# Manuale illustrato VZ FRITZ SMS

[English](en/Manual.md) · [Installazione](INSTALL-GITHUB.md) · [FAQ](FAQ.md)

Le schermate storiche riguardano v0.5.0. Polling, quota v3 e nuova localizzazione appartengono allo sviluppo 0.5.2-dev.0.

La guida è per FRITZ!Box 6850 LTE con FRITZ!OS 8.25 e Home Assistant Core 2026.12.4, verificati fisicamente. Altre combinazioni possono richiedere passaggi diversi. Per prima cosa verifica sul router che la SIM e il firmware supportino SMS; controlla la tariffa. Non aprire porte Internet per l'integrazione. Da un browser collegato alla tua LAN accedi al router fidato.

## 1. Crea un utente FRITZ!Box dedicato

1. Apri **Sistema → Utenti FRITZ!Box → Aggiungi utente**. Usa un nome dedicato, ad esempio `ha-sms`, e una password lunga, unica; non usare il tuo account personale.

![Modulo aggiunta utente reale e vuoto](img/router/03-router-aggiungi-utente.png)

2. Seleziona **Impostazioni del FRITZ!Box**. Sul firmware verificato Telefonia e Smart Home vengono attivati automaticamente e non sono deselezionabili separatamente. Lascia disattivati NAS, VPN e accesso da Internet. Non è un permesso espressamente SMS-only; proteggi l'account e mantienilo locale.

![Autorizzazioni osservate, prima del salvataggio](img/router/06-router-permessi-dedicato.png)

3. Applica la configurazione; completa l'eventuale conferma fisica richiesta dal FRITZ!Box.

## 2. Certificato pubblico HTTPS

Vai in **Internet → Abilitazioni → Servizi FRITZ!Box → Certificato**, premi *Scarica certificato (public key)*. Non importare certificati, non abilitare porte o accesso remoto. La verifica TLS nell'integrazione è distinta dalla fiducia del browser.

![Schermata vera del router, campi privati e impronta oscurati](img/router/05-router-certificato.png)

In Home Assistant puoi incollare il PEM pubblico (`-----BEGIN CERTIFICATE-----` ... `-----END CERTIFICATE-----`) oppure l'impronta SHA-256. Se il file è DER (ad es. `.cer`), in Terminale: `openssl x509 -inform DER -in boxcert.cer -noout -fingerprint -sha256`. Se è PEM: `openssl x509 -in boxcert.pem -noout -fingerprint -sha256`. La SHA-1 mostrata dal FRITZ!Box non è accettata. Non incollare chiavi private. Se il certificato cambia inaspettatamente, verifica l'autenticità del nuovo certificato prima di aggiornare l'integrazione.

## 3. Associa l'autenticatore TOTP

Nella scheda dell'utente dedicato cerca **Conferma via app (password monouso)** e premi Configurare autenticatore. Se già associato compare Modifica autenticatore. Completa eventuale conferma fisica; quando compare il QR, non chiuderlo prima di avere sia l'associazione sia il segreto Base32 dello stesso QR.

