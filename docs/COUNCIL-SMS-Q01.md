# Council SMS-Q01 · quote di invio e notifiche domotiche

1 gennaio 2027. Proprietario: Vittorio Zacca. Coordinatore e responsabile: Dot. Baseline pubblica `31f14789fb1655519afe0e1281596c7eea5279ad` (0.5.1 RC1). **Consultazione progettuale conclusa; nessuna modifica al componente, nessuna nuova release autorizzata.**

## Problema e metodo

La limitazione corrente (un tentativo ogni 60 secondi e cinque nell'ora mobile) può impedire notifiche domotiche ravvicinate, ad esempio un allarme seguito da un'interruzione di corrente. Il proprietario ha chiesto inoltre di centralizzare il controllo. Nel LAB sono state sottomesse tre proposte indipendenti, poi svelate e confrontate: 3/3 ricevute, 3/3 riscontri, nessuna obiezione bloccante alla sola direzione progettuale. Codex e Claude hanno letto copie separate del sorgente esportato dal commit indicato, senza metadati Git; Dot ha verificato l'origine. Si tratta di analisi statica e deliberazione, non di prove di invio. Nessun costo extra, utilizzo incluso verificato prima di ciascuna fase.

## Evidenze e contributi

| Partecipante | Riscontro verificabile e proposta |
|---|---|
| Codex · sviluppo | `AttemptBudget._reserve` applica quota atomica SQLite; `RouterClient.send_sms` contiene un secondo limitatore fisso in RAM. Profili d'esempio 1/5/20, 3/12/30, 5/20/50 (per 60 s/1 h/24 h), autorità globale e conteggio di tutti i tentativi; riserva critica solo con autorizzazione verificabile. |
| Claude Code · revisione sicurezza | `_guard_clock` e potatura del ledger oggi sono tarati su un'ora. Il riuso del TOTP in raffica non è verificato sul router; il mock attuale non lo esclude. Configurazione e traduzioni necessitano coerenza. Ha evidenziato la possibile indisponibilità dopo blackout e ha corretto la proposta iniziale sulla priorità: un'entità Notify separata non prova l'identità di un'automazione senza contesto utente. |
| Dot · coordinamento, analisi e deliberazione | Ha verificato localmente il codice: `Runtime.send_manual` e `Runtime.send_sms` convergono sullo stesso `AttemptBudget`; `RouterClient._send_preflight` blocca a 100 record. Ha valutato convergenze e divergenze, deciso la sequenza di lavoro e chiuso il Council per evidenza. |

Entrambi i revisori hanno confermato la raccomandazione nella seconda fase, distinguendo gli aspetti da provare. Non è stato svolto un collaudo funzionale in questa consultazione.

## Decisione tecnica

1. Un'unica politica di quota globale e persistente, applicata atomicamente prima di ogni tentativo, in tutti i percorsi Notify, manuale e verifica. Eliminare la duplicazione delle costanti; mantenere guardie coerenti e non consentire percorsi di produzione privi di prenotazione. Il limitatore volatile non può sostituire il ledger.
2. Profili chiusi e configurabili dall'amministratore, con finestre mobili e tetto giornaliero non disattivabile. Valori da validare rispetto alla SIM: ad esempio 1/5/20 per il prudente, 1/12/30 per la domotica iniziale; un eventuale profilo da 3/60 s solo dopo verifica sperimentale di TOTP e protocollo. Il tetto giornaliero è *una nuova protezione*, non presente oggi; contare tutti i tentativi, anche incerti o non iniziati, per sicurezza. Esporre blocchi e tempi di attesa, senza contenuti SMS o numeri.
3. Migrazione e rollback senza azzeramento implicito. Lo schema attuale conserva un'ora di storico: le 24 ore precedenti sono ignote. Studiare un addebito prudenziale o quarantena e un clock guard conservativo che mantenga i tentativi pre-discontinuità fino alla scadenza della nuova finestra. Non accorciare la protezione; verificare disponibilità dopo blackout. Se le prove falliscono, mantenere la soluzione prudenziale.
4. Rinviare la riserva critica automatizzata finché l'autorizzazione della rotta non sia verificabile, senza parametri di priorità auto-dichiarati. Una riserva non è garanzia di consegna: TOTP, rete, registro pieno e indisponibilità possono bloccare SMS. Per allarmi critici prevedere un canale indipendente.
5. Avvisi di capacità e blocco invariato a 100 record; nessuna cancellazione automatica e nessuna coda con reinvio automatico dopo esito incerto. Deduplicazione opzionale solo dopo valutazione di eventi legittimi e privacy.

## Gate per futura implementazione

Prove vere in Docker: finestre mobili e confini, concorrenza SQLite, tre percorsi condivisi, profilo aggiornato senza reset, migrazione e rollback, clock/reboot e perdita di alimentazione, registro 99/100/101, revoca sotto lock, falsificazione priorità, TOTP rifiutato, incertezza e assenza di retry, sentinelle privacy. Rapporto HA Code Auditor, revisione indipendente, copertura integrale senza esclusioni opportunistiche, CI Linux/macOS, interfaccia renderizzata e prova fisica autorizzata prima di una futura release. Tutti i valori riportati sono ipotesi e non sono configurabili nella 0.5.1 RC1.

Nota editoriale: il limitatore RAM descritto nel referto riguarda la revisione precedente a Q01; la fase Q01 ha consolidato la quota nel ledger persistente.
