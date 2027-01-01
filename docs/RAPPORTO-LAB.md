# VZ FRITZ SMS · rendiconto del LAB e collaudo

**Proprietario: Vittorio Zacca. Responsabile e coordinatore: Dot.** Candidato 0.5.0, data del collaudo reale 1 gennaio 2027. Questo dossier pubblico riporta le prove verificabili e la cronologia per fasi. Il repository di sviluppo privato, comprendente gli originali dei referti, le revisioni e le evidenze integrali, viene conservato separatamente per preservare privacy e tracciabilità. Nessun dato personale degli SMS, recapito, segreto TOTP, token o dato di configurazione è necessario per usare il progetto.

## Obiettivo e metodo

Un'integrazione Home Assistant che utilizzi il registro SMS dei router FRITZ!Box con SIM e funzioni SMS, preservando il controllo del proprietario. Il progetto è nato nell'ambiente VZ Agent Hub LAB: discussione tecnica (Council), incarichi e revisione incrociata, scelta in base a evidenze, sviluppo e test isolati in Docker; produzione separata. Il proprietario ha stabilito regole di sicurezza, trasparenza, costo e qualità. Nessuna sessione IA extra a pagamento è stata autorizzata. I ruoli sono attribuiti soltanto a collaboratori con evidenza di un contributo reale.

## Cronologia

| Fase | Obiettivo, evidenza e risultato |
|---|---|
| 0.1.0–0.3.1, 31 dicembre | Studio del protocollo locale SMS e HTTPS pinning, account dedicato, TOTP, Notify e registro. Verifica prima in Docker e poi sul FRITZ!Box fisico; primo pacchetto privato da GitHub installato per la prova utente. Riferimenti a implementazioni pubbliche mantenuti in [REFERENCES.md](../REFERENCES.md). |
| 0.3.2 | Direzione ricevuto/inviato identificata sul firmware 8.25, valori 6 e 0; valori ignoti non reinterpretati. Lettura reale sul Raspberry in sola lettura. |
| 0.4.0 | Gestione selettiva, anteprima, cancellazione e supporto agli esiti incerti; verifica autorizzazioni e concorrenza. |
| 0.5.0 | ChatGPT Browser consegna la plancia; correzioni e verifiche con criteri Impeccable, simulazione mobile/desktop. Esempio di automazione sirena fittizia. Primo collaudo reale di invio, cancellazione e demo. |
| Riesame finale | Codex, Claude Code e ChatGPT Browser sottopongono referti distinti; Council confronta finding su revoca autorizzazioni, sessioni, quota, registri, privacy e capacità SMS. Correzioni e test in copie isolate. Baseline di riesame `718ff00a7b08eedf94aed2e549fb55d2ae388072`; ultimo candidato sorgente interno `9a0a5964096da24979b559c92ac488625721dd7a`. Il pubblico snapshot conserva esattamente i 18 file del componente ([hash SHA-256](evidenze/lab/component-sha256.json)). |
| 1 gennaio 05:29–06:46 | Backup HA verificato, installazione del candidato esatto sul Raspberry, riavvio Core controllato; lettura 99 SMS e migrazione quota con ora prudenziale. 3 invii e 3 cancellazioni di soli record di prova collaudati; ripristino sola lettura, Spook 111/111, 0 riparazioni pendenti. |
| 1 gennaio 06:55–07:05 | Riscontro visuale fisico del proprietario su iPhone, poi collaudo autonomo della cancellazione multipla e ricarica. Quattro foto e risultati documentati di seguito. |
| Preparazione alla distribuzione | Revisione privacy della cronologia e degli asset, predisposizione di snapshot senza storia privata e documentazione redatta. Il gate di installazione pulita dal repository pubblico è separato dagli esiti del collaudo precedente. |

## Contributi e ruoli

