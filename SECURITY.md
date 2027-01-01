# Segnalazioni di sicurezza

Non aprire issue pubbliche contenenti password, segreti TOTP, QR, certificati privati, recapiti, messaggi, log o backup HA. Se individui una vulnerabilità, usa il canale privato di segnalazione del repository quando disponibile; in mancanza, pubblica solo una richiesta di contatto priva di dettagli sensibili. Indica versione, ambiente e riproduzione con dati sintetici. Il progetto non è un servizio ufficiale FRITZ!Box/Home Assistant; non garantisce disponibilità per allarmi critici né compatibilità universale.

Usa un account LAN dedicato e TLS verificato, senza porte Internet. Password e TOTP sono conservati nella configurazione locale di HA: proteggi i file `.storage`, l’accesso amministrativo e i backup cifrati. Un utente con diritto di controllo dell’entità Notify può consumare quota verso il destinatario fisso. Non ripetere automaticamente esiti incerti; usa un canale indipendente per allarmi importanti.

Versione stabile documentata: v0.5.0; RC1 e sviluppo sono candidati. Canale privato, se attivo: [Security advisories](https://github.com/Victtor968/VZ-FRITZ-SMS/security/advisories/new). Nessuna promessa di una finestra di supporto per versioni precedenti.

[English security guidance](docs/en/SECURITY.md).
