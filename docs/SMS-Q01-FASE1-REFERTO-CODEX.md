# SMS-Q01 · Fase 1 · Referto individuale Codex

1 gennaio 2027 · copia LAB `dev-sms-q01-20270101/candidate`.

**Implementazione completata nella copia isolata. Accettazione integrale in attesa di Dot.** HEAD locale iniziale `b15d35bce2baccc9437a7d658032baa92469931d`, worktree inizialmente pulito. Il Council cita la baseline pubblica `31f14789fb1655519afe0e1281596c7eea5279ad`; questo refactoring parte dal HEAD effettivo della copia assegnata.

## Decisione e mapping

`AttemptBudget._reserve` resta l'unico motore delle quote SMS. Applica la distanza di 60 secondi e il massimo di cinque tentativi nella finestra mobile di 3600 secondi nella transazione SQLite `BEGIN IMMEDIATE`. Le soglie, la potatura, la migrazione già esistente, la protezione monotonic/boot e il database stesso sono identici al sorgente iniziale.

| Ingresso | Percorso e prenotazione |
|---|---|
| Servizio HA `notify.send_message` | `FritzSMSNotify.async_send_message → Runtime.send_sms → RouterClient.send_sms → AttemptBudget.reserve(None)` |
| Composizione manuale / risposta | Conferma Options o pannello → `Runtime.send_manual → RouterClient.send_sms → AttemptBudget.reserve(expected_previous)` |
| Verifica autorizzata | `VZFritzSMSOptions.async_step_verify → Runtime.send_sms(test=True) → RouterClient.send_sms → AttemptBudget.reserve(expected_previous)` |
| Controllo credenziali | `RouterClient.check` autentica e legge informazioni TOTP, senza mutazione SMS. |
| Client indipendente | `RouterClient.send_sms` richiede i due argomenti keyword `reserve` e `settle`. I test TLS del client passano un vero `AttemptBudget` ove si esercita la quota. |

La coppia di callback è un contratto interno Python. Il Runtime passa sempre metodi del ledger dell'installazione, ottenuto da `_state(hass)`; nessun ingresso UI o servizio espone quelle callback. Un chiamante Python indipendente deve fornire un ledger. La firma obbligatoria blocca gli argomenti omessi; coppie incomplete o risultati di prenotazione privi di ID intero positivo sono rifiutati prima del login. In particolare un booleano non può essere scambiato per ID 1 durante la cancellazione. L'API interna assume callback attendibili: codice Python arbitrario nello stesso processo ha accesso anche alle primitive del router.

L'ordine sotto il lock I/O condiviso resta autorizzazione, prenotazione atomica, guardie e protocollo, logout e settlement. `_finish_locked` mantiene l'attesa della prenotazione e della chiusura anche durante la cancellazione. L'esito incerto e il divieto di retry sono conservati. Il contatore RAM `RouterClient._attempts` e le soglie duplicate sono stati rimossi. I rifiuti per quota usano ora il messaggio del ledger anche nella medesima istanza client.

`budget.py`, `__init__.py`, `config_flow.py`, `notify.py`, traduzioni, frontend, protocollo del router, TOTP, capienza, privacy, schema, marker, timeout, permessi, priorità, downgrade e algoritmi di clock sono rimasti alla baseline. Nessuna nuova quota o profilo giornaliero.

## File modificati o aggiunti

