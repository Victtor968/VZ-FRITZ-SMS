# GitHub Actions: accettazione automatica

Il gate storico della stabile e il successivo gate RC1 sono documentati sotto. Per il baseline integrato 8efb850, Dot ha comunicato il run 53128898199 con tre job verdi (ARM64, Ubuntu e macOS); i log non sono stati riletti in questo incarico senza rete. Per la revisione LAB del 1 gennaio 2027 il nuovo gate resta da eseguire integralmente da Dot (Core, browser, Hassfest e mutazioni). Vedi il [referto corrente](REVIEW-FIX-20270101-REFERTO-CODEX.md).

Il workflow [Acceptance CI](../.github/workflows/acceptance.yml) esegue i test già presenti a ogni push su qualsiasi ramo, pull request verso main, e su richiesta manuale. Usa soltanto runner standard GitHub per repository pubblici; non usa credenziali del router, API a pagamento, cache persistenti o artifact storage. Se il repository diventa privato, i job non partono. Il codice della release 0.5.0 e il suo tag restano invariati.

- Python + Core: runner ARM64 Ubuntu 24.04, immagine Core 2026.12.4 fissata al digest originale, container privo di rete e sorgente in sola lettura. Inventario completo Python e tutti e sette i runtime Core; fallisce con test mancanti, skip, esclusioni o copertura inferiore al 100%.
- JavaScript: Ubuntu 24.04 e macOS 26, Node 25.5.0, lockfile npm e Chromium Playwright 1.63.0; frontend effettivo strumentato, adapter sintetico. Inventario completo e 100% richiesto separatamente per istruzioni, funzioni, rami e linee. Nessuna prova fisica iPhone in CI.
- Azioni ufficiali fissate a commit, token con sola lettura e nessun secret del progetto; risultati pubblici nei log e nei riepiloghi dei job.

## Fase 2 SMS-Q01 (candidato LAB)

Il gate Python esegue esplicitamente `python -m tests.check_sms_q01_mutations` dopo i sette scenari Core. Ogni mutazione deve causare una failure di asserzione, senza errori o skip. Restano obbligatori inventario e coverage al 100%, zero esclusioni. Vedi [referto Fase 2](SMS-Q01-FASE2-REFERTO-CODEX.md).

## Prima esecuzione indipendente (storica, precedente alla correzione CI-01)

Data: 1 gennaio 2027. Commit CI `ac37e57f8e007a3cbbd3368e58fbcdf87bd7ef6e`. [Run 53107742229](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53107742229).

| Verifica | Risultato osservato |
|---|---|
| Python | 309/309, zero skip o expected failure |
| Runtime Core | 7/7 |
| Python coverage | 1988/1988 istruzioni, 666/666 rami; zero esclusioni; **100%** |
| JavaScript funzionale | 97/98, un fallimento |
| JavaScript coverage | 1118/1119 istruzioni, 880/881 rami, 143/143 funzioni, 793/794 linee; nessuna esclusione |

### Finding CI-01 — compatibilità layout a 320 × 568

Il test `compact cancellation at mobile width, dismiss restores focus and preserves selection` non supera il limite geometrico già presente nel gate LAB: barra di selezione 67,53125 px contro massimo 65 px. Notifica 50 px, prima riga entro 557,421875 px, larghezza pagina 320 px, dimensioni dei pulsanti osservate almeno 44 px. La prova critica successiva di chiusura notifica non è stata completata nello stesso scenario a causa del fallimento dell'assert; il run non dimostra tale comportamento su Linux.

Non si tratta di un errore di invio/cancellazione o di un collaudo fisico fallito. Su macOS LAB lo scenario aveva superato il limite; la differenza di ambiente/rendering è una pista da verificare, non una causa dimostrata.

**Gate JavaScript Linux: NON SUPERATO.** Nessun test eliminato, rilassato, ignorato o sostituito per ottenere il verde. La correzione della compatibilità grafica richiederà una proposta separata dal tag 0.5.0, con verifica visuale ripetuta e nuovo collaudo. Il badge riporta lo stato reale, anche in caso di fallimento.

Il primo gate LAB e il collaudo reale restano evidenze distinte. Vedi [rapporto LAB](RAPPORTO-LAB.md) e [installazione da GitHub](INSTALL-GITHUB.md).

## Correzione CI-01 e lacuna TZ: nuovo gate

Il [Council CI-01](COUNCIL-CI01.md) ha analizzato l'insufficiente diversità degli ambienti nel precedente LAB, la geometria dipendente dai font, e una seconda lacuna relativa alla copertura della data civile in UTC. Il candidato `d2e895904242d2ae47935ee2cd435ab11e6835b9` passa [tutti e tre i job CI](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53110496551): 309+7 Python/Core e 100/100 JS indipendentemente su Linux e macOS, 100% di tutte le metriche, zero contatori mancanti. Il nuovo scenario font ampio e il nuovo scenario DST in contesti Europe/Rome e UTC non cambiano le soglie o l'inventario dei 98 test esistenti. Main contiene lo sviluppo candidato; installare la release stabile dal tag, non da main.

## SMS-Q02 (sviluppo locale)

Seconda iterazione: inventario di 346 scenari, inclusi tutti i 330 ID del
candidato precedente, e sette script runtime Core. Il gate richiede 100%
statement e branch, zero esclusioni, 20 mutazioni (15 precedenti e cinque
nuove) e il gate browser. Il manifest dichiara il minimo pyotp>=2.10.0, come richiesto da Hassfest
per una dipendenza gestita da Core. La CI verifica esattamente pyotp 2.10.0
nell'immagine pinned. Qualsiasi aggiornamento
di PyOTP richiede nuova verifica del contratto TOTP e della compatibilità Core;
il pin ufficiale CI resta invariato. Il referto distingue l'esecuzione offline
dal gate Docker, demandato a Dot per il vincolo sul socket.