| Partecipante | Ruolo e contributi effettivi | Valutazione complessiva |
|---|---|---|
| Codex | Sviluppo, HA Integration Developer/criteri HA Code Auditor; implementazione frontend R3/R6, finding riprodotti su revoca, lifecycle e concorrenza, review backend incrociata C01. Non attribuiti test Docker non eseguiti direttamente per limiti sandbox. | **92/100** (37+27+19+9) |
| Claude Code | HA Code Auditor; implementazione backend R1/R2/R4/R5, 28 scenari nuovi, controllo di privacy, ledger e coercizione input, riesame incrociato frontend e gate reale 718ff00; distinto il proprio backend dalla verifica indipendente. | **93/100** (36+29+19+9) |
| ChatGPT Browser | Design/frontend, criteri Impeccable trasmessi e verifica effettiva UI con Chrome, riscontri oggettivi, referto finale sulla capienza e sull'accessibilità. Non attribuito l'uso diretto della skill cloud se non disponibile né una prova fisica iPhone effettuata dal proprietario. | **91/100** (35+28+19+9) |
| Dot | Responsabile e coordinatore: strategia, incarichi, integrazione, decisioni su evidenze, HA Code Auditor, QA/LAB, collaudo Raspberry, backup, Spook, documentazione e release. | **93,05/100**, giudizio del proprietario del 1 gennaio 2027, fondato sulle evidenze allora disponibili (vedi calcolo sotto). |
| Vittorio Zacca | Ideatore, proprietario del progetto, direttive, autorizzazioni, verifica ricezione sul telefono e collaudo autonomo plancia fisica. | Non classificato come agente. |

Pesi dei contributi: qualità 40, evidenza 30, collaborazione 20, completamento 10. Punteggio motivato, non compenso o certificazione, non media automatica delle schede storiche. Nessun agente aggiuntivo accreditato in mancanza di contributo verificato. I risultati e la documentazione appartengono al progetto, non ai fornitori IA. La grafica è un'illustrazione della squadra, non un'approvazione ufficiale di quei marchi.

### Valutazione del coordinatore da parte del proprietario (1 gennaio 2027)

Vittorio Zacca ha definito e applicato una griglia separata per il coordinatore Dot. La media aritmetica della squadra valutata da Dot (Codex 92, Claude Code 93, ChatGPT Browser 91) è 92/100. Dot non entra in questa media e non attribuisce a se stesso alcun punteggio. Il contributo del proprietario non è un agente.

| Criterio | Peso | Voto | Contributo al risultato |
|---|---:|---:|---:|
| Capacità organizzativa (media squadra) | 50% | 92/100 | 46,00 |
| Risultato verifica HA Code Auditor (ultimo punteggio numerico documentato, 0.5.0) | 20% | 85,25/100 | 17,05 |
| Collaborazione (recepire e discutere le direttive, non accettarle passivamente) | 20% | 100/100 | 20,00 |
| Valutazione discrezionale del proprietario | 10% | 100/100 | 10,00 |
| **Totale** | **100%** | | **93,05/100** (9,305/10; 9,31/10 arrotondato) |

Il quarto criterio riconosce che alcuni risultati dipendono da fattori al di fuori della responsabilità diretta del coordinatore. Il giudizio è esclusivamente del proprietario, distinto dalla valutazione tecnica del prodotto e non da confondere con un audit del codice della 0.5.2, ancora in collaudo.

Referti individuali del riesame finale: [Codex](evidenze/council/718ff00-codex.md), [Claude Code](evidenze/council/718ff00-claude.md), [ChatGPT Browser](evidenze/council/718ff00-browser.md). I referti sono riferiti alla revisione indicata, non pretendono di essere esecuzioni del commit successivo; il coordinatore ha integrato i residui finding e ripetuto i gate sulla revisione finale.

## Gate tecnico del candidato esatto

Core 2026.12.4 Docker e router sintetico, `bash tests/lab-check.sh`, rete isolata, immagine pinned e dipendenze in cache offline. **309/309 Python**, 7 script Core, 1988/1988 istruzioni, 666/666 rami; **98/98 JavaScript**, 1119/1119 istruzioni, 143/143 funzioni, 881/881 rami e 794/794 linee. Zero skip o esclusioni opportunistiche; controlli di sensibilità su mutanti in copia isolata, con controllo positivo sulla baseline. [JSON gate](evidenze/lab/9a0a596-dot-gate.json). Copertura strutturale non equivale a prova esaustiva fisica o voto 100/100.

Rendering effettivo LAB: tema chiaro e scuro, 320/390/430/768/1024/1440, nessun overflow orizzontale osservato; [matrice](evidenze/lab/render-matrix.json). Le due anteprime [320 scuro](evidenze/lab/9a0a596-preview-dark-320.png) e [390 chiaro](evidenze/lab/9a0a596-preview-light-390.png) mostrano il controllo di consenso. Il Browser ha verificato 100/100 SMS sintetici, avviso a capienza piena, annullamento senza mutazione e filtro direzione ignota. Limite P3 osservato: avviso persistente e notifica temporanea occupano spazio verticale su 320×568; chiudendo la sola notifica non critica rimane l'avviso di soglia e il primo SMS torna visibile. Non è un'esecuzione iPhone fisica.

## Collaudo Raspberry, FRITZ!Box e iPhone