| File | Intervento |
|---|---|
| `custom_components/vz_fritz_sms/router.py` | Prenotazione e settlement obbligatori, rimozione contatore volatile, convalida ID. |
| `tests/test_protocol.py` | Ledger reale per i test indipendenti; quote e concorrenza; conservazione del caso incerto senza retry. |
| `tests/test_selective_delete.py` | Ledger reale anche per risposta con identità cambiata; esito `not_started` verificato. |
| `tests/test_coverage_router.py` | Potatura di cinque record scaduti dimostrata sul vero database; cancellazione di prenotazione fallita seguita da send di controllo. |
| `tests/test_council_r1_r5.py` | Orologio del ledger come unica fonte temporale; rimossi i reset del deque. |
| `tests/check_verify_preflight_runtime.py` | Rimosso reset del deque dopo avanzamento dell'orologio. |
| `tests/test_notify_quota.py` | Nuovo scenario Core di condivisione quota tra i tre ingressi. Conservata la prova di reload. |
| `tests/test_reservation_policy.py` | Tre scenari SQLite/RouterClient senza socket. |
| `tests/check_sms_q01_mutations.py` | Diagnostico esplicito, mutazioni in memoria, baseline e verifica di fallimenti per assert. |
| `tests/expected_python_scenarios.json` | Inventario 309 → 316, tutti i precedenti ID conservati nello stesso ordine. |
| `docs/SMS-Q01-FASE1-REFERTO-CODEX.md` | Referto. |

## Nuove prove dell'inventario

| Scenario | Asserzioni principali |
|---|---|
| `NotifyQuota.test_all_send_entry_points_share_rolling_quota` | Core reale, Options verifica/manuale e servizio Notify, 59/60 s, due Notify concorrenti, cinque righe accettate, nuova verifica dopo reload respinta a 3599 s e accettata a 3600 s. |
| `ProtocolTests.test_durable_boundaries_across_clients_and_restart` | TLS sintetico, stesso client positivo al confine 60, ricostruzione client e ledger, negazione a 3599 e ammissione a 3600; zero chiamate router sulle negazioni. |
| `ProtocolTests.test_independent_clients_cannot_race_sqlite_quota` | Due client, due lock e due oggetti ledger sullo stesso file inizializzato; un solo tentativo accettato, un rifiuto quota, una sola apply. |
| `ProtocolTests.test_reservation_required_no_fallback` | Argomenti omessi, callback mancanti, ID None/False/0/-1; zero richieste router, nessuna creazione del database. |
| `ReservationPolicy.test_not_started_counts_against_both_windows` | Vero SQLite e vero metodo send, login sintetico non disponibile; prenotazione visibile sotto lock prima del login, settlement, limiti 59/60 e 3599/3600 dopo riapertura del ledger. |
| `ReservationPolicy.test_settlement_holds_lock_and_next_send_sees_spent_attempt` | Settlement sospeso, seconda richiesta realmente in attesa del lock, esito provvisorio incerto, poi settlement e rifiuto quota. |
| `ReservationPolicy.test_cancelled_invalid_reservation_never_settles_another_id` | ID 1 riservato, callback malformata restituisce True dopo cancellazione; zero login e zero settlement, esito incerto preesistente conservato. |

Le prove precedenti su riavvio host, discontinuità di clock, crash fra accettazione e settlement, revoca, esiti incerti, capacità 99/100/101, TOTP, cancellazioni e privacy restano nell'inventario. I precedenti assert sul deque sono stati sostituiti da assert sul ledger o sugli effetti di invio. La prova di potatura verifica che sopravviva soltanto la riga 6 accettata. La prova di mancata prenotazione durante cancellazione verifica anche un successivo invio positivo su un vero budget.

## Risultati locali osservati

Python 3.14.3 su macOS. Le librerie `homeassistant`, `aiohttp`, `pyotp`, `cryptography` e `coverage` non risultano installate nel Python disponibile. Non sono state installate dipendenze.

Comandi realmente eseguiti dalla candidate:

```sh
git status --short
git rev-parse HEAD
PYTHONDONTWRITEBYTECODE=1 python3 -m tests.acceptance_unittest
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_reservation_policy tests.test_protocol
PYTHONDONTWRITEBYTECODE=1 python3 -m tests.check_sms_q01_mutations --offline-import-only
git diff --check
git diff --exit-code HEAD -- custom_components/vz_fritz_sms/budget.py custom_components/vz_fritz_sms/__init__.py custom_components/vz_fritz_sms/config_flow.py custom_components/vz_fritz_sms/notify.py tests/lab-check.sh .github/workflows/acceptance.yml
```

