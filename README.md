# VZ FRITZ SMS

[English](README.en.md) · [Italiano](README.md)

**Stato:** [v0.5.2](https://github.com/Victtor968/VZ-FRITZ-SMS/releases/tag/v0.5.2), con quota persistente, osservazione automatica facoltativa (sperimentale) e localizzazione integrata.

[![Acceptance CI](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/workflows/acceptance.yml/badge.svg?branch=main)](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/workflows/acceptance.yml)

Stato delle verifiche automatiche su GitHub: [CI e risultati](docs/CI.md). Il badge riguarda le verifiche di main e non sostituisce il collaudo fisico.

**Evidenza storica 0.5.1 RC1:** [Riesame Council CI-01](docs/COUNCIL-CI01.md), correzione e [candidato 0.5.1 RC1](https://github.com/Victtor968/VZ-FRITZ-SMS/releases/tag/v0.5.1-rc.1) collaudato dal LAB e installato sul Raspberry. [Rapporto aggiornamento](docs/COLLAUDO-0.5.1-RC1-RASPBERRY.md). Per le versioni storiche usa il manuale del tag corrispondente; v0.5.0 aveva plancia in italiano e limite 1/min, 5/ora.

Gestisci gli SMS del tuo FRITZ!Box con connessione mobile direttamente da Home Assistant: consulta, cerca, invia e cancella messaggi selezionati. Usa Notify per avvisi da automazioni e script senza un servizio SMS cloud separato.

Progetto indipendente, non affiliato a FRITZ!, Home Assistant, OpenAI o Anthropic; marchi usati a scopo descrittivo.

![Schema sintetico del collegamento locale HA–FRITZ!Box](docs/img/presentazione-sintetica.svg)

*Illustrazione sintetica, non schermata di collaudo.*

## Stato e compatibilità

**Configurazione fisica verificata**, con precedente collaudo di 0.5.0 e installazione pubblica pulita distinta nel LAB. Test effettivi su FRITZ!Box 6850 LTE, FRITZ!OS 8.25, Raspberry Pi 4 con Home Assistant Core 2026.12.4. Un router per installazione. Altri firmware/modelli, guasti e uso prolungato non sono certificati. La funzione SMS dipende dalla SIM e dal firmware del router; se il firmware non dispone di SMS, l'integrazione non può crearla.

### Modelli FRITZ!Box e stato delle verifiche

| Modello | Evidenza disponibile | Collaudo hardware dell'integrazione |
|---|---|---|
| **6850 LTE** | FRITZ!OS 8.25, funzione SMS verificata | **Eseguito** (Raspberry Pi 4, HA Core 2026.12.4) |
| 6890 LTE | [Funzione SMS documentata da FRITZ!](https://fritz.com/apps/knowledge-base/FRITZ-Box-6890-LTE/4142_SMS-mit-FRITZ-Box-empfangen-und-senden) | Non eseguito; compatibilità API da verificare |
| 6850 5G | [Funzione SMS documentata da FRITZ!](https://fritz.com/apps/knowledge-base/fritz-box-6850-5g/4142_sms-mit-fritz-box-empfangen-und-senden) | Non eseguito; compatibilità API da verificare |
| 6860 5G | [Funzione SMS documentata da FRITZ!](https://fritz.com/it-it/apps/knowledge-base/FRITZ-Box-6860-5G/4142_ricevere-e-inviare-sms-con-il-fritz-box) | Non eseguito; compatibilità API da verificare |
| 6820 LTE v2 | **Possibile candidato**: [note firmware ufficiali](https://download.avm.de/fritzbox/fritzbox-6820-lte-v2/other/fritz.os/info_en.txt) documentano invio e registro SMS da 7.27; firmware disponibile 7.59 | Non eseguito; protocollo e firmware da verificare |
| 6820 LTE v3 | **Possibile candidato**: [note firmware ufficiali](https://download.avm.de/fritzbox/fritzbox-6820-lte-v3/other/fritz.os/info_en.txt) documentano invio e registro SMS da 7.27; firmware disponibile 7.59 | Non eseguito; protocollo e firmware da verificare |
| 6820 LTE v4 | **Possibile candidato da verificare**: [firmware ufficiale 7.59](https://download.avm.de/fritzbox/fritzbox-6820-lte-v4/other/fritz.os/); funzione SMS non confermata dalle note consultate | Non eseguito; nessuna compatibilità dichiarata |

La presenza della funzione SMS nel router non garantisce da sola che gli stessi endpoint, autenticazione e operazioni siano compatibili. Solo il primo modello è collaudato su hardware reale.

- Lettura locale, elenco ricevuti/inviati, ricerca e dettaglio; gestione anche da telefono.
- Invio manuale con anteprima e consenso esplicito, risposta solo a numeri internazionali verificati; Notify verso destinatario fisso configurato.
- Cancellazione selettiva (sperimentale) fino a 10 SMS per operazione, con anteprima irreversibile, rilettura e stato confermato/incerto/rimanente. Nessuna cancellazione automatica; l'interfaccia del router non fornisce una garanzia atomica contro altri client.
- Osservazione automatica SMS facoltativa di 0.5.2 (sperimentale), disattivata per impostazione iniziale, con lettura abilitata e intervalli 15/30/60 minuti. La plancia amministrativa carica il registro una volta all’apertura in primo piano. Il polling genera un evento per le automazioni, non aggiorna il registro visibile: usa **Ricarica** dopo il primo caricamento. La scadenza privacy non provoca nuove letture. [Guida e limiti del polling](docs/POLLING-SMS-Q02.md). HTTPS con pinning del certificato, account dedicato, PBKDF2 v2 e TOTP. Nessun fallback HTTP o retry automatico degli invii.
- Quota persistente v5 in 0.5.2: Prudente (1/min, 5/ora, 20/24h) o Domotica (1/min, 12/ora, 30/24h), finestre mobili; età monotona persistita, disponibilità in base alla quota anche dopo riavvio e correzione oraria; transizione da registro solo orario di 24 ore con 5/ora e tetto giornaliero sui tentativi noti; durante una precedente attesa v3, gli ID mancanti contribuiscono alle finestre di quota con l’età minima provata, consentendo l’invio quando c’è capacità residua. Limite conservativo di registro a 100; avviso da 90. Non è garanzia di gratuità; i costi dipendono dal piano SIM.

## Ti è utile VZ FRITZ SMS?

Se il progetto ti è utile, puoi lasciargli una ⭐ su [GitHub](https://github.com/Victtor968/VZ-FRITZ-SMS). Un [riscontro nei ticket](https://github.com/Victtor968/VZ-FRITZ-SMS/issues) aiuta a verificare altri modelli: indica modello, revisione hardware, FRITZ!OS, versione di Home Assistant e quali funzioni hai provato, anche quando funzionano. Non includere numeri di telefono, testi SMS, credenziali, certificati o registri non anonimizzati. Grazie!

## Inizia qui

1. Leggi la [guida illustrata passo passo](docs/Manuale.md) e prepara il router, il certificato pubblico e l'autenticatore.
2. Segui [installazione e aggiornamento](docs/INSTALL-GITHUB.md). Parti in sola lettura, poi abilita soltanto le funzioni che vuoi effettivamente usare.
3. Per automazioni vedi [esempio sirena virtuale](docs/ESEMPIO-ALLARME-SMS.md), [Notify e quota](docs/NOTIFY-DISPONIBILITA-QUOTA.md) e [contratto degli esiti](docs/CONTRATTO-BACKEND-ESITI-SMS.md).

| Registro, tema scuro (LAB sintetico) | Dettaglio su iPhone fisico (redatto) |
|---|---|
| [Registro storico LAB](docs/evidenze/lab/9a0a596-dark-390.png) | ![Dettaglio SMS su iPhone reale, dati redatti](docs/evidenze/iphone/iphone-plancia-dettaglio-redatto.png) |

[FAQ IT](docs/FAQ.md) · [Installazione EN](docs/en/INSTALL.md) · [Manuale EN](docs/en/Manual.md)

## Sicurezza e privacy

L'account dedicato deve poter configurare il FRITZ!Box da LAN: sul firmware verificato il permesso Impostazioni implica anche Telefonia e Smart Home. Non è un account SMS-only. Password e TOTP restano nella configurazione locale HA: proteggi e cifra i backup. Disabilita accesso remoto, NAS e VPN; non aprire porte pubbliche. Non condividere QR TOTP, password, certificati privati, numeri o SMS. L'integrazione non salva testo ricevuto in sensori; le normali azioni e automazioni HA possono registrare il testo *in uscita* in Recorder o tracce. Un esito accettato dal router non equivale a consegna. Per un esito incerto, controlla il router e il telefono, senza ritentare automaticamente. Le automazioni HA possono saltare Notify indisponibile senza errore; quota ordinaria esaurita dà errore. Non usare questa come unica via per avvisi critici. Vedi [ripristino quota](docs/ROLLBACK-QUOTA-SMS.md).

## Verifica v0.5.2

[Risultati CI del codice](docs/CI.md#verifica-del-codice-052): 385 test Python, sette scenari Core e 119 scenari JavaScript, copertura misurata 100% su istruzioni e rami Python e su istruzioni, rami, funzioni e linee JavaScript. Su Raspberry Pi 4 reale, due aperture consecutive della plancia hanno caricato il registro senza intervento; invio manuale dalla plancia e ricezione sul telefono sono stati verificati dal proprietario su iPhone fisico. Spook non segnalava anomalie attive. Il polling è sperimentale: sul router reale un SMS di prova da iPhone è arrivato alle 16:16; alle 16:28:55 il bus Core ha ricevuto l’evento locale con dati vuoti senza ricarica manuale. Gli effetti sullo stato di lettura e gli altri modelli restano da verificare. Vedi [limiti](docs/POLLING-SMS-Q02.md).

## Come è stato sviluppato e collaudato (evidenze storiche v0.5.0)

Proprietario: **Vittorio Zacca**. Coordinatore e responsabile: **Dot**. Collaboratori effettivi: ChatGPT Browser, Codex e Claude Code. Ambiente VZ Agent Hub LAB, Docker isolato, revisione indipendente e confronto su evidenze, sviluppo fuori dalla produzione e successivo collaudo con backup sul Raspberry.

- 309 test Python e 7 script Core, 100% di istruzioni e rami; 98 test JavaScript, 100% di istruzioni, rami, funzioni e linee misurati. Nessun test fittizio o esclusione opportunistica; sono prove nel LAB, non copertura di ogni scenario fisico.
- Tre SMS autorizzati ricevuti dal proprietario, tre cancellazioni dei soli record di prova confermate, 99 storici preservati al termine del collaudo coordinato; prova successiva della cancellazione multipla da iPhone eseguita dal proprietario. Spook 111/111 e nessuna riparazione attiva al checkpoint.
- Gate pubblico superato: download anonimo ZIP, wizard e plancia in Core fresco isolato, invio al solo mock e riavvio; ripetuti tutti i test a copertura 100%. [Riscontro installazione](docs/INSTALL-GITHUB.md).
- HA Code Auditor RC4: **85,25/100** (valutazione tecnica interna circoscritta, non certificazione). Dettagli, limiti, referti individuali e foto nel [rapporto pubblico del LAB](docs/RAPPORTO-LAB.md).

Riproduzione nel LAB: `bash tests/lab-check.sh` con immagine Core già scaricata e dipendenze in cache offline; non puntare i test ai dispositivi reali. Per la sola stabile v0.5.0, lo [snapshot condotto a collaudo](docs/evidenze/lab/component-sha256.json) contiene gli hash dei 18 file installati. La storia completa privata è preservata; qui è riportato lo snapshot verificato e le evidenze adatte alla distribuzione.

[Changelog](CHANGELOG.md) · [Riferimenti tecnici e terze parti](REFERENCES.md) · [Segnalazioni di sicurezza](SECURITY.md)

## Licenza

Codice e documentazione originale del progetto: [Apache License 2.0](LICENSE). Riferimenti e licenze di terze parti: [NOTICE](NOTICE), [REFERENCES.md](REFERENCES.md) e `legal/`. I marchi e contenuti di terzi non sono concessi in licenza dal progetto.

[Preparazione privacy e distribuzione](docs/PRIVACY-E-DISTRIBUZIONE.md) · [Attribuzioni e licenze](NOTICE)
