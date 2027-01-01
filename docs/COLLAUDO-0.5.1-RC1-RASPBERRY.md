# VZ FRITZ SMS 0.5.1 RC1 · aggiornamento reale 1 gennaio 2027

Proprietario: Vittorio Zacca. Responsabile del progetto: Dot. Candidato derivato dal riesame [Council CI-01/DST](COUNCIL-CI01.md); due revisori indipendenti e due riesami finali. Obiettivo: aggiornare l'installazione esistente preservando registro, consensi, quota e storico. Nessun aggiornamento del firmware o del Core; nessun costo SMS.

## Integrità e verifiche precedenti al Raspberry

- Versione nel manifest: 0.5.1; tag candidato `v0.5.1-rc.1`, commit `31f14789fb1655519afe0e1281596c7eea5279ad`; [prerelease](https://github.com/Victtor968/VZ-FRITZ-SMS/releases/tag/v0.5.1-rc.1). Il tag stabile v0.5.0 rimane invariato.
- ZIP 108698 byte, 23 file (18 componente + licenze/riferimenti); SHA-256 `00b940c5283033e619657f55a2adc6ace3d0d9490d4db842c04795c31f5adfa8`. Scaricato senza credenziali dal GitHub pubblico, verificato checksum e confronto 18/18 file con sorgente candidato.
- [GitHub CI 53112257811](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53112257811): tre job PASS. Python 309/309 + sette runtime Core, 1988 istruzioni e 666 rami al 100%, zero esclusioni; JavaScript 100/100 su ciascun runner Linux/macOS, tutte le metriche 100%, 1119 istruzioni, 881 rami, 143 funzioni, 794 linee, zero contatori mancanti.
- LAB: Core 2026.12.4, ultima stabile alla verifica odierna; gate locale sul commit esatto 100% Python/JS, 100/100 JS, 309/309 Python +7 Core. Pacchetto scaricato installato nella copia esistente isolata Docker, 18/18 file verificati, UI mostra versione 0.5.1. In Chrome Mac, viewport emulato 320×568, annullamento anteprima reale sul mock: selezione 58,796875 px, notifica 50 px, target ≥44 px, nessun overflow, 12 messaggi prima/dopo.

## Collaudo Raspberry

FRITZ!Box 6850 LTE, FRITZ!OS 8.25, Raspberry Pi 4 e Home Assistant Core 2026.12.4 (ambiente di prova storico); firmware non modificato.

1. Backup manuale nativo in sola destinazione locale completato (549365760 byte), verificato anche su filesystem. Copia di rollback separata dei 18 file precedenti e dei quattro file di stato (due SQLite e rispettivi marker), corrispondenza byte per byte; integrità database OK, schema quota 2 / cancellazione 1, nessun sidecar.
2. Configurazione precedente: lettura, invio, invio manuale e cancellazione abilitati; invio verificato **non attivo**. Sospensione temporanea delle tre funzioni mutative attraverso opzioni native, lettura mantenuta, nessun cambiamento a credenziali/destinatario.
3. Nessuna automazione o script in esecuzione (controllo aggregato e conferma del dialogo di riavvio). Sostituiti esclusivamente `frontend/vz-sms-panel.js` e `manifest.json`, dagli esatti file del pacchetto pubblico. Confronto 18/18, ledger intatti. Riavviato solo Core, non il Raspberry.
4. Versione 0.5.1 visibile in Integrazioni. Prima lettura durante l'avvio non riuscita, UI esplicita e nessuna mutazione; nuova lettura dopo avvio completo riuscita (84 messaggi). In sola lettura comandi mutativi disabilitati. Verifica diretta CSS candidato nel nuovo documento, viewport emulati 320 e 390 px: filtri flessibili, target alti 44 px e larghezza minima rispettata, nessun overflow.
5. Ripristinate esattamente le opzioni precedenti; lettura e cancellazione selettiva disponibili, invio manuale non operativo perché la verifica di invio era già disattiva prima dell'aggiornamento. Nessuna verifica SMS a pagamento/richiesta di invio effettuata. Nel browser reale su Mac, anteprima di un SMS con consenso non selezionato e pulsante definitivo disabilitato; annullamento, selezione conservata, notifica esplicita, ricarica: **84 prima/dopo**, nessuna conferma. Nessun SMS inviato o eliminato. Il controllo finale dei quattro file di stato mostra byte identici al rollback e integrità SQLite OK.
6. Riparazioni native: zero in sospeso. Spook: baseline all'indomani del precedente collaudo 111/111; dopo il riavvio nessun finding attivo, prima scansione ancora in completamento (93/101 controlli attivi avviati al checkpoint). Controllo finale alle 09:43 CET: Spook 6.2.1 mostra 111/111 controlli superati, 100%, niente da sistemare; 101/101 controlli attivi. [CI del commit documentale c8947f5](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53113737444) conclusa con successo. La verifica fisica iPhone resta distinta e pendente.

## Stato

**Aggiornamento e collaudo software/lettura reali superati**, con consensi precedenti ripristinati. La verifica grafica finale sul dispositivo fisico iPhone del proprietario resta pendente: Chromium Mac con viewport emulato non equivale a iPhone. Non pubblicare come nuova stabile prima della verifica del proprietario; la release precedente resta disponibile. Nessun output privato, telefono, credenziale, TOTP o testo SMS pubblicato in questo rapporto.
