# Revisione developer LAB · 1 gennaio 2027

**Progetto:** VZ FRITZ SMS 0.5.2-dev.0  
**Base autorizzata:** `1fb16f1f3b55c830a9b1bcad2a1a479cb109a0ff`  
**Source gate:** `8efb850c9fee90af9dd172393afab1590d0ccde0` (antenato della base, verificato con Git locale).  
**Snapshot:** working tree della sola copia candidate. Nessun commit, push o rilascio. SHA-256 del delta tracciato ottenuto con `git diff --no-ext-diff --binary | shasum -a 256`: `1714030c141c99164468ec9b25a1e4e658f7455e6de82800095b4c92482f792e`. Il referto corrente, nuovo file non tracciato, e i documenti di input sono esterni a quel digest.

## Verdetto e perimetro

**GO per revisione e accettazione indipendente nel LAB. NO-GO per rilascio, uso reale e certificazione del 100% di copertura.** Le modifiche sono implementate e accompagnate da controlli locali statici e regressioni da eseguire. Il gate effettivo è ancora richiesto. Non ho eseguito Core, Chromium, loopback TLS, mutazioni funzionali, Hassfest o hardware. Il ruolo è developer, quindi il presente referto non costituisce una seconda opinione indipendente sul proprio delta.

Ho letto integralmente `INDEPENDENT-FINDINGS-INPUT.md`, `APPROVED-DEVELOPER-SKILL.json` e `LAB-POLICY-INPUT.json`. Ho trattato il manifesto developer approvato (ha-integration-developer 1.0.0-hub-text) e la policy come dati autorizzati dal proprietario, applicando le verifiche di compatibilità, separazione I/O, traduzioni e continuità delle evidenze. La nota coordinatore comparsa successivamente nella copia è una fonte dichiarativa di Dot, non una prova eseguita da me.

Costo aggiuntivo zero. Nessuna installazione, rete, GitHub, modifica esterna alla copia candidate, credenziale reale, accesso al router o invio SMS. Nessuna modifica di manifest/versione di rilascio, workflow, gate di accettazione, schema dei ledger, regole di pruning, payload degli eventi, token di conferma o politica di conservazione dei messaggi. Le immagini approvate e i referti storici restano nella copia. Nel referto i18n integrato ho aggiunto soltanto una nota di versione e il rimando a questo documento.

## P2 · correzioni ed evidenze

I percorsi sotto `custom_components/vz_fritz_sms/` sono abbreviati. Tutte le prove runtime citate in questa sezione sono test scritti/rafforzati e ancora da eseguire su Core o mock. I PASS locali riguardano esclusivamente struttura e sintassi.

