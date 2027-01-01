# Referto individuale: VZ FRITZ SMS 0.5.2-dev.0

**Candidato:** commit dichiarato `8efb850c9fee90af9dd172393afab1590d0ccde0`, delta rispetto a `7373174`
**Metodo:** sola lettura statica secondo AUDIT-SKILL. Non ho eseguito test, comandi o accessi di rete e non ho modificato file.

## 1. Verdetto

| Ambito | Giudizio |
|---|---|
| Prosecuzione nel LAB (mock, loopback) | **GO** |
| Rilascio o uso reale | **NO-GO**, fuori mandato e con rilievi aperti |

| P0 | P1 | P2 | P3 |
|---:|---:|---:|---:|
| 0 | 0 | 4 (1 potenziale) | 12 |

**Perché GO:** nell'ambito letto non ho trovato percorsi che aggirino consenso, quota o autorizzazione, né reinvii automatici. I P2 riguardano messaggi fuorvianti e un caso da provare su hardware. Nei percorsi esaminati il codice si ferma in modo conservativo.

**Condizioni:** correggere P2-1, P2-2 e P2-3 prima di un candidato al rilascio. P2-4 richiede una prova hardware autorizzata.

## 2. Evidenze e limiti

- **Verificato:** ciò che ho letto nel codice o nei test. Un test letto dimostra che cosa controlla, non che passi.
- **Dichiarato da Dot:** i risultati di esecuzione, di cui non ho i log.
- **Ipotesi:** comportamento di Core, browser o firmware non osservato.

**Letti:** tutti i moduli Python, i JS e i cataloghi del componente, il delta dei test e i manuali IT/EN.

**Non letti integralmente:**
- cinque dei sette runtime Core;
- `functional.mjs` fuori dal delta e `instrument.cjs`;
- `frontend-audit.md`, assente dallo snapshot JSON approvato;
- `CI.md`, `Decode-TOTP.swift`, alcuni referti storici e le immagini.

**Non verificabili qui:** identità del commit, hash, URL esterni e documentazione HA ufficiale aggiornata.

## 3. Verifica A1–A6 e B1–B2

I percorsi abbreviati si riferiscono a `SOURCE/custom_components/vz_fritz_sms/`.

| ID | Esito statico | Evidenza |
|---|---|---|
| **A1** reason tipizzati | Conforme | Insieme chiuso in `router.py:57-60`, filtrato in `panel_api.py:271-282`. La UI usa una Map chiusa (`vz-sms-panel.js:1012-1021`) e ignora `message`. Test con canary e `None`; lato browser anche `__proto__`. |
| **A2** sanitizzazione segnalata | Conforme | `panel_api.py:27-53` e validazione in `vz-sms-panel.js:21-31`. Prova WS positiva e negativa in `tests/check_panel_ws_runtime.py:42-51`. |
| **A3** controllo i18n statico | Conforme, euristico | `i18n-static.mjs:99-112` contiene 13 controlli negativi. Non è una prova completa dei flussi dinamici. |
| **A4** bundle completo | Conforme | `panel_host.py:14` richiede i tre JS. Copia parziale provata in `test_coverage_panel.py:123-130`. |
| **A5** host e lingua | Conforme | `vz-sms-host.js:41-73` riscrive solo se il testo cambia e gestisce la vista nulla. |
| **A6** data nell'anteprima delete | Conforme | `vz-sms-panel.js:908` usa la data originale; test ISO e data assente. |
| **B1** parsing BlockTime | Conforme | `router.py:39-49` rifiuta duplicati, figli, attributi e radice errata. Se manca, il GET blocca; nel POST è ammesso. |
| **B2** ripristino BlockTime | Conforme | `router.py:361-372`: sblocco solo dopo GET a zero, challenge valida e nuovo controllo dei permessi, prima del POST. |

**Gate Core fallito e corretto:** la correzione di Dot è corretta. L'assert resta un'uguaglianza esatta sui sette campi, e sono state aggiunte la prova con U+202E e il ritorno a `False`. Il test non è stato indebolito.

## 4. Rilievi P2

### P2-1 · Motivi di blocco ricondotti a un messaggio fuorviante
**Stato:** verificato nel codice.

**Righe:** `router.py:86`, `:614`, `:721`; `vz-sms-i18n.js:182` e `:372`.

Tre cause diverse producono `other`, mostrato come «Invio non iniziato. Verifica autorizzazioni e quota»:
- tempo residuo della sessione insufficiente;
- messaggio di origine cambiato;
- BlockTime durante il login di invio.

Un amministratore autorizzato e con quota disponibile viene quindi mandato a controllare la cosa sbagliata. Nel secondo e terzo caso la prenotazione è già avvenuta: **il tentativo consuma quota**. Il caso BlockTime riguarda anche Notify.

