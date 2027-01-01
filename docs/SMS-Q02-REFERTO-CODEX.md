# Referto individuale Codex · SMS-Q02

**Esito:** sviluppo parziale implementato e verificato offline. Gate completo
non eseguito. Nessuna autorizzazione di release.

Base verificata con Git: `5e48f5af0fde185ced56eea69d586815793ed0d4`.
Modifiche nella copia isolata candidate, senza commit. Letti tutti e quattro
gli input del Council, inclusi policy LAB e manifesto skill approvato. Le
evidenze riportate per Fase 2 appartengono alla base, non alle modifiche Q02.

## Modifiche

- Quota: correzione wall clock sullo stesso boot conserva la scadenza
  monotona anche quando è osservata a scadenza. Migrazione e nuovo boot
  mantengono 24 ore. Orologio/boot non verificabile blocca.
- Testimone RAM: sequenza e digest di righe, schema e guardia, sotto lock
  locale e transazione SQLite. Regressione a caldo blocca reserve e settle.
  Il testimone non è indipendente dal processo. Un restore completo con
  Core riavviato sullo stesso host può perdere lo storico: test esplicito.
- Notify: distinzione diagnostica tra store, attesa e hold clear, timer
  locale di 15 minuti per un errore store, timer monotono per l'attesa
  nota. Il dispatcher può ancora saltare un'entità indisponibile; esempio
  alternativo documentato. Tentativi falliti contano contro la quota.
- Polling: coordinator nativo con listener runtime, opt-in tramite selezione
  separata OFF/15/30/60, 30 consigliato. Lettura necessaria, skip lock e
  coda, timeout lettura 30 s più logout protetto (15 s per richiesta).
  Cache HMAC in RAM, baseline, massimo un evento senza payload per ciclo.
  Backoff e stop auth/BlockTime. Nessuna scrittura SMS o ledger dal polling.
  La soluzione usa il dettaglio interno asyncio Lock._waiters per evitare
  di accodarsi dietro un'operazione già in attesa; da verificare su Core.
- Cataloghi inglese/italiano e fonte strings coerenti, manifest riordinato
  e requisito pyotp >=2.10.0. CI conserva immagine e versione effettiva
  pinned. Fase generale i18n plancia/servizi e pseudo-locale ancora aperta.

## Comandi effettivi

| Comando | Risultato |
|---|---|
| `git rev-parse HEAD` | hash base atteso |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m tests.check_sms_q01_mutations --offline-import-only` | 73 test offline passati, 15 mutazioni rilevate |
| Script Python locale, ast.parse su componenti e test; json.load e confronto chiavi/placeholder | PASS, 151 foglie cataloghi, strings = en |
| Confronto inventario con `git show HEAD:tests/expected_python_scenarios.json` | tutti i 325 ID presenti, 330 previsti |
| `git diff --check` | PASS |
| `docker image ls` | permission denied sul socket Docker locale |
| `bash tests/lab-check.sh` | interrotto su docker image inspect, permission denied |
| `python3 -m pip show homeassistant aiohttp pyotp voluptuous` | pacchetti assenti nel Python locale 3.14.3 |

La modalità offline usa solo import stub e SQLite, come previsto dallo script
preesistente. Non attesta il funzionamento Home Assistant. Il gate 100%
statement/branch con zero esclusioni, sette scenari Core, esecuzione dei 330
test, gate JS, Hassfest e versione effettiva pyotp restano da verificare.
I nuovi test nativi polling e Notify sono presenti ma non eseguiti. Le
asserzioni precedenti sul riavvio del timer durante hold sono aggiornate
alla decisione Council, conservando gli ID originali.

## Limiti aperti

- Non è possibile certificare compatibilità del coordinator, del suo
  lifecycle e delle traduzioni native senza Core reale. Mancano ancora prove
  esaustive di concorrenza, timeout, capacità, permessi, cancellazione e
  mutazioni negative specifiche del polling. Non si può dichiarare copertura
  completa. I test P3 su reauth profilo non predefinito e downgrade effettivo
  v3 con codice vecchio richiedono ulteriori prove.
- BlockTime polling è gestito in RAM nello stesso processo. Il controllo
  accesso del setup preesistente continua a essere eseguito a reload; resta
  da verificare la politica di blocco tra generazioni e restart.
- I dati del registro arrivano temporaneamente in memoria tramite TLS.
  L'orario dell'evento metadata può essere osservato e storicizzato.
  Non ci sono prove firmware su effetti di lettura e capacità fisica,
  né attestazione consegna o stato letto.
- Sono ancora dovute le verifiche di policy LAB complete, inclusi Hassfest,
  render e accessibilità della fase i18n, e revisione indipendente.
- Nessun accesso a Raspberry, router fisico, Internet, altri agenti o API
  di terzi. Nessun SMS, commit, push o release.

**Stato release: bloccata.** Il referto registra il lavoro locale e le prove
effettive, senza attribuire al candidato Q02 il PASS della base.
