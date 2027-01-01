# Audit documentazione e localizzazione · 1 gennaio 2027

Proprietario: Vittorio Zacca. Responsabile: Dot. Revisore indipendente: Claude Code. Analisi di `main` pubblico `b15d35bce2baccc9437a7d658032baa92469931d` (clone anonimo verificato) e candidato LAB `6b3178ee945abda9d54973f71b18629ec85879fd` (snapshot esportato da commit). Non è un audit conclusivo della prossima versione: è l'inventario iniziale per i rimedi.

## Completezza strutturale e limiti

- 33 file condivisi nell'inventario di Markdown e JSON/JS del componente identici byte per byte; 1 referto supplementare nel locale. Il refactor Python differisce intenzionalmente. Confronto SHA-256 locale, non deduzione dal numero di versione.
- `strings.json`, `translations/it.json`, `translations/en.json`: **141/141 chiavi per lingua**, nessuna chiave mancante o extra e nessuna divergenza nei placeholder verificati, in entrambi gli snapshot. Questo non prova la copertura complessiva: la plancia custom non usa ancora quei dizionari.
- Claude ha esaminato la documentazione principale, i rapporti LAB/Council, i file del componente, esempi e workflow, e visualizzato gli screenshot principali. Non ha eseguito codice o browser, verificato link esterni oppure aperto integralmente tutti gli asset e le licenze. Dot ha verificato la parità e i riscontri critici nel codice; verifica integrale degli asset, link e test di rendering ancora da completare.

## Finding principali

| ID | Priorità | Evidenza | Rimedio previsto |
|---|---|---|---|
| L1 | P1 | `vz-sms-panel.js`: testo di UI, sicurezza, ARIA, notifiche e date in italiano; condizioni su titoli localizzati in `render`. | Dizionario it/en, codici interni stabili, fallback e formattazione per locale. |
| L2 | P1 | `panel_api.py` restituisce messaggi italiani mostrati in plancia; `services.yaml` non dispone di traduzioni complete per le azioni. | Codici esito + traduzione, etichette delle azioni native e placeholder coerenti. |
| L3 | P2 | `vz-sms-host.js`, `notify.py`, `config_flow.py`: testi fissi, lingua server e profilo possono divergere; messaggi di reauth incompleti. | Localizzare anche demo, errori, esito e consensi; chiarire revoca. |
| D1 | P1 | CHANGELOG dichiara localizzazione italiano/inglese senza precisare il perimetro. Guida inglese per l'utente assente. | Indicare il perimetro reale della versione storica; guida it/en completa prima della nuova release. |
| D2 | P2 | README/INSTALL/CI/PRODUCT: stato stabile vs candidato e vecchie indicazioni non sempre separate; `manifest.json` collega una guida di un modello FRITZ diverso. | Versionare chiaramente, aggiornare link, preservare rapporti storici con contestualizzazione. |
| D3 | P2 | Riconfigurazione, reauth, aggiornamento browser, disinstallazione, recupero quota e risoluzione problemi non sufficientemente guidati. | Manuale passo passo, avvisi su nuovo SMS di verifica e backup; riscontri su LAB. |
| D4 | P3 | Link relativi nei referti, screenshot di avvio e test manuali storici con etichette superate. | Controllo file/ancore, aggiornare evidenze con dati sintetici e schermate effettive. |

Gli asset di presentazione sono da ricontrollare per minimizzazione: privilegiare screenshot con dati sintetici nella nuova documentazione; nessun contenuto di messaggi o credenziale aggiunto a questo rapporto.

## Requisito vincolante del proprietario

**Nessuna etichetta visibile hardcoded nell'applicazione.** Testi UI, avvisi, descrizioni delle azioni, accessibilità e messaggi presentati dal backend devono essere risolti tramite cataloghi di lingua, mentre logica, stati e confronti usano esclusivamente codici stabili non tradotti. Preservare semantica dei consensi: cambio lingua con anteprima aperta richiede verifica del comportamento. Tradurre date/plurali coerentemente e non reinterpretare orari non verificati. Fallback deterministico it/en; nessun testo originale SMS tradotto o interpretato.

