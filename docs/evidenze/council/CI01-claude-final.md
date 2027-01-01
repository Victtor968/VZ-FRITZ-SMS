**GO per il codice del candidato e i test, a condizione che la CI finale su `d2e8959` sia verde su entrambi i sistemi.** Mi aspetto 100/100 scenari e zero statement, funzioni, rami e righe mancanti. Non ho trovato bloccanti, test fittizi, scenari rimossi, soglie abbassate o manipolazioni della copertura.

**Verifiche**
- **CSS CI-01** (`vz-sms-panel.js:328-343`): le regole valgono solo fino a 480px e sono identiche in `@media` e `@container`. La cascata fa prevalere correttamente `flex` sulla griglia, anche con quattro filtri. Logica, consensi e azioni non cambiano.
- **DST UTC/Rome** (`functional.mjs:75-107`): ho ricalcolato a mano i due ordini attesi e sono corretti. Senza la guardia, in Rome `gap` pareggerebbe con `valid civil` e lo precederebbe, quindi il test fallirebbe. Usa fusi reali, senza alterare `Date`.
- **Merge della copertura** (`functional.mjs:98-104`, `396`): somma solo contatori realmente eseguiti, dopo aver confrontato file e mappe con la baseline. Il contesto Rome rende raggiungibile la riga 74 anche su runner in UTC.
- **Inventario:** il diff aggiunge solo due scenari (`expected-scenarios.json:26` e `86`), per un totale di 100. `full-gate.cjs` e `instrument.cjs` non compaiono nel diff.
- **Workflow** (`acceptance.yml:64-126`): la matrice Linux/macOS usa il Chromium di Playwright e il gate resta invariato. Il passo diagnostico `if: always()` non può trasformare un fallimento in successo.

**Finding non bloccanti**
1. **Controlli "testo intero" deboli** (`functional.mjs:241`, `260`). Il conteggio e i pulsanti vanno a capo e crescono in altezza, quindi `whole()` difficilmente può fallire. A protezione restano i limiti di altezza e `filterLines`. Nello stato "1 fuori dai risultati" non c'è un limite di altezza: il testo può occupare più righe senza che il test lo segnali.
2. **Spezzatura dentro le parole non rilevata.** "Rivedi eliminazione" eredita `overflow-wrap:anywhere` (`vz-sms-panel.js:190`) in una colonna al 45% (`:332`). Con testo molto ingrandito potrebbe spezzarsi a metà parola, e il test passerebbe. È una deduzione dal CSS, non l'ho riprodotta.
3. **`@container` non testato da solo.** Tutti i viewport del nuovo scenario attivano anche `@media`. Manca il caso di finestra larga con pannello stretto, per esempio con la barra laterale di HA.
4. **Font non verificato** (`functional.mjs:230`). Il test non controlla che `monospace` sia davvero applicato. Nel codice attuale la variabile è corretta (`vz-sms-panel.js:147`), ma un `assert` sullo stile calcolato eviterebbe un passaggio a vuoto in futuro.
5. **Commento più forte del controllo** (`functional.mjs:96-102`). Cita lo stesso "source digest", ma confronta solo chiavi e mappe. Nella stessa esecuzione i file serviti sono comunque gli stessi.
6. **Nomi dei job cambiati.** Con la matrice i check hanno il suffisso del sistema. Se la protezione del branch richiede il vecchio nome, va aggiornata.

**Limiti**
- Ho fatto solo lettura statica di diff e sorgenti: non ho eseguito test, browser o git, né consultato la CI.
- Le misure UI e le prove negative restano evidenze del coordinatore, non riprodotte da me.
- Il perimetro non include una certificazione né prove su dispositivo fisico. Chromium su macOS non equivale a Safari o all'app HA su iPhone.