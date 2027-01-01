# SMS-Q02 · Seconda iterazione
## Referto individuale Codex · 1 gennaio 2027

**Esito sviluppo locale — correzioni predisposte, verifica SQLite offline positiva. Chiusura Q02 e rilascio ancora NO-GO in attesa del gate indipendente completo.**

### Identità e perimetro

- HEAD verificato: `2fa22fd36b69cb14d2e7e09499552795605a5607`.
- SHA-256 di `git diff --binary` dei file tracciati dopo le correzioni: `3dafb1516a30e3afa961d4de4f1d08930a7bba55e48bb31fef4bf29e6c70bcbc`. Il referto nuovo e i quattro input forniti sono file non tracciati, fuori da questa impronta.
- Input consultati: CLAUDE-Q02-INPUT.md, COUNCIL-Q02-INPUT.json, LAB-POLICY-INPUT.json, APPROVED-DEVELOPER-SKILL.json (ha-integration-developer 1.0.0-hub-text), skill locale ha-code-auditor e riferimenti locali.
- Target custom integration, Core 2026.12.4 dell'immagine CI già fissata. Nessuna prova del comportamento della versione Core effettiva nella sessione locale.
- Ambiente locale macOS, Python 3.14.3, SQLite 3.53.4, Node 25.5.0. Dipendenze Core, aiohttp, pyotp, coverage, voluptuous e cryptography assenti. Consultazione delle fonti ufficiali online vietata dal perimetro della sessione.
- Nessun accesso alla rete o al socket Docker, nessun dispositivo reale, invio SMS reale, subagente, costo extra, commit, push o release.

### Baseline indipendente ricevuta

Il gate Dot sul candidato iniziale è 329/330, con fallimento della race fra due client (motivo quota_store anziché quota). Il rerun diagnostico 330/330 non dimostra l'eliminazione del non determinismo. Dati ricevuti da Vittorio/Dot: sette script Core PASS, 15 mutazioni rilevate, coverage 2203 statement con 9 mancanti, 726 branch con 2 parziali, 99%, Hassfest PASS. Il referto Claude sul candidato iniziale è NO-GO con 2 P1 e 6 P2. Queste evidenze appartengono alla baseline, non alla copia modificata.

## P1 · Esito per finding

| Finding | Intervento e prova | Stato |
|---|---|---|
| P1-1 Witness per oggetto | Registro condiviso per percorso canonico, risolto nel worker SQLite, conservato per tutta la vita del processo Core. Snapshot di sequenza e digest esatto; pubblicazione dello stato precedente e del nuovo durante il commit, ripristino del precedente in caso di fallimento. Lock di pubblicazione per ledger, dopo BEGIN, con osservazioni indipendenti durante COMMIT. Latch per istanza. | Eseguito offline. Prove reali SQLite e mutanti specifici positivi. |
| P1-1 Race client indipendenti | Il test TLS originale conserva l'asserzione esatta quota. Nuovo test TLS forza entrambi i vincitori e ripete quattro race. La prova SQLite forza i due ordini, usa un alias simbolico canonico e ripete 20 race per esecuzione. Il test BEGIN concorrente originario rimane. | SQLite verificato. TLS da verificare su Core isolato. |
| P1-1 Restore, commit, scrittura esterna | Restore a caldo con due istanze, nuova istanza anche dopo rilascio delle vecchie, latch dopo ripristino dello snapshot corretto, scrittura SQLite da processo esterno. Commit realmente fallito con SQLITE_BUSY provocato da un lettore; verifica delle righe, rifiuto di una prenotazione fallita ricreata esternamente, successiva prenotazione riuscita. Lettore reale durante COMMIT pendente. Il limite del restore integrale dopo restart è verificato in un nuovo sottoprocesso Python con file, marker, boot simulato e clock invariati. | Eseguito offline. |
| P1-2 Coverage mancante | Prove Core native su intervallo invalido al setup e nelle opzioni, lettura TLS con envelope malformato, autenticazione rifiutata con revoca, saturazione di 1000 impronte, stop, timer e sospensione del polling HA. | Sorgenti e test predisposti. Coverage effettivo ancora da misurare da Dot; soglia originale 100% intatta. |

La scelta di mantenere il testimone per l'intera vita del processo evita anche il recupero a caldo tramite sostituzione di tutti gli oggetti ledger. Il registro conserva solo snapshot limitati di sequenza e digest, uno per percorso di ledger visto nel processo. In produzione è previsto un ledger quota per installazione. L'orologio monotono, la quarantena, la semantica SQLite e la politica di conteggio dei tentativi rimangono quelle del candidato iniziale. Il limite di un backup integrale seguito da un nuovo processo rimane documentato.

## P2 · Esito per finding

