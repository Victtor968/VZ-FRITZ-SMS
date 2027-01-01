# Council CI-01 · 1 gennaio 2027

**Perimetro:** candidato di correzione, non release. Il tag stabile v0.5.0 resta immutato. Proprietario: Vittorio Zacca. Responsabile del riesame e integratore: Dot. Revisione indipendente: Codex e Claude Code, referti in sola lettura [Codex](evidenze/council/CI01-codex.md) e [Claude Code](evidenze/council/CI01-claude.md). Quote incluse verificate prima di ciascuna invocazione; nessuna sessione extra o a consumo.

## Evidenze e ricostruzione

- Due esecuzioni pubbliche sul codice 0.5.0: [prima](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53107742229) e [main](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53108109638). Entrambe 97/98 JavaScript, stesso risultato 67,53125 px contro la soglia 65.
- Codex e Claude convergono indipendentemente sulla causa geometrica: colonna auto del pulsante di 160,84375 px, spazio residuo del contatore circa 95 px, tre righe da 18,84375 px più 11 px di bordo/padding = 67,53125 px. La fixture conserva i margini body nativi (8 px per lato), pertanto a 320 px il pannello effettivo è 304 px. Non modifichiamo la fixture per aggirare il limite.
- Il coordinatore ha variato **solo** il font del tema HA sul sorgente originale in Chrome macOS 159.0.8154.113: system-ui 55 px, monospace 67,53125 px e tre righe del contatore. Debian/Chromium 146 nel container isolato già disponibile non riproduceva lo scarto con le metriche locali: il solo fatto che sia Linux non dimostra causalità. La dipendenza dalle metriche è provata; l'identità esatta del font del runner Ubuntu originale non è ancora stabilita. [Misure e font effettivi nei browser locali](evidenze/ci01/font-metrics.json).
- I filtri si spezzavano anche su parole brevi con font largo. Correzione: limitare la colonna del pulsante al 45% in contenitore stretto; rendere i filtri flessibili, con ritorno naturale se necessario. Nessuna modifica alla logica dell'integrazione, nessun testo abbreviato o occultato, nessuna riduzione della dimensione dei caratteri o dei target.

| Stato originale (Mac, font di stress monospace) | Candidato, stesso ambiente |
|---|---|
| ![Prima](evidenze/ci01/mac-wide-font-before.png) | ![Dopo](evidenze/ci01/mac-wide-font-after.png) |

[Rendering con font di sistema del Mac](evidenze/ci01/mac-system-font-after.png). Schermate reali del browser con SMS sintetici, non iPhone fisico.

## Causa di processo

Non mancava un'asserzione: mancava un ambiente rappresentativo. Python veniva eseguito in Docker, JavaScript sull'host Mac con Chrome; i revisori avevano perimetri distinti, ma mancava una matrice obbligatoria di motore/OS/font × stato operativo. La review UI precedente riguardava in particolare l'avviso registro pieno; la geometria di annullamento della cancellazione non era stata misurata indipendentemente su Linux. L'installazione fisica e il collaudo iPhone coprivano l'ambiente del proprietario, non i font di altri sistemi. Dot, come coordinatore, assume la responsabilità della lacuna del processo. Non è attribuita una colpa individuale non dimostrata.

Misura preventiva: GitHub CI con runner standard Linux e macOS e versione Chromium Playwright fissata via lockfile. Registrare OS e versione browser; conservare l'inventario originale e aggiungere un test reale con font largo, due temi e viewport 320, 390, 430 px. Il nuovo scenario fallisce sul CSS originale (67,53 px, filtri spezzati, prima riga oltre 568 px) e passa sul candidato locale; controlla anche focus, selezione, testo della selezione nascosta e zero conferme SMS. La correzione non abbassa alcuna soglia; a font di stress su Mac la barra passa a 58,78 px, contatore due righe, prima riga 558,9 px. La verifica CI integrale e il collaudo fisico del candidato sono fasi separate.

## Ricerche mirate (fonti primarie)