![Pannello reale dell'autenticatore già associato; dettagli privati oscurati](img/router/04-router-conferma-via-app.png)

- Il codice a sei cifre generato dall'app serve al router per confermare l'associazione; cambia periodicamente.
- Il **segreto Base32** associato a quel QR serve invece alla configurazione HA. Non va inviato in chat, né caricato su decodificatori online. Se il router mostra una chiave manuale, usa quella. Su macOS, se serve, il [lettore locale opzionale](strumenti/Decode-TOTP.swift) usa Vision senza rete e copia negli appunti il segreto; richiede Swift. Compila `swiftc Decode-TOTP.swift -o Decode-TOTP` e prova `./Decode-TOTP --selftest` con dati fittizi. Quindi avvia il programma, copia solo il QR negli appunti con Ctrl+Cmd+Shift+4 e selezionando il QR, premi Invio secondo le istruzioni del programma; non sovrascrivere gli appunti prima di incollare nel campo HA successivamente all'associazione. Sovrascrivi gli appunti subito dopo. Se il wizard genera un nuovo QR, ripeti entrambi i passaggi da quel QR.

[Conferma supplementare, supporto ufficiale FRITZ!Box](https://uk.fritz.com/service/knowledge-base/dok/FRITZ-Box-6850-LTE/3282_Extra-confirmation-to-configure-certain-functions/).

## 4. Installa e configura Home Assistant

Segui [l'installazione manuale da GitHub](INSTALL-GITHUB.md), poi cerca **VZ FRITZ!Box SMS (LAB)** in Dispositivi e servizi → Aggiungi integrazione. Imposta l'indirizzo LAN del router e il PEM o SHA-256; inserisci nome dell'utente dedicato, password e segreto TOTP Base32. Il wizard maschera password e segreto e non invia SMS. La chiave viene verificata con un test autorizzato; il controllo iniziale non prova il TOTP di invio.

Per cominciare lascia attiva solo la lettura; invio e cancellazione sono consensi distinti. Se configuri un destinatario Notify, deve essere un numero internazionale del destinatario autorizzato (`+` e prefisso internazionale). Completa la configurazione, apri la voce laterale **SMS**, premi Carica messaggi. Se il registro non compare, controlla certificato, credenziali e presenza della funzione nel router, senza bypassare la sicurezza.

[Registro LAB storico sintetico, tema scuro](evidenze/lab/9a0a596-dark-390.png)

## 5. Consultazione e gestione

- Ricarica mostra lo stato del registro sul router, con avviso a 90 e blocco dell'invio a 100; la plancia aggiorna su richiesta. In sviluppo Q02 è disponibile un’osservazione backend facoltativa, inizialmente disattivata ([guida e limiti](POLLING-SMS-Q02.md)). Filtra Tutti/Ricevuti/Inviati, cerca per numero o testo. Un mittente alfanumerico non consente una risposta con numero internazionale. Le direzioni ignote non sono indovinate.
- Per abilitare l'invio: Impostazioni → Dispositivi e servizi → integrazione → Configura → Impostazioni. Attiva **Consenti invio SMS**, poi **Verifica invio SMS** e controlla il destinatario prima di autorizzare il solo SMS di prova. Conferma la ricezione sul telefono. La funzione manuale richiede anche **Consenti invio manuale a numero confermato (separato da Notify)**. Dalla plancia premi Nuovo SMS, scrivi testo e numero, rivedi e conferma; non inviare a numeri non verificati. Notify mantiene il suo destinatario configurato. La lunghezza conservativa massima è 70 unità UTF-16, senza emoji/simboli non supportati dal router. Consulta [Notify e quota](NOTIFY-DISPONIBILITA-QUOTA.md) per blocchi e stato.
- Per cancellare abilita **Consenti cancellazione selettiva** in Impostazioni dell'integrazione. Apri un SMS e premi Rivedi eliminazione, oppure dal registro premi Seleziona (massimo 10 per operazione), controlla ogni anteprima, spunta il consenso e conferma. L'operazione è irreversibile. Se esito incerto, fermati e controlla il router. Non cancellare dati di terzi o usare cancellazione indiscriminata; un backup HA non recupera SMS eliminati. Dopo l'esito premi Ricarica.

### Verifica reale della cancellazione multipla su iPhone

| 1. Selezione | 2. Anteprima e consenso |
|---|---|
| ![Selezione 99 SMS](evidenze/iphone/iphone-proprietario-01-selezione-redatta.png) | ![Conferma di due](evidenze/iphone/iphone-proprietario-02-conferma-redatta.png) |

| 3. Esito del server | 4. Ricarica del registro |
|---|---|
| ![Due confermate e zero incerte](evidenze/iphone/iphone-proprietario-03-esito.png) | ![84 SMS dopo gestione](evidenze/iphone/iphone-proprietario-04-registro-84-redatto.png) |

*Schermate fisiche del proprietario, corpi dei messaggi oscurati. È documentato il lotto di due, non che tutte le 15 righe di differenza appartengano a una sola operazione.*

## 6. Automazioni e applicazioni

Dopo un test autorizzato puoi usare da script/automazione l'azione nativa `notify.send_message` con l'ID effettivo della tua entità Notify. Non automatizzare reinvii o cancellazioni. Il testo in uscita può essere registrato da Home Assistant; non inviare segreti. Esempio guidato della [sirena virtuale](ESEMPIO-ALLARME-SMS.md), disabilitata per impostazione iniziale. Per app fidate la normale API HA è utilizzabile con i permessi appropriati; un token HA non è un token limitato agli SMS. Non esporre il router né consegnare password o token amministrativi. Consulta [contratto degli esiti](CONTRATTO-BACKEND-ESITI-SMS.md).

## 7. Sicurezza e ripristino

Dopo un test puoi tornare in sola lettura, disabilitando invio, manuale ed eliminazione, affinché nessuna azione mutativa parta per errore. Non aggirare la guardia quota, non modificare database/marker a mano. Il backup HA non recupera i messaggi cancellati dal router. Gli SMS possono comportare costi SIM; per avvisi importanti verifica la disponibilità e predisponi un canale alternativo. Leggi [backup/rollback](ROLLBACK-QUOTA-SMS.md) e [rapporto di collaudo](RAPPORTO-LAB.md).


## 8. Riconfigurazione e lingua

Trova l’IP LAN nella panoramica rete del router o nei dettagli del gateway del dispositivo collegato. Per password/TOTP nuovi usa Riautenticazione quando richiesta oppure Riconfigura l’integrazione. Per IP o certificato usa Riconfigura dopo verifica indipendente dell’identità del router. Il flusso rifiuta il cambio simultaneo di IP e pin: ripristina temporaneamente l’indirizzo o certificato già verificato per cambiare un solo dato alla volta; se impossibile, conserva backup e ledger, disabilita tutto e configura nuovamente in sola lettura dopo rimozione dell’entry. La riautenticazione revoca verifica invio, invio manuale e cancellazione. Riabilita separatamente solo ciò che desideri; il test invio esplicito può comportare costo e il suo testo di prova fisso è in italiano.

Nel candidato di sviluppo la plancia usa la lingua del profilo HA (IT, EN, fallback EN); il cambio lingua revoca un consenso ancora aperto. Consulta le [limitazioni della verifica integrata](I18N-INTEGRATED-REFERTO-CODEX.md). I dati SMS restano nella lingua originaria. I form nativi spiegano i simboli neutri con una legenda nella lingua dell’utente: ✓ equivale ad accettazione router (non consegna), ⚠ a esito incerto. Le informazioni diagnostiche e gli identificatori di protocollo usano codici stabili.

## 9. Polling e diagnosi (sviluppo)

**Perché non vedo i messaggi caricarsi da soli?** Il polling osserva il registro in background e genera un evento per le automazioni quando rileva una variazione in ingresso dopo il primo ciclo di riferimento. Non aggiorna la plancia e non carica automaticamente i testi. Per consultare i messaggi premi **Carica messaggi** oppure **Ricarica**. Non serve tenere aperta la plancia affinché il polling funzioni; non è una garanzia di consegna o un avviso visivo automatico.

Solo dopo la prova hardware autorizzata, in Impostazioni abilita lettura e scegli osservazione 15/30/60 minuti (30 consigliato); Off disattiva. Il primo ciclo stabilisce la baseline. L’evento `vz_fritz_sms_incoming_observed` è vuoto e non certifica nuovi SMS non letti; può essere registrato l’orario. Mancano ancora prove hardware direzione/new unread ed effetti smsList; le risposte SID/BlockTime vanno osservate naturalmente o simulate nel LAB, senza provocare un blocco reale. Nessun avviso garantito a HA spento. Dopo un arresto per BlockTime, autenticazione o saturazione, il polling resta fermo fino a reload esplicito dopo verifica della causa. Con SID zero e BlockTime positivo nel POST, la riautenticazione manuale riuscita è richiesta prima di riattivare gli accessi automatici nel processo corrente. Scarica diagnostica nativa per esaminare codici di stop; non condividere configurazioni o token. Usa `vz_fritz_sms.delivery_status` per l’ultimo esito e il tempo di attesa quota, senza testo o numero. Consulta [polling](POLLING-SMS-Q02.md), [quota](ROLLBACK-QUOTA-SMS.md) e [FAQ](FAQ.md).


### Esempio: avviso locale quando il polling osserva una variazione

Dopo aver verificato il polling, puoi usare [il pacchetto di esempio italiano](../examples/incoming-observation-demo.yaml). Installa una sola variante linguistica. L’automazione è disattivata all’avvio e va attivata volontariamente in Impostazioni → Automazioni e scene; crea una notifica persistente in Home Assistant con ID fisso, senza inviare SMS, cambiare l’allarme o esporre numero e testo. In Strumenti per sviluppatori → Eventi, emetti `vz_fritz_sms_incoming_observed` con dati `{}` per provare solo il collegamento dell’automazione; non è una prova di ricezione o polling fisico. L’evento può provenire da altro codice HA: non è un comando autenticato e non garantisce un SMS nuovo o non letto. Disattiva l’esempio dopo la prova. [Dettagli e privacy](POLLING-SMS-Q02.md).

### Esiti e quota nel candidato LAB

Le prenotazioni effettuate prima di un blocco contano anche se l’SMS non è
partito. La plancia distingue margine sessione insufficiente prima o dopo la
prenotazione, messaggio di risposta cambiato e pausa di autenticazione. Il
tempo residuo di quota, quando disponibile, indica il minimo per il limite
rilevato e le altre finestre possono ancora bloccare. Un registro degli esiti
non disponibile sospende la cancellazione; un'operazione interrotta richiede
controllo del registro e degli esiti. La conferma nativa con esito precedente
incerto presenta un avviso dedicato e richiede il consueto consenso.
