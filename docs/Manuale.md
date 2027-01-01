# Manuale illustrato VZ FRITZ SMS

[English](en/Manual.md) · [Installazione](INSTALL-GITHUB.md) · [FAQ](FAQ.md)

Le schermate storiche riguardano v0.5.0. Polling, quota v5 e plancia bilingue riguardano la versione 0.5.2. La precedente 0.5.0 ha plancia italiana e quota 1/min, 5/ora.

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

In Home Assistant puoi incollare il PEM pubblico (`-----BEGIN CERTIFICATE-----` ... `-----END CERTIFICATE-----`) oppure l'impronta SHA-256. Se il file è DER (ad es. `.cer`), in Terminale: `openssl x509 -inform DER -in boxcert.cer -noout -fingerprint -sha256`. Se è PEM: `openssl x509 -in boxcert.pem -noout -fingerprint -sha256`. Incolla solo l’impronta dopo `=` (non la dicitura `sha256 Fingerprint=`). La SHA-1 mostrata dal FRITZ!Box non è accettata. Non incollare chiavi private. Se il certificato cambia inaspettatamente, verifica l'autenticità del nuovo certificato prima di aggiornare l'integrazione.

## 3. Associa l'autenticatore TOTP

Nella scheda dell'utente dedicato cerca **Conferma via app (password monouso)** e premi Configurare autenticatore. Se già associato compare Modifica autenticatore. Completa eventuale conferma fisica; quando compare il QR, non chiuderlo prima di avere sia l'associazione sia il segreto Base32 dello stesso QR.

