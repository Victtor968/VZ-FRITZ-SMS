# Collaudo controllato 0.5.2 · Raspberry Pi 4

**Stato: in corso, 1 gennaio 2027, ore 13:14 CET.** Proprietario Vittorio Zacca, coordinatore Dot. Core 2026.12.4, FRITZ!Box 6850 LTE FRITZ!OS 8.25. Il candidato non è una release stabile. Nessun nuovo agente o costo IA extra per queste verifiche fisiche.

## Provenienza e gate

Sorgente verificato `98055bd03329e72a36e3c94fdb417f9bd5887a5d`, archivio pubblico del commit documentale `786667f519e610b9c40099ea183f1690eecb6b7b`, SHA-256 `99717a014d835b0d8f9baa48b56f70c683da3e26164ad06194ebf3e47e3121d6`. Scaricato come utente anonimo da GitHub; 20 file del componente confrontati byte per byte con l'inventario auditato. [CI](https://github.com/Victtor968/VZ-FRITZ-SMS/actions/runs/53133543448): tre job verdi; 360 test Python, 7 scenari Core, 30 mutanti, 113 scenari JS; 100% di copertura misurata, nessuna esclusione. [Riesame indipendente Claude](evidenze/lab/latch-052/98055bd-claude.md): nessun nuovo P0/P1/P2; condizioni e P3 residui espliciti, verifica statica, non certificazione.

## Installazione e prime verifiche reali

| Controllo | Evidenza | Esito |
|---|---|---|
| Backup prima del cambio | Backup manuale locale confermato dall'UI; 549713920 byte (524,25 MiB), completato 12:48:59. Nessuna copia esterna | PASS |
| Impostazioni preesistenti | Lettura, invio, manuale e cancellazione abilitati; invio non verificato. Prima del riavvio, salvato sola lettura via UI nativa, senza cambiare destinatario o credenziali | PASS |
| Installazione | Verifica hash dei 20 file prima e dopo copia, Core fermato, due DB e due marker conservati in rollback locale, copia verificata, Core riavviato, script `END phase=complete rc=0` | PASS |
| Versione nativa | UI reale: 0.5.2-dev.0, un dispositivo e una entità | PASS |
| Registro e filtri | Chrome sul Raspberry: 85 messaggi, 85 ricevuti, 0 inviati; più recente ricevuto 1 gennaio ore 11:43. Lettura, tutti/ricevuti/inviati, ritorno a tutti. Nessun SMS inviato/cancellato. Comandi mutativi disabilitati | PASS |
| Impostazioni native | Polling OFF; 15/30/60 min disponibili, prudente 1/min, 5/h, 20/24h predefinito, domotica 1/min, 12/h, 30/24h disponibile; nessuna modifica dei profili | PASS |
| Migrazione quota | Schema SQLite 3, quick_check ok per entrambi i registri. Durata hold registrato 86400 s, scadenza stimata 2 gennaio 2027 alle 12:55:06 CET (da riconfermare in runtime, non aggirare) | PASS migrazione; invio da collaudare dopo hold |
| Spook | Baseline e scansione post-riavvio: 111/111, 100%, 101 controlli attivi su 101, niente da sistemare. UI nativa: nessuna riparazione pendente, solo 2 aggiornamenti preesistenti (non installati) | PASS |
| Log Core | Finestra degli ultimi 1000 log, 3 righe VZ SMS (0 errori/critici, 2 avvisi standard custom integration, 1 avviso coerente con quota/migrazione), 17 righe relative a Spook, 0 errori/critici. Contatori aggregati e classificazione, non log pubblicati | PASS per il perimetro osservato |
| iPhone fisico | Il proprietario ha fornito alle 13:14 un riscontro positivo con schermata fisica: filtro Ricevuti selezionato, 85 risultati su 85, data più recente 1 gennaio 11:43, comandi Nuovo SMS e Seleziona disabilitati. Test visivo della lista e filtro Ricevuti; non prova invio, cancellazione o tutti i filtri su iPhone | PASS per il perimetro osservato |
| Polling hardware | OFF. La lettura corrente non dimostra l'effetto sul flag letto/non letto o la consegna di un evento su un nuovo SMS; verifica separata necessaria | IN ATTESA |

Nessun dato privato (mittenti, destinatari, testo, credenziali, certificati, identificativi macchina, backup) pubblicato. Il conteggio 85 è una nuova osservazione reale; non attesta pari identità dei record della precedente prova. Non si presume che un SMS letto manualmente sia nuovo/non letto. Non provocare lockout reali, non aggirare i 24 h, non promuovere la stabile prima del completamento. La prova iPhone fisico è distinta dal rendering Chrome e dai viewport emulati.

## Riscontro del proprietario, 13:14 CET

Vittorio Zacca ha verificato la plancia in uso sul proprio iPhone e ha giudicato positivamente il risultato, confermando il blocco di invio. La schermata mostra testata, ricerca, tre filtri e conteggio leggibili, senza overflow orizzontale osservabile; mostra l ordinamento più recente prima. Il riscontro è dell utente sul dispositivo fisico, non del browser emulato. La foto originale rimane privata perché include testi SMS; non è stata trasferita nel repository. La prova di invio resta successiva al termine della pausa prudenziale.