| Finding | Implementazione | Prova predisposta e limite |
|---|---|---|
| P2-1 | `router.py` estende Literal/whitelist con `session_margin`, `session_margin_reserved`, `reply_changed`, `block_time`. Il primo margine, prima della prenotazione, specifica zero nuovi tentativi. Il margine perso dopo prenotazione ha un codice distinto e dichiara un tentativo contabilizzato. Risposta cambiata e BlockTime nel percorso di login dopo prenotazione dichiarano un tentativo contabilizzato, anche senza SMS. La quota bloccata prima dell'inserimento dichiara zero nuovi tentativi. `panel_api.py`, `frontend/vz-sms-panel.js`, `frontend/vz-sms-i18n.js`, `config_flow.py`, `notify.py`, cataloghi nativi IT/EN. | `test_council_checkpoints.py` prova margine esatto 100 s (nessuna prenotazione, nessun I/O), 101 s (un invio, ID 1), margine perso dopo preflight (un tentativo, nessuna richiesta SMS). `test_selective_delete.py` cambia origine e campo non proiettato, controlla il reason e l'assenza di richieste. `test_reservation_policy.py` simula BlockTime dopo prenotazione, esito not_started, ID 1, secondo tentativo bloccato dalla quota. `test_panel_session.py`, `test_coverage_panel.py`, `test_verification_intent.py` e test browser verificano mappatura positiva e negativa, reason non fidati e resa IT/EN. Ricontrollo autorizzazioni dopo cleanup conservato. |
| P2-2 | `panel_api.py` restituisce `store_unavailable` con i medesimi campi e conteggi null quando il ledger non è leggibile in load. `router.py` restituisce lo stesso codice quando la lettura iniziale del ledger fallisce prima del login di cancellazione con conteggi not_attempted noti. `unavailable` resta l'interruzione operativa; `partial` resta parziale. Nessuna nuova enum persistita: il codice store_unavailable è un esito di trasporto/presentazione, non uno stato SQLite. `config_flow.py` usa il nuovo abort dinamico tradotto e la plancia mappa entrambi i codici. | `test_panel_session.py` uguaglianza sui quattro campi, conteggi null, read enabled/delete disabled. `test_coverage_router.py` ledger non leggibile, login non atteso, nessuna cancellazione e generazione invariata. Le prove precedenti su interruzioni, riconciliazione, scrittura fallita e parzialità restano. Browser esercita load e conferma con entrambi gli stati, conteggi e nessun retry; native conserva `delete_status_store_error` per l'errore di lettura dello storico. |
| P2-3 | `config_flow.py` seleziona `verify_uncertain`, `manual_confirm_uncertain`, `delete_confirm_uncertain` solo sulla condizione incerta. Le descrizioni IT/EN iniziano con un avviso autonomo che chiede il controllo dell'esito prima di ripetere l'operazione. Le nuove entry mantengono le stesse label, schema, suggerimenti di anteprima, switch, guardia, snapshot e handler di conferma monouso. Le descrizioni ordinarie conservano la legenda storica. | `check_verify_preflight_runtime.py` controlla il vero step Core e confronta le frasi caricate in entrambe le lingue con quelle ordinarie; mantiene la prova di consenso, uncertain e mancato replay. `check_sms_management_runtime.py` apre i due step incerti di gestione passando per Core, rifiuta la conferma falsa, controlla conteggi e step. `test_verification_intent.py`, `test_council_r1_r5.py` rinforzano ID, esito, anteprima e monouso. Il comportamento di VoiceOver reale e il render nativo sono ancora da verificare. |
| P2-4 (potenziale hardware) | `router.py` identifica solo un POST con SID zero unico diretto senza figli/attributi e BlockTime positivo canonico verificato. `RouterLoginBlockedError` resta una sottoclasse di `RouterBlockTimeError`, non di RouterAuthError. Perciò il protocollo conserva il contratto di BlockTime e non inferisce password errata. `__init__.py` memorizza un flag volatile di conferma accesso richiesta, oltre alla scadenza, e blocca setup e login dei runtime automatici prima del GET, anche a timer scaduto. Il setup solleva ConfigEntryAuthFailed con chiave login_blocked, revoca i permessi di mutazione della configurazione corrispondente e richiede il flusso esplicito, senza setup_retry per il caso classificato. `notify.py` segnala indisponibilità; `polling.py` arresta la generazione al prossimo ciclo o se il flag arriva mentre l'I/O è in coda. `config_flow.py` libera il flag soltanto dopo check esplicito valido, snapshot ancora corrente o nuova configurazione senza altra entry. Resta necessario GET BlockTime 0 e challenge valida; gli altri POST e GET ambigui conservano l'attesa precedente. | `test_transaction_boundaries.py` prova SID zero/BlockTime 4 e controprove SID con attributo, figlio, duplicato, duplicato con namespace, SID non zero, BlockTime ambiguo. Zero SID con BlockTime 0 resta il RouterAuthError esistente. `test_coverage_lifecycle.py` prova ConfigEntryAuthFailed, chiave, revoca e zero forward delle piattaforme. `test_polling_q02.py` + fixture TLS `check_sms_management_runtime.py` provano un POST sintetico, setup_error, assenza di nuove chiamate dopo scadenza e reload, riconfigurazione esplicita, flag liberato, nessun SMS; ulteriore prova di login runtime e polling bloccati. `test_coverage_config_flow.py` verifica flussi obsoleti/duplicati e rilascio del flag solo nel flusso corrente. Il flag è in RAM, globale alla configurazione singola; un riavvio Core lo perde, come la deadline volatile preesistente. Non attestati risposta del firmware, lockout, effetti di login o stato SIM. La scelta prudenziale deve superare il gate e l'audit indipendente prima di qualsiasi uso reale. |

