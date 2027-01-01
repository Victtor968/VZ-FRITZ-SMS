# Verifica integrata 0.5.2-dev.0 · LAB · 1 gennaio 2027

**Candidato di sviluppo, non rilascio.** Revisione verificata: `8efb850c9fee90af9dd172393afab1590d0ccde0`. Proprietario Vittorio Zacca, coordinatore Dot. La versione stabile e il Raspberry non sono stati modificati.

## Consegne e riscontro indipendente

- Codex, sviluppo: consegna congelata `e20a0d765f5690a9e7abee8aaed2da5a8046826b`, [referto individuale](I18N-INTEGRATED-REFERTO-CODEX.md). Native HA, motivi stabili WebSocket, metadati di sanitizzazione, cataloghi e documentazione bilingue. Contributo accertato; nel LAB la prima consegna non è stata accettata come gate superato.
- Claude Code, audit precedente dei delta UI/Q02: A1–A6, B1–B2, valutati con HA Code Auditor; il riesame integrato indipendente è in corso. Nessun verdetto finale attribuito al revisore prima della consegna.
- Dot: revisione del delta, integrazione verifiche TLS indipendenti (`027f86a`), reject attributi ambigui e clear successivo al guard, mutazione negativa supplementare (`b0d678f`). Il primo gate integrato ha superato 350 test ma fallito lo scenario Core WS sul set dei campi (nuovo `controlsReplaced`). Non è stato ignorato: `8efb850` mantiene allowlist esatta, verifica booleano negativo su dati puliti e positivo su carattere di controllo sintetico, corpo originale immutato nel mock e nessuna mutazione SMS. Ripetuto tutto il gate. L'immagine storica approvata è rimasta byte-identica; il referto storico CI01 ha soltanto correzioni editoriali dei link esplicite.

## Evidenze effettive

| Verifica | Esito |
|---|---|
| Core 2026.12.4 Docker, rete none, immagine SHA256 `c3df3045f5b54ba0d889fe0f584284fb0c0feb249e2cfd93c1908e831d6cbfea` | 350/350 Python, zero skip o expected failure; 7 scenari Core reali con router TLS sintetico |
| Copertura Python | 2344/2344 istruzioni, 758/758 rami, zero mancanti/esclusi/parziali |
| Controlli di sensibilità | 21 mutazioni rilevate |
| Browser Chromium test | 112/112; 855/855 linee, 1208/1208 istruzioni, 169/169 funzioni, 942/942 rami, zero skipped |
| Traduzioni | 178 chiavi native per lingua; 188 chiavi plancia per lingua; parità, placeholder, riferimenti, AST e controlli negativi |
| Hassfest immagine pinned `26397c976eabb4f614cb11359c84afab05eb17c53b633a0ef4a891e00c5fdc94` | 1 integrazione, 0 non valide |

I comandi effettivi: `python -m tests.check_native_i18n`, `python -m coverage run --branch --source=custom_components.vz_fritz_sms -m tests.acceptance_unittest`, tutti e sette `tests/check_*_runtime.py` con coverage append, `python -m tests.check_sms_q01_mutations`, `python -m coverage report --fail-under=100`, `python -m coverage json` e verifica raw dei mancanti/esclusi; `npm test` con versioni Babel già presenti e coincidenti con lockfile; esecuzione Hassfest offline. La suite contiene un warning di shutdown da listener di update, presente anche nel candidato backend precedente; non è classificato come pass di lifecycle assoluto e va riesaminato.

## Verifica visuale e localizzazione

Matrice sintetica 320/390/1280 IT/EN/fallback DE e pseudo test-only con stress font; quattro stati registro/compose/modal/delete. L'osservazione diretta del coordinatore ha confermato anteprima inglese con consenso non selezionato e pulsante distruttivo disabilitato, compose italiana a 320 px con testo e destinatario sintetici. Rendering emulato, non telefono fisico.

![Conferma eliminazione inglese, dati sintetici](evidenze/lab/i18n-integrato/390-en-delete.png)

![Composizione italiana, dati sintetici](evidenze/lab/i18n-integrato/320-it-compose.png)

Nel simulatore Home Assistant Docker interno 8132, backup locale e update della sola integrazione a byte identici, rete interna con router mock. Core mostra versione `0.5.2-dev.0`. Verifica diretta Chrome: 12 SMS sintetici, `Messaggi SMS` / `SMS messages`, date locali it/en, `Ignote` / `Unknown`, attesa prudenziale 1440 minuti e invio disabilitato; testo SMS invariato. In configurazione nativa, menu e form italiano/inglese, polling OFF (15/30/60 disponibili), profili prudente 1/min 5/h 20/24h e domotica 1/min 12/h 30/24h correttamente visualizzati. Form chiusi senza invio o salvataggio, ripristinata lingua italiana. Una repair LAB HTTP YAML preesistente, estranea all'integrazione, osservata; non è un collaudo Spook sul Raspberry.

## Limiti e prossimi gate

Non abbiamo attestato: CI GitHub su questo candidato, riesame indipendente integrato finale, hardware e iPhone fisico, comportamento nuovi SMS/flag di lettura e BlockTime del firmware reale, né polling attivo in produzione. La pausa prudenziale non deve essere aggirata. Nessun nuovo costo AI, niente release o installazione in produzione prima di completamento. Eventuali errori di autenticazione reali non vanno provocati appositamente per sperimentare un lockout. Persistono i limiti documentati sul ripristino di vecchi backup indistinguibili e sul carattere best-effort del polling; non promettiamo affidabilità assoluta.
