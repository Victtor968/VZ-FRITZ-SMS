<!-- Nota editoriale: nel referto storico sono stati convertiti in riferimenti testuali i link relativi a file e righe dello snapshot 718ff00, non disponibile nel repository pubblico; il contenuto del referto non è stato alterato. -->

# Council VZ FRITZ SMS — Referto individuale Codex

**Riesame indipendente mirato delle correzioni backend R1/R2/R4/R5**

| Parametro | Valore |
|---|---|
| Data | 31 dicembre 2026 |
| Commit verificato | `718ff00a7b08eedf94aed2e549fb55d2ae388072` |
| Baseline | `c8c05e0` |
| Versione integrazione | 0.5.0 LAB |
| Core di riferimento | 2026.12.4 |
| Metodologia | HA Code Auditor, copia `skill-reference` |
| **Verdetto LAB** | **GO con riserva circoscritta** |

## 1. Sintesi del giudizio

Le correzioni backend rappresentano un miglioramento sostanziale rispetto alla baseline. La distinzione degli esiti di invio, la conservazione del rischio residuo e il confronto transazionale delle conferme risultano tecnicamente fondati.

Ho individuato **un nuovo finding di gravità bassa**, riprodotto personalmente mediante esecuzione isolata dei metodi originali estratti dal sorgente.

| Gravità | Nuovi finding verificati |
|---|---:|
| Critica | 0 |
| Alta | 0 |
| Media | 0 |
| Bassa | 1 |

Il finding riguarda la comunicazione della saturazione del registro durante un preflight di invio quando l'amministratore viene revocato nel corso della lettura. Il blocco dell'invio rimane efficace.

---

## 2. Riesame delle correzioni

| Area | Giudizio circoscritto |
|---|---|
| `JournalCapacityError` | Correzione verificata |
| Revoca post-lettura del registro | Correzione verificata |
| Distinzione pre/post POST | Corretta nell'implementazione esaminata |
| Categorie diagnostiche locali | Adeguate, con finding C01 |
| Proiezione `review_outcome` | Verificata anche con SQLite in memoria |
| Confronto transazionale | Corretto per analisi statica |
| Notify | Semantica operativa preservata |
| Retention | Coerente con il contratto documentato |

### 2.1 Capacità del registro e autorizzazione

In router.py (`custom_components/vz_fritz_sms/router.py:144`), `journal_fields()` distingue correttamente:

- Registro valido fino a 100 messaggi.
- Registro oltre 100 messaggi.
- Formato malformato.

Il controllo della dimensione precede l'elaborazione delle singole righe. Non vengono prodotti snapshot parziali.

Particolarmente corretta è la gestione in RouterClient.read_journal (`custom_components/vz_fritz_sms/router.py:362`). L'eccezione di capacità viene trattenuta fino al completamento del logout e alla nuova verifica dell'autorizzazione.

Ho riprodotto personalmente il seguente comportamento con dati sintetici.

| Messaggi | Attore autorizzato | Attore revocato durante la lettura |
|---:|---|---|
| 99 | Lettura riuscita | `RouterError` |
| 100 | Lettura riuscita | `RouterError` |
| 101 | `JournalCapacityError` | `RouterError` |

**Esito:** correzione efficace sul percorso di lettura esaminato.

### 2.2 Distinzione fra invio non iniziato ed esito incerto

In router.py (`custom_components/vz_fritz_sms/router.py:511`), la variabile `sent_request` definisce un confine conservativo prima del primo POST `smsSendMsg`.

La gestione osservata nel codice rispetta queste condizioni.

- Errore di connessione precedente all'invio classificato come preflight.
- Registro pieno, illeggibile o indisponibile classificato separatamente.
- Autenticazione esplicitamente rifiutata prima dell'invio mantiene la propria tipologia.
- Dopo il primo POST, gli errori ordinari producono `SendUncertain`.
- Il rifiuto esplicito del secondo fattore dopo il POST produce `SendUncertainAuth`.
- Il fallimento del salvataggio locale dopo l'accettazione produce un esito incerto.

In config_flow.py (`custom_components/vz_fritz_sms/config_flow.py:520`), la conferma viene consumata prima dell'attesa asincrona. Anche la revoca del runtime successiva all'accettazione del router viene gestita conservativamente mediante `test_incomplete`.

**Giudizio:** la correzione riduce concretamente il rischio di indurre un reinvio erroneo.

### 2.3 Categorie diagnostiche sicure

Le categorie introdotte sono locali e riconoscibili.

`connection`, `journal_full`, `journal_unavailable`, `journal_unreadable`, `clock_hold`, `quota`, `quota_store`, `previous_changed`, `other`.

La traduzione attraverso `not_started_key()` usa `reason`. I call site esaminati assegnano valori locali espliciti. Non ho individuato un percorso attraverso cui una risposta del router possa alimentare direttamente la chiave di traduzione.

L'insieme `PREFLIGHT_REASONS` costituisce attualmente un inventario delle categorie. Il costruttore non ne impone l'appartenenza. Questo è un limite di robustezza interna, senza un percorso di sfruttamento dimostrato nel perimetro esaminato.

