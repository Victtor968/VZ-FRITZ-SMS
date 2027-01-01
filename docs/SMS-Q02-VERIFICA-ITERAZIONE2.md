# SMS-Q02 — verifica seconda iterazione

1 gennaio 2027, proprietario Vittorio Zacca, coordinatore Dot. **Sviluppo LAB, non release.** Il candidato esaminato alla fine di questa fase è `73731745e75dae615ba02c600ab696dcd4eb3974`, base primo gate respinto `2fa22fd36b69cb14d2e7e09499552795605a5607`.

## Sequenza verificabile

1. Codex ha consegnato `651b209ecbdc6adea13386fe23dbd9bc230d1134`, [referto individuale](SMS-Q02-ITERAZIONE2-REFERTO-CODEX.md), con lineage condivisa, prove di concorrenza, restore in vero processo separato, priorità polling, diagnostica e protezioni. Primo gate Dot: 3 errori di fixture dovuti alla nuova firma del guard di accesso; Hassfest ha respinto il pin della dipendenza gestita da Core. Consegna formalmente respinta, nonostante il contributo significativo.
2. Dot ha corretto le sole firme dei tre mock senza togliere asserzioni e ripristinato il requisito minimo pyotp indicato da Hassfest; la CI continua a verificare la versione esatta 2.10.0. Commit `93b632e2257ea8fa349b2e4476339d0807a156e1`: 344/344, 7 scenari Core, 19 mutazioni, 0 istruzioni mancanti e un ramo parziale. Hassfest verde. Dieci round indipendenti di due prove di concorrenza reale con TLS mock, inclusi vincitori forzati, tutti superati.
3. Claude Code ha effettuato il riesame statico indipendente del commit precedente, confermando il P1 witness risolto, e il P1 copertura residua. Il P2 nuovo era un BlockTime malformato che poteva impedire il recupero finché Core non fosse riavviato, anche con polling spento. Due ulteriori P2 hardware, non lettura/direzione e password/BlockTime, restano da verificare fisicamente. Il referto è stato accettato come evidenza di revisione, non come GO di release.
4. Dot ha aggiunto una prova Core autentica del fallimento di registrazione del listener: la runtime è ritirata, il poller non può interrogare, nessuna mutazione SMS, il reload recupera. Commit `3091c44511eea4f5a0ae51215f7504e2c3b8275a`: 345/345, 7 Core, 19 mutazioni, 100% di istruzioni e rami.
5. Dot ha corretto il P2 disponibilità: dopo il termine locale si può rileggere una challenge pubblica senza credenziali; durate numeriche ricontrollate entro 60 minuti, malformate o mancanti dopo 15 minuti. Le credenziali sono inviate soltanto dopo esplicito BlockTime 0 del router. Questo non è un bypass del blocco. Test con polling spento, valori malformati/mancanti/enormi, nessun accesso prima della scadenza, nessun POST durante il blocco e recupero; mutazione mirata che accetta l'assenza del valore respinta. Commit `7373174`.

## Gate finale verificato da Dot

Docker isolato senza rete esterna, Home Assistant Core 2026.12.4, immagine `sha256:c3df3045f5b54ba0d889fe0f584284fb0c0feb249e2cfd93c1908e831d6cbfea`; pyotp esatto 2.10.0, mock TLS e dati sintetici.

| Verifica | Risultato |
|---|---|
| Python | 346/346, tutti gli ID originari preservati |
| Core | 7/7 |
| Istruzioni | 2323/2323, 0 mancanti, 0 escluse |
| Rami | 752/752, 0 mancanti, 0 parziali |
| Mutazioni | 20/20 rilevate |
| Concorrenza mirata | 10/10 round dei due test, commit `93b632e`, codice ledger invariato nel successore |
| Browser precedente | 100/100, 100% linee/istruzioni/funzioni/rami, codice UI invariato nel Q02 |
| Hassfest | 1 integrazione, 0 invalide, commit `93b632e`, manifest invariato nel successore |

Il riesame indipendente del delta finale e la verifica integrata con la localizzazione sono ancora in corso. Il limite del restore di backup completo dopo riavvio Core è dichiarato; non dimostriamo compatibilità hardware, effetti della lettura sullo stato SMS o liveness del router reale. Nessuna modifica al Raspberry o al router, nessuna release, invio o cancellazione reali. Contributi: Codex sviluppo e test offline; Claude Code due revisioni indipendenti; Dot coordinamento, gate, correzioni mirate e rendicontazione. Valutazioni finali a conclusione del progetto.
