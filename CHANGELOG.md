# Changelog

## 0.5.3 — Candidato di collaudo

- Aggiornamento di manutenzione; funzioni e impostazioni esistenti invariate.

## 0.5.2 — Rilascio nell’ambito collaudato

- Quota persistente con profili Prudente e Domotica, finestre mobili e disponibilità in base alla quota effettiva; conservazione dell’età dimostrata delle prenotazioni dopo riavvii.
- Osservazione automatica facoltativa e sperimentale degli SMS in arrivo, evento senza contenuto per automazioni, intervalli 15/30/60 minuti; registro della plancia caricato all’apertura visibile, poi aggiornabile su richiesta.
- Localizzazione della plancia e delle funzioni native in italiano e inglese, con fallback inglese; manuale bilingue e diagnostica degli esiti.
- Nessun invio automatico di prova, retry o cancellazione automatica. Consensi e quota restano controllati dal backend; guida al ripristino del ledger inclusa.

## 0.5.1 — Candidato di collaudo, non release stabile

- Compatibilità responsive della barra di selezione e dei filtri con font di sistema differenti, senza ridurre testo o target.
- Test di regressione con font largo e due fusi orari espliciti (DST UTC/Europe-Rome). CI Linux/macOS, 100/100 scenari JS; backend invariato.
- Riscontri e referti indipendenti in [Council CI-01](docs/COUNCIL-CI01.md). Il tag stabile v0.5.0 rimane immutato fino al completamento del collaudo del nuovo pacchetto.


## 0.5.0 — Rilascio nell’ambito collaudato (1 gennaio 2027)

- Pannello SMS responsivo, registro e direzioni, ricerca, anteprima, invio manuale e risposta vincolata al mittente verificato; gestione multipla con esito autorevole e invalidazione cache.
- Consensi indipendenti, recheck di ruolo/configurazione, guardie di sessione e intento, quota SQLite persistente e guardia monotona, gestione dei risultati incerti, controllo capienza; nessun retry/auto-delete.
- Menu nativi italiano/inglese, plancia in italiano, icona locale, guida router e demo sirena opzionale a consenso separato.
- 309 test Python + 7 script Core, 98 JS, coperture effettive 100% misurate. Collaudo Raspberry e FRITZ!Box 6850 LTE / FRITZ!OS 8.25, iPhone fisico con ricezione 3/3 e operazioni selettive; audit 85,25/100. Limiti espliciti nel rapporto LAB. Gate di installazione pulita da repository pubblico superato, distinto dalla precedente fase privata: ZIP/clone anonimi, wizard Chrome, mock, riavvio, regressioni complete.

## Fasi LAB precedenti

- 0.3.1: primo package privato con HTTPS, TOTP e Notify, lettura/test fisici.
- 0.3.2: classificazione direzioni su firmware osservato, sola lettura.
- 0.4.0: gestione selettiva SMS e nuovi controlli di sicurezza; candidate non distribuite pubblicamente.
