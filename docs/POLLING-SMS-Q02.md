# Osservazione SMS in arrivo (sviluppo)

Opzione amministrativa disattivata per impostazione iniziale. È necessario
abilitare la lettura. Intervalli 15, 30 (consigliato), 60 minuti. Il coordinator
si attiva con un listener di runtime e non richiede una prima lettura del
registro durante il setup. Il controllo di accesso del setup preesistente resta
in vigore.

Il polling non ricarica la plancia: genera un evento per le automazioni, senza testo o numero. Il registro visibile si aggiorna esclusivamente su richiesta mediante **Carica messaggi / Ricarica**; non occorre lasciare la plancia aperta.

Il ciclo salta il lock I/O occupato o con richieste in coda e cede la priorità
dopo ogni richiesta del ciclo di lettura, effettuando il logout se dispone di SID.
Il budget temporale complessivo è 45 secondi, 30 per lettura e 15 riservati al
logout protetto. L'opzione di sistema HA che disabilita il polling sospende
l'osservazione. Ogni ciclo effettua un login, fino a 96 al giorno a 15 minuti
(48 a 30 minuti, 24 a 60); verificare il possibile effetto sul registro eventi
del router durante il collaudo.
Nessuna prenotazione quota, mutation SMS o conferma TOTP. La prima lettura
stabilisce il riferimento, anche dopo reload. Errori di rete causano backoff
fino a quattro ore e una nuova baseline; autenticazione respinta o BlockTime
arrestano l'osservazione con un warning fisso per arresto. Un BlockTime
ricevuto durante una richiesta di accesso viene conservato nel processo;
per un blocco GET o una risposta POST ambigua, il setup dopo reload resta in attesa senza contattare il router prima della
scadenza e poi verifica una nuova challenge pubblica. Il prossimo controllo
è differito fino a un massimo di 60 minuti per durate numeriche e 15 minuti
per durate mancanti o malformate. Questi limiti regolano solo la rilettura
della challenge: nessuna credenziale viene trasmessa finché il router non
restituisce esplicitamente BlockTime 0 in un unico elemento diretto valido e una challenge PBKDF2 valida. Solo allora la scadenza precedente viene azzerata. Duplicati, elementi annidati o radice errata non autorizzano credenziali. Un valore ancora bloccante rinnova
la pausa; non è necessario riavviare Core.
La diagnosi espone solo codici di arresto (none, retired, block_time, capacity,
auth, system_disabled). La cache HMAC volatile conserva fino a 1000
identità osservate, comprese quelle scomparse dal registro. Alla saturazione
l'osservazione si ferma fino a reload. Le letture oltre capacità restano errori
e causano backoff.

L'evento `vz_fritz_sms_incoming_observed` contiene dati vuoti, al massimo uno
per ciclo. Rileva solo direction incoming verificata, con identità differenziata
dai campi del messaggio e senza flag mutabili di lettura. L'orario dell'evento
può essere visibile agli ascoltatori del bus e conservato nello storico
Recorder. Il contenuto e le impronte non vengono esportati. Un riutilizzo
UID con contenuto e timestamp identici è indistinguibile da un duplicato.