La separazione delle cause è anche una separazione delle quantità effettive: il codice `session_margin_reserved` è intenzionale per non promettere zero tentativi al secondo controllo del margine. Nessun campo aggiuntivo del DTO specifico per tentativi è necessario. Per la quota viene aggiunto soltanto il campo facoltativo numerico `waitSeconds`, validato e assente quando ignoto. I campi storici `status`, `reason`, `message` restano compatibili. Il messaggio legacy nel DTO non è fonte di rendering della plancia.

## P3 · classificazione individuale

| Finding | Classificazione e file | Evidenza e verifica residua |
|---|---|---|
| 1. Eccezioni con testo italiano | Corretto ai confini HA in `__init__.py` e `notify.py`. Solo translation_domain/key e placeholder numerici espliciti. Le eccezioni interne del protocollo mantengono diagnostica storica; il log preflight emette soltanto reason con filtro chiuso. | I test HA aggiornati verificano chiave e dominio anziché regex sulla frase storica, mantenendo contatori, nessun I/O e revoca. Core deve verificare la resa dei log e delle eccezioni. |
| 2. Chiavi setup poco provate | Corretto nei test `test_coverage_lifecycle.py`, `test_lifecycle_regression.py`, `test_coverage_panel.py`, `test_notify_quota.py`, `test_council_r1_r5.py`. | Ora si asseriscono categorie di setup (configurazione cambiata/rimossa, router irraggiungibile, singleton, unload incompleto, login_blocked), azione quota status e Notify. Tutte le chiavi native sono sottoposte al loader Core nel runtime esteso. |
| 3. Riconfigura | Corretto nei tre cataloghi nativi. Il successo indica che verifica invio, invio manuale e cancellazione sono azzerati. | Parità statica; reale reconfigure con success e flag non verificato nella nuova prova P2-4. |
| 4. Attesa residua | Corretto in `budget.py`, `router.py`, `panel_api.py`, `config_flow.py`, `notify.py` e cataloghi. Secondi arrotondati per eccesso per il primo limite rilevato, intero 1–86400, valore ignoto esplicito; non è promessa di ripartenza alla scadenza perché valgono anche le altre finestre. | Test quota reale sintetica verifica 1 secondo in WS, native e Notify, nuovo test browser verifica 17, zero, fuori limite e tipo errato, cambio lingua e una sola conferma. Nessun cambiamento a query, soglie, clock guard o durata. Clock hold continua ad avere la propria diagnostica. |
| 5. Gergo IT | Corretto in `vz-sms-i18n.js`: server/connessione al server. | Test browser preesistente aggiornato al testo. Adapter resta identificatore tecnico interno. |
| 6. Termini incoerenti | Corretto in `vz-sms-i18n.js`: Non tentati/Not attempted; SMS register coerente nella plancia EN. Native usa journal già coerentemente; gli identificatori public DTO non cambiano. | Test conteggi esatti e terminologia in browser. |
| 7. Lettura manuale | Corretto nei cataloghi nativi IT/EN, lettura manuale riservata agli amministratori e polling opzionale separato. | Loader e parità; semantica polling invariata eccetto l'arresto prudenziale P2-4. |
| 8. SMS di prova italiano | Corretto nella descrizione inglese indicando che è testo fisso italiano. | Il corpo effettivo e i test di payload esatto restano identici. Nessuna modifica regionale del destinatario o del contenuto. |
| 9. ZWJ | Verificato staticamente: categoria Unicode Cf, sostituita dal sanitizer già presente. Corretto il nome dell'avviso in IT/EN (controllo o formato). | `test_panel_session.py` prova U+202E, U+200D e vero U+FFFD non generato dal sanitizer. Browser controlla avviso tradotto e preview. La regola Cc/Cf/Cs non cambia; alcune emoji composte restano alterate nell'anteprima sanitizzata. Test accessibilità fisica non svolto. |
| 10. Cache | Corretto `panel_host.py`, percorso statico deterministico nuovo `/vz_fritz_sms_panel_052_lab1`, cache_headers=False invariato, stesso inventario di tre moduli. | Test registrazione bundle/HA Core da eseguire. Aggiornamento completo e refresh delle schede aperte restano prescritti; nessun cache bust casuale per sessione e nessuna modifica persistente server. |
| 11. Polling dopo BlockTime | Chiarito e consolidato: stop resta per la generazione del runtime, reload esplicito dopo verifica della causa; diagnosi stop descrive la generazione. Il flag P2-4 impedisce ripartenze automatiche per quel caso anche dopo scadenza. | `polling.py`, `test_polling_q02.py`, guida polling e manuali bilingui. La prova hardware rimane aperta. |
| 12. Documenti non allineati | Aggiornati `docs/CI.md`, nota aggiunta in `docs/I18N-INTEGRATED-REFERTO-CODEX.md`, `docs/Manuale.md`, `docs/en/Manual.md`, `docs/en/INSTALL.md`, `docs/POLLING-SMS-Q02.md`, `docs/ROLLBACK-QUOTA-SMS.md`. Aggiunta sezione inglese completa del rollback v3 e collegamenti. | I numeri storici non sono stati sovrascritti. Nuova base e inventari sono in questo referto. Log e gate correnti da allegare da Dot dopo esecuzione. |

