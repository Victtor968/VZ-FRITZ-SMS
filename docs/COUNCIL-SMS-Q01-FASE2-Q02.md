# LAB: quota SMS, fase 2 e decisione SMS-Q02

Data: 1 gennaio 2027. Proprietario: Vittorio Zacca. Responsabile e coordinatore: Dot.

**Stato: sviluppo verificato intermedio; non autorizzato per release o produzione.** Il ramo è una fotografia storica della fase 2, non la versione stabile. Il candidato esaminato è `5e48f5af0fde185ced56eea69d586815793ed0d4`, su base fase 1 `6b3178ee945abda9d54973f71b18629ec85879fd`.

## Fase 2: implementazione e gate

Codex ha implementato due profili centralizzati, con il medesimo registro persistente SQLite v3 e prenotazione prima di ogni tentativo, compresi quelli non iniziati o incerti. Prudente (predefinito): 60 secondi, 5/ora, 20/24 ore; Domotica: 60 secondi, 12/ora, 30/24 ore. Finestre mobili; il cambio profilo non azzera lo storico. Migrazione e boot incerto bloccano conservativamente per 24 ore. [Referto individuale Codex](SMS-Q01-FASE2-REFERTO-CODEX.md).

Dot ha verificato il candidato esatto in Docker isolato, Home Assistant Core 2026.12.4, immagine `sha256:c3df3045f5b54ba0d889fe0f584284fb0c0feb249e2cfd93c1908e831d6cbfea`. Nessun router o Raspberry reale coinvolto.

| Verifica | Esito |
|---|---|
| Inventario Python | 325/325 (316 precedenti + 9) |
| Scenari Core | 7/7 |
| Coverage Python istruzioni | 2031/2031, 0 mancanti, 0 escluse |
| Coverage Python rami | 688/688, 0 mancanti, 0 parziali |
| Mutazioni mirate | 13/13 rilevate |
| Browser JavaScript | 100/100, 0 errori |
| Coverage JS | 794/794 linee, 1119/1119 istruzioni, 143/143 funzioni, 881/881 rami |

Il gate non dimostra l'assenza di difetti né un comportamento su hardware. La verifica indipendente statica di Claude Code, separata dal referto Codex, ha dato GO al solo sviluppo, 0 P0, 0 P1, 3 P2, 6 P3: possibile attesa eccessiva dopo blackout e correzione oraria; Notify non disponibile e chiamata saltata; ripristino di backup precedente sullo stesso boot non rilevato dopo restart Core; tentativi falliti che consumano il limite (scelta deliberata). Il revisore non ha eseguito i test o attestato autonomamente l'hash del proprio snapshot; il coordinatore ha validato il sorgente e i gate. Entrambi i referti sono stati acquisiti e riesaminati nel LAB.

## Council SMS-Q02: decisione

Dot, Codex e Claude Code hanno formulato proposte indipendenti e partecipato al secondo riesame. Tre proposte, nessuna obiezione bloccante allo sviluppo. Il Council non ha autorizzato una release.

- Protezione quota: mantenere la quarantena di 24 ore per migrazione/boot ignoto. Durante la quarantena dello stesso boot, mantenere la scadenza monotona nonostante correzioni dell'ora. Rilevare sostituzioni a caldo con riferimento high-water e digest sotto lock. Spiegare il limite del ripristino completo di un backup sullo stesso boot dopo riavvio Core: senza un testimone indipendente non è possibile garantire la rilevazione. Notifica esplicita di blocco e canale alternativo per avvisi critici. Nessun indebolimento di autenticazione, autorizzazioni o limiti.
- Polling: facoltativo e disattivato di default; quando abilitato, intervallo 30 minuti (15/30/60 configurabili). Coordinatore backend con lifecycle, timeout complessivo, priorità operazioni SMS, nessuna sovrapposizione; backoff e arresto per autenticazione/BlockTime. Nessuna rispedizione, cancellazione o conferma TOTP automatica. Prima lettura come baseline senza replay; deduplicazione volatile e soli metadati aggregati senza messaggi, mittenti, identificativi o impronte personali negli eventi, log o Recorder. Comportamento del firmware e carico da verificare separatamente su hardware prima di affermarne la compatibilità.
- Localizzazione e documentazione: cataloghi IT/EN/fallback, nessuna etichetta visibile hardcoded, codici applicativi stabili, parità delle chiavi e placeholder, linee guida ufficiali Home Assistant, prove di rendering reali e pseudolocalizzazione solo di test. Hassfest, regressione e audit indipendente prima di una nuova candidata. Documentazione coerente fra GitHub, pacchetto e sorgente locale.

Questi punti sono criteri di accettazione, non funzionalità già collaudate. L'implementazione Q02 e il successivo gate restano pendenti alla stesura di questo rapporto.

## Contributi effettivi

- Codex: implementazione fase 2, rapporto individuale, prove offline e proposta/deliberazione Q02.
- Claude Code: revisione statica indipendente fase 2, rilievi documentati e proposta/deliberazione Q02.
- Dot: coordinamento e responsabilità, esecuzione dei gate Docker/JS e analisi delle evidenze, decisione del Council e documentazione.

Valutazioni finali a conclusione della nuova versione. Nessun costo extra autorizzato. Test su dati sintetici; nessuna modifica al Raspberry o al router durante questa fase.
