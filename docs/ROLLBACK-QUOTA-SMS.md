# Quota SMS: aggiornamento, attesa e ripristino

Lo schema SQLite v5 applica due profili chiusi, selezionabili dall’amministratore nelle impostazioni dell’integrazione.

| Profilo | Intervallo minimo | Ora mobile | 24 ore mobili |
|---|---:|---:|---:|
| Prudente (predefinito) | 60 s | 5 | 20 |
| Domotica | 60 s | 12 | 30 |

Tutti i tentativi prenotati contano, inclusi quelli non iniziati e gli esiti incerti. Con storico giornaliero completo il tetto assoluto è 30 tentativi nelle 24 ore mobili. Un cambio di profilo, di configurazione o un reload conserva il registro. Un profilo sconosciuto o corrotto blocca gli invii. I limiti possono impedire notifiche legittime e non garantiscono la consegna o la gratuità degli SMS.

## Prima di aggiornare

1. Sospendere automazioni e operazioni SMS; attendere quelle in corso e fermare Core. In un aggiornamento in-place con configurazione invariata non serve revocare la verifica. Per rollback o quando non è possibile fermare le operazioni, disabilitare invio, manuale e cancellazione; la riattivazione dell’invio richiede un nuovo test esplicito.
2. Effettuare e verificare un backup coerente di Home Assistant, dell'integrazione e dei file del registro di quota, incluso l'indicatore di inizializzazione e l'eventuale journal SQLite. Non copiare file SQLite in scrittura.
3. Un registro v0/v1/v2 ha uno storico giornaliero incompleto. Per 24 ore di tempo monotono verificato valgono 1/min e 5/ora e il tetto giornaliero scelto sui tentativi noti. Il profilo completo subentra automaticamente. L'effettivo totale tra prima e dopo l'aggiornamento può superare il tetto giornaliero selezionato. Se la potatura precedente rende incerta anche l'ora, occorre un'ora senza invii. Un nuovo registro verificato può inviare subito.
4. Il riavvio Core/host e le correzioni dell'orario non impongono una nuova attesa generale. L'età provata dei tentativi è conservata con checkpoint ogni cinque minuti durante l'attività di quota e allo spegnimento ordinato. Il tempo a macchina spenta o non registrato prima di un arresto improvviso non conta. Una precedente attesa v3 viene sostituita dalle normali finestre di quota calcolate sull’età minima dimostrabile delle prenotazioni. Gli ID mancanti (sequenza meno righe conservate) sono contabilizzati separatamente come debito virtuale, con al massimo 30 elementi nel calcolo. Il debito scade con il tempo monotono verificato. La migrazione v4 applica lo stesso trattamento quando i metadati provano il cutoff; altrimenti conserva l’attesa residua; una regressione monotona o un'identità di avvio non verificabile blocca l'invio senza countdown. I timestamp storici e gli esiti irrisolti sono conservati.

5. La lettura non richiede tale attesa. La plancia segnala l’attesa in minuti. Ricaricarla dopo la scadenza.

## Ripristino

I file sono `.storage/vz_fritz_sms_attempts.sqlite3` e `.storage/vz_fritz_sms_delete.sqlite3`, rispettivi `.initialized` ed eventuali `-journal`. Se il registro è mancante, vuoto o corrotto, non esiste sblocco automatico. Arrestare Core, conservare tutti i file e ispezionare solo una copia con `PRAGMA quick_check`; usare assistenza se non è valido.

Il codice v1/v2/v3/v4 rifiuta il registro v5. Non cancellare, ricreare o modificare la versione del database, né il marker di inizializzazione. Se entrambi spariscono durante l'esecuzione, l'istanza del registro globale si blocca in modo permanente fino al riavvio del processo. Un ripristino di configurazione non azzera il registro.

Un backup storico non garantisce il rispetto della quota, perché può omettere tentativi recenti. Il ripristino di codice o dati richiede invio disabilitato, conservazione del registro attuale e verifica dell’ultimo possibile tentativo. Attendere almeno 24 ore intere senza invii prima di considerare una riabilitazione. Un esito incerto richiede il controllo del registro autorevole. Nessun reinvio automatico.

## Evidenza storica LAB (schema v2)

In Core 2026.12.4 isolato, su dati sintetici: creazione di un tentativo con codice 0.5.0 originale, migrazione al nuovo schema e attesa di 60 minuti, rifiuto delle operazioni di quota dal vecchio codice sul database v2 con impronte dei file invariate, backup v1 ancora leggibile. I test attraversano inoltre il capodanno senza azzerare né il limite al minuto né quello nell'ora. Il test di cambio identità di avvio fallisce quando viene rimosso il controllo nel sorgente, e passa nel candidato. Non sono prove su un FRITZ!Box reale.