Ambiente: Raspberry Pi 4, HA Core 2026.12.4, FRITZ!Box 6850 LTE / FRITZ!OS 8.25, SIM reale del proprietario. Backup HA prima dell'installazione: 550922240 B, struttura e presenza confermate; non prova di restore e non backup degli SMS. Core riavviato dopo aver verificato assenza di automazioni/script in esecuzione. Candidato installato byte per byte 18/18. Migrazione quota v2 con 3 record storici conservati e un'ora naturale di attesa prudenziale. Nessun bypass, prova fisica soltanto al numero del proprietario autorizzato.

| Ora CET | Prova | Risultato |
|---|---|---|
| 06:36 | Verifica invio nativa | Router accetta 1, iPhone riceve 1, 99→100; nuovo invio bloccato. |
| 06:36–06:39 | Annullamento e cancellazione selettiva 1 | Annulla non muta; 1 confermata, 0 incerte, 0 rimanenti; registro 100→99. |
| 06:39 | Invio manuale | Anteprima autorevole, destinatario esatto già verificato, consenso OFF iniziale; router accetta 1 e iPhone riceve 1. |
| 06:39–06:41 | Cancellazione selettiva 2 | Solo SMS test, 1 confermata, 0 incerte, 0 rimanenti; 100→99. |
| 06:41 | Sirena virtuale | OFF→ON una notifica reale, ON→OFF zero ulteriori SMS; iPhone riceve 1. |
| Dopo 06:41 | Cancellazione selettiva 3 | Solo SMS demo, 1 confermata, 0 incerte, 0 rimanenti; 100→99. |
| 06:45 | Stato finale del collaudo coordinato | 99 righe ricevute storiche (identità etichette visibili confrontata localmente; non hash integrale del payload); nessuna mutazione dello storico. Lettura ON, invio/manuale/delete/verifica OFF; sirena demo e automazione OFF. Due DB integri, 3 tentativi accettati. Spook 111/111, 0 attive, 5 ignorate preesistenti; Repairs 0 pendenti. |

[Risultati operativi strutturati](evidenze/iphone/operational-checks.json), [ricezione manuale 06:39](evidenze/iphone/iphone-0639-elenco-redatto.png), [ricezione demo 06:41](evidenze/iphone/iphone-0641-demo-redatto.png), [primi due messaggi raggruppati dalla UI iPhone alle 06:36](evidenze/iphone/iphone-raggruppamento-0636-0639.png). Gli orari sono distinti nel registro e nell'elenco iPhone; la conversazione può raggrupparli. Non si scambia l'accettazione router per la prova fisica di ricezione.

### Collaudo autonomo del proprietario su iPhone

Alle 06:55 il proprietario ha aperto il [dettaglio reale in sola lettura](evidenze/iphone/iphone-plancia-dettaglio-redatto.png): testo lungo a capo, avviso e pulsanti leggibili. In seguito ha abilitato la cancellazione selettiva e usato il registro. Alle 07:05 ha fornito quattro immagini in ordine funzionale: [selezione](evidenze/iphone/iphone-proprietario-01-selezione-redatta.png) con 99 SMS, 0/10; [anteprima](evidenze/iphone/iphone-proprietario-02-conferma-redatta.png) due SMS, consenso e istruzioni irreversibilità; [esito server](evidenze/iphone/iphone-proprietario-03-esito.png) 2 confermati, 0 incerti, 0 rimanenti, registro invalidato; [ricarica](evidenze/iphone/iphone-proprietario-04-registro-84-redatto.png) 84 SMS, avviso soglia non più presente. La differenza netta complessiva osservata è 15, mentre è documentato specificamente un solo lotto di due; le altre operazioni non sono ricostruite né attribuite al LAB. Test autonomo del proprietario, distinto dal collaudo coordinato. Nessun invio/cancellazione a terzi da parte del coordinatore. Vittorio ha confermato il buon funzionamento dell'integrazione e la qualità della resa sull'iPhone.

Tutte le foto reali pubblicate sono state selezionate e, dove necessario, oscurate nei soli campi privati; numeri personali, corpi dei messaggi e metadati non necessari non sono pubblicati. I risultati, gli orari, i contatori e la geometria dei controlli restano leggibili. Le immagini del LAB hanno dati sintetici.

## HA Code Auditor RC4

