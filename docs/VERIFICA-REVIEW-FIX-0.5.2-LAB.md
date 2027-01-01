# Verifica dei rimedi dopo audit indipendente · 0.5.2-dev.0

**Sviluppo LAB, non rilascio** · 1 gennaio 2027 · Proprietario Vittorio Zacca, coordinatore Dot. Il Raspberry e la stabile non sono cambiati.

## Cronologia e responsabilità

1. Baseline `8efb850` / report `1fb16f1`: [gate precedente](VERIFICA-INTEGRATA-0.5.2-LAB.md), [CI 53128898199](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53128898199) verde ARM64, Ubuntu, macOS.
2. Claude Code tramite HA Code Auditor, [referto indipendente originale](evidenze/lab/review-fix-052/8efb850-claude.md): 0 P0, 0 P1, 4 P2 (uno potenziale hardware), 12 P3; GO solo sviluppo. Nessun punteggio finale inventato.
3. Codex tramite HA Integration Developer, consegna originale `4e1f73f8fb7c1aebb2dc2d206f48cf807aca82da`: [referto per ogni finding](REVIEW-FIX-20270101-REFERTO-CODEX.md). Correzioni per ragioni distinte, esito incerto esplicito, errori archivio, testi IT/EN, arresto credenziali automatiche nel processo Core, test e documentazione. Costo aggiuntivo IA €0: uso incluso verificato, nessun credito extra. La consegna non ha superato il primo gate reale e viene registrata come non accettata nella revisione LAB.
4. Dot: preflight sull'identico delta SHA256 `1714030c141c99164468ec9b25a1e4e658f7455e6de82800095b4c92482f792e`, 357/358: expected storico `test_not_started` anziché `test_not_started_block_time` per GET con BlockTime positivo, quindi mantenuti zero invii e revoca non richiesta, attesa chiara. Dopo correzione: 358/358, sei scenari Core, settimo fail TypeError perché la variabile locale `step` sovrascriveva helper del test. Rinomina `consent_step`, nessun assert rimosso; scenario reale ripetuto e passato. Warning teardown test Notify diagnosticato in baseline (3/3 warning originali, 0/3 corretti con verifiche effettive) e incorporato da Codex; nuovo warning nel polling auth-revocation con test che terminava durante reload: Dot attende Core e verifica setup_error, runtime ritirato e zero mutazioni (3/3 positivi, zero warning). Commit test-only `ce4a2e03e446d37c61ae20097b5c493ed7f7e61c`.
5. Primo gate sul commit `ce4a2e0`: 358/358 e tutti sette Core, ma mutante `on_block_clear` ha causato un **errore di setup**, non un fallimento di asserzione. Il nuovo mutante di funzione di modulo `not_started_key` ricompilava l'intero modulo config_flow e registrava una seconda ConfigFlow nel Core; conseguenza tentativo resolver zeroconf sulla rete Docker none. Nessun errore viene contato come kill. Dot ha isolato la compilazione della sola funzione di modulo, mantenendo esecuzione con globals reali e tutti gli assert; commit test-only `dbdea8b0c07599e47e0c7b9db37117e52699e89f`. Ripetuti tutti i 25 mutanti, poi tutto il gate integrale.

## Risultati riprodotti

| Verifica | Evidenza |
|---|---|
| Python Core 2026.12.4, Docker rete none SHA256 `c3df3045f5b54ba0d889fe0f584284fb0c0feb249e2cfd93c1908e831d6cbfea` | 358/358 + 7 runtime Core con router TLS sintetico; zero skip/errori |
| Copertura Python | 2398/2398 istruzioni, 782/782 rami, zero mancanti/parziali/esclusi |
| Mutazioni | 25/25 rilevate tramite asserzione, zero errori e zero skip |
| JS Chromium | 113/113, 858/858 linee, 1211/1211 istruzioni, 170/170 funzioni, 951/951 rami, zero skipped; file sorgenti identici tra `ce4a2e0` e `dbdea8b` |
| Native i18n | 203 chiavi per lingua, loader Core reale IT/EN/fallback DE per tutte le chiavi; 193 chiavi plancia per lingua, AST e controlli negativi |
| Hassfest offline pinned `26397c976eabb4f614cb11359c84afab05eb17c53b633a0ef4a891e00c5fdc94` | 1 integrazione, 0 non valide; sorgenti identici |
| Warning teardown noto | Nessun warning «still running after final writes shutdown stage» nel gate finale |

Comandi: `python -m tests.check_native_i18n`, `python -m coverage run --branch --source=custom_components.vz_fritz_sms -m tests.acceptance_unittest`, sette `tests/check_*_runtime.py` coverage append, `python -m tests.check_sms_q01_mutations`, `python -m coverage report --fail-under=100`, `python -m coverage json` con raw missing/excluded/partial zero; `npm test` con dipendenze già presenti; Hassfest offline. Test di shutdown corretti solo con attesa del lavoro e asserzioni di stato, non soppressione warning. Non equiparare fixture, mutanti e test su hardware vero.

## Controllo grafico

Matrice sintetica 320/390/1280 IT/EN/fallback DE/pseudo, font stress. Dot ha osservato direttamente il render italiano a 320: anteprima completa, data originale, consenso non selezionato e pulsante elimina disabilitato; render inglese a 390: destinatario e testo sintetici, conferma non spuntata e invio disabilitato. **Emulazione browser**; non collaudo iPhone/VoiceOver.

![Anteprima eliminazione a 320 px](evidenze/lab/review-fix-052/320-it-delete.png)

![Anteprima invio inglese a 390 px](evidenze/lab/review-fix-052/390-en-send.png)

## Residui e condizioni di avanzamento

Riesame indipendente del delta finale in corso. Il blocco dopo POST SID zero + BlockTime positivo e strutturalmente valido impedisce ulteriori login automatici nel processo Core corrente; non equivale a prova di password errata, il firmware reale non è stato provocato. Latch volatile e ripristino vecchio backup sono limiti espliciti. La locale conferma/reautenticazione e l'assenza di retry devono restare fail-closed. Polling opt-in OFF, no PII e nessuna mutazione automatica; comportamento unread/read flags e nuovo SMS reale ancora da verificare. Test fisico Raspberry e iPhone, Spook, CI sul nuovo ramo e collaudo installazione pubblica restano necessari. Nessuna promozione della stabile né rilascio anticipato.
