# Referto frontend localizzazione — candidato LAB

Base verificata: `2fa22fd36b69cb14d2e7e09499552795605a5607`. Le modifiche sono nel candidato isolato, senza commit. Ho consultato il referto, il pre-inventario frontend, la policy LAB e il manifesto developer approvato. Le evidenze di seguito riguardano il frontend.

## Architettura e inventario

- `vz-sms-i18n.js` contiene 178 chiavi IT e 178 EN, con identificatori semantici, parametri nominati e varianti plurali. Il modulo statico è servito dalla directory frontend già esposta da HA. Non richiede librerie di localizzazione, servizi esterni o persistenza.
- Precedenza a `hass.locale.language`, poi `hass.language`. La sottolingua BCP47 italiana (anche `it-CH`) usa IT; EN e lingue non supportate usano EN. Il pannello, l'host e la demo dichiarano `lang`.
- Titoli, pulsanti, filtri, ricerca, ARIA, placeholder, errori dei campi, riepiloghi e stati del registro, consensi, esiti, scadenze, annunci, visualizzazioni vuote e demo leggono il catalogo. Gli stati della macchina e i codici di notifica rimangono identificatori stabili. Gli errori della bozza sono codici e vengono risolti in fase di render.
- `Intl.DateTimeFormat`, `Intl.NumberFormat`, `Intl.PluralRules` e `Intl.ListFormat` governano presentazione e liste. Le date non interpretabili conservano il testo originario; la data senza ora leggibile non aggiunge una falsa precisione oraria. Ordinamento, corpi, numeri telefonici, UID e snapshot rimangono dati. I formati ISO e civili validati dal parser esistente sono visualizzati nella lingua corrente.
- Cambio lingua durante una sessione conserva la lease originale, i messaggi, la selezione, i filtri e la bozza. Una preparazione in corso viene annullata; il token tardivo viene annullato tramite il percorso esistente. Una finestra con consenso ancora revocabile viene annullata, così il consenso può essere letto e ripetuto nella nuova lingua. Una conferma già consumata prosegue una sola volta e mostra lo stato di attesa in nuova lingua. Il backend conserva l'autorità. Un cambio lingua dopo scadenza non può ripristinare dati.
- Le notifiche e gli avvisi mantengono codici e parametri numerici o riepiloghi minimali. Nessuna risposta grezza del server viene inserita nel DOM. Il markup costante della demo è preesistente; i testi del catalogo sono assegnati con `textContent`.
- Identità, TTL, controlli di autorizzazione, operazioni atomiche, gestione dell'incertezza e contratto WS restano quelli della base. Nessun accesso al router, SMS reale, Docker, installazione, rete esterna, commit, push o rilascio.

## CSS e UX

La struttura, colori, contrasti, target da 44 px e layout esistenti sono preservati. La griglia dei metadati e la larghezza della chiusura notifica sono rese più flessibili per i testi lunghi. Gli assert di geometria già presenti restano nel gate. Il nuovo scenario stress prevede Verdana, viewport 320×568, 390×844, 1280×900, chiaro e scuro, IT, EN, fallback e pseudo locale. Lo pseudo è unicamente un override nel fixture browser, con marcatori e vocali accentate/espansione prima dell'interpolazione. I canary dimostrativi, anche con simboli e placeholder letterali, rimangono invariati.

## Test e risultati osservati

Confronto con il pre-inventario fornito: delle 152 voci del panel, 23 occorrenze candidate restano testualmente nel modulo (classi CSS e messaggi tecnici di eccezioni interne, intercettate prima del render). Nessuna delle 8 voci host è ancora presente testualmente nel modulo host. Questo confronto è complementare all'AST, non è una misura percentuale di copertura i18n.

