# Installazione e aggiornamento da GitHub

[English](en/INSTALL.md) · [Manuale](Manuale.md) · [FAQ](FAQ.md)

Versione: [v0.5.2](https://github.com/Victtor968/VZ-FRITZ-SMS/releases/tag/v0.5.2). Il collaudo storico in fondo riguarda v0.5.0; per quella versione usa il manuale del tag.

## Requisiti

- Home Assistant (versione verificata: Core 2026.12.4); accesso amministrativo; FRITZ!Box con funzione SMS e SIM attiva, sulla stessa rete locale.
- Backup di Home Assistant verificato, accesso ai file di configurazione. Il backup HA non recupera gli SMS cancellati nel router.
- Non usare altre versioni assumendo compatibilità garantita. Il nome mostrato nell'integrazione esatta verificata è `VZ FRITZ!Box SMS (LAB)`; la release conserva il codice già collaudato.

## Installazione manuale del pacchetto

1. Apri le **Releases** del repository pubblico VZ-FRITZ-SMS e scegli `v0.5.2`. Scarica `VZ-FRITZ-SMS-0.5.2.zip` e `SHA256SUMS-0.5.2.txt`. Non scaricare copie da fonti non fidate.
2. Verifica l'hash del ZIP. Su macOS: `shasum -a 256 -c SHA256SUMS-0.5.2.txt`; su Linux: `sha256sum -c SHA256SUMS-0.5.2.txt`. Su Windows PowerShell: `Get-FileHash VZ-FRITZ-SMS-0.5.2.zip -Algorithm SHA256` e confronta con il file. Se non coincide, interrompi.
3. Estrai l'archivio; copia la directory `custom_components/vz_fritz_sms` nella directory di configurazione HA, creando `custom_components` se non esiste. Il file deve trovarsi in `<config>/custom_components/vz_fritz_sms/manifest.json`, senza cartelle duplicate. Non copiare test, immagini del manuale o credenziali.
4. In Strumenti per sviluppatori → YAML, verifica configurazione e riavvia soltanto Home Assistant se nessuna attività importante è in esecuzione. Attendi avvio completo.
5. Impostazioni → Dispositivi e servizi → Aggiungi integrazione, cerca VZ FRITZ!Box SMS (LAB). Segui la [guida](Manuale.md) per configurare router, credenziali e sola lettura. Non attivare invio o cancellazione prima della verifica del registro.

Non è attestata qui la presenza nel catalogo ufficiale HACS; questa procedura manuale non richiede HACS. Il gate ZIP v0.5.0 è documentato sotto.

## Aggiornamento

Prima di sostituire i file, sospendi automazioni e azioni SMS e attendi tutte le operazioni in corso; verifica di poter fermare Core in sicurezza. Esegui un backup verificato; con Core fermo conserva insieme `.storage/vz_fritz_sms_attempts.sqlite3`, `.storage/vz_fritz_sms_delete.sqlite3` e i relativi file `.initialized` ed eventuali `-journal`. In un aggiornamento ordinario in-place non modificare consensi e destinatario: disabilitare l’invio nell’integrazione revoca la verifica e richiede un nuovo test. Per un rollback o se non puoi impedire altre operazioni, disabilita le funzioni mutative e segui la procedura specifica. Segui [ripristino quota](ROLLBACK-QUOTA-SMS.md) prima di sostituire i file. Non cancellare o manipolare i ledger; in caso di storico incompleto o quota effettivamente esaurita, rispetta l’attesa indicata dal sistema. La transizione v5 da storico solo orario applica 5/ora per 24 ore verificate e il tetto giornaliero sui tentativi noti. Dopo il riavvio prova prima la sola lettura. Riattiva le automazioni solo dopo aver verificato il sistema. La verifica del destinatario resta valida se configurazione e credenziali sono invariate e valide.

Dopo il riavvio completo ricarica completamente il browser, anche su iPhone. Se la plancia è ancora vecchia, chiudi le schede HA e svuota la cache del sito. Verifica che il pacchetto includa tutti i file del [componente](INVENTARIO-COMPONENTE.md), in particolare i tre moduli JS. Non mescolare file di versioni diverse.

## HACS (repository personalizzato)

Se hai già HACS, apri HACS → menu → Repository personalizzati, inserisci l’URL del repository pubblico e scegli Integrazione. Se il repository è accettato, scegli la versione v0.5.2 e verifica che la directory del componente sia completa. Riavvia e segui il manuale. Questo percorso non è stato collaudato: se HACS non accetta il repository usa lo ZIP verificato.

## Disinstallazione

Disabilita polling e funzioni mutative, attendi il termine delle operazioni, rimuovi l’integrazione da Dispositivi e servizi, elimina la cartella del componente (oppure rimuovila da HACS), riavvia e ricarica il browser. Rimuovi eventuali automazioni e package demo. I ledger in .storage possono restare: conservali con marker e journal SQLite per non perdere la storia della quota. Non cancellarli per sbloccare invii. Sul FRITZ!Box revoca o elimina l’utente dedicato se non serve più; i backup HA precedenti possono ancora contenere password e TOTP.

## Collaudo eseguito da repository pubblico il 1 gennaio 2027 · PASS

Dopo la verifica di privacy e la preparazione del prerelease 0.5.0, il nuovo repository pubblico è stato aperto solo dopo aver confermato che l'archivio LAB rimaneva privato. Il coordinatore ha scaricato realmente ZIP e checksum dagli URL pubblici **senza autenticazione** (`curl -q -fLsS`); clone del tag con `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_TERMINAL_PROMPT=0`, `credential.helper=`. SHA-256 `efd375ddff534e0640013b984d23df21e000b11826b22eaaad74be66ee47ac5d` verificato sul download, 109008 byte; tag pubblico `f234e6cc4a6ed26cbe156d1fc156b76654ab177a`. ZIP valido, 23 file tra componente e avvisi legali, estratti solamente i 18 del componente nella configurazione fresca; confronto 18/18 tra ZIP, tag e candidato fisico 9a0a596.

| Passo eseguito | Esito osservato |
|---|---|
| Nuovo Docker Core 2026.12.4 da directory vuota salvo componente e config base | Rete Docker interna isolata, router TLS fittizio, proxy solo localhost, nessuna connessione alla LAN di produzione. |
| Onboarding nativo Chrome | Nuovo utente esclusivamente sintetico, nessuna posizione reale, analisi/telemetria tutte OFF. Nessun ripristino di vecchie configurazioni. |
| Aggiungi integrazione | Ricerca VZ FRITZ!Box SMS (LAB) con icona locale realmente visibile, wizard 1 router/PEM o SHA-256, 2 credenziali mascherate, TOTP, entrambi consensi inizialmente OFF. Lettura ON, invio OFF; creazione nativa riuscita. |
| Plancia SMS | Voce laterale visibile, 12 messaggi fittizi caricati, Nuovo SMS e Seleziona disabilitati; filtro Ignote esplicito, resa chiara osservata direttamente su Chrome. |
| Funzioni e destinatario | Invio abilitato sul solo destinatario sintetico, manuale e delete ancora OFF; verifica nativa senza consenso rifiutata con messaggio esplicito, poi consenso singolo e successo. |
| Effetto del mock | 12→13 messaggi, un nuovo SMS sintetico registrato, SQLite `router_accepted` esattamente 1 e `quick_check` OK. Nessun SMS reale o costo SIM. |
| Riavvio del solo nuovo container Core | Plancia torna disponibile, 13 SMS fittizi letti, registro tentativi mantiene 1 accettato, integrità e 18 hash invariati. |
| Regressioni dal download pubblico | 309/309 Python e 7 script Core, 1988/1988 istruzioni, 666/666 rami; overlay dei file dallo ZIP su test del clone pubblico. 98/98 JS, 1119 istruzioni, 143 funzioni, 881 rami, 794 linee, tutti 100%, nessuna esclusione/skip. Exit 0 entrambi. |

Il wizard e la plancia sono stati osservati direttamente nel browser Chrome reale sull'istanza fresca; non sono fotografie di un altro prodotto né prove su iPhone fisico per questa fase. La normale integrazione Radio Browser non si configura senza Internet nell'ambiente volutamente isolato: non è un difetto VZ FRITZ SMS. Il test di installazione pubblico non coinvolge il Raspberry di produzione, già collaudato separatamente sul codice identico. Al termine sono stati fermati solo i tre container di questa prova. [Risultati strutturati](evidenze/lab/public-installation.json) · [Rapporto LAB](RAPPORTO-LAB.md).

**Gate di distribuzione manuale superato** nell'ambito provato. Nessuna certificazione Marketplace/HACS, altri firmware o disponibilità critica. Il tag 0.5.0 resta immutato; questa è un'appendice documentale successiva al collaudo.
