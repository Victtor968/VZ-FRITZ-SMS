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
