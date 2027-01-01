# Riesame mirato N1, N2, P3-1: `98055bd`

## Verdetto

| Punto | Chiuso |
|---|---|
| **N1** | **Sì** |
| **N2** | **Sì** |
| **P3-1** | **Sì** |

**Nuovi P0/P1/P2: nessuno. GO per LAB e per hardware controllato**, alle condizioni in fondo. Non è un giudizio sul rilascio.

La mia verifica è solo statica: non ho eseguito nulla. `SOURCE/` non è un repository git, quindi non posso confermare lo SHA in modo indipendente. I percorsi senza cartella sono in `SOURCE/custom_components/vz_fritz_sms/`.

## N1: chiuso
- **Latch solo automatico:** il client manuale riceve un callback nullo (`__init__.py:68`), ma conserva la pausa BlockTime (`:66`). Un latch già attivo non viene rimosso da un tentativo manuale fallito.
- **Setup in coda:** `check_block_time` ricontrolla entry e credenziali (`__init__.py:409`). Viene chiamato dopo il lock, prima del GET e subito prima del POST (`router.py:433-436`, `:369`, `:382`). Tra l'ultimo controllo e la richiesta POST non ci sono altre attese.
- **Fixture:** ora chiama la vera `_track_block_time` (`test_coverage_panel.py:63`), quindi la lacuna precedente è coperta.
- **Test:** `test_polling_q02.py:124` verifica un solo POST, nessun latch, configurazione e `verified_send` intatti, Notify disponibile dopo la scadenza. `:152` verifica zero richieste dal setup superato.

## N2: chiuso
- **Percorso guidato:** il blocco a runtime apre la riautenticazione (`__init__.py:60`). L'apertura del flusso non contatta il router.
- **Diagnostica:** espone il solo booleano `login_confirmation_required` e segnala il polling come bloccato (`diagnostics.py:15-16`, `:29`).
- **Test:** `test_polling_q02.py:78-122` verifica un solo flusso reauth anche dopo tentativi ripetuti, il polling sospeso e nessuna nuova richiesta, invio o cancellazione.

## P3-1: chiuso
- Il latch viene controllato sotto lock e prima di `reserve()` (`router.py:652-656`, `:669`).
- Il motivo dedicato è presente in Notify, test, invio manuale e plancia, in entrambe le lingue.
- Due invii ripetuti lasciano invariato lo stato della quota (`test_polling_q02.py:102-107`).

## Evidenze Dot
- **Coerenti con il codice:** 360/360 Python, 30 mutanti eliminati (i 5 nuovi corrispondono al delta), copertura 100%, 113/113 JS, 206 chiavi native, Hassfest con 0 invalidi e i due esempi.
- **Non visibili nell'estratto:** le 194 chiavi UI e l'assenza di avvisi allo spegnimento. I 7 scenari Core compaiono solo come «Executing»; l'esito poggia sulla riga «all exits 0».
- **Correzioni dopo il primo gate:** legittime. `before_login` nella fixture riproduce il valore predefinito e il mock `deny` ora esegue il guard. Nessuna asserzione è stata indebolita.

## Residui P3, non bloccanti
1. **Controllo prima del POST:** è corretto nel codice, ma nessun test cambia le credenziali tra GET e POST. Il test attuale copre solo l'attesa del lock.
2. **Riconfigura già aperta:** per quanto so di Core, non presente nel pacchetto, `async_start_reauth` non apre un secondo flusso se ce n'è già uno di riconfigurazione. Se l'utente lo abbandona, la riautenticazione può non comparire fino al reload. Il latch resta visibile in diagnostica.
3. **Polling dopo un errore manuale:** se un ciclo cade durante la pausa, il poller si ferma fino al reload (`polling.py:80-83`). Letture e Notify possono invece riprendere.
4. **Cancellazione con latch attivo:** non prenota e non contatta il router, ma restituisce il generico `unavailable`, senza indicare la riautenticazione.
5. **Riavvio di Core:** il latch resta volatile, limite già documentato.

Gli altri P3 del referto precedente non sono stati rivalutati, salvo i mutanti sul latch, ora presenti.

## Condizioni per l'hardware
Il comportamento reale di SID e BlockTime resta **non provato**.

1. Iniziare da accesso e lettura con polling spento, poi un solo SMS autorizzato. Cancellazione solo con autorizzazione separata.
2. Non provare credenziali errate e non provocare lockout: la chiusura di N1 e N2 non autorizza questa prova.
3. Se compare il latch, fermarsi, attendere lo sblocco e completare la riautenticazione. Non riavviare Core per aggirarlo.
4. Dopo una riautenticazione, verifica, invio manuale e cancellazione vanno riabilitati esplicitamente.
5. Non usare Notify come unico canale di allarme.
