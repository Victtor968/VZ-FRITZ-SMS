# Changelog

## LAB · 0.5.2-dev.0 · localizzazione integrata (verifica in corso)

- Cataloghi plancia IT/EN con fallback EN, motivi preflight stabili, metadato di sanitizzazione e traduzioni native per il servizio di esito e le eccezioni. Guide IT/EN.
- Candidato di sviluppo con Q01/Q02, senza rilascio o promozione. Gate integrato e verifica hardware Q02 ancora da completare.

## LAB · SMS-Q02 (sviluppo, gate da completare)

- Quarantena monotona invariata durante correzioni dell'orologio sullo stesso boot. Testimone del ledger condiviso per percorso canonico e conservato nel processo Core.
- Diagnosi esplicita di quota e disponibilità Notify, con esempio di canale alternativo.
- Osservazione del registro opt-in, intervalli 15/30/60 minuti, priorità a operazioni foreground, arresto con motivo diagnostico e evento vuoto dopo baseline.
- Nuove prove SQLite concorrenti, mock TLS e privacy, traduzioni native IT/EN. Il manifest richiede PyOTP >=2.10.0; la CI verifica precisamente 2.10.0.

## LAB · SMS-Q01 Fase 2

- Profili quota Prudente e Domotica con limite giornaliero mobile e conteggio di tutti i tentativi.
- Schema v3, quarantena di 24 ore per migrazione e discontinuità, latch di integrità globale.
- Le diagnosi di integrità, orologio e conferma precedente possono prevalere sul limite ordinario.
- Gate di mutazione esplicito in CI.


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