- Controllo statico Babel AST e parità eseguiti con Node e dipendenze presenti nel LAB: PASS, 178 chiavi per lingua. Controlla riferimenti letterali, chiavi inutilizzate, parametri, forme plurali, sink DOM diretti e markup demo. I controlli negativi per etichetta hardcoded, chiave mancante, diversità dei placeholder e dipendenza della logica dal titolo tradotto falliscono come atteso. È un controllo statico mirato; non costituisce una prova formale di tutti i flussi dinamici.
- Sintassi JS e `git diff --check`: PASS.
- Inventario congelato dei 100 scenari: prefisso identico, otto scenari aggiunti (108 complessivi). Le fixture storiche specificano IT. La revoca tramite hass nullo verifica il fallback EN, l'asserzione interna dell'errore verifica codice e traduzione, e il test di notifica critica usa ora un codice effettivo mantenendo l'asserzione di sicurezza. Due vecchi script di verifica cercavano un pulsante con etichetta superata; ora cercano “Rivedi SMS”. Non sono stati eseguiti contro HA.
- Gate pieno mantiene la verifica di statements, branches, functions e aggiunge esplicitamente lines. Nessuna esclusione. La strumentazione Istanbul finale ha prodotto i seguenti conteggi:

| Modulo | Statements | Functions | Branches | SHA-256 |
|---|---:|---:|---:|---|
| host | 120 | 17 | 51 | 8a0b96f742c96c8ffdbc007dda39639547223ff28dfe177bebdd9e4f5ec4508d |
| i18n | 12 | 5 | 12 | 9d45202936780f12ab69aa9ee20af607b214659fdb89ac49d4bc76e579dbcc40 |
| panel | 1066 | 146 | 865 | 6392a915a59504ca872e871dc26fa94834555cacbc921bbb58ab85294abd3eba |

Il tentativo di `npm test` è stato bloccato dal sandbox alla chiamata `listen(127.0.0.1)` con EPERM, prima dell'avvio Chromium. Non ho misurato copertura eseguita, esiti dei 108 scenari, geometria o screenshot. La matrice sintetica produce immagini di elenco, composizione, conferma invio e conferma eliminazione nella sottodirectory `output/i18n-synthetic`, senza richieste confirm nei rendering. Dot deve eseguire il gate completo nell'ambiente LAB autorizzato con le dipendenze preesistenti, controllare le immagini e verificare la copertura 100% in tutte le metriche. Il risultato browser è emulato; iPhone fisico e VoiceOver restano da verificare separatamente. Nessuna evidenza fisica è stata prodotta.

## Limiti del contratto backend per Dot

Il WS `confirm_send` restituisce `status: not_started` e `message`, senza esporre il campo reason dell'eccezione. Per conservare il test preflight specifico della base, la singola risposta storica esatta del registro pieno seleziona una chiave locale (testo sorgente usato esclusivamente come riconoscimento di compatibilità della presentazione). Tutti gli altri messaggi grezzi restano invisibili, usando un esito localizzato generico. Nessuna decisione operativa dipende da quel testo. Per rimuovere questa compatibilità e restituire la granularità originaria, esporre in una fase coordinata il reason stabile già disponibile in Python:

- `journal_full`, `journal_unavailable`, `journal_unreadable`
- `quota_store`, `clock_hold`, `previous_changed`, `quota`
- `connection`, `other`

Eventuali durate residue devono essere parametri numerici validati, con unità dichiarata. Il catalogo frontend non può ricavare con sicurezza questi dettagli dal messaggio arbitrario. La localizzazione delle eccezioni native, servizi e sanitizzazione dei caratteri di controllo effettuata dal backend è fuori da questo incarico. Il campo SMS ricevuto viene preservato come dato. Il titolo HA della sidebar è “SMS”, acronimo neutro registrato dal backend.

## Stato

Implementazione e verifiche statiche disponibili per revisione indipendente. Gate browser, copertura eseguita al 100%, verifica HA reale, screenshot e prova fisica pendenti. Nessuna attestazione di readiness o rilascio.
