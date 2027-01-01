# Domande frequenti

[English](en/FAQ.md) · [Manuale](Manuale.md) · [Installazione](INSTALL-GITHUB.md)

| Sintomo | Azione |
|---|---|
| Router non raggiungibile | Controlla IP LAN, certificato verificato, account dedicato e TOTP. Nessun fallback HTTP. |
| IP e certificato cambiati | Riconfigura un solo dato alla volta. Se impossibile, segui [riconfigurazione](Manuale.md#8-riconfigurazione-e-lingua). |
| Plancia non aggiornata | Attendi avvio completo HA, ricarica browser e cache; verifica tutti i file della stessa versione. |
| Notify indisponibile | Controlla consensi e verifica invio, quota e `vz_fritz_sms.delivery_status`. |
| Esito incerto | Verifica registro e telefono, non ritentare automaticamente. |
| Registro pieno | A 100, invio bloccato; oltre 100 usa il router nativo. Nessuna eliminazione automatica. |
| Riautenticazione | Revoca verifica invio, manuale e cancellazione; test esplicito nuovo per riattivare invio. |
| Quota bloccata | Conserva ledger e marker; attendi scadenza, consulta [rollback](ROLLBACK-QUOTA-SMS.md). |
| Polling attivo ma registro non aggiornato | Comportamento previsto: osservazione in background ed evento per automazioni; premi Carica messaggi / Ricarica per consultare lo stato attuale. |
| Polling senza eventi (sviluppo) | Baseline iniziale, lettura abilitata, intervallo e diagnostica; nessuna garanzia per periodo spento o direzione ignota. |
| SMS di prova in italiano | Corpo fisso del test storico; i dati SMS non sono tradotti. |

Per notifiche vedi [esempio sirena](ESEMPIO-ALLARME-SMS.md) e [Notify](NOTIFY-DISPONIBILITA-QUOTA.md).
