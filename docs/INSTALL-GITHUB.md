# Installazione e aggiornamento da GitHub

## Requisiti

- Home Assistant (versione verificata: Core 2026.12.4); accesso amministrativo; FRITZ!Box con funzione SMS e SIM attiva, sulla stessa rete locale.
- Backup di Home Assistant verificato, accesso ai file di configurazione. Il backup HA non recupera gli SMS cancellati nel router.
- Non usare altre versioni assumendo compatibilità garantita. Il nome mostrato nell'integrazione esatta verificata è `VZ FRITZ!Box SMS (LAB)`; la release conserva il codice già collaudato.

## Installazione manuale del pacchetto

1. Apri le **Releases** del repository pubblico VZ-FRITZ-SMS e scegli `v0.5.0` (se indicato come prerelease, è il candidato di collaudo). Scarica `VZ-FRITZ-SMS-0.5.0.zip` e `SHA256SUMS-0.5.0.txt`. Non scaricare copie da fonti non fidate.
2. Verifica l'hash del ZIP. Su macOS: `shasum -a 256 -c SHA256SUMS-0.5.0.txt`; su Linux: `sha256sum -c SHA256SUMS-0.5.0.txt`. Su Windows PowerShell: `Get-FileHash VZ-FRITZ-SMS-0.5.0.zip -Algorithm SHA256` e confronta con il file. Se non coincide, interrompi.
3. Estrai l'archivio; copia la directory `custom_components/vz_fritz_sms` nella directory di configurazione HA, creando `custom_components` se non esiste. Il file deve trovarsi in `<config>/custom_components/vz_fritz_sms/manifest.json`, senza cartelle duplicate. Non copiare test, immagini del manuale o credenziali.
4. In Impostazioni → Strumenti → YAML, verifica configurazione e riavvia soltanto Home Assistant se nessuna attività importante è in esecuzione. Attendi avvio completo.
5. Impostazioni → Dispositivi e servizi → Aggiungi integrazione, cerca VZ FRITZ!Box SMS (LAB). Segui la [guida](Manuale.md) per configurare router, credenziali e sola lettura. Non attivare invio o cancellazione prima della verifica del registro.

Non è attestata qui la presenza nel catalogo ufficiale HACS; questa procedura manuale non richiede HACS. Il ZIP pubblico deve essere verificato da un'installazione pulita prima di dichiarare concluso il gate di distribuzione.

## Aggiornamento

Disabilita tutte le funzioni mutative, verifica che non ci siano operazioni pendenti, esegui il backup e conserva in modo coerente database e marker quota/eliminazione. Segui [ripristino quota](ROLLBACK-QUOTA-SMS.md) prima di sostituire i file. Non cancellare o manipolare i ledger; se la migrazione crea un'attesa prudenziale di 60 minuti, attendi naturalmente. Dopo il riavvio prova prima la sola lettura. Ripristina solo i consensi effettivamente desiderati dopo aver verificato il sistema.
