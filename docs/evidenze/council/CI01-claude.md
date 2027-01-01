# CI-01 VZ FRITZ SMS: referto individuale Claude

**Verdetto: NO-GO sulla compatibilità del layout Linux a 320×568.** Nelle prove lette non risulta alcun invio o cancellazione indebita. La verifica è solo statica: non ho eseguito test, browser o CI, e le misure osservate vengono da `CI01-EVIDENCE.txt`.

`panel.js`, `host.js` e `functional.mjs` indicano i file omonimi del frontend e di `tests/browser/coverage/`.

## 1. Causa tecnica

**Dato osservato:** la barra di selezione misura 67,53125 px contro un massimo di 65. Il test è in `functional.mjs:187`.

**Derivazione dai numeri e dal CSS:**
- La barra ha 5+5 px di padding e 1 px di bordo (`panel.js:281`).
- Il testo `.small` è 13 px con interlinea 1,45 (`panel.js:148`, `:184`), cioè circa 18,84 px a riga.
- Tre righe fanno 56,53 px; con gli 11 px si ottiene esattamente 67,53.
- Quindi **«1 SMS selezionato / 10» va su tre righe**. Il pulsante, alto 44 px, non determina lo sforamento.
- La colonna del pulsante è `auto` e occupa 160,84 px. Al testo ne restano circa 95.

**La fixture non misura un pannello largo 320 px.** `functional.mjs:5` non azzera il margine di 8 px del `body`, quindi il pannello è largo 304 px. I filtri osservati, larghi 61 px, tornano con questo calcolo. Nel LAB in HA erano 65×44 (`docs/evidenze/lab/render-matrix.json`).

**Secondo difetto, non rilevato dal gate:** i filtri sono alti 49,78 px, quindi almeno un'etichetta va su due righe. Con `overflow-wrap:anywhere` (`panel.js:190`) è probabile una parola spezzata, forse «Ricevuti». Il test controlla solo i 44 px minimi.

**Ipotesi:** su Linux `system-ui` risolve in un font più largo di quello del Mac (`panel.js:147`). Il font effettivo non è registrato, e anche la versione di Chrome può differire.

## 2. Perimetro dei test

- **Asserzioni non eseguite:** dopo il fallimento saltano i controlli su prima riga, larghezza, 44 px, chiusura, focus, selezione conservata e assenza di `confirmDelete`. I primi tre risultano comunque rispettati nei numeri riportati.
- **Chiusura della notifica:** è esercitata anche altrove (`functional.mjs:251-253`), in scenari che risultano passati.
- **Copertura sotto il 100%:** mancano un'istruzione, un ramo e una linea. Senza il JSON di copertura non so quali siano, e non li attribuisco a questo scenario.
- **Stati non misurati in altezza:** 10 selezionati, selezione nascosta dal filtro, 390 px. Il testo «· 1 fuori dai risultati» (`panel.js:1145`) a mio giudizio supera i 65 px con qualunque font. È una stima da provare.
- **Ambiente:** un solo motore, nessuna variazione di font, zoom o spaziatura del testo.
- **Accessibilità:** i font sono fissati in px (`panel.js:148`, `:184`). La preferenza di dimensione del testo del browser probabilmente non ha effetto, contro l'intento di `PRODUCT.md:34`.

## 3. Perché è sfuggito ai controlli incrociati

**Fatti:**
- `tests/lab-check.sh:9` esegue Python in Docker, ma `:10-12` esegue i test JavaScript **sull'host**. `docs/RAPPORTO-LAB.md:38` li presenta insieme sotto «Docker… immagine pinned», e la distinzione si perde.
- `functional.mjs:35` preferisce Google Chrome per Mac quando è presente.
- I risultati registrano la versione del browser, non sistema operativo né font (`functional.mjs:317`).
- Il referto Claude Code precedente esegue il gate una volta, senza dichiarare sistema o browser. È il mio stesso ruolo, quindi questo limite riguarda anche noi.
- Il referto Codex non esegue la suite JavaScript.
- Il referto Browser non prova la modalità selezione (matrice T01–T11).
- La matrice di rendering non misura la barra di selezione.
- La CI pubblica su Linux è arrivata dopo la release (`RAPPORTO-LAB.md:78`).