Gate nuovo: inventario stringhe visibili/ARIA, chiavi e placeholder uguali, nessun accesso a dizionario non definito, controllo statico delle stringhe visibili hardcoded, test browser reali it/en e fallback, tema chiaro/scuro, font largo, 320/390/desktop, nessun overflow, target≥44 px, consensi equivalenti e nessun SMS reale. I 100 scenari JS precedenti restano, si aggiungono quelli bilingue. Verifica fisica distinta da emulazione. Documentazione utente italiano/inglese, con link funzionanti e informazioni di release coerenti. Rivedere nuovamente GitHub, checkout locale e pacchetto di distribuzione dopo l'implementazione.

## Progettazione polling (parte del medesimo incarico)

Parere Claude: usare un coordinator backend opzionale, non un polling del browser, dato l'effetto sul lock condiviso e il ciclo di login/logout. Rilevato rischio `BlockTime` su password errata, timeout teorico multiplo delle richieste, necessità di disaccoppiare autorizzazione del timer dal contesto HTTP e mantenere revoca/invalidazione esistente. Raccomanda default prudente 15 min, 5–60 selezionabili dopo prove; baseline nuova a riavvio, nessun replay, solo metadati in RAM, evento minimale esplicitamente autorizzato, backoff e arresto su errori. Rischi: UID riciclati, lettura vuota transitoria, effetti sconosciuti del firmware sullo stato letto, latenza su invio. Dot concorda sul backend e valuterà con il Council i dettagli; la frequenza definitiva e l'hardware sono **non verificati**. Riferimento ufficiale: [Fetching data](https://contributors.home-assistant.io/core/integrations/fetching-data/), da confrontare con Core 2026.12.4. Nessuna attività sul router reale né introduzione di polling durante questa review.

## Direttive ufficiali Home Assistant e gate Hassfest

Il proprietario ha richiesto il rispetto esplicito delle [direttive ufficiali per le traduzioni delle integrazioni](https://contributors.home-assistant.io/core/integrations/translations/), consultate il 1 gennaio 2027. Per una custom integration i file operativi sono `translations/<lingua>.json` (codici BCP 47), con `en.json` completo quale fallback; non dipendere dal flusso di compilazione/Lokalise del Core. Mantenere `strings.json` solo come fonte di sviluppo coerente con `en.json`, non come risorsa runtime. Non inserire riferimenti `%key` non risolti nei file distribuiti. Usare chiavi stabili, placeholder coerenti, sezioni `config`, `options`, `services`, `exceptions`, `entity`, `issues`, `selector` dove applicabili. Per eccezioni Home Assistant utilizzare `translation_domain`, `translation_key` e placeholder; per gli stati usare codici, non testo. Per la plancia custom vale una localizzazione di progetto, da verificare sulla lingua e locale del frontend della versione Core testata, senza confonderla con il meccanismo nativo.

Verifica effettiva iniziale: clone pubblico `b15d35b`, Hassfest ufficiale disponibile localmente `ghcr.io/home-assistant/hassfest@sha256:26397c976eabb4f614cb11359c84afab05eb17c53b633a0ef4a891e00c5fdc94`, Docker amd64, rete disabilitata e sorgente montata sola lettura. Exit 1: due errori **manifest** (ordine chiavi) e **requirements** (`pyotp==2.10.0` fissa una dipendenza del Core; il validatore richiede una versione minima compatibile). Nessun errore del validatore translations, che non prova assenza di hardcoding o parità semantica. Il catalogo sorgente `strings.json` corrisponde esattamente all'inglese. Correggere entrambi gli errori preservando la verifica della versione effettivamente usata dal Core; aggiungere Hassfest al gate e un controllo supplementare di tutte le lingue, chiavi effettivamente usate e UI custom. Nuova release bloccata fino a successo Hassfest, gate funzionali e revisione indipendente.