Esempio didattico opzionale: [avviso locale IT](../examples/incoming-observation-demo.yaml) / [EN](../examples/incoming-observation-demo.en.yaml), una sola variante. È disattivato all’avvio e non invia SMS. L’evento vuoto non è una prova autenticata di messaggio nuovo o non letto; non usarlo per comandi ad alto impatto. Se desideri non registrare l’orario di questi eventi, puoi aggiungere `vz_fritz_sms_incoming_observed` alla lista `recorder: exclude: event_types` della configurazione esistente (non sostituirla), verificando prima la configurazione. Non rimuove la cronologia già registrata, non blocca il bus e non esclude notifiche, tracce, altri dati o backup. Consulta [Recorder](https://www.home-assistant.io/integrations/recorder/).
### Politica di arresto del candidato LAB del 1 gennaio 2027

L’arresto del polling per BlockTime, autenticazione o saturazione è definitivo
per quella generazione del runtime. Un controllo manuale riuscito o la scadenza
del timer non fa ripartire il poller. Dopo aver verificato la causa, ricaricare
esplicitamente l’integrazione per ricreare la baseline. La diagnosi descrive
l’arresto della generazione, anche quando il blocco temporaneo del router è
terminato.

Se il POST di autenticazione restituisce un unico SID zero valido e un
BlockTime positivo esplicito, l'accesso non è confermato. Il processo mantiene
un flag volatile di conferma richiesta, oltre alla scadenza BlockTime. Il setup
richiede la riautenticazione e non tenta automaticamente nuove credenziali.
Le richieste dei runtime automatici si fermano prima della challenge anche
dopo la scadenza; Notify diventa non disponibile e il poller si arresta al
successivo ciclo. Soltanto una verifica esplicita di accesso riuscita nel
flusso di riautenticazione o riconfigurazione corrente (o una nuova
configurazione senza altra entry) libera il flag. Resta necessario il GET con
BlockTime 0 e challenge valida. Il flag è in memoria e non sopravvive al
riavvio del processo Core. Questo è un comportamento prudenziale del LAB
da verificare su mock e, separatamente, su hardware autorizzato; non certifica
che la password sia errata.

Non è una garanzia di avviso per ogni SMS, né certifica consegna o stato letto
firmware. La capacità e gli effetti della lettura su FRITZ!Box richiedono
collaudo hardware autorizzato. Esperimenti futuri sul 6850: ricevere un SMS
nuovo senza leggerlo, confrontare status e direzione prima e dopo apertura nel
pannello nativo e verificare se smsList modifica lo stato letto; inoltre
osservare eventuali risposte SID/BlockTime che si producono naturalmente, o
simularle nel LAB, senza provocare un blocco reale. Distinguere il blocco
temporaneo dalla revoca certa. La classificazione prudenziale di un POST con SID zero e BlockTime positivo non permette di inferire la causa del rifiuto. Il comportamento fisico resta da verificare.

## English

Incoming SMS observation is initially off and requires read permission. Background observation emits an automation event without message text or number; it does not automatically refresh the panel. Use **Load messages / Reload** to view the current journal. The panel does not need to be open.
Choose 15, 30 (recommended), or 60 minutes in native settings. Each successful
cycle may emit at most one empty `vz_fritz_sms_incoming_observed` event after
the baseline; event timing may be visible on the bus and retained by Recorder.
The observation skips busy or queued I/O, yields after each read request,
backs off after failures, and stops on auth, BlockTime or cache saturation.
The total deadline is 45 seconds (30 read, 15 protected logout). HA system
polling disable suspends observation. Reload establishes a new baseline;
for a GET block or ambiguous POST response, while a known BlockTime is active, setup defers its authentication check
without requesting the router. The next unauthenticated challenge check is
deferred at most 60 minutes for numeric durations, 15 minutes for malformed
or missing durations. Credentials are sent only after the router explicitly
reports a single valid direct BlockTime 0 and a valid PBKDF2 challenge; only then is the prior deadline cleared. Duplicate, nested or malformed BlockTime elements do not authorize credentials. A continued block renews the wait. Each cycle logs in, up to 96 times daily at 15 minutes. Diagnostics
expose bounded stop reason codes only. No SMS mutation, automatic send or
delivery guarantee. Verify unread/new versus read direction, read side effects,
router login log volume on authorized hardware before enabling real
observation. Observe naturally occurring authentication pauses or simulate
them in the LAB; do not intentionally cause a real lockout.


### Stop policy for the 1 January 2027 LAB candidate

A poller stopped by BlockTime, authentication or cache saturation stays
stopped for that runtime generation, even after a successful manual check or
expiry of the known pause. Inspect the cause and explicitly reload the
integration to establish a new baseline. A diagnostic stop reason describes
the generation that stopped.

When a credential POST returns a single valid zero SID with an explicit
positive BlockTime, access is unconfirmed. The process records a volatile
confirmation-required flag alongside the BlockTime deadline. Automatic setup
requires reauthentication instead of repeating credential POSTs. Automatic
runtime logins stop before fetching a challenge even after the deadline;
Notify becomes unavailable and the poller stops at its next cycle. An
explicit successful access check in the current reauthentication or
reconfiguration flow, or a new configuration without another entry, clears
the flag. A fresh GET with valid BlockTime 0 and PBKDF2 challenge remains
required. The flag is in memory and does not survive a Core process restart.
This precautionary LAB behavior requires mock and separate authorized hardware
verification. The firmware response does not establish that the password is
wrong.


### Optional local notice example

Use the [English package](../examples/incoming-observation-demo.en.yaml) or [Italian package](../examples/incoming-observation-demo.yaml), never both. It starts disabled, uses a fixed-ID local notification, and does not send SMS. The empty event is not authenticated proof of a new/unread message. A narrowly scoped [Recorder exclusion](https://www.home-assistant.io/integrations/recorder/) can be merged into existing `recorder: exclude: event_types` for `vz_fritz_sms_incoming_observed`; it does not erase existing history, block live bus listeners or guarantee absence from traces, notifications or backups. Observe natural authentication responses or simulate in the LAB; never deliberately trigger a real lockout.

Test evidence (1 January 2027, Core 2026.12.4 Docker, network none): `python -m tests.check_incoming_demo_example` exercised both packages independently. Default OFF and unrelated event produced no notice; two empty synthetic events resulted in two local service calls and one fixed-ID notification; disabling again prevented a third notice. No SMS, alarm action or router I/O. This is wiring validation, not hardware polling or delivery.

Il latch del processo viene applicato soltanto a un POST di accesso automatico strutturalmente valido; un errore di credenziali durante il flusso esplicito di configurazione non revoca una configurazione sana. Core apre il flusso di riautenticazione quando una entry attiva è bloccata; la diagnostica espone `login_confirmation_required`. Nessuna nuova prenotazione quota viene effettuata se l’accesso automatico è già sospeso. / The process latch only applies to a structurally valid automatic credential POST. A failed manual reconfiguration does not latch a healthy configuration. Core starts the reauthentication flow for a loaded entry; diagnostics expose a boolean and a blocked automatic send does not reserve a new attempt.