- **Riproduzione proposta:** su mock, sessione con TTL 300 s, confermare con 100 s o meno residui. Atteso: zero POST e reason `other`.
- **Controllo positivo:** con più di 100 s residui, un solo invio.
- **Alternativa:** aggiungere `session_margin`, `reply_changed` e `block_time` all'insieme chiuso, con testi IT/EN in plancia, flussi nativi e Notify.

### P2-2 · «Registro non disponibile» per una cancellazione interrotta
**Stato:** verificato. Ereditato in IT, ora propagato in EN.

**Righe:** `router.py:594-599`; `panel_api.py:205`; `vz-sms-panel.js:141`; `vz-sms-i18n.js:144` e `:334`; `translations/it.json:295` e `:311`.

`unavailable` indica sia un'operazione interrotta sia un registro illeggibile. Il flusso nativo dice «Operazione interrotta», la plancia «registro non disponibile». Dopo una cancellazione parziale l'utente può credere a un guasto di lettura.

- **Riproduzione proposta:** su mock, un errore prima della richiesta di cancellazione successiva; confrontare plancia e options flow.
- **Controllo positivo:** ledger illeggibile, per cui il testo attuale è corretto.
- **Alternativa:** codice separato `store_unavailable`; `unavailable` tradotto come «operazione interrotta».

### P2-3 · Consenso nativo affidato a un simbolo
**Stato:** cambio verificato; impatto su utenti e screen reader ipotizzato.

**Righe:** `config_flow.py:194-198`, `:484`, `:510`; `translations/it.json:165`, `:212`, `:248`.

L'esito precedente è ora un glifo (`—`, `×`, `⚠`, `✓`) seguito da una legenda sempre completa. Chi ha un esito incerto legge lo stesso paragrafo di chi non ne ha, salvo un carattere. L'avviso contro il doppio invio è meno evidente proprio dove serve.

- **Riproduzione proposta:** aprire la conferma con esito `uncertain` e poi `none`, confrontando testo e lettura VoiceOver.
- **Controllo positivo:** con `uncertain` l'avviso specifico deve comparire come frase propria.
- **Alternativa:** step o descrizioni tradotte distinte per l'esito incerto.

### P2-4 · Credenziali errate con BlockTime nel POST
**Stato:** potenziale, ereditato da Q02, dipendente dal firmware.

**Righe:** `router.py:373-380`; test in `test_transaction_boundaries.py:79`.

Se il router risponde con SID zero e BlockTime maggiore di zero, il client solleva `RouterBlockTimeError`, mai `RouterAuthError`. Quindi non partono revoca della verifica e riautenticazione. Nei retry del setup le credenziali errate potrebbero essere riprovate dopo ogni sblocco. È una scelta deliberata e coperta da test.

- **Riproduzione proposta:** su mock, GET con BlockTime 0 e POST con SID zero e BlockTime 4; contare i POST nei retry.
- **Controllo positivo:** SID zero con BlockTime 0 produce `RouterAuthError`.
- **Alternativa:** dopo prova hardware autorizzata, un esito «credenziali respinte con blocco» che chieda la riautenticazione senza nuovi tentativi.

## 5. Rilievi P3

1. **Eccezioni con testo italiano:** `__init__.py:205,316,340,358,362,403-417` e `notify.py:40,59,66` passano il messaggio insieme a `translation_key`. Log e `str(err)` potrebbero restare italiani (ipotesi su Core). `__init__.py:397` usa già la forma senza testo.
2. **Chiavi delle eccezioni poco provate:** nei test trovo asserzioni su `translation_key` solo per Notify (`test_coverage_panel.py:433,477`), non per le eccezioni di setup.
3. **Riconfigura:** `reconfigure_successful` (`it.json:127`, `en.json:127`) non avvisa che verifica, invio manuale e cancellazione vengono azzerati (`config_flow.py:165`).
4. **Attesa residua persa:** `budget.py:411-418` la calcola, ma i messaggi di quota non la mostrano. Alternativa: placeholder numerici.
5. **Gergo in IT:** «adapter» e «coordinatore» in `vz-sms-i18n.js:18,80-81`; l'inglese usa «server».
6. **Termini incoerenti:** «Rimanenti/Remaining» (`:137`, `:327`) contro «Non tentati» nel nativo; in EN si alternano «register» e «journal» (`:334`, `:362`, `:371`).
7. **«La lettura è manuale»** (`it.json:102`, `en.json:102`): impreciso se si attiva il polling opzionale.
8. **SMS di prova in italiano nella UI inglese** (`en.json:165`): riporta fedelmente il testo inviato, ma va spiegato o localizzato insieme al messaggio.
9. **Falso avviso sui caratteri:** la sanitizzazione include ZWJ, quindi alcune emoji composte risultano «caratteri di controllo sostituiti».
10. **Cache frontend:** il percorso statico `/vz_fritz_sms_panel_050` è invariato (`panel_host.py:8`). Possibile JS vecchio dopo l'aggiornamento; i manuali prescrivono il refresh.
11. **Polling dopo BlockTime:** il poller fermato resta fermo fino al reload, anche dopo lo sblocco. È documentato come arresto, ma la diagnosi può risultare superata.
12. **Documenti non allineati:** il referto i18n cita 349 test e 20 mutazioni; `CI.md:3` dà il gate ancora pendente. Vanno aggiornati solo allegando i log del commit finale.