### 2.4 Proiezione del rischio e confronto transazionale

La query `_LATEST` in budget.py (`custom_components/vz_fritz_sms/budget.py:43`) acquisisce mediante una singola istruzione SQLite sia l'ultima riga sia l'esistenza di tentativi irrisolti ancora conservati.

Ho eseguito la query originale e `_outcomes()` su SQLite in memoria.

| Sequenza accumulata | `last_outcome` | `review_outcome` |
|---|---|---|
| Incerto | `uncertain` | `uncertain` |
| Successivo non iniziato | `not_started` | `uncertain` |
| Successivo accettato | `router_accepted` | `uncertain` |
| Rimozione della precedente riga incerta | `router_accepted` | `router_accepted` |

In AttemptBudget._reserve (`custom_components/vz_fritz_sms/budget.py:265`), il confronto della coppia `(attempt_id, review_outcome)` avviene dopo `BEGIN IMMEDIATE` e prima della potatura e dell'inserimento.

Questo rende coerente il controllo della conferma con la prenotazione durevole. Anche le anteprime native e WebSocket utilizzano la nuova proiezione.

**Giudizio:** soluzione architetturalmente corretta e proporzionata.

### 2.5 Notify e retention

`notify.py` conserva il percorso originario. L'invio Notify continua a utilizzare la prenotazione senza una coppia di conferma preventiva, rispettando quota e autorizzazioni.

La retention continua a operare durante la prenotazione secondo le regole SQLite preesistenti. Il rischio irrisolto rimane visibile finché la relativa riga è conservata. Il limite è esplicitato nel contratto backend (`docs/CONTRATTO-BACKEND-ESITI-SMS.md`).

La query aggiuntiva non introduce nuovi campi persistenti, migrazioni o scritture periodiche. Restano le scritture già previste per prenotazione, regolazione della quota e registrazione dell'esito. L'impatto fisico sullo storage Raspberry e sul Recorder non è stato misurato personalmente.

---

## 3. Nuovo finding verificato

### C01 — Diagnostica della saturazione dopo revoca durante il preflight

**Gravità:** bassa
**Evidenza:** riproduzione personale in memoria
**Priorità:** P1, prima del passaggio a Raspberry

**Posizione:** RouterClient._send_preflight (`custom_components/vz_fritz_sms/router.py:491`).

Il metodo controlla l'autorizzazione prima della lettura del registro. Se riceve almeno 100 messaggi, solleva immediatamente `SendPreflightError` con categoria `journal_full`.

Questa eccezione impedisce di raggiungere il successivo `_permit()` previsto prima del POST di invio.

Un amministratore revocato mentre attende la risposta della lettura può pertanto ricevere la nuova diagnostica specifica della saturazione nella schermata di verifica.

#### Riproduzione

Ho eseguito i metodi originali `_send_preflight()` e `send_sms()`, estratti tramite AST, con trasporto, autorizzazione e persistenza simulati.

La revoca è stata determinata durante la risposta sintetica a `smsList`.

| Messaggi | Categoria ottenuta dopo revoca | Richieste di invio | Esito registrato nel simulatore |
|---:|---|---:|---|
| 99 | `other` | 0 | `not_started` |
| 100 | `journal_full` | 0 | `not_started` |
| 101 | `journal_full` | 0 | `not_started` |

Ho inoltre verificato la trasformazione della categoria in `test_not_started_journal_full` attraverso la funzione originale `not_started_key()`.

#### Impatto

La nuova diagnostica nativa consente di distinguere lo stato di saturazione del registro dopo la perdita dell'autorizzazione.

L'informazione esposta è limitata al raggiungimento della soglia. Nessun testo SMS, destinatario, invio o cancellazione viene prodotto nel caso riprodotto.

Il percorso di lettura ordinaria gestisce già correttamente questo confine di autorizzazione.

#### Correzione e criterio di accettazione

Estendere al preflight il principio di nuova verifica dell'attore prima di comunicare diagnostiche dipendenti dal registro appena letto.

Il test di regressione dovrebbe revocare l'amministratore durante `smsList` e verificare:

- Risposta generica indipendente dal numero di messaggi.
- Zero POST `smsSendMsg`.
- Zero SMS prodotti e zero cancellazioni.
- Esito durevole coerente con `not_started`.
- Controllo positivo con amministratore ancora autorizzato e categoria `journal_full`.

Il finding è confermato a livello dei metodi backend. La riproduzione attraverso HTTP Options di Core resta da eseguire.

---

## 4. Qualità e sensibilità dei test

Ho riesaminato i 28 scenari aggiunti in test_council_r1_r5.py (`tests/test_council_r1_r5.py`), oltre al nuovo script check_verify_preflight_runtime.py (`tests/check_verify_preflight_runtime.py`).

### Asserzioni significative