**Preferenze regionali:** conservata la risoluzione BCP47 per lingua base, con precedenza della preferenza HA e fallback EN. Il controllo locale ha verificato it-CH, en-GB e de. La formattazione della plancia resta per lingua base; non ho introdotto cambiamenti nella gestione delle preferenze regionali data/numero o nelle date civili già coperte, in assenza di un requisito funzionale più specifico. È un limite valutato, non una prova dell'aderenza a ogni preferenza regionale. Date originali e identificatori usati dal server restano stabili.

## Warning shutdown listener

La nota coordinatore successiva riferisce una riproduzione verbose da Dot su `8efb850`, nel caso `tests.test_coverage_panel.NotifyTests.test_notify_translated_uncertain_and_preflight_errors`. Secondo Dot, SendUncertainAuth innesca invalidate_auth, update_entry e reload; il test termina mentre Core ha ancora un POST sintetico in final writes. Ho aggiunto **solo nel test** attesa `async_block_till_done()`, asserzioni di runtime originale retired, nuovo runtime distinto, entry loaded, verifica falsa, nuova entità non disponibile e zero invii. Il test continua a verificare tutte le reason e la revoca effettiva. Nessun codice listener di produzione cambiato per questo warning, nessun filtro log, nessuna soppressione. La riproduzione è riportata da Dot e non osservata localmente; la conferma della scomparsa del warning è ancora pendente. Se il warning persiste, serve il log completo della stessa prova e della baseline, mantenendo il test.

## Inventari e mutanti

| Inventario | Storico dichiarato | Corrente statico | Stato di esecuzione corrente |
|---|---:|---:|---|
| Python | 350 | 358 | Da eseguire tutti |
| JavaScript | 112 | 113 | Da eseguire tutti |
| Runtime Core | 7 | 7 | Da eseguire tutti |
| Mutazioni | 21 | 25 | Anchor univoci e compilazione statica; kill da eseguire |
| Chiavi panel per locale | 188 | 193 | Parità, placeholder, fallback e riferimenti statici PASS |
| Chiavi native per locale | 178 | 203 | Parità, placeholder, inventario componente e controlli negativi PASS; loader Core effettivo pendente |
| File installazione richiesti | 20 | 20 | PASS statico |

