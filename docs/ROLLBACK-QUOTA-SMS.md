# Quota SMS: aggiornamento, attesa e ripristino

Lo schema SQLite v3 applica due profili chiusi, selezionabili dall’amministratore nelle impostazioni dell’integrazione.

| Profilo | Intervallo minimo | Ora mobile | 24 ore mobili |
|---|---:|---:|---:|
| Prudente (predefinito) | 60 s | 5 | 20 |
| Domotica | 60 s | 12 | 30 |

Tutti i tentativi prenotati contano, inclusi quelli non iniziati e gli esiti incerti. Il tetto assoluto è 30 tentativi nelle 24 ore mobili. Un cambio di profilo, di configurazione o un reload conserva il registro. Un profilo sconosciuto o corrotto blocca gli invii. I limiti possono impedire notifiche legittime e non garantiscono la consegna o la gratuità degli SMS.

## Prima di aggiornare

1. Disabilitare invio, invio manuale e cancellazione. Non eseguire operazioni pendenti. Disabilitare invio revoca la verifica: una successiva riattivazione richiede un test esplicito, potenzialmente a pagamento.
2. Effettuare e verificare un backup coerente di Home Assistant, dell'integrazione e dei file del registro di quota, incluso l'indicatore di inizializzazione e l'eventuale journal SQLite. Non copiare file SQLite in scrittura.
3. Ogni registro preesistente v0/v1/v2, anche vuoto, ha una finestra giornaliera ignota. La migrazione conserva ID ed esiti e avvia 24 ore di quarantena misurate dall’orologio monotono. Una nuova creazione verificata può inviare subito.
4. Anche il riavvio host o una discontinuità dell'orologio impongono 24 ore intere di attesa. Durante una quarantena già attiva, una correzione del wall clock sullo stesso boot conserva la scadenza monotona; un nuovo boot o una regressione monotona ricomincia l’attesa. È la soluzione conservativa adottata per evitare un rebase non dimostrato. Le righe precedenti restano fino al termine della quarantena, quindi possono uscire dalla quota alla successiva prenotazione. Il reload di HA con continuità verificata conserva la scadenza.
5. La lettura non richiede tale attesa. La plancia segnala l’attesa in minuti. Ricaricarla dopo la scadenza.

## Ripristino

Il codice v1/v2 rifiuta il registro v3. Non cancellare, ricreare o modificare la versione del database, né il marker di inizializzazione. Se entrambi spariscono durante l'esecuzione, l'istanza del registro globale si blocca in modo permanente fino al riavvio del processo. Un ripristino di configurazione non azzera il registro.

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

Un ripristino integrale seguito da riavvio Core sullo stesso boot può risultare
indistinguibile dal normale stato persistito. Il test di regressione documenta
esplicitamente questa possibilità in un vero sottoprocesso Python, preservando
file, marker, boot simulato e orologi. Una nuova istanza nel medesimo processo
resta soggetta al testimone.
Serve un testimone indipendente dal backup
per una soluzione completa. Resta obbligatoria la procedura di attesa prudenziale
di almeno 24 ore in caso di ripristino con storico incerto.
