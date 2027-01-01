# Riesame indipendente post-rimedi, `dbdea8b` rispetto a `1fb16f1`

## Verdetto

| Ambito | Giudizio |
|---|---|
| Collaudo LAB (mock, loopback) | **GO** |
| Collaudo hardware controllato | **GO condizionato**: valgono i limiti in fondo; prova con credenziali errate esclusa finché N1 è aperto |
| Rilascio | Non valutato, fuori mandato |

**P0: 0 · P1: 0 · P2: 2 nuovi · P3: 7.** P2-1, P2-2 e P2-3 sono chiusi. P2-4 è chiuso nel caso principale, ma il latch introduce N1 e N2. Entrambi bloccano in modo conservativo: non ho trovato invii indebiti, aggiramenti del consenso o della quota.

**Base delle conclusioni**
- **Statico (mio):** ho letto tutto il delta e i moduli Python coinvolti. Ho letto solo in parte `vz-sms-panel.js` e i test, e di AUDIT-SKILL solo `SKILL.md`. Non ho eseguito nulla.
- **Evidenze Dot:** l'estratto è coerente con quanto dichiarato e contiene 25 righe di mutanti eliminati. Non riporta però SHA, comandi o codici di uscita. Non ho ricontato le chiavi (203 e 193) e non ho visto i nuovi screenshot.
- **Hardware:** nessuna evidenza.

I percorsi senza cartella sono in `SOURCE/custom_components/vz_fritz_sms/`.

## P2 precedenti

| ID | Esito | Motivo |
|---|---|---|
| **P2-1** | Chiuso | Il margine insufficiente prima della prenotazione dà `session_margin` (`router.py:653`), dopo dà `session_margin_reserved` (`:738`). `reply_changed` (`:637`) e `block_time` (`:735`) arrivano dopo la prenotazione, quindi «un tentativo conta» è corretto. |
| **P2-2** | Chiuso | Il registro illeggibile dà `store_unavailable` prima del login (`router.py:558-561`, `panel_api.py:205`). `unavailable` ora significa «operazione interrotta». |
| **P2-3** | Chiuso | I tre step `*_uncertain` aprono con una frase autonoma. Delegano agli stessi handler, quindi snapshot, anteprima, conferma booleana e monouso sono invariati (`config_flow.py:362`, `:468`, `:503`). Lettura VoiceOver non provata. |
| **P2-4** | Chiuso nel caso principale | Vedi sotto. |

**P2-4, cosa regge**
- Il latch scatta solo con SID zero unico, senza figli né attributi, e BlockTime positivo canonico (`router.py:388-395`).
- Un GET con BlockTime maggiore di zero non lo attiva.
- Il controllo avviene dentro il lock I/O, prima del GET (`:371`): una richiesta in coda non lo scavalca.
- Tra il successo della verifica manuale e la rimozione del latch non ci sono `await` (`config_flow.py:162-169`).
- Un flusso obsoleto, o un flusso iniziale con un'altra entry presente, non lo rimuove.

## Nuovi P2

### N1 · Un errore di battitura in Riconfigura blocca un'integrazione sana
**Stato:** verificato nel codice; la frequenza reale dipende dal firmware.

**Causa:** `create_client` collega `on_login_blocked` anche al client manuale (`__init__.py:45`, `:67`). Il latch è globale e non legato alle credenziali rifiutate.

**Scenario:** l'entry è caricata e funzionante. L'amministratore sbaglia la password in Riconfigura e il router risponde SID zero con BlockTime 4.
- Le credenziali salvate restano valide, ma letture, invii e polling si fermano anche dopo la scadenza.
- Notify diventa indisponibile. Core salta le entità indisponibili **senza errore** (`docs/NOTIFY-DISPONIBILITA-QUOTA.md:13`), quindi un allarme SMS può andare perso in silenzio.
- Se il flusso viene abbandonato e l'entry ricaricata, vengono revocati anche verifica, invio manuale e cancellazione (`__init__.py:415-419`).

**Variante (corsa stretta):** un setup in coda con credenziali vecchie può ripartire dopo una riconfigurazione riuscita. Le invia una volta e riattiva il latch, perché `check_block_time` non ricontrolla l'entry (`:407-414`).

**Perché i test non lo vedono:** le fixture Core sostituiscono `create_client` con una versione senza `_track_block_time` (`test_coverage_panel.py:59-67`). Il client manuale di produzione non viene quindi provato con il latch.

**Correzione minima:**
```python
client.on_login_blocked = require_confirmation if automatic else (lambda: None)
# in check_block_time, prima degli altri controlli:
if not same_router_auth(data_copy, entry.data):
    raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="credentials_changed")
```
Un latch già attivo resta attivo, e la scadenza BlockTime continua a valere.

