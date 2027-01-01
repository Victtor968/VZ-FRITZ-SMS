# Osservazione SMS in arrivo (sviluppo)

Opzione amministrativa disattivata per impostazione iniziale. È necessario
abilitare la lettura. Intervalli 15, 30 (consigliato), 60 minuti. Il coordinator
si attiva con un listener di runtime e non richiede una prima lettura del
registro durante il setup. Il controllo di accesso del setup preesistente resta
in vigore.

Il ciclo salta il lock I/O occupato o con richieste in coda. Lettura entro
30 secondi e logout protetto entro il timeout di rete esistente di 15 secondi.
Nessuna prenotazione quota, mutation SMS o conferma TOTP. La prima lettura
stabilisce il riferimento, anche dopo reload. Errori di rete causano backoff
fino a quattro ore e una nuova baseline; autenticazione respinta o BlockTime
arrestano l'osservazione. Un BlockTime ricevuto dal polling è rispettato anche
dopo reload nello stesso processo. Il cache HMAC volatile conserva fino a 1000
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
collaudo hardware autorizzato.

## English

Incoming SMS observation is initially off and requires read permission.
Choose 15, 30 (recommended), or 60 minutes in native settings. Each successful
cycle may emit at most one empty `vz_fritz_sms_incoming_observed` event after
the baseline; event timing may be visible on the bus and retained by Recorder.
The observation skips busy I/O, backs off after failures, and stops on auth,
BlockTime or cache saturation. Reload establishes a new baseline. No SMS
mutation, automatic send or delivery guarantee. Hardware effects remain
unverified.
