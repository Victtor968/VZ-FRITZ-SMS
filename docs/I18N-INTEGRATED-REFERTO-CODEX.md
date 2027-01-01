# Referto sviluppo integrato i18n e riesame delta · 1 gennaio 2027

**Candidato locale 0.5.2-dev.0, modifiche nel working tree autorizzato.** Git HEAD prima delle modifiche: `e6a52ce1b20f8d8f633dc42602b78937e10efe82`. Le revisioni `7373174` (backend Q02) e `4121c1f` (frontend) sono presenti nella storia Git locale. Il delta HEAD rispetto a 7373174 riguarda il frontend e il relativo referto/test; il delta rispetto a 4121c1f include l'iterazione Q02. I gate comunicati da Dot riguardano quelle revisioni: 346/346 Python, 7 Core, 20 mutazioni, 2323 istruzioni/752 rami al 100%; 108/108 JS, 1198 istruzioni/928 rami/168 funzioni/848 linee al 100%. Non sono risultati dell'attuale working tree.

Ho letto il doppio referto, il pre-inventario, i criteri LAB, il manifesto developer, il referto frontend e il supplemento indipendente A/B. Riferimento richiesto: [guida ufficiale Home Assistant alle traduzioni](https://contributors.home-assistant.io/core/integrations/translations/). Non consultata via rete per il vincolo offline. Home Assistant Core 2026.12.4 non è importabile nel Python locale; le API native e il comportamento del loader devono essere confermati sull'immagine pinned da Dot. Nessun download, installazione, contatto router o Raspberry, invio SMS, nuovo agente, costo extra, commit, push o release.

## Rilievi indipendenti e interventi

| ID | Intervento nel candidato | Evidenza ancora necessaria |
|---|---|---|
| A1 | `confirm_send` espone reason dalla whitelist preflight, più auth per rifiuto certo e other per casi ignoti. Status, consumo token, consenso e campo message storico conservati. La UI usa una mappa chiusa; nessun confronto della frase italiana. Prova di ogni reason IT/EN, sconosciuto o assente con messaggio storico, singolo confirm. | Gate Python e browser. |
| A2 | Sanitizzazione sostituisce Cc/Cf/Cs con �, conserva newline/tab e normalizzazione preesistente. `controlsReplaced` booleano accompagna la riga; incluso nel DTO validato, snapshot e confronto anteprima, assenza ammessa per vecchio DTO. Avviso localizzato separatamente in lista, dettaglio e preview. Il testo SMS non è tradotto. | Gate e render sintetico, inclusi flag malformato e assenza di conferma. |
| A3 | Esteso AST per confronti di message/title/detail con stringhe, chiamate _announce/_meta, append, template, array e variabili costanti; controlli negativi. Pseudo test attraversa testo visibile e attributi di accessibilità con eccezioni esplicite per dati, date e simboli. Demo inclusa nel nuovo scenario. Dipendenze Babel dichiarate alle versioni già bloccate. | AST esteso e matrice pseudo effettivi pendenti. Il controllo è euristico, non prova formale di tutti i flussi dinamici. |
| A4 | Verifica dei tre file JS prima della registrazione e prova specifica della copia senza i18n; inventario 20 file, gate offline e CI. | Core e pacchetto completo. |
| A5 | Stato live demo aggiornato solo se cambia testo; guardia vista assente durante revoca e nuova prova di ripetizione/revoca. | Chromium, VoiceOver fisico. |
| A6 | Anteprima delete conserva data originaria (secondi, frazioni, offset), test IT/EN ISO/civile/sola data e data assente. Ordinamento e parser esistenti conservati. | Browser e resa visiva. |
| B1 | Helper BlockTime unico, radice SessionInfo, un solo elemento diretto senza figli; GET assente/ambiguo blocca, POST assenza ammessa come contratto storico, ambiguità blocca senza revoca certa; 00, namespace, duplicati e sottoelementi testati. Limiti 3600/900 conservati, 00 malformato. | Core e test TLS sintetici; verifica hardware esplicitamente pendente. |
| B2 | Callback azzera la pausa solo dopo GET con zero non ambiguo e challenge PBKDF2 validata; challenge errata o duplicata non azzera. POST bloccante rinnova la pausa. Test nuovi e asserzione sul deadline nel test storico; mutazione missing BlockTime conserva il proprio significato adattando l'ancora al helper. | Gate 20 mutazioni e Core; hardware BlockTime. |

I rilievi P3 di ricerca con data formattata, conservazione lingua su hass nullo, preferenze regionali HA e fuso, testo di annullamento al cambio lingua, pronuncia dei dati SMS e clipping interno delle pane restano possibili miglioramenti da valutare. La chiave mancante usa ora testo neutro nella lingua risolta. Il gate grafico esistente e le soglie non sono stati ridotti.

## Traduzioni native e documentazione

Cataloghi nativi en/it completi e identici come struttura: 178 chiavi foglia per lingua, `strings.json` byte-identico a en. Aggiunte descrizioni del servizio `delivery_status` (nessun campo), eccezioni preflight, Notify e setup, correzione riautenticazione e data_description per testo. Config e opzioni conservano identificatori e controlli. I motivi degli esiti e le anteprime native non leggono più la lingua del server: i form restano quelli esistenti e la legenda nativa tradotta spiega indicatori neutrali per direzione, esito e dati. Questo è un cambiamento di presentazione del fallback nativo, con date civili ISO e testo SMS invariato. In particolare ⚠ identifica l'esito incerto e ✓ l'accettazione router (non consegna). Conteggi precedenti passano come parametri numerici; verifica del preview e consenso restano. I test delle stringhe storiche ora verificano i simboli e la semantica nei cataloghi caricati da Core. Il corpo fisso del test SMS resta un dato storico italiano. Gli identificatori del servizio e della diagnosi sono codici macchina. Notify rimane l'entità principale del dispositivo con nome del dispositivo, acronimo neutro, conservando nome e unique_id esistenti; non esiste una seconda entità diagnostica o una repair issue del componente da tradurre. La riautenticazione resta nativa Core. Le eccezioni HA conservano il messaggio diagnostico storico oltre a translation_domain/key; la resa effettiva dei clienti HA e il fallback de sono da verificare.

Catalogo plancia 188 chiavi IT e EN, fallback EN, motivi stabili, marker separato, testo neutro per chiave mancante. Il catalogo è servito localmente e il modulo è richiesto nel registry. I log espliciti del componente usano inglese e diagnostica tecnica; le stringhe interne degli errori del router restano diagnosi del protocollo utilizzate da test storici e dai boundary.

README, installazione, manuale, FAQ, sicurezza bilingui; guide di quota e polling collegate, esempio sirena inglese alternativo (installare una sola variante), helper macOS con locale OS; versione stabile 0.5.0, RC1 0.5.1 e sviluppo 0.5.2-dev.0 distinti. Corrette note storiche relative a plancia solo IT della stabile, installazione pubblica, CI multi-runner, rollback e test esplicito, manifest, link relativi del referto storico (nota editoriale), nota di versione PRODUCT e quota RAM. L'immagine storica presentazione è conservata su indicazione del coordinatore, identica al file HEAD. Il referto segnala testo SMS leggibile senza stabilire se reale; il README usa uno schema sintetico nuovo, non screenshot di collaudo. Non si può inferire la sicurezza della cronologia pubblica. Il banner HA nelle schermate storiche è segnalato; render nuovi dopo avvio completo devono essere acquisiti da Dot. Referti e numeri storici conservati.

## Test e comandi effettivi

Ambiente Python 3.14.3 e Node v25.5.0; nessuna dipendenza aggiunta all'ambiente.

| Comando / verifica | Risultato osservato |
|---|---|
| `git rev-parse HEAD`, `git diff --stat 7373174 HEAD`, `git diff --stat 4121c1f HEAD` | Identità base confermata; delta presenti. |
| `python3 -m tests.check_native_i18n` | PASS, 178 chiavi per lingua, 20 file, tre controlli negativi parità/placeholder/reference. |
| Python standard library: ast.parse di tutti i .py componente e test; json.loads dei cataloghi e inventari | PASS sintassi e struttura, nessuna esecuzione Core. |
| Node ESM import locale del catalogo, confronto chiavi/placeholder, fallback it-CH/de, chiave mancante IT/EN, assenza confronto result.message | PASS, 188/188 chiavi. |
| `node --check` sui moduli frontend modificati e sui due script browser | PASS sintassi. |
| `bash -n tests/lab-check.sh`, `git diff --check` | PASS. |
| Python standard library: verifica dei collegamenti relativi ai documenti principali IT/EN e al referto CI01 | PASS per esistenza del file di destinazione; ancore web esterne non verificate. |
| Confronto inventari JSON con `git show HEAD:<path>` | 346→349 Python e 108→112 browser; tutti i precedenti ID nell'ordine originario, nessun duplicato. 7 script runtime mantenuti, 20 mutazioni mantenute (adattata ancora BlockTime). |
| `python3 -c 'import homeassistant; print(homeassistant.__file__)'` | FAIL ModuleNotFoundError; Core locale assente. |
| `python3 -c 'import aiohttp, pyotp, coverage; print("Runtime dependencies available")'` | FAIL ModuleNotFoundError aiohttp. |
| `node tests/browser/coverage/i18n-static.mjs` | FAIL MODULE_NOT_FOUND @babel/parser, prima dell'AST. Nessun npm install. |

Il gate statico nativo è ora parte del workflow e del comando LAB preesistente; l'AST browser resta obbligatorio. Non ho eseguito Docker, Chromium, Hassfest, mutazioni, misurazioni di copertura, rendering HA, Swift tool o operazioni hardware. I nuovi assert sulla lingua, codici, metadati, invalidazione, foglio cataloghi e BlockTime sono scritti e non ancora attestati come passati. Il gate completo deve essere eseguito senza filtri con coverage 100% in tutte le metriche e nessuna esclusione. P2 hardware direzione/new unread, alterazione dello stato letto e autenticazione BlockTime restano aperti. Il candidato non è pronto per rilascio o prova reale.


## Nota di versione successiva (1 gennaio 2027)

Questo documento conserva i conteggi e le evidenze del candidato storico.
Il delta successivo richiesto nel LAB parte dalla base
`1fb16f1f3b55c830a9b1bcad2a1a479cb109a0ff` con source gate `8efb850`.
Inventari, correzioni e stato delle verifiche correnti sono riportati nel
[referto della revisione](REVIEW-FIX-20270101-REFERTO-CODEX.md).
