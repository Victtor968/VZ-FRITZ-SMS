# Un esempio pratico: sirena virtuale e notifica SMS

Nel laboratorio, il pulsante **Sirena dimostrativa SMS** rappresenta una entità fittizia, separata da qualsiasi allarme vero. Un'attivazione manuale genera una transizione `off` → `on`; l'automazione Home Assistant invoca una sola volta l'azione nativa `notify.send_message` per l'entità VZ FRITZ SMS già abilitata e verificata. Spegnere la sirena non invia SMS. Non è previsto alcun retry automatico: quota, permessi ed esito del router rimangono controllati dall'integrazione. Tra due invii deve trascorrere almeno un minuto; in caso di blocco consultare la traccia prima di riprovare.

## Riprodurre il flusso

1. Nel LAB impostare `sms_target` nel package sul singolo ID Notify verificato dell’integrazione. Il valore distribuito è vuoto. Dopo il caricamento attivare **Abilita invio SMS dimostrativo**, che torna spento a ogni avvio. Aprire Info e demo nella plancia e usare la sirena; l’interruttore separato di abilitazione è disponibile nelle entità HA del package. Gli utenti con permesso di controllo degli helper e dell’entità Notify possono consumare quota: non attivare il package in un ambiente condiviso senza valutare i permessi reali.
2. Attivare la sirena virtuale. L'automazione si attiva e richiama Notify; solo il router sintetico riceve la richiesta.
3. Consultare il registro e la traccia dell'automazione; uno stato della sirena ON non dimostra l'invio. L'accettazione del router non dimostra consegna al telefono.
4. Disattivare la sirena. Non parte un secondo messaggio.

## Adattare l'esempio

Il file [alarm-demo.yaml](../examples/alarm-demo.yaml) è un esempio opzionale di package Home Assistant. Può essere copiato e adattato sostituendo l'entità Notify con quella della propria integrazione. Non è installato automaticamente in produzione e non va collegato all'allarme reale senza una verifica della propria configurazione. Prima di attivare l'invio su un router reale, verificare destinatario autorizzato, quota, costi e consenso dell'amministratore. Non usare dati sensibili o segreti nel testo: le automazioni e i servizi nativi di Home Assistant possono registrarli nelle proprie tracce.

## SMS-Q02

Anche un tentativo fallito prima del login consuma quota. Router spento,
tentativi ripetuti o chiamate Notify autorizzate possono esaurire la quota
comune (Prudente 5/ora e 20/24h; Domotica 12/ora e 30/24h).
Una notifica non disponibile può essere saltata dal dispatcher Core.
Prevedere un canale indipendente con controllo dello stato, come illustrato
in [Disponibilità Notify](NOTIFY-DISPONIBILITA-QUOTA.md).

Per le etichette inglesi usa [alarm-demo.en.yaml](../examples/alarm-demo.en.yaml). Installa una sola variante. Se non hai già abilitato i package, crea la directory packages sotto la configurazione HA e aggiungi (dentro la sezione homeassistant già esistente, se presente):

```yaml
homeassistant:
  packages: !include_dir_named packages
```

Copia il file scelto nella directory, verifica configurazione e riavvia Core.
