# Quota SMS: aggiornamento, attesa e ripristino

La quota locale limita gli invii a un tentativo al minuto e cinque nell'ultima ora. Lo schema SQLite v2 registra la continuità monotona del sistema operativo e mantiene gli esiti precedenti, anche al riavvio di Home Assistant o al cambio d'anno. Non è un contatore giornaliero.

## Prima di aggiornare

1. Disabilitare invio, invio manuale e cancellazione. Non eseguire operazioni pendenti.
2. Effettuare e verificare un backup coerente di Home Assistant, dell'integrazione e dei file del registro di quota, incluso l'indicatore di inizializzazione e l'eventuale journal SQLite. Non copiare file SQLite in scrittura.
3. Installare il candidato verificato. Se il registro v1 contiene tentativi, l'invio resta bloccato per un'ora prudenziale misurata dall'orologio monotono. La lettura non richiede tale attesa. La plancia segnala l'attesa; ricaricarla dopo la scadenza. Nessun azzeramento della quota.

## Ripristino

Il codice precedente rifiuta il registro v2: non è una perdita di dati. Non cancellare, ricreare o modificare la versione del database, né il marker di inizializzazione. Conservare una copia coerente del registro v2 con i nuovi tentativi. Una procedura di rollback mantiene l'invio disabilitato; ripristinare insieme codice e dati da un backup coerente soltanto dopo aver stabilito il momento dell'ultimo possibile tentativo e attendere almeno un'intera ora senza invii prima di considerare una riabilitazione. In alternativa tornare al codice v2 lasciando intatta la quota. Un esito incerto richiede il controllo del registro autorevole; nessun reinvio automatico.

## Evidenza LAB

In Core 2026.12.4 isolato, su dati sintetici: creazione di un tentativo con codice 0.5.0 originale, migrazione al nuovo schema e attesa di 60 minuti, rifiuto delle operazioni di quota dal vecchio codice sul database v2 con impronte dei file invariate, backup v1 ancora leggibile. I test attraversano inoltre il capodanno senza azzerare né il limite al minuto né quello nell'ora. Il test di cambio identità di avvio fallisce quando viene rimosso il controllo nel sorgente, e passa nel candidato. Non sono prove su un FRITZ!Box reale.

Aggiornamento del 1 gennaio 2027: la migrazione con tre tentativi storici e l’attesa naturale di 60 minuti sono state osservate anche sul Raspberry reale. Dopo la scadenza, i tre nuovi invii autorizzati e i ledger integri sono stati documentati nel [rapporto LAB](RAPPORTO-LAB.md).
