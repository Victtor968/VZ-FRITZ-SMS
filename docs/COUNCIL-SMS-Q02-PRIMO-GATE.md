# SMS-Q02 — prima consegna e riesame indipendente

1 gennaio 2027. Proprietario: Vittorio Zacca. Coordinatore: Dot. Candidato `2fa22fd36b69cb14d2e7e09499552795605a5607`, base `5e48f5af0fde185ced56eea69d586815793ed0d4`.

**NO-GO. Sviluppo intermedio non distribuibile.** Il ramo documenta un tentativo non accettato, senza modifica della release stabile né di Home Assistant in produzione.

## Prove effettive

- Codex, sviluppo: [referto individuale](SMS-Q02-REFERTO-CODEX.md), 73 prove offline/15 mutazioni; non aveva disponibilità del socket Docker. Ha dichiarato esplicitamente le verifiche incomplete.
- Dot, gate isolato Home Assistant Core 2026.12.4, Docker senza rete, mock sintetico TLS: 329/330, una regressione in `test_independent_clients_cannot_race_sqlite_quota`: atteso `quota`, rilevato `quota_store`. Seconda esecuzione diagnostica 330/330, ma NON è un esito accettabile: il difetto dipende dall'ordine concorrente. Tutti i 7 scenari Core sono passati; 15/15 mutazioni rilevate. Coverage combinata 2203 istruzioni, 9 mancanti; 726 rami, 2 parziali; 99% arrotondato, dunque non conforme al requisito. Nessun test precedente eliminato o escluso.
- Hassfest ufficiale offline: 1 integrazione, 0 invalide. Risolti i precedenti rilievi su ordine del manifest e requisito pyotp. Non è una certificazione complessiva.
- Claude Code, audit statico indipendente, ha confermato due P1 e sei P2. Nessun P0. Non ha eseguito i test né attestato da sé l'hash del proprio snapshot; il coordinatore ha distribuito lo snapshot congelato e verificato separatamente l'esecuzione.

## Cause e rilievi

| Priorità | Evidenza | Azione |
|---|---|---|
| P1 | Testimone del ledger per istanza: una scrittura legittima da secondo client viene interpretata come manomissione | Condividere il testimone per percorso nello stesso processo, preservare rilevazione di regressione e transazione. Forzare entrambi gli ordini e provare rollback a caldo. |
| P1 | 9 istruzioni non coperte: polling saturazione/auth, router registro invalido/revoca, intervallo invalido | Test nuovi funzionali; gate 100% invariato, mutazioni sensibili. |
| P2 | Priorità parziale durante polling; arresto silenzioso e stato diagnostico non sempre rappresentativo | Cedere alle operazioni SMS accodate, limite temporale verificato; motivi enumerati senza dati; prove lifecycle e timeout. |
| P2 | Direzione dei messaggi nuovi non letti e risposte BlockTime con password errata | Comportamento firmware ancora da provare su router reale; nessuna modifica arbitraria ai protocolli o all'autenticazione. |
| P2 | Mancano test timer reale, effetti di revoca, dedup UID e privacy; documenti in contraddizione | Prove Core e negative; allineare README, CHANGELOG e rollback. |

I rilievi restano aperti finché non vengono verificati sul nuovo commit. La revisione e le evidenze separano test offline, mock Core, analisi statica e hardware; durante questa fase nessun SMS reale, nessuna cancellazione e nessuna modifica a Raspberry/router.

## Decisione del coordinatore

Consegna Codex respinta nel LAB. Referto Claude accettato come evidenza di revisione, non come autorizzazione al rilascio. Nuovo incarico di correzione con Codex, seguito da riesame indipendente; criteri e test inalterati. La localizzazione completa seguirà la stabilizzazione dei contratti di backend. Nessun costo extra autorizzato.
