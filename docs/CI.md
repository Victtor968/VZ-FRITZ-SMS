# GitHub Actions: accettazione automatica

Il workflow [Acceptance CI](../.github/workflows/acceptance.yml) esegue i test già presenti a ogni push e pull request verso main, e su richiesta manuale. Usa soltanto runner standard GitHub per repository pubblici; non usa credenziali del router, API a pagamento, cache persistenti o artifact storage. Se il repository diventa privato, i job non partono. Il codice della release 0.5.0 e il suo tag restano invariati.

- Python + Core: runner ARM64 Ubuntu 24.04, immagine Core 2026.12.4 fissata al digest originale, container privo di rete e sorgente in sola lettura. Inventario completo Python e tutti e sette i runtime Core; fallisce con test mancanti, skip, esclusioni o copertura inferiore al 100%.
- JavaScript: Ubuntu 24.04 x64 e macOS, Node 25.5.0, lockfile npm e Chromium Playwright 1.63.0; frontend effettivo strumentato, adapter sintetico. Inventario completo e 100% richiesto separatamente per istruzioni, funzioni, rami e linee. Nessuna prova fisica iPhone in CI.
- Azioni ufficiali fissate a commit, token con sola lettura e nessun secret del progetto; risultati pubblici nei log e nei riepiloghi dei job.

## Prima esecuzione indipendente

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


## Verifica del codice 0.5.2

1 gennaio 2027, commit `8c49b018a803a54adb3ac5b63c10d88055e3d309`, [run 53153082518](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53153082518): tutti e tre i job con esito positivo (Core ARM64, JavaScript Linux e macOS).

| Verifica | Esito |
|---|---|
| Python | 385/385, 2571/2571 istruzioni, 852/852 rami |
| Runtime Core | 7/7 |
| JavaScript | 119/119, 1232/1232 istruzioni, 970/970 rami, 173/173 funzioni, 867/867 linee |
| Copertura | 100% di tutte le metriche misurate, nessuna esclusione opportunistica |

Collaudo LAB separato: 36 prove di mutazione e verifica responsive su Core effettivo con dati sintetici. Il collaudo fisico del candidato in configurazione documentata ha confermato il caricamento all’apertura, invio manuale dalla plancia su iPhone e ricezione sul telefono. Prova fisica distinta: il 1 gennaio 2027, SMS di prova in ingresso alle 16:16, evento spontaneo `vz_fritz_sms_incoming_observed` alle 16:28:55 CET (origine LOCAL, `data: {}`) sul Core reale, prima di ricaricare il registro. Dopo la ricarica, il registro confermava il messaggio ricevuto. Intervallo configurato 15 minuti; non è garanzia di latenza, stato non letto o consegna. La copertura non attesta compatibilità con ogni firmware o disponibilità critica.


## Verifica del codice 0.5.3

1 gennaio 2027, commit `ba6c5dafcf3cd4246ed67ae2e9251a987d69879c`, [run 53164192115](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53164192115): tre job positivi (Core ARM64, JavaScript Linux e macOS).

- Python: 385/385, 2571/2571 istruzioni e 852/852 rami.
- Core: 7/7 scenari.
- JavaScript: 121/121, 1238/1238 istruzioni, 970/970 rami, 176/176 funzioni, 873/873 linee.
- Copertura misurata: 100% su tutte le metriche riportate. Il collaudo resta circoscritto alle configurazioni documentate.
