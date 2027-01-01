# Disponibilità di Notify e attesa prudenziale

[English](en/NOTIFY.md)

## Che cosa significa lo stato

L'entità Notify è **indisponibile** quando l'integrazione sa di non poter inviare: attesa prudenziale dell'orologio in corso, registro quota illeggibile o mancante, profilo quota invalido, invio non verificato o disabilitato, credenziali revocate, conferma manuale dell’accesso richiesta dopo un POST autenticazione con SID zero e BlockTime positivo, configurazione in ricarica. Il latch riguarda soltanto l’accesso automatico: un errore in Riconfigura non sospende permanentemente le credenziali valide già salvate. La pausa temporanea BlockTime rimane rispettata. Se richiesto, completa il flusso di riautenticazione guidato; la diagnostica espone soltanto `login_confirmation_required` come booleano.

**Disponibile** vuol dire soltanto che, all'ultima lettura locale, nessuno di questi blocchi era noto. Non certifica che il router sia raggiungibile né che un SMS verrà consegnato: il timer quota è esclusivamente locale e il router può andare offline tra un tentativo e l'altro.

I limiti ordinari (un tentativo al minuto, 5/ora e 20/24h oppure 12/ora e 30/24h) **non** rendono Notify indisponibile: l'azione risponde con un errore esplicito.

Con schema v5 un riavvio ordinario o una correzione del wall clock conserva la quota. Il tempo non verificato a macchina spenta non libera posti. Una precedente attesa v3 viene convertita in quota dei tentativi conservati e debito virtuale per gli ID mancanti, all’età minima provata. Le attese ereditate senza prova sufficiente restano in vigore. Durante la migrazione da storico solo orario valgono 5/ora e il tetto giornaliero sui tentativi noti per 24 ore di tempo verificato. `quota_transition_seconds` è informativo e non rende Notify indisponibile.

## Attenzione nelle automazioni

Home Assistant **salta senza errore** le entità indisponibili: durante l'attesa `notify.send_message` termina senza eccezione, non contatta il router e non registra tentativi. Il messaggio non viene accodato né recuperato alla scadenza. Se l’entità è disponibile ma la quota è esaurita, l’azione restituisce invece un errore: controlla la traccia dell’automazione. Lo stato `unknown` prima del primo invio Notify non significa indisponibilità.

Per gli avvisi importanti controllare lo stato e prevedere un canale realmente indipendente. L’esempio seguente mostra solo un avviso locale: non garantisce la consegna né sostituisce un canale indipendente. Sostituisci l’ID con quello effettivo della tua entità; un utente HA con permesso di controllo sull’entità può consumare la quota verso il destinatario fisso:

```yaml
- if: "{{ states.notify.sms_fritz_box is none or is_state('notify.sms_fritz_box', 'unavailable') }}"
  then:
    - action: persistent_notification.create
      data:
        message: "SMS non disponibile: avviso non inviato"
  else:
    - action: notify.send_message
      target:
        entity_id: notify.sms_fritz_box
      data:
        message: "Avviso: controllare Home Assistant"
```

## Quando viene aggiornato

| Evento | Effetto |
|---|---|
| Caricamento o ricarica | Lettura prima dell'attivazione |
| Esito di un invio Notify, manuale o di prova, anche fallito | Nuova lettura |
| `vz_fritz_sms.delivery_status` (amministratore, da Strumenti per sviluppatori; non per automazioni) | Nuova lettura |
| Caricamento plancia amministrativa con Notify verificato | Nuova lettura, anche senza invio manuale |
| Fine dell'attesa nota | Un solo timer rilegge il registro; una correzione wall clock sullo stesso boot conserva la scadenza monotona |

Il timer non autorizza invii. `AttemptBudget.reserve()` resta l'unica autorità e ricontrolla tutto a ogni tentativo, anche se lo stato mostrato fosse superato.

Con il registro quota illeggibile un singolo timer locale verifica ogni 15 minuti. Una riparazione verificabile può ripristinare Notify senza accesso al router. Si può anticipare la verifica con `delivery_status`. Una regressione rilevata dal testimone RAM resta bloccata. Le diagnostiche amministrative distinguono `quota_store_blocked`, `quota_clock_blocked` e `quota_hold_clear`. Quest’ultimo non misura la quota residua.

Un salto d'orologio durante il funzionamento non genera eventi: Notify può restare disponibile fino alla lettura successiva. In quel caso il primo invio viene rifiutato con errore e l'entità diventa indisponibile.

## Contratto per la plancia

La lettura amministrativa della plancia osserva la quota anche se l'invio manuale è disabilitato, purché Notify sia abilitato e verificato. `runtime.clock_hold_seconds()` aggiorna anche Notify, con lo stesso contratto (secondi interi oppure `RouterError`) e senza contatto col router per la sola quota. L'invio manuale non viene abilitato da questa lettura; lettura e cancellazione restano indipendenti.