![Pannello reale dell'autenticatore già associato; dettagli privati oscurati](img/router/04-router-conferma-via-app.png)

- Il codice a sei cifre generato dall'app serve al router per confermare l'associazione; cambia periodicamente.
- Il **segreto Base32** associato a quel QR serve invece alla configurazione HA. Non va inviato in chat, né caricato su decodificatori online. Se il router mostra una chiave manuale, usa quella. Su macOS, se serve, il [lettore locale opzionale](strumenti/Decode-TOTP.swift) usa Vision senza rete e copia negli appunti il segreto; richiede Swift. Compila `swiftc Decode-TOTP.swift -o Decode-TOTP` e prova `./Decode-TOTP --selftest` con dati fittizi. Poi copia solo il QR negli appunti con Ctrl+Cmd+Shift+4, avvia `./Decode-TOTP` e incolla subito la chiave nel campo HA. Il programma legge gli appunti all’avvio, non attende Invio. Evita Appunti universali e gestori degli appunti durante la procedura; sovrascrivi gli appunti subito dopo. Se il wizard genera un nuovo QR, ripeti entrambi i passaggi da quel QR.

[Conferma supplementare, supporto ufficiale FRITZ!Box](https://uk.fritz.com/service/knowledge-base/dok/FRITZ-Box-6850-LTE/3282_Extra-confirmation-to-configure-certain-functions/).

## 4. Installa e configura Home Assistant

Segui [l'installazione manuale da GitHub](INSTALL-GITHUB.md), poi cerca **VZ FRITZ!Box SMS (LAB)** in Dispositivi e servizi → Aggiungi integrazione. Imposta l'indirizzo LAN del router e il PEM o SHA-256; inserisci nome dell'utente dedicato, password e segreto TOTP Base32. Il wizard maschera password e segreto e non invia SMS. Home Assistant conserva entrambi nella configurazione locale dell’integrazione (`.storage`), insieme al destinatario: proteggi l’accesso amministrativo, i file e i backup con cifratura e non condividerli. La chiave viene verificata con un test autorizzato; il controllo iniziale non prova il TOTP di invio.

Per cominciare attiva solo la lettura; invio e cancellazione sono consensi distinti. Se configuri un destinatario Notify, deve essere un numero internazionale del destinatario autorizzato (`+` e prefisso internazionale). Completa la configurazione, apri la voce laterale **SMS**: la plancia amministrativa in primo piano avvia una sola lettura. Usa Carica messaggi o Ricarica se necessario. Se il registro non compare, controlla certificato, credenziali e presenza della funzione nel router, senza bypassare la sicurezza.

[Registro LAB storico sintetico, tema scuro](evidenze/lab/9a0a596-dark-390.png)

## 5. Consultazione e gestione

- Ricarica mostra lo stato del registro sul router, con avviso a 90 e blocco dell'invio a 100; la plancia aggiorna su richiesta. In 0.5.2 è disponibile un’osservazione backend sperimentale facoltativa, inizialmente disattivata ([guida e limiti](POLLING-SMS-Q02.md)). Filtra Tutti/Ricevuti/Inviati, cerca per numero o testo. Un mittente alfanumerico non consente una risposta con numero internazionale. Le direzioni ignote non sono indovinate.
- Per abilitare l'invio: Impostazioni → Dispositivi e servizi → integrazione → Configura → Impostazioni. Attiva **Consenti invio SMS**, poi **Verifica invio SMS** e controlla il destinatario prima di autorizzare il solo SMS di prova. Conferma la ricezione sul telefono. La funzione manuale richiede anche **Consenti invio manuale a numero confermato (separato da Notify)**. All’apertura la plancia acquisisce il registro: appena l’operazione termina premi Nuovo SMS. Se il caricamento fallisce o la sessione scade, usa Carica messaggi / Ricarica, scrivi testo e numero, rivedi e conferma; non inviare a numeri non verificati. Notify mantiene il suo destinatario configurato. L’integrazione applica il limite di 70 unità UTF-16 e rifiuta emoji e simboli come `°` (scrivi `30 C`); non tronca né suddivide il testo. Un riavvio ordinario o un aggiornamento che conserva configurazione e verifica non richiede un altro SMS di prova. Consulta [Notify e quota](NOTIFY-DISPONIBILITA-QUOTA.md) per blocchi e stato.
- La cancellazione è sperimentale. Per cancellare abilita **Consenti cancellazione selettiva** in Impostazioni dell'integrazione. Apri un SMS e premi Rivedi eliminazione, oppure dal registro premi Seleziona (massimo 10 per operazione), controlla ogni anteprima, spunta il consenso e conferma. L'operazione è irreversibile. Se esito incerto, fermati e controlla il router. Non cancellare dati di terzi o usare cancellazione indiscriminata; un backup HA non recupera SMS eliminati. Dopo l'esito premi Ricarica.

### Verifica reale della cancellazione multipla su iPhone

| 1. Selezione | 2. Anteprima e consenso |
|---|---|
| ![Selezione 99 SMS](evidenze/iphone/iphone-proprietario-01-selezione-redatta.png) | ![Conferma di due](evidenze/iphone/iphone-proprietario-02-conferma-redatta.png) |

| 3. Esito del server | 4. Ricarica del registro |
|---|---|
| ![Due confermate e zero incerte](evidenze/iphone/iphone-proprietario-03-esito.png) | ![84 SMS dopo gestione](evidenze/iphone/iphone-proprietario-04-registro-84-redatto.png) |

*Schermate fisiche del proprietario, corpi dei messaggi oscurati. È documentato il lotto di due, non che tutte le 15 righe di differenza appartengano a una sola operazione.*

## 6. Automazioni e applicazioni

Dopo un test autorizzato puoi usare da script/automazione l'azione nativa `notify.send_message` con l'ID effettivo della tua entità Notify. Non automatizzare reinvii o cancellazioni. Un utente con permesso di controllo dell’entità Notify può inviare al destinatario fisso e consumare quota; la gestione della plancia resta amministrativa. Home Assistant salta senza errore un’entità indisponibile: non parte né viene accodato alcun SMS. Lo stato `unknown` prima del primo invio Notify non è indisponibilità. Una quota ordinaria esaurita restituisce invece errore. Usa un canale indipendente per gli avvisi importanti.

```yaml
action: notify.send_message
target:
  entity_id: notify.example_sms
data:
  message: "Avviso dimostrativo"
```

Sostituisci l’ID con il tuo; non inserire un titolo o un altro destinatario. Il testo in uscita può essere registrato da Home Assistant; non inviare segreti. Esempio guidato della [sirena virtuale](ESEMPIO-ALLARME-SMS.md), disabilitata per impostazione iniziale. Per app fidate la normale API HA è utilizzabile con i permessi appropriati; un token HA non è un token limitato agli SMS. Non esporre il router né consegnare password o token amministrativi. Consulta [contratto degli esiti](CONTRATTO-BACKEND-ESITI-SMS.md).

## 7. Sicurezza e ripristino

Dopo un test puoi tornare in sola lettura, disabilitando invio, manuale ed eliminazione, affinché nessuna azione mutativa parta per errore. Non aggirare la guardia quota, non modificare database/marker a mano. Il backup HA non recupera i messaggi cancellati dal router. Gli SMS possono comportare costi SIM; per avvisi importanti verifica la disponibilità e predisponi un canale alternativo. Leggi [backup/rollback](ROLLBACK-QUOTA-SMS.md) e [rapporto di collaudo](RAPPORTO-LAB.md).


## 8. Riconfigurazione e lingua

Trova l’IP LAN nella panoramica rete del router o nei dettagli del gateway del dispositivo collegato. Per password/TOTP nuovi usa Riautenticazione quando richiesta oppure Riconfigura l’integrazione. Per IP o certificato usa Riconfigura dopo verifica indipendente dell’identità del router. Il flusso rifiuta il cambio simultaneo di IP e pin: ripristina temporaneamente l’indirizzo o certificato già verificato per cambiare un solo dato alla volta; se impossibile, conserva backup e ledger, disabilita tutto e configura nuovamente in sola lettura dopo rimozione dell’entry. Riconfigura e la riautenticazione revocano verifica invio, invio manuale e cancellazione. Riabilita separatamente solo ciò che desideri; il test invio esplicito può comportare costo e il suo testo di prova fisso è in italiano.

Nella versione 0.5.2 la plancia usa la lingua del profilo HA (IT, EN, fallback EN); il cambio lingua revoca un consenso ancora aperto. Consulta le [FAQ e risoluzione problemi](FAQ.md). I dati SMS restano nella lingua originaria. I form nativi spiegano i simboli neutri con una legenda nella lingua dell’utente: ✓ equivale ad accettazione router (non consegna), ⚠ a esito incerto. Le informazioni diagnostiche e gli identificatori di protocollo usano codici stabili.

## 9. Polling e diagnosi (0.5.2, sperimentale)

**Prova di ricezione da iPhone:** in Messaggi indirizza un SMS alla SIM del FRITZ!Box e scrivi solo nel campo del testo, lasciando vuoto **Oggetto**. Nel collaudo del proprietario, compilare Oggetto ha causato un mancato recapito; il progetto tratta SMS testuali, non MMS. La sola bolla verde non certifica la ricezione sul router. Vedi anche [differenze fra iMessage, RCS e SMS/MMS](https://support.apple.com/it-it/104972).

**Perché non vedo i messaggi caricarsi da soli?** Il polling osserva il registro in background e genera un evento per le automazioni quando rileva una variazione in ingresso dopo il primo ciclo di riferimento. La lettura iniziale avviene una sola volta all’apertura visibile della plancia amministrativa e non dipende dal polling. Durante la consultazione il polling non aggiorna la plancia: premi **Ricarica** per visualizzare nuovi SMS. A sessione scaduta o errore, premi Carica messaggi; non avvengono retry impliciti. Non serve tenere aperta la plancia affinché il polling funzioni; non è una garanzia di consegna o un avviso visivo automatico.

Il polling è inizialmente disattivato. In un ambiente controllato, in Impostazioni abilita lettura e scegli osservazione 15/30/60 minuti (30 suggerito come equilibrio fra frequenza e accessi al router); Off disattiva. Il primo ciclo stabilisce la baseline. L’evento `vz_fritz_sms_incoming_observed` è vuoto e non certifica nuovi SMS non letti; può essere registrato l’orario. Mancano ancora prove hardware direzione/new unread ed effetti smsList; le risposte SID/BlockTime vanno osservate naturalmente o simulate nel LAB, senza provocare un blocco reale. Nessun avviso garantito a HA spento. Dopo un arresto per BlockTime, autenticazione o saturazione, il polling resta fermo fino a reload esplicito dopo verifica della causa. Con SID zero e BlockTime positivo nel POST, la riautenticazione manuale riuscita è richiesta prima di riattivare gli accessi automatici nel processo corrente. Scarica diagnostica nativa per esaminare codici di stop; non condividere configurazioni o token. Come amministratore, da Strumenti per sviluppatori (non da automazione), usa `vz_fritz_sms.delivery_status` per l’ultimo esito, l’attesa effettiva e l’eventuale transizione quota, senza testo o numero. Consulta [polling](POLLING-SMS-Q02.md), [quota](ROLLBACK-QUOTA-SMS.md) e [FAQ](FAQ.md).


### Esempio: avviso locale quando il polling osserva una variazione

Dopo aver verificato il polling, puoi usare [il pacchetto di esempio italiano](../examples/incoming-observation-demo.yaml). Installa una sola variante linguistica. L’automazione è disattivata all’avvio e va attivata volontariamente in Impostazioni → Automazioni e scene; crea una notifica persistente in Home Assistant con ID fisso, senza inviare SMS, cambiare l’allarme o esporre numero e testo. In Strumenti per sviluppatori → Eventi, emetti `vz_fritz_sms_incoming_observed` con dati `{}` per provare solo il collegamento dell’automazione; non è una prova di ricezione o polling fisico. L’evento può provenire da altro codice HA: non è un comando autenticato e non garantisce un SMS nuovo o non letto. Disattiva l’esempio dopo la prova. [Dettagli e privacy](POLLING-SMS-Q02.md).

### Esiti e quota in 0.5.2

Le prenotazioni effettuate prima di un blocco contano anche se l’SMS non è
partito. La plancia distingue margine sessione insufficiente prima o dopo la
prenotazione, messaggio di risposta cambiato e pausa di autenticazione. Il
tempo residuo di quota, quando disponibile, indica il minimo per il limite
rilevato e le altre finestre possono ancora bloccare. Un registro degli esiti
non disponibile sospende la cancellazione; un'operazione interrotta richiede
controllo del registro e degli esiti. La conferma nativa con esito precedente
incerto presenta un avviso dedicato e richiede il consueto consenso.