| Finding | Intervento e prova | Stato |
|---|---|---|
| Priorità operazioni SMS | Lock di produzione con conteggio pubblico di richieste pendenti. Skip se occupato o in coda, anche nella finestra fra rilascio e acquisizione del waiter; controllo dopo ogni richiesta di lettura, cessione con logout protetto e nessun backoff per lo skip. Compatibilità con asyncio.Lock esplicitamente fornito, accesso alla coda privata protetto da getattr e test con waiter cancellato. Prova di invio sintetico accodato durante la risposta TLS OTP info. | Da eseguire su Core/TLS. |
| Arresto silenzioso e BlockTime | Motivo enumerato, warning fisso una volta per arresto, diagnostica attiva/stale/stopped coerente con blocco, saturazione e preferenza HA. BlockTime conservato anche per accessi effettuati fuori dal polling. Setup differito durante blocco, nuovo controllo sotto lock se il BlockTime arriva mentre setup è accodato. Alla scadenza, setup riprende la normale autenticazione. Durata malformata trattata come blocco non scadente nel processo. | Da eseguire su Core/TLS. |
| Nuovi SMS e status firmware | Invariata la mappatura direzione comprovata sul 6850. Esperimento futuro documentato per SMS nuovo non letto, dopo lettura e possibile effetto di smsList sul flag letto. | Hardware non disponibile, fuori perimetro. |
| Password errata con BlockTime | Invariata interpretazione SID zero con BlockTime e test esistente malformato/info. Esperimento futuro documentato per distinguere blocco temporaneo e revoca certa. | Hardware non disponibile, fuori perimetro. |
| Prove polling e privacy | Timer reale DataUpdateCoordinator con intervallo accelerato nel test, preferenza nativa di sistema, malformed, backoff con tetto quattro ore e una sola richiesta registro a ciclo, cache overflow, auth/reload, mutazioni di flag e riuso UID, timeout e cancellazione durante HTTP e logout effettivi sul mock TLS. Deadline nominale complessiva 45 s (30 lettura, 15 logout protetto), prova accelerata delle scadenze con costanti verificate. Sette script Core mantenuti; script privacy esteso con evento osservato vuoto e controllo positivo Recorder effettivo, canary assente da stato, bus, log, tracce, diagnosi e database. | Predisposto; nessuna prova Core eseguita qui. |
| Documentazione | README, CHANGELOG, ROLLBACK, guida polling IT/EN, Manuale e CI allineati. | Controllo statico eseguito. |

L'eventuale logout remoto non confermato entro il termine resta un limite di trasporto; la sessione locale è comunque svuotata e il lock rilasciato dopo la cleanup protetta. Il timeout di logout su un ciclo di lettura riuscita produce Stale/backoff. Nessun recupero immediato a raffica.

## P3 e localizzazione

- Docstring del refresh quota corretto. Link manifest alla guida propria. PyOTP fissato a 2.10.0, versione verificata dalla CI precedente, per evitare aggiornamenti implicitamente ammessi senza una nuova prova di contratto TOTP e compatibilità Core. Nessuna modifica al pin o al workflow ufficiale CI.
- Documentata la possibile pressione sul registro eventi del router: fino a 96 login/giorno a 15 minuti (48 a 30, 24 a 60). A regime cinque richieste per ciclo riuscito, fino a 480 richieste/giorno a 15 minuti, esclusi setup e richieste manuali. Nessun accesso al ledger da parte del polling. Al massimo un evento vuoto per ciclo dopo baseline, con timestamp eventualmente persistito dal Recorder. Warning fisso per arresto. Effetto effettivo sul registro eventi firmware da misurare.
- La nuova baseline dopo errore assorbe gli arrivi intercorsi in modo conservativo, come da decisione Council; manteniamo la cache HMAC volatile e le limitazioni documentate.
- Inventario Q02 delle nuove stringhe native: messaggio options/error/invalid_poll_interval (intervallo e consenso lettura) e exceptions/poll_block_time/message (setup differito). Cataloghi strings.json ed en.json uguali, IT/EN con 152 chiavi foglia e parità dei placeholder, nessun riferimento nativo irrisolto rilevato. Codici diagnostici enumerati in lingua neutra. L'unico nuovo warning tecnico è fisso e senza contenuto SMS.
- Nessuna modifica alle etichette del pannello JS, all'accessibilità o al consenso. Render 320/390/desktop IT/EN/fallback, Hassfest e criteri i18n generali restano da verificare nel gate, come da policy LAB e rinvio della localizzazione generale dopo Q02.

## Evidenze eseguite localmente

| Verifica | Esito |
|---|---|
| `python3 -m tests.check_sms_q01_mutations --offline-import-only` | 78/78 baseline PASS, zero skip, 17/17 mutanti offline rilevati tramite fallimenti di asserzione; exit 0. Modalità import-only preesistente con stub di importazione vuoti per HTTP/TOTP, nessuna simulazione del motore SQLite. |
| Dieci ripetizioni consecutive del comando offline | 10/10 PASS; 780 esecuzioni baseline, 170 rilevazioni di mutanti, 200 race SQLite nel nuovo test oltre ai due ordini forzati per ripetizione. Ultimo rerun finale dopo aggiustamenti di docstring e asserzioni di cancellazione: 78/78 e 17/17. |
| AST Python | 44 file di integrazione e test, PASS. |
| Parsing JSON | 8 file di integrazione e test, PASS. Cataloghi nativi e placeholder PASS. |
| Sintassi JavaScript | `node --check` sui due sorgenti frontend e tre script JS del gate, 5/5 PASS. |
| Inventario | 344 ID previsti unici e ordinati, tutti i 330 ID originari presenti; 14 nuovi ID corrispondenti a metodi di test. Sette script runtime Core. |
| `git diff --check` | PASS. `git diff --exit-code -- tests/lab-check.sh .github/workflows` PASS. |