| Scenario | Evidenza richiesta dal test |
|---|---|
| Registro oltre capacità | Codice preciso, nessun risultato contenente dati, sessione eliminata |
| Revoca durante lettura | Errore generico e operazioni mutative assenti |
| Crescita del registro dopo preparazione | Cancellazioni e invii bloccati, ledger coerente |
| Registro pieno, quota e successivo successo | Rifiuto iniziale seguito da invio sintetico positivo |
| Guasto dopo primo POST | Un solo POST di invio, esito incerto, nessun replay |
| Rifiuto TOTP | Esito incerto e riavvio del percorso di autenticazione |
| Proiezione obsoleta | Rifiuto e uguaglianza delle righe SQLite prima/dopo |
| Proiezione esatta | Prenotazione riuscita |
| Notify | Invio positivo e successivo blocco per quota |
| Retention | Rischio conservato prima della potatura e aggiornato successivamente |

Le asserzioni negative verificano spesso gli effetti collaterali, il numero delle richieste, lo stato durevole e il consumo del consenso. Questa è copertura funzionale significativa.

Anche gli adattamenti ai test preesistenti risultano coerenti con il nuovo campo `review_outcome`. Nel test dell'invio manuale la fixture distingue intenzionalmente `last_outcome` da `review_outcome`, aumentando la capacità di rilevare una regressione.

### Limiti della copertura

- I test sulla revoca durante la lettura coprono il normale percorso del registro. Il finding C01 dimostra una combinazione adiacente assente dalla nuova suite.
- La presenza di tutte le chiavi di traduzione viene controllata, mentre la correttezza semantica delle traduzioni richiede comunque lettura.
- La copertura dei rami misura il passaggio attraverso il codice strumentato. Le combinazioni concorrenti richiedono scenari dedicati.
- I test TLS con router sintetico e Core reale hanno maggiore valore integrativo rispetto ai test che sostituiscono le risposte delle OptionsFlow con mock.

**Giudizio sulla suite:** buono. Sono presenti controlli negativi sostanziali, verifiche dello stato durevole e percorsi positivi capaci di rilevare blocchi indiscriminati.

---

## 5. Provenienza delle evidenze

### Verifiche personalmente eseguite

| Verifica | Risultato |
|---|---|
| Identità del commit Git | Corrispondenza esatta |
| `git diff --check c8c05e0 HEAD` | Superato |
| Compilazione in memoria dei sorgenti backend e dei due nuovi file Python di test | Superata |
| Inventario Python | 307 identificativi distinti |
| Inventario nuova suite Council | 28 scenari |
| Inventario script Core | 7 |
| Riproduzioni sintetiche di capacità e revoca | Eseguite |
| Riproduzione del finding C01 | Confermata |
| Query originale della proiezione su SQLite in memoria | Verificata |

Ambiente locale Python 3.14.3, SQLite 3.53.4. Le riproduzioni hanno utilizzato `python3 -B -I -S -c`, senza importare Home Assistant o effettuare connessioni di rete.

### Gate del coordinatore Dot

Risultati comunicati per il commit integrato:

| Componente | Risultato riportato |
|---|---:|
| Python | 307 superati |
| Core | 7 superati |
| JavaScript | 96 superati |
| Copertura righe e rami | 100% |
| Skip ed esclusioni | 0 |

Ho verificato staticamente che il nuovo gate Python (`tests/acceptance_unittest.py`) controlli l'inventario completo, il conteggio effettivo, i fallimenti e gli skip. Il gate Docker conserva il requisito del 100% e verifica l'assenza di esclusioni.

**I risultati del coordinatore non costituiscono una seconda esecuzione indipendente da parte mia.**

### Limitazioni

L'accesso al socket Docker è stato negato dalla sandbox. Non ho aggirato la restrizione.

Non ho eseguito la suite completa Python, Core o JavaScript, né misurato personalmente la copertura strumentale. Le verifiche dinamiche personali sono circoscritte alle riproduzioni sintetiche descritte.

Le fonti ufficiali esterne non sono state consultate durante questo riesame, conformemente al perimetro autorizzato.

Nessun file modificato, nessun accesso alla produzione, nessun contatto con GitHub o altri agenti.

---

## 6. Verdetto tecnico finale

| Perimetro | Verdetto |
|---|---|
| Prosecuzione del LAB sul commit esaminato | **GO** |
| Passaggio a Raspberry con funzioni mutative abilitate | **GO subordinato alla chiusura di C01 e alla relativa regressione** |
| Produzione o distribuzione pubblica | **NO-GO in questa fase** |

Le correzioni migliorano effettivamente sicurezza, gestione degli errori e affidabilità delle conferme. Il finding individuato interessa un'informazione diagnostica circoscritta, mentre la protezione contro l'invio dopo revoca rimane efficace nel caso riprodotto.

Non emergono nuovi blocker di gravità alta o critica nel perimetro backend richiesto.

Non attribuisco un nuovo punteggio complessivo all'integrazione, trattandosi di un riesame mirato con evidenza dinamica parziale.

**Giudizio individuale Codex:** candidato adeguato alla prosecuzione del LAB. La correzione di C01 consentirebbe di rendere uniforme il comportamento di autorizzazione post-lettura prima del collaudo Raspberry.

---

*Referto indipendente per Vittorio e Dot, Council VZ FRITZ SMS, 31 dicembre 2026.*
