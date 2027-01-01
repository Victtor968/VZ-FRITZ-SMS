# Council CI-01 · VZ FRITZ SMS

**Referto individuale Codex — 1 gennaio 2027**

| Parametro | Valutazione |
|---|---|
| Componente | Frontend v0.5.0 |
| Finding | CI-01, compatibilità CSS multipiattaforma |
| Gravità funzionale | Bassa (P3) |
| Gate di accettazione Linux | **FAIL** |
| Diagnosi CSS | Fortemente supportata dalle evidenze numeriche |
| Causa tipografica specifica | Da confermare sperimentalmente |
| Correzione | Proposta, da verificare |

Analisi indipendente della copia locale, senza consultare le risposte di Claude o Dot al CI-01. Consultate le evidenze storiche pertinenti, il precedente referto Codex, il referto Browser e il rendiconto LAB. Nessun file modificato, nessun accesso alla rete o alla produzione, nessun agente avviato.

## 1. Dati accertati

I due run GitHub Actions riportati in `CI01-EVIDENCE.txt` restituiscono esattamente lo stesso scostamento.

| Misura | Linux Chromium | Requisito | Esito |
|---|---:|---:|---|
| Altezza notifica annullamento | 50 px | ≤ 64 px | PASS |
| Altezza barra selezione | 67,53125 px | ≤ 65 px | **FAIL** |
| Bordo inferiore primo SMS | 557,421875 px | ≤ 568 px | Conforme |
| Larghezza documento | 320 px | 320 px | Conforme |
| Dimensioni minime dei pulsanti campionati | ≥ 44 px | ≥ 44 px | Conforme |

Lo scostamento effettivo è **2,53125 CSS px**, pari al 3,89% del limite.

L'assertion che interrompe lo scenario si trova in [functional.mjs, riga 187](../../../tests/browser/coverage/functional.mjs):

```js
assert.ok(dim.selection <= 65, JSON.stringify(dim));
```

Le verifiche successive sulla chiusura della notifica, sul ripristino del focus e sulla conservazione della selezione vengono interrotte in questo scenario.

La copertura risultante è coerente con un'interruzione anticipata del percorso di prova.

| Copertura | Linux |
|---|---:|
| Scenari | 97/98 |
| Istruzioni | 1118/1119 |
| Rami | 880/881 |
| Linee | 793/794 |
| Funzioni | 143/143 |

Gli otto scenari distinti alle righe 218–268 verificano inoltre la conservazione degli avvisi persistenti, la chiusura della notifica, il focus e la selezione a 320 e 390 px. Il loro superamento costituisce evidenza funzionale complementare.

Per attribuire con precisione il singolo ramo non coperto occorre il report Istanbul dettagliato.

## 2. Diagnosi tecnica CSS

### Localizzazione

File [vz-sms-panel.js](../../../custom_components/vz_fritz_sms/frontend/vz-sms-panel.js), costante `CSS`.

| Riga | Simbolo | Ruolo |
|---:|---|---|
| 147 | `:host` | Famiglia tipografica dipendente dall'ambiente |
| 148 | `:host` | Interlinea ereditata `1.45` |
| 184 | `.small` | Dimensione testo 13 px |
| 185 | `.filters button` | Geometria dei filtri |
| 188–190 | `button` | Target minimo 44 px e interlinea `1.3` |
| 281 | `.selection` | Griglia, padding e dimensionamento colonne |
| 282 | `.selection button` | Dimensionamento del pulsante |
| 283 | `.selection .small` | Testo autorizzato ad andare a capo |
| 1142–1148 | `_renderList()` | Costruzione della barra di selezione |

La regola principalmente responsabile è alla riga 281.

```css
.selection {
  border-top: 1px solid var(--vz-border);
  padding: 5px 10px;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 6px;
}
```

La colonna `auto` del pulsante può assorbire una quota elevata della larghezza disponibile, comprimendo il contatore nella prima colonna.