Aggiornamento del 1 gennaio 2027: la migrazione con tre tentativi storici e l’attesa naturale di 60 minuti sono state osservate anche sul Raspberry reale. Dopo la scadenza, i tre nuovi invii autorizzati e i ledger integri sono stati documentati nel [rapporto LAB](RAPPORTO-LAB.md).


## SMS-Q02 (sviluppo)

Il processo conserva un testimone volatile del ledger, composto dalla sequenza
SQLite e da un digest di righe e guardia orologio. Le istanze sul medesimo
percorso canonico condividono il testimone per tutta la vita del processo Core.
SQLite ordina le transazioni; il testimone pubblica solo gli snapshot prodotti
dal processo, conservando quello precedente durante il commit e ripristinandolo
se il commit fallisce. Il ripristino a caldo o una scrittura esterna incoerente
bloccano le operazioni, anche con file formalmente valido. Il latch resta per
l'istanza che rileva la manomissione. Il digest non viene esportato.

Un ripristino integrale seguito da riavvio Core o host può risultare
indistinguibile dal normale stato persistito. Il test di regressione documenta
esplicitamente questa possibilità in un vero sottoprocesso Python, preservando
file, marker, boot simulato e orologi. Una nuova istanza nel medesimo processo
resta soggetta al testimone.
Serve un testimone indipendente dal backup
per una soluzione completa. Resta obbligatoria la procedura di attesa prudenziale
di almeno 24 ore in caso di ripristino con storico incerto.


## English

SQLite schema v5 supports the Cautious (default) profile, with a minimum
60-second interval, five attempts per rolling hour and 20 per rolling 24-hour
window, and the Home automation profile, with 60 seconds, 12 and 30 respectively.
Every durable reservation counts, including operations that never start and
uncertain outcomes. Profile changes, configuration changes and reloads preserve
the ledger. An unknown profile or invalid ledger blocks sending. Quota does
not certify delivery or prevent SIM charges.

### Upgrade and recovery

1. Pause automations and SMS operations; wait for in-flight work and stop Core. An in-place update preserving configuration does not revoke verification. For rollback or if other operations cannot be prevented, disable sending, manual sending and deletion; re-enabling then requires an explicitly approved test SMS.
2. With writes stopped, back up and verify Home Assistant, the entire component,
   both quota and deletion ledgers, initialization markers and SQLite journals.
   Preserve the current ledger and latest possible attempt. Do not copy
   SQLite files while writes are in progress.
3. Migrating v0/v1/v2 preserves IDs and outcomes. For 24 hours of verified
   elapsed time, the 1/min and 5/hour limits apply alongside the selected
   daily ceiling on known reservations. The actual total across the upgrade
   may exceed the new daily ceiling. Unknown hourly pruning history requires
   one hour without sends. A verified fresh ledger can send immediately.
4. Core/host restart and wall-clock correction preserve proven reservation
   age and do not impose a new blanket hold. Checkpoints run every five
   minutes while quota history is active and at orderly shutdown. Unknown
   downtime and uncheckpointed time earn no credit. An active v3 hold uses quota windows and the proven minimum reservation age for retained attempts and missing IDs (sequence minus retained rows). Missing IDs are stored separately as virtual debt, capped at 30 entries in quota calculations, and expire with verified elapsed time. The v4 migration uses this treatment when the metadata proves the cutoff; otherwise it preserves the remaining hold. A prior v2 safety hold also remains in force. Unverifiable boot identity
   or monotonic regression blocks sending without a countdown. Older v1/v2/v3/v4
   code rejects v5. A coherent backup restoration followed by a Core or host
   restart may be indistinguishable from normal persisted state.
5. For code or data rollback, keep sending disabled and wait at least 24
   hours without sending if recent history is uncertain. Check the
   authoritative router journal before considering re-enabling, especially
   after uncertain outcomes. Never resend automatically. Deleted router SMS
   cannot be recovered from a Home Assistant backup.

Keep the historical LAB evidence above distinct from the current v5 behavior
and from physical router verification. Manual read access does not require the
quota wait. The panel reports the known clock hold in minutes and the
detected rate-limit minimum remaining wait in seconds when available. Refresh
after the wait and check all quota windows before authorizing a new attempt.