**Test:** entry caricata, POST manuale bloccato, latch assente e Notify disponibile dopo la scadenza; poi la variante con setup in coda. La fixture deve chiamare `_track_block_time`.

### N2 · Blocco a runtime senza percorso guidato né diagnosi
**Stato:** verificato nel codice.

- Durante il setup, `ConfigEntryAuthFailed` fa aprire a Core la riautenticazione. Se il blocco arriva da lettura, invio o polling, `require_confirmation` aggiorna solo le entità (`__init__.py:55-59`).
- I messaggi chiedono di completare la riautenticazione, ma nessun flusso è aperto. Servono Riconfigura o un reload.
- `diagnostics.py:14-32` non espone il latch. A polling spento e timer scaduto, runtime e quota possono risultare regolari mentre Notify è indisponibile.

**Correzione minima:** dopo N1, chiamare `entry.async_start_reauth(hass)` nel callback automatico per le entry caricate e aggiungere alla diagnostica il booleano `login_confirmation_required`. Il test deve trovare un solo flusso reauth e nessun POST aggiuntivo.

## P3

1. **Quota consumata senza contattare il router:** con latch attivo, un invio o un test nativo prenota (`router.py:666`) e poi fallisce in `before_login`. Il messaggio attribuisce la pausa al router. Meglio bloccare prima della prenotazione, con un motivo dedicato.
2. **Conteggio non uniforme:** `auth`, `connection` e `journal_*` arrivano dopo la prenotazione, ma i testi non dicono che il tentativo conta (`vz-sms-i18n.js:177-186`).
3. **Errore del registro alla prenotazione della cancellazione:** resta `unavailable`, cioè «interrotta» (`router.py:575`, `:622`). È prudente, ma nasconde la causa.
4. **Plancia:** una cancellazione mai iniziata per `store_unavailable` appare sotto il titolo «incerto», perché lo stato manca da `failedStatuses` (`vz-sms-panel.js:14`, `:1002`). Anche questo è prudente.
5. **Mutanti:** nessuno copre il latch. Aggiungere almeno: rimozione di `before_login`, sblocco anticipato del latch, rimozione del controllo strutturale sul SID.
6. **Documenti:** `docs/CI.md:3` e il referto developer danno il gate ancora da eseguire. `NOTIFY-DISPONIBILITA-QUOTA.md:5` non cita il latch.
7. **Evidenza:** allegare il log completo con SHA, versioni e codici di uscita.

**P3 precedenti:** nel delta risultano trattati tutti e 12. Restano aperti solo l'allineamento dei documenti (punto 6) e, come limite dichiarato, le emoji composte alterate nell'anteprima.

## Test e correzioni di Dot

- **`dbdea8b` non indebolisce il runner.** L'ancora deve essere unica sia nel file sia nella funzione. Il mutante usa i globals reali e il runner esige fallimenti di assertion, zero errori e zero skip (`check_sms_q01_mutations.py:134-161`). Evitare la seconda registrazione di ConfigFlow è corretto.
- **`ce4a2e0` rafforza il test.** Attende il reload e verifica `setup_error`, mantenendo le asserzioni precedenti (`test_polling_q02.py:392-399`).
- **L'expected BlockTime aggiornata è più specifica**, non più permissiva (`test_council_r1_r5.py:236`).
- **Il 100% di copertura è compatibile con N1**, perché la combinazione mancante sta nella fixture.

## Rischio residuo documentato, non bloccante

- **Riavvio di Core:** latch e scadenza sono volatili. Nel caso classificato è possibile un nuovo POST con le credenziali salvate per ogni avvio, solo dopo un GET con BlockTime 0. Renderlo persistente non è necessario ora.
- **Risposte POST ambigue:** non attivano il latch e il setup può riprovare. È una scelta dichiarata in `POLLING-SMS-Q02.md`.
- **Poller fermo:** resta fermo fino al reload.

## Condizioni per l'hardware

1. Procedere per gradi: accesso e lettura, poi un solo SMS autorizzato, con polling inizialmente spento. Cancellazione solo con autorizzazione separata.
2. Non usare Notify come unico canale di allarme.
3. Non provare credenziali errate. Se capita un errore in Riconfigura, attendere lo sblocco e completare il flusso con quelle corrette.
4. Correggere N1 e N2 e rieseguire il gate prima di qualsiasi prova negativa di accesso e prima di un candidato al rilascio.

**Blocker per il LAB:** nessuno. **Score:** non attribuito; mancano esecuzione indipendente, log completo e prove hardware.