**Conclusione (inferenza):** c'erano più revisori, ma poca diversità di ambiente. Totali concordanti e copertura al 100% sono stati una prova di esecuzione del codice, non di resa grafica portabile. Mancava un responsabile esplicito della matrice piattaforma × stato.

## 4. Rimedio minimo proposto (non provato)

1. **Colonna del pulsante limitata:** in `.selection` usare `grid-template-columns:minmax(0,1fr) minmax(0,8em)`, con pulsante a tutta larghezza. «Rivedi eliminazione» può andare su due righe restando sotto i 54 px utili, e al testo restano circa 136 px.
2. **Testo su due righe previste:** «1 / 10 selezionati» e, se serve, «1 fuori dai risultati». La seconda riga va verificata con un font largo.
3. **Filtri:** correggere a parte la parola spezzata, dopo aver identificato l'etichetta.

Restano invariati target di 44 px, soglia di 65 px, testi informativi leggibili e logica di consenso. Niente ellissi, testo nascosto o font ridotto. Servono una versione nuova, senza toccare il tag 0.5.0, e nuovi hash.

## 5. Matrice antifrode

| Asse | Casi | Criterio |
|---|---|---|
| Piattaforma | Linux CI; Mac LAB; WebKit come prova aggiuntiva | Stesso commit, stesse soglie |
| Font | Nativo; variabile `--paper-font-body1_-_font-family` di HA; font largo versionato nei test | Font effettivo registrato (CDP `CSS.getPlatformFontsForNode`) |
| Larghezza | 320×568 e 390×844, con margine fixture di 8 px **e** a pannello pieno | Nessun overflow |
| Stato | 1 e 10 selezionati; nascosti 0, 1 e 10; 3 e 4 filtri; avvisi capienza, quota e clock | Barra ≤65; target ≥44; nessuna parola spezzata |
| Zoom | Reflow equivalente a 200% e 400%; zoom reale manuale | Comandi raggiungibili, nulla tagliato |
| Testo | Solo testo al 200%; spaziatura WCAG 1.4.12 | Nulla tagliato o sovrapposto; 44 px |
| Accesso | Tastiera, focus visibile, nomi accessibili; VoiceOver su iPhone manuale | Focus corretto dopo la chiusura |
| Sicurezza | Tutti i casi sopra | Zero `confirmSend` e `confirmDelete`; solo adapter sintetico |

La soglia di 65 px vale per tutti i profili con testo al 100%. Con testo al 200% due righe la superano per geometria: propongo criteri separati, da far approvare al proprietario, senza modificare il gate esistente.

## 6. Criteri per la nuova validazione

1. **Prima il rosso:** i nuovi casi devono fallire sul frontend 0.5.0.
2. **Controlli negativi:** un pulsante a 40 px e il vecchio CSS della barra devono far fallire il gate.
3. **Poi il verde:** inventario completo (i 98 attuali più i nuovi), zero skip, retry o filtri, copertura 100% sulle quattro metriche.
4. **Diagnostica completa:** raccogliere tutte le misure prima di fallire, così un assert non nasconde i successivi.
5. **Evidenze per ogni run:** SHA del commit e del frontend, sistema, browser, font, larghezza effettiva del pannello, screenshot.
6. **Integrità dei test:** nessuna soglia allentata e nessun CSS di test che corregga il prodotto. Ogni modifica a `expected-scenarios.json` va rivista.
7. **Revisione incrociata:** chi rivede dichiara ambiente e stati provati. Conferme dallo stesso ambiente contano come una sola.
8. **Collaudo finale:** Core in LAB e iPhone fisico, senza mutazioni reali, prima di dichiarare chiuso CI-01.

**Limiti:** non ho aperto i log dei run GitHub, le fonti W3C e Playwright citate nell'evidenza, gli screenshot o `9a0a596-dot-gate.json`. Non ho modificato alcun file.