### L'evidenza numerica decisiva

Il testo del contatore utilizza 13 px con interlinea ereditata di 1,45.

```text
Interlinea nominale = 13 × 1,45 = 18,85 px

Tre righe renderizzate:
3 × 18,84375 = 56,53125 px

Padding verticale = 10 px
Bordo superiore  =  1 px

Totale           = 67,53125 px
```

**Il valore ricostruito coincide esattamente con quello registrato nei due run Linux.**

Il pulsante «Rivedi eliminazione» è alto soltanto 44 px. La sua altezza quindi non spiega i 67,53125 px della barra.

L'ipotesi dominante è che il paragrafo del contatore occupi tre righe.

### Ricostruzione orizzontale

La fixture di `functional.mjs` mantiene i margini predefiniti del `body`. Assumendo i consueti 8 px per lato, la geometria risulta coerente anche orizzontalmente.

| Elemento | Larghezza |
|---|---:|
| Viewport | 320 px |
| Corpo dopo i margini | 304 px |
| Shell dopo il padding | 284 px |
| Interno del pannello dopo i bordi | 282 px |
| Barra dopo il padding orizzontale | 262 px |
| Pulsante misurato | 160,84375 px |
| Gap | 6 px |
| Spazio residuo per il contatore | **95,15625 px** |

La larghezza dei quattro filtri conferma indirettamente questa ricostruzione.

```text
4 × 61 + 3 × 6 = 262 px
```

### Catena causale ipotizzata

```mermaid
flowchart TD
    A["Metriche tipografiche Linux"] --> B["Larghezza intrinseca pulsante"]
    B --> C["Colonna auto da 160,84 px"]
    C --> D["Contatore con circa 95 px disponibili"]
    D --> E["Contatore su tre righe"]
    E --> F["Altezza barra 67,53125 px"]
    F --> G["Assertion ≤ 65 px fallita"]
```

**Confidenza alta** nella spiegazione geometrica. La disposizione effettiva delle tre righe e il carattere utilizzato devono ancora essere osservati nel DOM Linux.

## 3. Perché emerge su Chromium Linux

La famiglia tipografica dichiarata alla riga 147 è:

```css
font-family: var(
  --paper-font-body1_-_font-family,
  system-ui,
  -apple-system,
  BlinkMacSystemFont,
  "Segoe UI",
  sans-serif
);
```

`system-ui` dipende dall'ambiente operativo. Anche i pulsanti ereditano la famiglia tipografica, con peso 600.

Le metriche dei glifi influenzano:

- La larghezza intrinseca di «Rivedi eliminazione».
- La larghezza residua del contatore.
- I punti di interruzione delle righe.
- L'altezza finale della griglia.

Un secondo indizio è fornito dai filtri Linux, alti 49,78125 px.

```text
2 × 16,890625 + 14 + 2 = 49,78125 px
```

Il valore è compatibile con un filtro su due righe e il conseguente allineamento in altezza degli altri filtri nella stessa griglia.

Esiste anche una differenza documentata nella versione del motore.

| Ambiente | Browser |
|---|---|
| LAB macOS | 159.0.8154.113 |
| CI Ubuntu | 153.0.8010.12 |

Fonte locale: [gate LAB](../lab/9a0a596-dot-gate.json), `CI01-EVIDENCE.txt`.

Attribuire definitivamente il difetto a uno specifico font, al sistema operativo o alla versione Chromium richiede un confronto controllato.

## 4. Correzione CSS minima proposta

Intervenire esclusivamente sulla distribuzione orizzontale delle colonne della barra di selezione nei contenitori stretti.

Aggiungere alla sezione `@container vz (max-width:480px)`, righe 332–335:

```css
.selection {
  grid-template-columns: repeat(2, minmax(44px, 1fr));
}
```

La modifica consiste in una sola dichiarazione CSS.

