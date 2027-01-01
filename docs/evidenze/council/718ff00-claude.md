# Referto: frontend Codex, etichette R3/R6 e integrità dei test

**Verdetto: GO per il LAB**, limitato a frontend e test. Nessun finding bloccante: 1 basso sui test, 2 bassi su testo e documentazione, 3 note informative.

- **Candidato:** `718ff00a7b08eedf94aed2e549fb55d2ae388072`, baseline `c8c05e0`.
- **Indipendenza:** ho implementato io il backend (`ef60b30`). Qui l'ho letto solo per verificare il contratto con la plancia, quindi non vale come audit indipendente del backend.
- **Punteggio:** non assegnato, perché il riesame è mirato.

## 1. Prove osservate

### Esecuzione mia
Ho lanciato una sola volta `./tests/lab-check.sh` in questa copia. Exit code 0.

| Controllo | Risultato |
|---|---|
| Python | 307/307, zero skip o expected failure |
| Script Core `check_*_runtime.py` | 7 eseguiti, tutti completati |
| Copertura Python | 1981/1981 istruzioni, 664/664 rami, 0 escluse |
| Browser | 96/96, nessun errore di pagina |
| Copertura JS | 1119/1119 istruzioni, 143/143 funzioni, 881/881 rami, 0 skipped |
| SHA-256 `vz-sms-panel.js` | `5e32228cd20f2ab724183ee6963b485e7db128a22bb1dd8d5f76d4561eb3c2e3` |

I file tracciati sono invariati. Il gate ha creato solo `node_modules/` e `output/`, entrambi ignorati da git.

### Gate di Dot
I totali coincidono con quelli che mi hai comunicato. Non ho visto i log di Dot: è una concordanza, non una verifica della sua esecuzione.

### Solo analisi statica
Alcuni comandi composti di analisi sono stati negati e non li ho aggirati. Ho confrontato gli inventari con diff e conteggi, non con uno script. Non ho eseguito mutation test: i mutanti citati sotto sono dedotti dal codice.

## 2. Verifica dei requisiti

| Requisito | Esito | Evidenza |
|---|---|---|
| Warning durevole | **Conforme** | Il testo sta in `_flags.warning` (`vz-sms-panel.js:660`), separato dalle notifiche. Resta dopo selezione, anteprima annullata e chiusura della notifica. |
| Soglie 90/100 | **Conforme** | Il backend è provato a 89, 90, 99 e 100. La plancia è provata a 90 e 100 righe. |
| Quota e clock | **Conforme** | Provati da soli e combinati, a 320 e 390 px. |
| Pulizia su revoca, TTL, cambio utente | **Conforme** | `_invalidateContext` azzera i flag. Il test controlla anche l'assenza del testo nel DOM. |
| Pulizia su reload | **Conforme** | Il warning sparisce già a richiesta pendente, prima della risposta. |
| `sms_capacity_exceeded` | **Conforme** | Confronto esatto a `:670`, testo locale fisso. `message` ed `error` non vengono mai letti in questo percorso. |
| Codice simile o assente | **Conforme** | Il codice con spazio finale e quello `undefined` danno il messaggio generico. I canary non compaiono. |
| Filtro Ignote | **Conforme** | Testo visibile «Ignote», nome accessibile «Ignote · direzione sconosciuta». Target di almeno 44×44 px. |
| Doppio consenso | **Conforme nel codice** | Due caselle, controllate sia sul pulsante (`:880`) sia in `_confirm` (`:922-923`). Prova incompleta: vedi F1. |
| Etichetta `review_outcome` | **Conforme** | L'invio parla di «almeno un tentativo conservato», l'eliminazione mantiene «Esito precedente incerto». Resta F2. |
| Controlli backend | **Invariati dai commit frontend** | `0faefeb`, `0cfc2c1` e `718ff00` non toccano Python. Anche `_canSend`, `_canDelete` e `_confirm` sono immutati. |

**Criteri Impeccable:**
- Contrasto del warning almeno 4,5:1, provato in scuro a 320 px e in chiaro a 390 px.
- Nessuno scorrimento orizzontale.
- Il messaggio di errore indica causa e rimedio.
- Il focus torna al controllo corretto.

## 3. Integrità dei test