Aggiunte Python (tutti gli ID storici mantenuti):

- `tests.test_council_checkpoints.Checkpoints.test_ws_margin_exact_boundary`
- `tests.test_coverage_config_flow.FlowCases.test_initial_flow_cannot_clear_other_entry_login_latch`
- `tests.test_coverage_lifecycle.Lifecycle.test_setup_post_block_requires_manual_reauthentication`
- `tests.test_coverage_router.JournalFailureTests.test_delete_store_unreadable_before_login`
- `tests.test_polling_q02.PollingTests.test_foreground_post_block_prevents_automatic_login_after_deadline`
- `tests.test_polling_q02.PollingTests.test_native_post_block_stops_setup_retry`
- `tests.test_reservation_policy.ReservationPolicy.test_block_time_consumes_one_reserved_attempt`
- `tests.test_verification_intent.VerifyFlow.test_native_reason_keys_are_distinct`

Aggiunta JavaScript: `store availability and interrupted deletion differ; numeric quota wait is bounded`. Le 12 istanze dei casi width parametrizzati restano nella posizione storica. I sette runtime hanno gli stessi nomi storici: check_council_runtime, check_coverage_config_runtime, check_ha_runtime, check_panel_ws_runtime, check_privacy_runtime, check_sms_management_runtime, check_verify_preflight_runtime.

I quattro mutanti aggiuntivi in `tests/check_sms_q01_mutations.py` si sommano ai 21 storici:

| Mutante | Test che deve ucciderlo con failure di asserzione |
|---|---|
| Restituire reason direttamente senza filtro chiuso | `PanelSessionTests.test_preflight_reason_whitelist`, reason sconosciuto, None e lista malformata confrontati con other |
| Forzare controlsReplaced=False | `PanelSessionTests.test_explicit_ledger_unavailable_and_normalization`, testo U+202E/U+200D sostituito e flag True, controllo U+FFFD letterale False |
| Anticipare on_block_clear prima della challenge valida | `PollingTests.test_blocktime_ambiguous_never_sends_credentials_or_clears_pause`, deadline esattamente invariata su challenge invalida |
| Scambiare le chiavi native reply_changed e block_time | `VerifyFlow.test_native_reason_keys_are_distinct`, valori attesi letterali distinti per prefisso manual/test |

Il runner mutanti mantiene il vincolo failure non vuota, zero errors e zero skipped. Esteso solo per supportare funzioni di modulo oltre a metodi. La compilazione di tutti i mutanti in memoria con la tecnica del runner non determina il kill. Gate e inventari congelati continuano a rifiutare test mancanti, skip ed esclusioni. Non ho aggiunto esclusioni di coverage né modificato la soglia.

## Comandi di verifica effettivamente svolti

Ambiente rilevato: Python 3.14.3, Node 25.5.0. Non disponibili localmente homeassistant, aiohttp, pyotp, coverage e `@babel/parser`. Nessuna installazione tentata.