Valutazione del coordinatore basata su audit e referti indipendenti, non certificazione né autovalutazione del coordinatore: **85,25/100** (precedente LAB 84,25/100, incremento di evidenza fisica, non modifica del codice). Architettura 8,5; qualità codice 8; funzionalità 9; affidabilità 8,5; sicurezza 8,5; qualità test 9,5; conformità HA 7,5; prestazioni 7; documentazione 9. Pesi rispettivamente 10/10/15/15/15/15/10/5/5%. Il perimetro fisico non dimostra altri firmware, guasti di connessione reale, concorrenza con altri client del router, invii a terzi, disponibilità ininterrotta o lungo periodo; la cancellazione sul router non è atomica, il ruolo impostazioni è più ampio di SMS-only. Conta il risultato effettivo, non il numero di agenti.

**Release Candidate: GO nell'ambito operativo provato**, subordinata al collaudo del pacchetto installabile da repository pubblico. Non dichiarata Production Ready universale e non presentata come integrazione ufficiale Home Assistant o FRITZ!Box.

## Gate finale di distribuzione da repository pubblico · 1 gennaio 2027

Dopo la separazione privacy del LAB privato (77 commit storici preservati) e la licenza Apache 2.0 autorizzata, il nuovo repository pubblico indipendente è stato verificato senza credenziali. Il pacchetto ufficiale `VZ-FRITZ-SMS-0.5.0.zip` è stato scaricato anonimamente; checksum e 18/18 file corrispondono allo stesso codice fisicamente verificato. Il nuovo Core 2026.12.4 è stato avviato da una configurazione fresca con mock sintetico su rete interna isolata. Onboarding e wizard reali in Chrome, icona locale visibile, consensi inizialmente OFF, lettura 12 SMS sintetici, direzione ignota esplicita, rifiuto senza consenso, unico test sintetico autorizzato 12→13, ledger 1 accettato e integro anche dopo il riavvio. Ripetuto il gate da ZIP e clone pubblico: 309 Python +7 Core e 98 JS, istruzioni/rami/funzioni/linee misurate 100%, exit 0. Nessun accesso al router fisico in questa fase. [Collaudo installazione](INSTALL-GITHUB.md#collaudo-eseguito-da-repository-pubblico-il-1-gennaio-2027--pass) · [risultato strutturato](evidenze/lab/public-installation.json).

**Gate di installazione manuale dalla release pubblica superato.** L'ambito operativo è quello già collaudato su 6850 LTE/8.25/Core 2026.12.4; restano i limiti documentati e il progetto è indipendente. Punteggio audit 85,25/100 invariato: i nuovi test confermano riproducibilità del candidato, non dimostrano compatibilità universale.

## Verifica indipendente in GitHub Actions · 1 gennaio 2027

A richiesta del proprietario, Dot ha aggiunto una CI pubblica che ripete gli stessi test con runner standard gratuiti, senza modificare il tag o i 18 file della release. La prima esecuzione ha confermato il gate Python/Core al 100% e rilevato uno scostamento grafico a 320 px su Chromium Linux: 97/98 scenari JS; non è stato alterato alcun test o soglia. [Referto CI, log pubblici e limiti](CI.md).

## Secondo Council · CI-01 e determinismo timezone

Due referti indipendenti iniziali e due riesami finali, analisi sperimentale, test negativi, verifica visuale Core 2026.12.4 e CI con Linux e macOS. Tutti e tre i job della matrice finale sono verdi (309+7 Core e 100/100 JavaScript, 100% strutturale). [Resoconto completo con cause, prove, decisioni e rapporti](COUNCIL-CI01.md). Il tag stabile v0.5.0 è invariato; il candidato non è un nuovo rilascio fisico.

## 0.5.1 RC1 · aggiornamento dall'archivio GitHub pubblico

A richiesta del proprietario, è stato creato un candidato con numero versione 0.5.1; CI, download anonimo e gate LAB integrali superati, backup nativo e rollback verificati, installati soltanto CSS e manifest sul Raspberry e riavviato Core. Lettura reale riuscita, 84 SMS invariati, impostazioni originali ripristinate e nessuna mutazione. [Rapporto RC1 con prove e limiti](COLLAUDO-0.5.1-RC1-RASPBERRY.md). Release stabile 0.5.0 invariata; verifica iPhone fisico pendente.

Nota editoriale della revisione integrata: il referto storico è conservato. La revisione del 1 gennaio 2027 ha segnalato testo SMS leggibile nell’immagine di presentazione; origine reale o sintetica non accertata. L’asset storico è conservato su indicazione del coordinatore; il README di sviluppo usa una nuova illustrazione puramente sintetica. L’eventuale presenza nella cronologia pubblica richiede una decisione separata del proprietario. Le schermate LAB a 390 px con banner di avvio sono evidenza storica; nuovi render a Home Assistant avviato restano da acquisire.