Con i 262 px ricostruiti, le due colonne disporrebbero ciascuna di circa 128 px.

Il testo del contatore avrebbe maggiore spazio e il pulsante potrebbe distribuirsi naturalmente su due righe.

### Risultato atteso

| Elemento | Linux attuale | Dopo correzione, stima |
|---|---:|---:|
| Colonna contatore | 95,16 px | 128 px |
| Colonna pulsante | 160,84 px | 128 px |
| Altezza barra | 67,53 px | 58,78 px |

La stima di 58,78 px deriva da un pulsante su due righe, con interlinea, padding e bordi esistenti.

Si preservano:

- Dimensione dei caratteri.
- Interlinea.
- Testo integrale del contatore e del pulsante.
- Target minimo 44 × 44 px.
- Focus visibile.
- Avvisi operativi e persistenti.
- Comportamento JavaScript.

La container query è già utilizzata nel componente e consente di applicare la modifica anche a un pannello stretto inserito nell'interfaccia Home Assistant.

**La proposta deve superare la verifica sperimentale prima dell'integrazione.**

## 5. Evidenze ancora mancanti

Per chiudere formalmente il finding occorrono:

1. Screenshot Linux dello stato esatto che fallisce.
2. Rettangoli del paragrafo, del pulsante e della barra.
3. Valori risolti di `gridTemplateColumns`, padding, gap, font, peso e interlinea.
4. Font realmente utilizzati per i glifi, rilevabili tramite CDP `CSS.getPlatformFontsForNode`.
5. Inventario dei font disponibili sui due sistemi.
6. Misure equivalenti dello scenario riuscito su macOS.
7. Report Istanbul con identificazione del ramo e dell'istruzione mancanti.
8. Versione precisa dell'ambiente di rendering, DPR, `scrollY`, locale e larghezza effettiva del componente.

Il solo `getComputedStyle(element).fontFamily` restituisce la famiglia dichiarata e può lasciare irrisolta l'identità del carattere effettivamente utilizzato.

## 6. Piano di verifica riproducibile

### A. Riproduzione della baseline

In un ambiente LAB predisposto offline, con dipendenze e browser già disponibili:

```bash
cd tests/browser/coverage
node instrument.cjs ../../../custom_components/vz_fritz_sms/frontend output
ONLY_TEST='compact cancellation at mobile width' npm run test:partial
```

Usare Ubuntu 24.04, Node 25.5.0, Playwright 1.63.0 e Chromium 153.0.8010.12.

Questi comandi sono proposti per la successiva sessione di verifica. Non sono stati eseguiti durante il presente riesame.

### B. Falsificazione della causa

| Esperimento | Risultato atteso |
|---|---|
| CSS originale su Linux | Riproduzione di 67,53125 px |
| Misura diretta del contatore | Altezza 56,53125 px, tre righe |
| Modifica esclusiva delle colonne | Contatore più largo e barra ≤ 65 px |
| Ripristino del CSS originale | Ritorno dello scostamento |
| Stesso font effettivo sui due sistemi | Riduzione della differenza, se tipografica |
| Font differenti sullo stesso Chromium | Variazione della larghezza intrinseca e dei ritorni a capo |
| Stesso font e diverse versioni Chromium | Isolamento dell'eventuale contributo del motore |

La spiegazione geometrica sarebbe falsificata se il paragrafo risultasse già disposto su due righe oppure se l'ampliamento della sua colonna lasciasse invariata l'altezza della barra.

La specifica ipotesi tipografica si indebolirebbe qualora font identici, verificati sui glifi effettivi, continuassero a produrre lo stesso scarto tra gli ambienti.

### C. Matrice di regressione

**Viewport**

- 320 × 568, caso obbligatorio CI-01.
- 360 × 640.
- 390 × 844.
- 430 × 932.
- 768 × 1024.
- 1024 × 768.
- 1440 × 900.

**Font**

