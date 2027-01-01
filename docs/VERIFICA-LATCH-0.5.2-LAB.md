# Verifica dei rilievi N1/N2 · 0.5.2-dev.0 · 1 gennaio 2027

**Candidato non stabile; primo collaudo Raspberry in sola lettura avviato.** Vedi [collaudo hardware in corso](COLLAUDO-0.5.2-RASPBERRY.md). Coordinatore Dot; proprietario Vittorio Zacca. Revisione sorgente verificata `98055bd03329e72a36e3c94fdb417f9bd5887a5d`.

## Origine dei rilievi e contributi

[Referto indipendente di Claude Code su dbdea8b](evidenze/lab/latch-052/dbdea8b-claude.md), con HA Code Auditor: P2-1/2/3 risolti, caso principale P2-4 risolto, zero P0/P1, nuovi N1/N2 e sette P3. La [CI del candidato precedente](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53132073538) era verde su tutti e tre gli ambienti, ma il 100% di copertura non sostituisce la revisione delle combinazioni di stato. Referto accettato come evidenza statica, non autorizzazione al rilascio.

Dot ha corretto N1 (latch applicato a un tentativo di accesso manuale e possibile setup obsoleto in coda) e N2 (runtime senza flusso di riautenticazione guidato o diagnosi), con due nuovi test reali Core e rafforzamento dei precedenti. Il client manuale registra comunque la pausa BlockTime del router, ma non invalida permanentemente una configurazione sana. L'accesso automatico ricontrolla identità e credenziali correnti sotto lock e prima del POST; il latch da POST strutturalmente valido con SID zero e pausa positiva avvia un solo percorso reauth nativo (deduplica Core). La diagnostica aggiunge un booleano `login_confirmation_required` senza credenziali o dati SMS. Un invio già sospeso dal latch non consuma un tentativo: ragione distinta e tradotta. Il latch è del processo corrente, non persistente dopo riavvio Core; non induce una prova con credenziali errate sul router reale.

Commit `51f19fbbb3e66af81a3a6f4793f30f50bee70ca0` (codice/suite), `d508bbd0287b539dc6522eb440fc3322d76fef5e` (mutanti e documentazione), `98055bd03329e72a36e3c94fdb417f9bd5887a5d` (fixture). Primo gate sul d508bbd: cinque errori legati alla fixture costruita con `__new__` senza `before_login`, e un fallimento nel mock di cancellazione che non accettava il nuovo parametro `guard`. Nessun errore viene contato come kill o pass. Corrette le fixture, conservando tutte le asserzioni e l'ordine di revoca/cancellazione. Gate completo rieseguito. Il costo IA aggiuntivo per i riesami inclusi è zero; sottoscrizioni e credito extra verificati prima di ogni sessione.

## Verifiche effettive

- Quattro regressioni mirate Core: riconfigurazione manuale rifiutata preserva credenziali sane e disponibilità dopo scadenza; setup con credenziali sostituite mentre in coda non fa I/O; latch a runtime apre un solo flusso reauth, diagnosi veritiera, zero prenotazioni aggiuntive e zero mutazioni; setup bloccato si riprende solo dopo riconfigurazione riuscita. **4/4**.
- Gate completo Core 2026.12.4 Docker isolato, network none: **360/360** Python, **7** runtime Core, **30/30** mutanti con fallimenti di asserzione; 2406/2406 istruzioni e 784/784 rami (100%, zero missing/partial/excluded). Nessun precedente warning di shutdown listener.
- Chromium: **113/113** scenari, 100% linee, istruzioni, funzioni e rami, zero skipped. JS e cataloghi byte-identici tra d508bbd e 98055bd (correzione solo fixture Python). Hassfest ufficiale offline: 0 integrazioni non valide; 206 chiavi native per lingua e 194 chiavi plancia. [Evidenza strutturata con hash dei log locali](evidenze/lab/latch-052/gate.json).
- Esempio incoming italiano e inglese: entrambe le versioni OFF all'avvio, evento estraneo ignorato, due eventi vuoti simulati producono due chiamate locali e una sola notifica con ID fisso, OFF niente nuova notifica, zero invii SMS e comandi di allarme. Vedi [guida polling](POLLING-SMS-Q02.md). È una verifica sintattica/funzionale su Core reale del collegamento event→persistent_notification, **non** ricezione hardware o polling reale.

Comandi eseguiti: `python -m tests.check_native_i18n`, `python -m coverage run --branch --source=custom_components.vz_fritz_sms -m tests.acceptance_unittest`, sette `tests/check_*_runtime.py` coverage append, `python -m tests.check_sms_q01_mutations`, `python -m coverage report --fail-under=100`, `python -m coverage json` con raw missing/excluded/partial zero, `python -m tests.check_incoming_demo_example`, `npm test`, Hassfest offline. I log interi restano nel LAB locale, hash/pubblicazione delle verifiche riproducibili nel repository e nella CI, non contengono credenziali reali. Il [riesame indipendente finale di Claude](evidenze/lab/latch-052/98055bd-claude.md) conferma N1, N2 e P3-1 chiusi: zero nuovi P0/P1/P2, GO LAB e hardware controllato con riserve. È solo revisione statica, non collaudo o giudizio finale sul rilascio.

## Evidenze grafiche sintetiche

![Eliminazione italiana 320 px](evidenze/lab/latch-052/320-it-delete.png)

![Invio inglese 390 px](evidenze/lab/latch-052/390-en-send.png)

La matrice di test è emulata, non uno screenshot fisico iPhone. La prova del nuovo motivo usato in caso di latch è inclusa nello scenario 113/113: verifica testo IT/EN, nessun invio ripetuto e reason sconosciuto ignorato. L'anteprima non consente azioni distruttive senza spunta; la verifica visuale della plancia nel LAB e su iPhone va completata separatamente.

**Limiti:** nessuna prova con credenziali errate reali, nessuna certezza sul formato del rifiuto firmware; la pausa non si aggira. Stato volatile del latch dopo Core restart, assenza di replay nel polling, recupero quota da vecchi backup indistinguibili e affidabilità non garantita degli avvisi in assenza di connettività sono documentati. Niente promozione stable 0.5.0 né invio reale prima di revisione/CI e collaudo controllato. Per allarmi importanti usare un canale alternativo.