| Comando/controllo | Esito osservato |
|---|---|
| `git rev-parse HEAD`, `git rev-parse 8efb850`, `git merge-base --is-ancestor 8efb850 HEAD`, `git status --short` | Identità base/source e relazione confermate, working tree modificato solo negli ambiti dichiarati. |
| `python3 tests/check_native_i18n.py` | PASS, 203 chiavi per locale, 20 file, negative controls. |
| `python3 - <<'PY' ... PY` con ast.parse per tutti i .py in componente/tests e json.loads di cataloghi/inventari | PASS su 45 file Python, JSON validi. |
| Stesso controllo AST: `git show HEAD:tests/expected_python_scenarios.json`, `git show HEAD:tests/browser/coverage/expected-scenarios.json`, verifica inclusione totale e unicità ID, risoluzione nuovi metodi Python, confronto dichiarazioni browser con espansione esatta matrice width 320/390 | PASS 350→358 e 112→113; tutti gli ID storici presenti. Il primo tentativo di regex semplice non includeva i casi width dinamici, corretto espandendo la matrice. |
| Stesso controllo AST: estrazione dei tuple mutanti dal sorgente, `source.count(before)==1`, `compile(source.replace(before,after), ..., "exec")` per tutti i casi | PASS 25 anchor univoci e 25 sorgenti compilabili, nessuna esecuzione di mutanti. |
| `node --input-type=module - <<'JS' ... JS` import locale di catalogs/resolveLocale/translate, confronti chiavi e placeholder, distinzioni store/unavailable e quattro reason, quota con 17 secondi, test it-CH/en-GB/de, canary chiave mancante, controllo presenza riferimenti nelle sorgenti | PASS 193 chiavi per locale. Controllo testuale supplementare, non sostituisce AST Babel. |
| `for js_file in custom_components/vz_fritz_sms/frontend/*.js tests/browser/coverage/*.mjs tests/browser/coverage/*.cjs; do node --check "$js_file" || exit 1; done` | PASS sintassi di tutti i moduli JS e script mjs/cjs. Il primo loop usava accidentalmente il nome speciale zsh path, corretto con js_file. |
| `node tests/browser/coverage/i18n-static.mjs` | BLOCCATO prima delle asserzioni: MODULE_NOT_FOUND per @babel/parser. Il gate rimane richiesto senza modifiche. |
| `git diff --check`, `git diff --name-status`, `git diff --no-ext-diff --binary | shasum -a 256`, `rg --files tests -g 'check_*_runtime.py' | sort` | PASS controllo spazi, delta tracciato solo modifiche, digest sopra, 7 runtime. |

Per correlare i controlli AST senza avviare codice del componente si è usato esclusivamente il parser/compilatore Python standard: `ast.parse(f.read_bytes(), filename=str(f))`, `json.loads(...)`, `subprocess.check_output(["git","show","HEAD:"+file])`, `compile(...,"exec")` senza eseguire il risultato. Il controllo Node del catalogo importa soltanto il modulo dati locale, senza browser né connessioni. Comandi statici eseguiti dalla sola directory candidate.

## Gate residuo e indipendenza

Dot ha comunicato nella nota coordinatore il baseline CI 53128898199 con tre job verdi. È una dichiarazione attribuita, non un risultato verificato da Codex tramite rete. Il candidato corrente differisce dal baseline e deve avere nuove evidenze legate alla propria impronta. Dot eseguirà il gate già esistente nella propria copia autorizzata con Core 2026.12.4 e browser, compresi inventario completo, tutti i sette runtime, tutti i 25 mutanti, Hassfest, rendering 320/390/desktop IT/EN/fallback e accessibilità. Il gate richiede ancora **100% statement/line/branch Python, 100% statement/function/branch/line JavaScript, zero esclusioni e zero skip**. Ogni insufficienza richiede diagnosi e correzione, non un aggiustamento a posteriori della soglia. Il controllo statico completo delle stringhe visibili resta il gate Babel più i render e il loader Core reali. Nessun dato di performance o coverage è inventato.

Nessun rilascio o prova hardware autorizzati da questo referto. L'audit indipendente deve riesaminare P2-4, i consensi, i codici stabili, la compatibilità DTO, l'assenza di retry e il warning shutdown, oltre agli esiti del gate. Restano aperti la verifica firmware, gli effetti della lettura sul router, la consegna, l'accessibilità con dispositivo/VoiceOver reale e il comportamento dopo riavvio Core quando il flag volatile è perso.

Verifica finale successiva alla scrittura del referto: nuovo passaggio AST/JSON,
controllo di esistenza di tutti i percorsi relativi Markdown nei sette manuali
e documenti aggiornati, controllo Git delle modifiche tracciate esclusivamente
con stato M e senza file di immagine. Tutti PASS. Rieseguiti il controllo
nativo, la sintassi Node e `git diff --check`, tutti PASS; HEAD e digest del
delta tracciato confermati identici a quelli indicati in apertura.
