# Contratto backend: capacità del registro, esiti e rischio conservato

Riguarda il contratto backend Python e i testi nativi; la plancia integrata usa lo stesso contratto.

## Capacità del registro

- Fino a 100 messaggi il registro è gestito. Con più di 100 il client solleva `JournalCapacityError` (sottoclasse di `RouterError`) prima di analizzare qualsiasi riga: nessuno snapshot parziale, quindi nessuna cancellazione. Il limite non è cambiato.
- Un registro di formato non riconosciuto resta un `RouterError` ordinario.
- La dimensione viene comunicata solo dopo avere ricontrollato runtime e amministratore. Anche le motivazioni tipizzate del preflight sono ricontrollate dopo logout e registrazione durevole, prima della comunicazione. Un attore revocato durante la lettura riceve l'errore generico.
- L'invio resta bloccato già da 100 messaggi (soglia prudenziale invariata).

| Superficie | Risposta oltre 100 messaggi |
|---|---|
| WebSocket `vz_fritz_sms/panel_load` | errore `code: sms_capacity_exceeded`, frase fissa che rimanda all'interfaccia nativa FRITZ!Box |
| Menu nativo: registro, ricevuti, inviati, direzione non verificata, cancellazione, risposta | abort `journal_capacity_exceeded` |

Ogni altro errore del WebSocket resta `sms_unavailable`.

## Non iniziato o incerto

`SendPreflightError` significa: nessuna richiesta di invio è partita. Porta una categoria locale fissa in `reason`, usata per scegliere la traduzione. Il testo delle eccezioni non viene usato come chiave.

| `reason` | Condizione |
|---|---|
| `journal_full` | registro con 100 o più messaggi |
| `journal_unavailable` | registro non ottenuto: rete, TLS o stato HTTP diverso da 200 |
| `journal_unreadable` | risposta ricevuta ma non interpretabile o non riconosciuta |
| `connection` | rete, TLS o stato HTTP prima del registro (accesso, secondo fattore) |
| `clock_hold` | attesa prudenziale dell'orologio |
| `quota` | un minuto fra i tentativi, 5/ora e 20/24h (Prudente) oppure 12/ora e 30/24h (Domotica) |
| `quota_store` | registro locale della quota non disponibile o non valido |
| `previous_changed` | la coppia vista in anteprima non è più attuale |
| `session_margin` | margine sessione insufficiente prima della prenotazione |
| `session_margin_reserved` | margine sessione insufficiente dopo prenotazione; il tentativo conta |
| `reply_changed` | messaggio di origine della risposta cambiato; nessun invio |
| `block_time` | pausa di autenticazione del router: rispettare il tempo indicato |
| `login_confirmation_required` | conferma manuale di accesso richiesta; nessun invio automatico |
| `other` | runtime o autorizzazione revocati, tempo insufficiente, origine della risposta cambiata, altro rifiuto locale |

Le credenziali rifiutate prima dell'invio restano `RouterAuthError`. Dopo la prima richiesta di invio ogni errore è `SendUncertain` o `SendUncertainAuth`.

Nella schermata **Verifica invio SMS**:

- `test_not_started` e varianti: nessun SMS inviato;
- `test_incomplete`: esito non dimostrato, compreso il caso di runtime revocato dopo l'accettazione del router;
- `SendUncertainAuth` e `RouterAuthError` revocano la verifica e avviano la riautenticazione;
- il modulo confermato è consumato: un secondo invio dalla stessa schermata viene rifiutato.

La conferma dell'invio manuale nativo usa le stesse categorie (`manual_not_started_*`). La quota non è cambiata: un tentativo prenotato e non iniziato conta ancora.

## `last_outcome` e `review_outcome`

`delivery_status` e la lettura interna dello stato restituiscono:

- `attempt_id`, `attempt_unix`, `last_outcome`: l'ultima riga reale del registro (`reserved` appare come `uncertain`);
- `review_outcome`: `uncertain` se almeno una riga **ancora conservata** è `uncertain` o `reserved`, altrimenti `last_outcome`.

Le anteprime native (verifica e invio manuale) e il campo `previous` di `panel_prepare_send` mostrano `review_outcome`. Alla conferma la coppia (`attempt_id` dell'ultima riga, `review_outcome`) viene confrontata nella stessa transazione che prenota il tentativo. Se differisce, nessuna riga viene inserita o eliminata.

Notify nativo non richiede alcuna conferma e non dipende da `review_outcome`. La quota resta l'unica autorizzazione e nulla viene reinviato automaticamente.

### Limiti

- `review_outcome` conserva il rischio delle righe riservate o incerte anche oltre la scadenza della quota. Alla prenotazione successiva si eliminano soltanto gli esiti risolti fuori quota. Il limite di integrità di 1000 righe resta: un registro saturo di esiti irrisolti richiede verifica e assistenza, senza azzeramento automatico.
- Un valore diverso da `uncertain` non certifica che in passato non ci siano stati esiti incerti, né la consegna. `router_accepted` significa solo accettato dal router.
- La migrazione allo schema v5 mantiene ID, timestamp ed esiti. `clock_hold_seconds` misura solo l’attesa effettiva; `quota_transition_seconds` indica la durata residua della transizione legacy senza bloccare l’invio. Il WebSocket restituisce `clockHoldSeconds` e `quotaTransitionSeconds`.
