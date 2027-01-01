# Referto individuale Codex · SMS-Q01 Fase 2

Candidato isolato LAB, HEAD verificato `6b3178ee945abda9d54973f71b18629ec85879fd`. Modifiche locali non committate. Consultati il Council, il referto P3 di Claude e il manifesto testuale APPROVED-DEVELOPER-SKILL.json. Il manifesto non ha conferito ulteriori permessi.

## Intervento

- Impostazioni amministrative con scelta chiusa Prudente (predefinita, 1/60 s, 5/ora, 20/24h) e Domotica (1/60 s, 12/ora, 30/24h). Finestre mobili, tetto assoluto 30, tutti gli stati contati. Profilo invalido blocca l'invio.
- SQLite v3 mantiene l'autorità unica e la transazione BEGIN IMMEDIATE. Cambiare profilo, ricaricare o ripristinare la configurazione non tocca il registro. Il clock guard usa 24 ore monotone di quarantena per registri preesistenti, anche vuoti, e per ogni discontinuità o reboot.
- Scelta conservativa esplicita: ho mantenuto la quarantena piena di 24 ore perché un rebase con disponibilità dopo un'ora richiederebbe una dimostrazione ulteriore della conservazione di tutti i tentativi pre-boot. Migrazione e attese conservano ID, timestamp ed esiti. Solo dopo l'intera attesa e alla prenotazione successiva le righe fuori dalla finestra vengono potate. Una nuova creazione verificata in transazione non richiede quarantena.
- Latch d'integrità sull'istanza globale della quota: la perdita simultanea osservata di DB e marker dopo inizializzazione blocca anche dopo reload o ripristino a caldo. Non è un secondo contatore. Un backup storico può perdere tentativi e non garantisce la quota. La procedura di rollback è aggiornata.
- Traduzioni HA it/en/strings per profili e messaggi. Gli errori backend indicano attesa residua per la finestra che blocca. Diagnostica con soli booleani aggregati. La plancia può già mostrare il messaggio del backend e il conto alla rovescia di clock hold.
- RouterClient, TLS, TOTP, autorizzazioni, preflight capacità 100, frontend JS e polling non modificati. La verifica del contratto strutturale di prenotazione rimane di livello interno: i due chiamanti di produzione usano il ledger, ma un futuro chiamante interno scorretto potrebbe introdurre una falsa prenotazione (P3-5). Nessuna nuova rotta di invio.

## Test e mutazioni

Inventario nominale: 325 ID, conservati tutti i 316 originari e aggiunti nove scenari. Rimappati i confini temporali, la potatura, la migrazione e i messaggi mutati. Il test Core condiviso include ora conferma della plancia e variazione profilo via OptionsFlow. Due dei sette script Core sono adattati alle nuove attese e alla allowlist diagnostica, l'inventario dei sette è conservato. Il gate CI e lab-check eseguono ora esplicitamente la mutazione; nessuna modifica alle soglie di coverage o aggiunta di esclusioni.

| Comando effettivo | Risultato osservato |
|---|---|
| `git rev-parse HEAD` | Hash atteso |
| `python3 -m tests.check_sms_q01_mutations --offline-import-only` | 71 scenari con SQLite reale e ID boot sintetico, tutti passati. 13/13 mutazioni rilevate da asserzioni: le sei originali, soglia e finestra giornaliera, latch, concorrenza BEGIN IMMEDIATE con transazioni sovrapposte, revoca sotto lock, cancellazione e ID booleano. |
| Verifica Python inline con sorgente baseline ottenuto da `git show HEAD:custom_components/vz_fritz_sms/budget.py` | Versione precedente rifiuta reserve/status/settle su DB v3, impronte byte per byte dei file invariate. |
| `python3 -m tests.acceptance_unittest` | Gate non superato: inventario effettivo di discovery differente per import mancanti nell'ambiente locale. |
| `python3 -m unittest tests.test_notify_quota` | ImportError: homeassistant assente. Nessuno scenario Core di questa suite eseguito. |
| Python inline con `ast.parse`, `json.loads` e confronto inventario Git | Sintassi Python e JSON valida, inventario originario conservato, strings/en identici, sette runtime. |
| `bash -n tests/lab-check.sh`, `git diff --check` | Pass |

Python locale 3.14.3 su macOS. Non installate dipendenze; Home Assistant Core, aiohttp, pyotp e coverage non disponibili nel Python locale. L'opzione offline usa stub di sola importazione per HTTP/TOTP, nessun invio o socket. La prova rollback è locale e sintetica. I test reali delle vie Notify, OptionsFlow e plancia sono predisposti nell'inventario, ma il loro esito e il coverage integrale richiedono l'ambiente Core già autorizzato per il gate successivo. Non eseguiti Docker, rete, HA reale, JavaScript browser, altri agenti o API. Nessun commit, push o release.

## Verdetto individuale

Implementazione candidata e gate parziale offline positivi. **GO per revisione e gate LAB successivi, verdetto di accettazione completo sospeso.** Il 100% statement/branch con zero esclusioni e il risultato Core/JS della Fase 2 non sono dimostrati. La durata di 24 ore dopo blackout è un impatto operativo rilevante; la verifica fisica e indipendente spetta al coordinatore.

Nuovo file documentale nell'inventario della consegna: questo referto, richiamato da docs/CI.md. Nessun nuovo file di test.