| Prova | Risultato |
|---|---|
| Acceptance wrapper ordinario | Arresto a inventario differente: discovery contiene errori di import in questo ambiente. |
| Unittest ordinario mirato | Errori di import `homeassistant` e `aiohttp`, nessun test eseguito. |
| Diagnostico offline | **63/63 superati**, zero skip. Vero SQLite, clock/boot sintetici, codice reale del budget e del client fino al confine trasporto. |
| Mutation sensitivity | **6/6 mutanti rilevati**, ciascuno da un fallimento di assert, zero errori di import/runtime nel test mutato. |
| Analisi sintattica | 42 file Python analizzati mediante `ast.parse`. |
| Inventario statico | 309 → 316 ID unici; tutti gli ID precedenti ancora presenti e nello stesso ordine; sette ID nuovi verificati nelle rispettive classi via AST. |
| Diff whitespace e invarianti elencati | `git diff --check` e `git diff --exit-code` sui file di produzione e gate indicati sopra, esito 0. |

Il diagnostico offline evita esclusivamente l'inizializzatore HA e importa moduli HTTP e TOTP vuoti, che non possono eseguire operazioni di rete. Sostituisce l'identificatore di boot Linux con un valore sintetico nelle prove locali, senza scrivere né alterare la sorgente sotto test. Il test di prenotazione usa il metodo reale `send_sms` e un login sintetico non disponibile; le prove TLS/Core ordinarie conservano router sintetico e librerie reali. Il diagnostico non è conteggiato nel gate acceptance, non produce un dato di copertura e non certifica l'integrazione Core.

Mutanti rilevati dal caso `test_not_started_counts_against_both_windows`:

| Mutazione in memoria | Esito |
|---|---|
| Distanza minima 60 → 59 s | Rilevata sul rifiuto atteso a 59 s. |
| Limite 5 → 6 tentativi | Rilevata sul sesto tentativo. |
| Finestra 3600 → 3599 s | Rilevata sul rifiuto atteso a 3599 s. |
| Settlement omesso | Rilevata sull'esito `not_started` atteso. |
| Lock condiviso sostituito da lock ad hoc | Rilevata sulla guardia di ingresso al login sotto il lock condiviso. |
| Prenotazione saltata e ID 1 simulato | Rilevata sulla verifica della prenotazione prima del login. |

Le mutazioni sono ricompilate in memoria e ripristinate dal context manager. Nessuna modifica persistente ai sorgenti durante le prove. Il comando è riproducibile nel LAB con dipendenze reali anche senza `--offline-import-only`, in ambiente Linux con boot ID disponibile.

## Limiti e consegna a Dot

Il dossier Council è stato letto. La skill locale esatta **HA integration developer** non è comparsa nel catalogo disponibile né nella ricerca locale per nome; non è stato possibile leggerla. La distinta skill HA Code Auditor è disponibile e l'audit indipendente è assegnato a Dot.

La verifica 100% statement + branch, l'inventario dinamico di Core, i sette runtime Core, TLS, test browser e riscontri fisici non sono stati eseguiti in questa sessione. Gate e soglie già esistenti sono intatti, senza pragma, skip o esclusioni aggiunti. Dot deve verificare il candidato con il gate completo fissato al digest LAB, inclusi i nuovi scenari e il diagnostico mutation con dipendenze reali. Nessun risultato positivo del gate completo è rivendicato.

Nessun accesso di rete, Docker, router fisico, produzione, API, altri agenti, pagamento, commit, push o release. Le scritture di progetto sono confinate alla candidate; i soli file temporanei di diagnostica e database sintetici sono stati creati nelle directory temporanee locali.
