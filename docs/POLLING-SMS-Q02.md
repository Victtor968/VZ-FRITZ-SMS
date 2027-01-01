# Osservazione SMS in arrivo (sviluppo)

Opzione amministrativa disattivata per impostazione iniziale. È necessario
abilitare la lettura. Intervalli 15, 30 (consigliato), 60 minuti. Il coordinator
si attiva con un listener di runtime e non richiede una prima lettura del
registro durante il setup. Il controllo di accesso del setup preesistente resta
in vigore.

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
il setup dopo reload resta in attesa senza contattare il router prima della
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
Non è una garanzia di avviso per ogni SMS, né certifica consegna o stato letto
firmware. La capacità e gli effetti della lettura su FRITZ!Box richiedono
collaudo hardware autorizzato. Esperimenti futuri sul 6850: ricevere un SMS
nuovo senza leggerlo, confrontare status e direzione prima e dopo apertura nel
pannello nativo e verificare se smsList modifica lo stato letto; inoltre
verificare la risposta SID/BlockTime a credenziali errate, distinguendo il
blocco temporaneo dalla revoca certa. Nessuna inferenza aggiuntiva di direzione
o autenticazione è introdotta senza tali prove.

## English

Incoming SMS observation is initially off and requires read permission.
Choose 15, 30 (recommended), or 60 minutes in native settings. Each successful
cycle may emit at most one empty `vz_fritz_sms_incoming_observed` event after
the baseline; event timing may be visible on the bus and retained by Recorder.
The observation skips busy or queued I/O, yields after each read request,
backs off after failures, and stops on auth, BlockTime or cache saturation.
The total deadline is 45 seconds (30 read, 15 protected logout). HA system
polling disable suspends observation. Reload establishes a new baseline;
while a known BlockTime is active, setup defers its authentication check
without requesting the router. The next unauthenticated challenge check is
deferred at most 60 minutes for numeric durations, 15 minutes for malformed
or missing durations. Credentials are sent only after the router explicitly
reports a single valid direct BlockTime 0 and a valid PBKDF2 challenge; only then is the prior deadline cleared. Duplicate, nested or malformed BlockTime elements do not authorize credentials. A continued block renews the wait. Each cycle logs in, up to 96 times daily at 15 minutes. Diagnostics
expose bounded stop reason codes only. No SMS mutation, automatic send or
delivery guarantee. Verify unread/new versus read direction, read side effects,
router login log volume and invalid credentials with BlockTime on authorized
hardware before enabling real observation.