L'inventario è verificato staticamente. La raccolta completa tramite unittest discovery e le esecuzioni TLS reali richiedono le dipendenze Core. Il gate Docker, Hassfest, browser e coverage restano da eseguire da Dot nell'ambiente LAB autorizzato. Il vincolo sul socket Docker è esplicito, non è stato tentato alcun accesso per aggirarlo. Nemmeno il server browser locale è stato avviato sotto il vincolo di assenza rete. La prova di sintassi JS non attesta il gate browser.

## Sensibilità delle asserzioni

| Variante | Test sensibile | Esito |
|---|---|---|
| Digest: accettazione di qualsiasi snapshot | test_hot_restore_state_regression_blocks_settlement | KILLED offline, ancora aggiornata |
| Ripristino del witness per oggetto | test_shared_hot_restore_and_external_write | KILLED offline, nuova |
| Mancato ripristino dello snapshot precedente dopo commit fallito | test_shared_failed_commit_does_not_publish_snapshot | KILLED offline, nuova |
| Rimozione del controllo della coda del lock | test_native_queued_foreground_and_http_cancellation | Predisposta per il gate Core |
| Eliminazione del testo dall'identità HMAC | test_native_uid_reuse_and_flags | Predisposta per il gate Core |

Le altre 14 mutazioni precedenti rimangono nel gate con le asserzioni originali (finestre quota, settlement, lock I/O, prenotazione e cancellazione, guard post-coda, BEGIN IMMEDIATE, integrità e quarantena). In totale 19 mutazioni previste nel gate pieno; 17 sono state eseguite nella modalità offline, 2 richiedono Core/TLS. Nessuna esclusione nel gate pieno.

## Inventario dei 14 nuovi ID

- tests.test_clock_guard.ClockGuard.test_canonical_path_failure_is_sanitized
- tests.test_clock_guard.ClockGuard.test_shared_failed_commit_does_not_publish_snapshot
- tests.test_clock_guard.ClockGuard.test_shared_hot_restore_and_external_write
- tests.test_clock_guard.ClockGuard.test_shared_lineage_both_winners_and_repeated_race
- tests.test_clock_guard.ClockGuard.test_shared_reader_during_writer_commit
- tests.test_polling_q02.PollingTests.test_native_blocktime_and_setup_deferral
- tests.test_polling_q02.PollingTests.test_native_blocktime_arrives_while_setup_queued
- tests.test_polling_q02.PollingTests.test_native_invalid_setup_and_system_polling
- tests.test_polling_q02.PollingTests.test_native_malformed_auth_and_overflow
- tests.test_polling_q02.PollingTests.test_native_queued_before_lock_acquisition_and_legacy_lock
- tests.test_polling_q02.PollingTests.test_native_queued_foreground_and_http_cancellation
- tests.test_polling_q02.PollingTests.test_native_total_timeout_and_cancel_during_logout
- tests.test_polling_q02.PollingTests.test_native_uid_reuse_and_flags
- tests.test_protocol.ProtocolTests.test_independent_clients_forced_winners_and_repeated_race

Adeguamenti ai test preesistenti: i sottocasi indipendenti clock usano percorsi distinti invece di cancellare un ledger già visto; la fixture v2 storica usa un percorso nuovo dopo aver asserito il rifiuto del downgrade a caldo; la lettura dopo una scrittura esterna da nuova istanza richiede ora il rifiuto di integrità; il test limite restore usa un subprocess reale preservando l'asserzione ID 2 nel nuovo processo e aggiunge il rifiuto sul vecchio processo. Il test polling BlockTime verifica l'assenza di richieste anche durante reload/setup differito, quindi ripristina la condizione di scadenza per proseguire le asserzioni di cancellazione. Il test di race TLS originale e le sue ragioni di errore rimangono immutati. La allowlist diagnosi nello script privacy conserva tutte le asserzioni precedenti e include il nuovo codice enumerato.

## Rischi residui e handoff

Dot deve eseguire il gate originale sul diff identificato, con 344/344 ID, sette script Core, 19 mutazioni, 100% statement/branch e zero esclusioni o rami mancanti, Hassfest e browser integrale. In particolare verificare la versione Core effettiva per timer, pref_disable_polling, setup retry, traduzione dell'eccezione e propagazione della cancellazione. Ripetere la race TLS originaria e il nuovo scenario con vittorie forzate, mantenendo le asserzioni di quota. Il riesame indipendente è indispensabile. Le prove hardware su direzione e BlockTime sono distinte e restano bloccanti prima di qualsiasi uso reale del polling.

Il referto è del developer che ha modificato il candidato. Il precedente verdetto indipendente rimane valido fino a un nuovo riesame. Nessuna promozione o autorizzazione al rilascio.
