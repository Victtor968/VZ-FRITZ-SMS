# Changelog

## 0.5.0 — Rilascio nell’ambito collaudato (1 gennaio 2027)

- Pannello SMS responsivo, registro e direzioni, ricerca, anteprima, invio manuale e risposta vincolata al mittente verificato; gestione multipla con esito autorevole e invalidazione cache.
- Consensi indipendenti, recheck di ruolo/configurazione, guardie di sessione e intento, quota SQLite persistente e guardia monotona, gestione dei risultati incerti, controllo capienza; nessun retry/auto-delete.
- Localizzazione italiano/inglese, icona locale, guida router e demo sirena opzionale a consenso separato.
- 309 test Python + 7 script Core, 98 JS, coperture effettive 100% misurate. Collaudo Raspberry e FRITZ!Box 6850 LTE / FRITZ!OS 8.25, iPhone fisico con ricezione 3/3 e operazioni selettive; audit 85,25/100. Limiti espliciti nel rapporto LAB. Gate di installazione pulita da repository pubblico superato, distinto dalla precedente fase privata: ZIP/clone anonimi, wizard Chrome, mock, riavvio, regressioni complete.

## Fasi LAB precedenti

- 0.3.1: primo package privato con HTTPS, TOTP e Notify, lettura/test fisici.
- 0.3.2: classificazione direzioni su firmware osservato, sola lettura.
- 0.4.0: gestione selettiva SMS e nuovi controlli di sicurezza; candidate non distribuite pubblicamente.