- **Browser:** gli 83 scenari originali sono tutti presenti e nello stesso ordine, più 13 nuovi, per un totale di 96.
- **Python:** 279 originali più 28 nuovi, per un totale di 307. Nessun test o file è stato rimosso o rinominato.
- **Scenari browser originali modificati:** due.
  - L'invio incerto ha due assert in più.
  - Il filtro usa il nuovo nome esatto.
  - Una terza riga cambia solo per il fine riga finale.
- **Test Python originali modificati:** sono adeguati a `review_outcome`, senza assert rimossi.
- **Gate più severo:** elenco e ordine congelati, rifiuto di skip, filtri ed esclusioni. Non ho trovato direttive per ignorare la copertura.

**Il nuovo caso «retained uncertain deletion» ha assert veri.** Verifica:
- il blocco iniziale e la riabilitazione esplicita;
- le due caselle nel dialogo;
- il pulsante ancora disabilitato con il solo consenso all'eliminazione;
- zero `confirmDelete` e un solo `cancel`.

## 4. Finding

### F1 · Basso · L'indipendenza dei due consensi è provata in un solo verso
- **Stato:** lacuna verificata leggendo i test. Il codice attuale è corretto.
- **Dove:** `functional.mjs:66` e `:90-92`.
- **Causa:** entrambi i test spuntano prima il consenso all'operazione, poi la verifica del registro. Manca il caso con la sola verifica del registro.
- **Riproduzione proposta, non eseguita:** a `vz-sms-panel.js:880` usare `priorUncertain ? !priorCheck?.checked : !consent?.checked`. Secondo la mia analisi i 96 scenari resterebbero verdi.
- **Impatto:** una regressione abiliterebbe il pulsante troppo presto. `_confirm` rifiuterebbe comunque la richiesta.
- **Seconda lacuna:** il test finisce con Annulla, quindi l'eliminazione con esito precedente incerto non arriva mai a `confirmDelete`.
- **Accettazione:** con la sola prima casella il pulsante resta disabilitato. Con entrambe parte una sola `confirmDelete`, con il token esatto.

### F2 · Basso · «Rischio» compare anche quando non c'è
- **Stato:** verificato nel codice, `vz-sms-panel.js:864`.
- **Riproduzione:** aprire l'anteprima di invio con `previous: 'none'`. Si legge «Rischio nel registro tentativi · Stato: nessuna operazione precedente».
- **Impatto:** l'avviso perde forza proprio dove serve. La sicurezza non cambia.
- **Rimedio:** usare «Registro tentativi · » e lasciare il rischio al riquadro già presente.

### F3 · Basso · Contratto non più esatto
- **Dove:** `docs/CONTRATTO-BACKEND-ESITI-SMS.md:3` dice «La plancia JavaScript non è stata modificata».
- **Causa:** la frase valeva per la mia consegna backend, non per il commit integrato.
- **Rimedio:** limitarla alla consegna backend o rimuoverla.

### Note informative
- **I1:** la pulizia del warning dopo una conferma (`:974`) è eseguita ma nessun assert la controlla. Basta un caso «near», invio confermato, warning assente.
- **I2:** `aria-describedby` è su «Nuovo SMS» anche quando è disabilitato e quindi non raggiungibile con Tab. Il warning resta visibile e annunciato nella regione live.
- **I3:** `tests/browser/verify-panel.mjs:35` attende «Rivedi e conferma», ma la plancia usa «Rivedi SMS». Lo script è fuori dal gate e il disallineamento non nasce da questo diff.

## 5. Limiti

- La plancia è stata provata in Chrome headless con adapter sintetico. Core è stato provato separatamente: manca una prova unica con il frontend reale di Home Assistant.
- La forma dell'errore `{code, message}` lato browser è simulata.
- Nessun FRITZ!Box reale, SMS reale, iPhone fisico o screen reader.
- Il 100% di copertura indica codice eseguito, non ogni comportamento verificato: F1 e I1 ne sono esempi.
- Nessun uso di GitHub, web o altri agenti.

## 6. Decisione

**GO per il LAB sul commit `718ff00`.** F1 è la prima correzione da fare, prima di altre modifiche al dialogo di conferma. F2, F3 e I1 possono entrare nello stesso passaggio. Dopo ogni modifica va rieseguito il gate sul nuovo commit.

Nessun giudizio sulla produzione.
