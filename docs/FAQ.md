# Domande frequenti

[English](en/FAQ.md) · [Manuale](Manuale.md) · [Installazione](INSTALL-GITHUB.md)

| Sintomo | Azione |
|---|---|
| Router non raggiungibile | Controlla IP LAN, certificato verificato, account dedicato e TOTP. Nessun fallback HTTP. |
| IP e certificato cambiati | Riconfigura un solo dato alla volta. Se impossibile, segui [riconfigurazione](Manuale.md#8-riconfigurazione-e-lingua). |
| Plancia non aggiornata | Attendi avvio completo HA, ricarica browser e cache; verifica tutti i file della stessa versione. |
| Notify indisponibile | HA può saltare l’azione senza errore e senza SMS. Controlla consensi, verifica e diagnostica; `unknown` non equivale a indisponibile. Usa un altro canale per avvisi importanti. |
| Esito incerto | Verifica registro e telefono, non ritentare automaticamente. |
| Registro pieno | A 100, invio bloccato; oltre 100 usa il router nativo. Nessuna eliminazione automatica. |
| Riconfigura o riautenticazione | Revoca verifica invio, manuale e cancellazione; test esplicito nuovo per riattivare invio. |
| Quota bloccata | Se una finestra di quota è esaurita, attendi il limite effettivo; un registro mancante o corrotto richiede assistenza, non un countdown. Conserva file e marker, consulta [rollback](ROLLBACK-QUOTA-SMS.md). |
| Polling attivo ma registro non aggiornato | Il polling osserva in background ed emette un evento; la plancia si carica all’apertura visibile, poi premi Ricarica per aggiornare il registro. |
| Polling senza eventi (0.5.2) | Baseline iniziale, lettura abilitata, intervallo e diagnostica; nessuna garanzia per periodo spento o direzione ignota. |
| Riavvio o aggiornamento ordinario | La verifica invio resta valida se configurazione e destinatario sono invariati e non c’è un errore di autenticazione; non inviare un nuovo SMS di prova per il solo riavvio. |
| SMS di prova in italiano | Corpo fisso del test storico; i dati SMS non sono tradotti. |

Per notifiche vedi [esempio sirena](ESEMPIO-ALLARME-SMS.md) e [Notify](NOTIFY-DISPONIBILITA-QUOTA.md).