- `system-ui` nativo macOS e Linux.
- Noto Sans, Liberation Sans, Arial e DejaVu Sans, se disponibili localmente.
- Font del tema Home Assistant effettivamente utilizzati.
- Ingrandimento testuale come verifica aggiuntiva di accessibilità.

**Stati**

- Selezione di 0, 1, 2 e 10 SMS.
- Selezioni fuori dai risultati del filtro.
- Tre e quattro filtri di direzione.
- Annullamento e chiusura della notifica.
- Registro pieno, quota indisponibile e attesa prudenziale.
- Tema chiaro e scuro.

### D. Gate finale integrale

Execute `npm test` sulla correzione effettiva, con inventario originale e soglie invariate.

Criteri di accettazione obbligatori:

- 98/98 scenari.
- 100% istruzioni, funzioni, rami e linee.
- Notifica ≤ 64 px.
- Barra selezione ≤ 65 px.
- Primo SMS entro 568 px nello scenario originale.
- Larghezza documento 320 px.
- Target campionati almeno 44 × 44 px.
- Ripristino del focus su `select`.
- Selezione conservata.
- Zero chiamate `confirmDelete` dopo annullamento.
- Nessun testo tagliato od occultato.

Ripetere anche il gate Python/Core esistente e la verifica visuale LAB.

## 7. Perché la revisione incrociata non ha intercettato CI-01

Le evidenze storiche suggeriscono una lacuna nella diversità degli ambienti di verifica.

| Verifica precedente | Limite rispetto a CI-01 |
|---|---|
| Riesame Codex del commit `718ff00` | Perimetro prevalentemente backend |
| Verifica grafica Browser | Chrome, viewport controllati e stato di registro pieno |
| Matrice rendering LAB | Ampiezza dei viewport, senza evidenza della specifica geometria Linux |
| Gate funzionale LAB 98/98 | Esecuzione riuscita su Chrome macOS |
| Collaudo fisico iPhone | Validazione operativa e visuale sul dispositivo del proprietario |
| Verifica GitHub Actions | Prima evidenza disponibile dello scarto su Ubuntu |

Il precedente finding `UI-FULL-01` aveva già individuato una sensibilità alla densità verticale a 320 × 568, in uno stato diverso con avviso di capienza persistente.

La copertura strutturale al 100% certificata dal LAB non garantiva che le medesime istruzioni producessero geometrie identiche con metriche tipografiche differenti.

Il gate esistente ha svolto correttamente la propria funzione quando è stato eseguito nel nuovo ambiente. La lacuna riguarda la matrice di esecuzione precedente al rilascio.

Non dispongo di evidenze sufficienti per attribuire responsabilità individuali ai revisori.

Fonti locali: [referto Codex](718ff00-codex.md), [referto Browser storico](718ff00-browser.md), [matrice LAB](../lab/render-matrix.json), [rapporto LAB](../../RAPPORTO-LAB.md).

## 8. Verdetto individuale

**CI-01 confermato. Gate Linux non superato. Gravità P3, bloccante rispetto ai criteri di accettazione automatica stabiliti dal progetto.**

La diagnosi più probabile è la compressione della colonna testuale causata dal dimensionamento intrinseco della colonna `auto` in `.selection`. La coincidenza numerica esatta dell'altezza costituisce un forte riscontro della causa prossima.

La modifica proposta alla griglia è circoscritta, reversibile e priva di variazioni alla logica operativa.

**GO alla sperimentazione della correzione CSS. NO-GO alla chiusura del finding fino alla riproduzione, alla falsificazione della causa e al superamento integrale dei gate originali.**

Il referto esprime esclusivamente il mio giudizio individuale, fondato sulle evidenze locali disponibili e sull'analisi statica del sorgente. Nessuna validazione empirica della correzione è dichiarata.
Nota editoriale: corretti esclusivamente i percorsi relativi dei collegamenti; i riferimenti di riga riguardano la revisione storica.