- [W3C CSS Fonts Module Level 4](https://www.w3.org/TR/css-fonts-4/): la scelta di system-ui varia con il sistema e il computed style non identifica necessariamente il font effettivo.
- [W3C CSS Grid Layout Module Level 1](https://www.w3.org/TR/css-grid-1/): track sizing intrinseco e contributi min/max-content.
- [Playwright visual comparisons](https://playwright.dev/docs/test-snapshots): host, versione e configurazione possono alterare il rendering; una misura su un solo ambiente non stabilisce portabilità.
- [Chrome DevTools: rendered fonts](https://developer.chrome.com/blog/devtools-answers-what-font-is-that): identificazione del carattere effettivamente usato.
- [Home Assistant Core 2026.12.4](https://github.com/home-assistant/core/releases/tag/2026.12.4): ultima stabile verificata mediante API ufficiale il 1 gennaio 2027; il gate LAB usa il digest identico a quello già approvato.

Nessun accesso alla rete domestica, nessun SMS reale, nessuna modifica al Raspberry o al tag stabile.

## Seconda lacuna emersa con la nuova matrice

Run [53109639958](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53109639958) e [53110052029](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53110052029): 99/99 scenari UI passati nei job completati, ma 1 istruzione e 1 ramo non coperti quando il browser usa UTC. Il contatore grezzo ha identificato `vz-sms-panel.js:73–74`: validazione round-trip di data civile locale (gap ora legale). Non è una regressione CSS né un errore funzionale dimostrato.

Il test precedente includeva 29/03/2026 02:30, ma validità e copertura implicitamente dipendevano dalla zona dell'host. La nuova prova usa due contesti Chromium distinti, `Europe/Rome` e `UTC`, e asserisce l'ordine esatto dei messaggi reali sintetici, inclusi il gap e timestamp con offset. In Italia quel momento civile non esiste, in UTC è valido. Il ramo non è coperto da una forzatura del codice: le misure sono prese dai browser che eseguono il test con asserzioni e un inventario strumentato identico. Un mutante locale che rimuove il rifiuto della data DST non supera la nuova prova. La produzione non è modificata in questa fase: l'intervento riguarda il test.

Fonti: [ECMAScript 2026, Numbers and Dates](https://tc39.es/ecma262/2026/multipage/numbers-and-dates.html), [Playwright BrowserContext timezone](https://playwright.dev/docs/emulation).

## Verifica diretta sulla versione stabile più recente di HA

Core 2026.12.4, verificata release ufficiale; simulatore Docker 8132 con rete interna, accesso solo loopback. Backup del frontend precedente, riavvio del solo LAB, 18/18 file corrispondenti al candidato. Nel nuovo documento è stato accertato il CSS aggiornato (la vecchia scheda SPA manteneva il modulo precedente in memoria prima del nuovo caricamento). A 320×568: barra selezione 58,796875 px, notifica 50 px, nessun overflow, tutti i target ≥44 px. A 390×844: barra 55 px, notifica 50 px, selezione conservata, tutti i target ≥44 px. Anteprima con consenso non selezionato e pulsante definitivo disabilitato, annullamento, chiusura notifica e ricarica: 12 SMS sintetici ancora presenti, nessuna conferma. Schermata osservata direttamente in Chrome sul Mac, non su iPhone fisico.

Gate locale successivo al primo candidato: 309/309 Python, 7/7 Core, 100% (1988 istruzioni, 666 rami), 99/99 JS, 100% in tutte le metriche. Mutazioni separate: CSS originale e riduzione dei target a 40 px entrambe fanno fallire il nuovo test responsive. Ulteriore scenario TZ in verifica CI.

## Verdetto finale del riesame software

Commit verificato: `d2e895904242d2ae47935ee2cd435ab11e6835b9`. [GitHub Actions 53110496551](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53110496551), **3/3 job PASS**.

| Ambiente | Verifica | Esito |
|---|---|---|
| GitHub ARM64, Core 2026.12.4 | Python 309/309, runtime Core 7/7 | 1988/1988 istruzioni, 666/666 rami; zero esclusioni; 100% |
| GitHub Ubuntu x64, Chromium Playwright | 100/100 | 1119/1119 istruzioni, 881/881 rami, 143/143 funzioni, 794/794 linee; zero contatori mancanti |
| GitHub macOS ARM64, Chromium Playwright | 100/100 | medesimi conteggi al 100%, zero contatori mancanti |
| LAB Mac, Core 2026.12.4, host TZ=UTC | 309/309 Python, 7/7 runtime, 100/100 JS | tutte le metriche al 100% |
| LAB browser Mac e Debian, finestra 1024 px e pannello 320 px | 4 font su ciascuno, container query isolata | 58,78125 px, filtri flex in 8/8 misure, [riscontri](evidenze/ci01/desktop-narrow.json) |

[Referto finale Codex](evidenze/council/CI01-codex-final.md) e [referto finale Claude Code](evidenze/council/CI01-claude-final.md): entrambi GO condizionato all'esito della CI, nessun bloccante. Il confronto verifica la conservazione dei 98 scenari originali, aggiunta di 2, gate e instrumentazione invariati. Dot ha accertato il risultato CI e provato le tre mutazioni negative (CSS originale, target 40 px, guardia DST rimossa). I referti sono statici; le prove eseguite dal coordinatore e dai runner sono distinte.

Finding minori: prova specifica della container query eseguita dopo il riesame come sopra; restano da ampliare in futuro test automatici di zoom/testo estremo e WebKit/iPhone fisico, assert su font effettivo e confronto digest sorgente oltre alla mappa strumentata, verifica delle protezioni branch se previste. Non sono state dichiarate prove fisiche del candidato. La protezione delle azioni non è stata modificata.

Valutazione contributi **per questa fase**, non sostituisce le valutazioni storiche: Codex 90/100 (36 qualità +25 evidenza +19 collaborazione +10 completamento); Claude Code 91/100 (37+25+19+10, utile identificazione del margine fixture e filtri spezzati). Entrambi hanno prodotto due referti indipendenti, senza affermare esecuzioni proprie non svolte. Dot, responsabile della diagnosi sperimentale, integrazione, test, CI e coordinamento, è valutato dal proprietario.

**Decisione:** CI-01 e la lacuna di copertura TZ risolti nel perimetro software. Il coordinatore integra in main lo sviluppo candidato, a parità di codice e test del commit verificato; il tag e lo ZIP stabile 0.5.0 non vengono modificati. Main è uno stato di sviluppo, non una nuova release: non installarlo al posto del pacchetto ufficiale. Nessuna modifica al Raspberry. Nuovo collaudo fisico del candidato e gate di distribuzione necessari prima di un eventuale rilascio 0.5.1.