## 6. Aree richieste

**Localizzazione nativa.** I cataloghi IT/EN risultano allineati e `strings.json` coincide con `en.json` alla lettura. Le chiavi di eccezione e di esito usate dal codice esistono. La compatibilità con Core 2026.12.4 è plausibile, ma la prova di esecuzione resta quella dichiarata da Dot. Il test del loader usa chiavi campione, non tutte le 178.

**Consenso e autorizzazioni.**
- Attore e runtime sono ricontrollati dopo l'attesa del lock e prima delle richieste di mutazione.
- Il token è legato alla connessione e monouso.
- I test coprono revoca in coda, scadenza, disconnessione e reload.

**Quota e polling.** Test, invio manuale e Notify passano dalla stessa prenotazione durevole, precedente al login. Il polling cede il passo alle operazioni in primo piano e non prenota quota. Resta il limite documentato: un ripristino completo seguito dal riavvio di Core può perdere lo storico.

**Lock e concorrenza.** Logout e registrazione dell'esito terminano prima del rilascio del lock, anche in caso di annullamento. Un errore dopo la prima richiesta di invio diventa «incerto», senza reinvio.

**Privacy.** I testi SMS arrivano nel DOM tramite `textContent`. Nei log che ho esaminato non compaiono testo SMS o risposte del router.

**Manuali e link.** Nei documenti letti i file di destinazione esistono e le ancore controllate sono coerenti. Alcuni link inglesi portano a documenti solo italiani, per esempio il rollback in `docs/en/INSTALL.md:27`.

## 7. Valutazione dei risultati di Dot

| Dichiarazione | Riscontro indipendente | Giudizio |
|---|---|---|
| 350 Python e 112 JS | Gli inventari congelati hanno gli stessi numeri | Coerente, esecuzione non verificata |
| 21 mutazioni rilevate | 21 nel sorgente; il gate richiede un fallimento senza errori o skip | Coerente, esecuzione non verificata |
| 188 chiavi UI | Conteggio corrispondente | Confermato staticamente |
| Copertura 100% e zero omissioni | Il gate rifiuta skip e copertura incompleta; nessuna esclusione trovata | Plausibile, log assenti |
| 7 scenari Core e Hassfest | Scenari presenti nel gate | Non verificabile senza log |

**Due cautele:**
- La copertura al 100% non intercetta messaggi sbagliati: P2-1 e P2-2 restano compatibili con quel risultato.
- Le 21 mutazioni riguardano quota, router e polling. Nessuna copre reason, `controlsReplaced`, localizzazione o `on_block_clear`.

**Mutazioni da aggiungere:**
- rimuovere il filtro dei reason;
- forzare `controlsReplaced=False`;
- anticipare `on_block_clear` a prima della challenge;
- scambiare due chiavi di traduzione.

## 8. Criteri della skill e score

| Area | Giudizio qualitativo |
|---|---|
| Sicurezza e consenso | Solido alla lettura |
| Concorrenza e gestione degli errori | Solido alla lettura |
| Localizzazione | Buona, con P2 aperti |
| Progettazione dei test | Buona, con lacune sulle mutazioni i18n |
| Documentazione | Buona, da riallineare |
| Accessibilità reale, hardware, firmware | **Non valutabile** |

**Score numerico: non attribuito.** Mancano esecuzioni riprodotte, log, parte dei test e la matrice quality-scale completa.

## 9. Ordine consigliato nel LAB

1. Correggere P2-1 e P2-2 con codici distinti e relativi test.
2. Ripristinare una frase esplicita per l'esito incerto (P2-3).
3. Aggiungere le quattro mutazioni e le asserzioni sulle chiavi delle eccezioni di setup.
4. Rieseguire il gate completo e allegare log, commit e hash.
5. Pianificare separatamente la prova hardware autorizzata di P2-4.

**Questo referto non attesta** funzionamento su FRITZ!Box, consegna degli SMS, effetti della lettura sul router, comportamento su iPhone o VoiceOver, né idoneità al rilascio.