# COUNCIL VZ FRITZ SMS — Ultimo riesame UI mirato indipendente

**Data:** 31 dicembre 2026 (Europe/Rome)
**Proprietario:** Vittorio Zacca
**Coordinatore:** Dot
**Revisore:** ChatGPT — verifica individuale, senza deleghe
**Commit oggetto del riesame:** `718ff00a7b08eedf94aed2e549fb55d2ae388072`
**Ambiente dichiarato dal coordinatore:** Home Assistant Core 2026.12.4; 18 file verificati; LAB con 100 SMS sintetici.
**URL unico autorizzato:** `http://127.0.0.1:8132/vz-fritz-sms`

## 1. Esito sintetico

**GO — grafica LAB nel perimetro del riesame mirato.**

- 2/2 viewport esaminati direttamente in Chrome: 320 × 568 e 390 × 844 CSS px.
- 0 difetti bloccanti, 0 difetti maggiori; 1 osservazione minore (P3), relativa alla densità temporanea a 320 px dopo annullamento.
- 100 SMS visualizzati inizialmente e 100 SMS visualizzati al termine, dopo ricarica; nessuna azione definitiva di invio o eliminazione eseguita.
- Avviso di capienza presente in lista, filtro, ritorno dal dettaglio/anteprima, dopo annullamento, dopo chiusura della sola notifica di annullamento e alla verifica finale.
- Il precedente riesame 5/5 resta storico: non ripetuto e non conteggiato come nuova evidenza.

Il GO è limitato all'interfaccia osservata nel LAB con questa fixture e non costituisce autorizzazione alla pubblicazione o alla produzione, né certificazione integrale di accessibilità o sicurezza del backend.

## 2. Metodo e provenienza delle evidenze

Ho utilizzato esclusivamente la scheda Chrome collegata al LAB indicato. All'apertura la pagina già esistente mostrava «Connessione persa»; ho ricaricato il medesimo URL e la pagina è tornata utilizzabile. Non ho aperto altri siti, altre schede, produzione o GitHub. Non ho eseguito chiamate API, ispezioni di sorgenti, comandi sul container, modifiche del codice o della configurazione. Il file di questo referto è l'unico nuovo artefatto prodotto.

Ho osservato realmente screenshot della pagina e dei dialoghi, letto l'albero accessibile e misurato i rettangoli del DOM renderizzato e gli stili calcolati dei controlli pertinenti. Ho usato interazioni UI ordinarie: filtro, apertura dettaglio, anteprima, movimento del focus, annullamento, ritorno alla lista, ricarica. Le misure sono in CSS px, arrotondate a un decimale quando necessario. Il tema osservato era scuro; nessuna impostazione di profilo o tema modificata. Il viewport originale (1512 × 805 CSS px) è stato ripristinato; la verifica finale ha restituito lo stesso URL, 1512 × 805 e DPR 2.

Il commit esatto, la versione Core e l'inventario dei 18 file sono dichiarati/verificati da Dot, non da me a livello di hash, distribuzione o filesystem: tali controlli esulavano dal perimetro esclusivamente UI. Il totale dei 100 SMS è invece stato riscontrato personalmente sull'interfaccia e, durante le misure di lista, nel numero di righe renderizzate. Non ho consultato referti di altri agenti.

## 3. Matrice delle prove

| ID | Prova | 320 × 568 | 390 × 844 |
|---|---|---|---|
| T01 | Registro pieno: messaggio esplicito, visibile nella parte superiore | PASS | PASS |
| T02 | Nuovo SMS realmente disabilitato | PASS | PASS |
| T03 | Ignote: nome accessibile comprende etichetta visibile e filtro operativo | PASS | PASS |
| T04 | Apertura di un dettaglio di SMS ricevuto | PASS | PASS |
| T05 | Anteprima di eliminazione di un solo SMS corretto | PASS | PASS |
| T06 | Consenso non selezionato e pulsante finale non abilitato | PASS | PASS |
| T07 | Annullamento senza selezionare il consenso | PASS | PASS |
| T08 | Avviso di capienza conservato dopo l'annullamento, ritornando in cima | PASS | PASS |
| T09 | Assenza di overflow orizzontale nei contenuti verificati | PASS | PASS |
| T10 | Target dei principali comandi operativi e focus verificato | PASS | PASS |
| T11 | Lista nuovamente con 100 righe dopo ritorno dal dettaglio | PASS | PASS |

**Verifica finale trasversale:** dopo il comando «Ricarica» e il ripristino del viewport originale, l'albero accessibile riportava «100 messaggi», «Nuovo SMS» disabilitato, filtro «Ignote · direzione sconosciuta» e stato «Attenzione · registro SMS. 100 messaggi disponibili. Registro pieno (100 SMS). Invio bloccato. Verifica quali SMS puoi eliminare.»

## 4. Registro pieno: gerarchia e dimensioni effettive

L'avviso contiene due livelli testuali:

- «Attenzione · registro SMS»;
- «Registro pieno (100 SMS). Invio bloccato. Verifica quali SMS puoi eliminare.»

La gerarchia è riconoscibile anche senza affidarsi esclusivamente al colore: presenza del titolo, testo esplicito di capienza e spiegazione del blocco. «Nuovo SMS» è un pulsante nativamente disabilitato, con `aria-describedby=register-warning`, collegato al testo di avvertimento. La disabilitazione è osservata, non dedotta soltanto dall'aspetto grigio. Anche «Rispondi» è disabilitato nei due dettagli ricevuti esaminati.

### 4.1 Geometria osservata in lista prima dell'annullamento

| Misura | 320 × 568 | 390 × 844 |
|---|---:|---:|
| Larghezza contenuto principale | 300 | 370 |
| Larghezza documento (`scrollWidth`) | 320 | 390 |
| Overflow orizzontale contenuto principale | 0 | 0 |
| Righe SMS osservate nel DOM della lista | 100 | 100 |
| Rettangolo avviso (x, y, larghezza, altezza) | 10; 164; 300; 90,4 | 10; 114; 370; 90,4 |
| Rettangolo testo avviso | 25; 203,8; 270; 37,7 | 25; 153,8; 340; 37,7 |
| Rettangolo primo SMS (x, y, larghezza, altezza) | 11; 449,3; 298; 108,8 | 11; 399,3; 368; 108,8 |
| Fondo del primo SMS | 558,1 | 508,1 |
| Primo SMS interamente visibile | Sì | Sì |

A 320 px il testo dell'avviso è leggibile su due righe, senza clipping; il primo SMS (fixture «LAB LUNGO») termina a 558,1, lasciando 9,9 px prima del limite inferiore del viewport. A 390 px la gerarchia ha più respiro. La persistenza dell'avviso è intesa come permanenza del contenuto nella pagina quando torna visibile la parte superiore, non come elemento fisso durante ogni scorrimento.

### 4.2 Target dei controlli

| Controllo | 320 × 568 | 390 × 844 |
|---|---:|---:|
| Nuovo SMS (disabilitato) | 147 × 44 | 182 × 44 |
| Ricarica | 145 × 44 | 180 × 44 |
| Campo ricerca | 149,4 × 44 | 219,4 × 44 |
| Cerca | 55,1 × 44 | 55,1 × 44 |
| Azzera | 61,5 × 44 | 61,5 × 44 |
| Seleziona | 99,2 × 44 | 99,2 × 44 |
| Ogni filtro, incluso Ignote | 65 × 44 | 82,5 × 44 |
| Info & demo (320) | 109,9 × 44 | — |

Il campione dei principali controlli e delle azioni di annullamento è conforme al criterio progettuale di 44 × 44 CSS px. Questo non equivale a una misura di tutti gli elementi di Home Assistant o di tutti i possibili stati della pagina.

## 5. Filtro Ignote

A ciascuna risoluzione, il comando con etichetta visibile «Ignote» è stato identificato nell'albero accessibile con nome completo **«Ignote · direzione sconosciuta»**. Il nome accessibile include esattamente il testo visibile, in testa al nome. L'attivazione produceva «1 risultato su 100», con il solo SMS sintetico di direzione sconosciuta e lo stato selezionato del filtro. Il registro risultava ancora pieno e Nuovo SMS ancora disabilitato.

A 320 e 390 px il filtro non introduceva scorrimento orizzontale. In seguito ho riportato il filtro a Tutti.

## 6. Dettaglio ricevuto, anteprima e annullamento

### 6.1 320 × 568

- Aperto il dettaglio del ricevuto sintetico `+39000000001`, testo «Synthetic message».
- Rettangolo del dettaglio: x 10, y 266,4, larghezza 300, altezza 391,8. Lo scorrimento verticale necessario è ordinario; nessun overflow orizzontale nel contenuto principale.
- Azioni misurate: Indietro 95,9 × 44; Rispondi 94,3 × 44 (disabilitato); Rivedi eliminazione 167,1 × 44 (abilitato).
- Aperta esclusivamente l'anteprima tramite «Rivedi eliminazione». Il dialogo mostrava esattamente un messaggio da eliminare, il destinatario/mittente pertinente al dettaglio, spiegazione dell'irreversibilità e istruzione di verifica dell'anteprima.
- Dialogo: x 12, y 12, larghezza 296, altezza 544; clientWidth/scrollWidth 294/294. Contenuto interno: larghezza client/scroll 274/274, altezza 278/279 (differenza di arrotondamento di 1 px). Nessun overflow orizzontale osservato; pulsanti visibili e raggiungibili.
- Dimensioni dei due pulsanti in fondo: Annulla 106,4 × 57; Elimina definitivamente 159,6 × 57. Etichetta di consenso 274 × 61,5; quadratino nativo 20 × 20 dentro l'area dell'etichetta, che offre una superficie più ampia.
- Consenso inizialmente non selezionato, azione finale «Elimina definitivamente» non abilitata (riscontro DOM/accessibilità). Focus iniziale su Annulla.
- Selezionato esclusivamente **Annulla**. Mai attivato il consenso e mai premuto il pulsante definitivo.
- Feedback: «Operazione annullata. Nessuna conferma inviata.» L'avviso di capienza rimane nel contenuto superiore, anche tornando in cima. Ritorno alla lista: 100 righe ancora presenti.
- L'avviso persistente e la notifica temporanea di annullamento coesistono. Ho chiuso soltanto quest'ultima mediante il controllo «Chiudi notifica di annullamento» (58,5 × 44). L'avviso di registro pieno è rimasto e il primo SMS è tornato interamente visibile.

### 6.2 390 × 844

- Aperto il dettaglio di un secondo ricevuto sintetico distinto, `+39000000002`, testo «Promemoria appuntamento dimostrativo.»
- Dettaglio: x 10, y 216,4, larghezza 370, altezza 339,8. Nuovo SMS e Rispondi disabilitati; Rivedi eliminazione abilitato. Avviso a y 114 intatto.
- Aperta l'anteprima per il singolo SMS corretto. Dialogo x 12, y 174,7, larghezza 366, altezza 494,6; clientWidth/scrollWidth 364/364, clientHeight/scrollHeight 493/493. Contenuto interno 341/341 di larghezza, 260/260 di altezza client/scroll.
- Consenso non spuntato. Elimina definitivamente non abilitato. Etichetta di consenso 340,6 × 61,5. Annulla 133,0 × 44; azione finale 199,6 × 44.
- Verificato movimento del focus da Annulla alla regione «Anteprima e informazioni da verificare» con focus visibile. Selezionato esclusivamente Annulla, senza consenso né conferma.
- Feedback di annullamento presente; avviso di registro pieno conservato. Ritorno in cima alla lista: 100 righe, zero overflow orizzontale. Anche con la notifica temporanea, il primo SMS era interamente visibile (y 455,3, fondo 564,1).

### 6.3 Integrità apparente del registro dopo le prove UI

Eseguito il comando UI «Ricarica». Al termine, verificato il viewport originario e lo stato della pagina: «100 messaggi», avviso persistente, Nuovo SMS ancora disabilitato e nome accessibile del filtro Ignote intatto. Il feedback di stato annunciava 100 messaggi disponibili.

Il conteggio UI è un'evidenza della conservazione del totale; non è una verifica byte per byte del registro né una prova diretta di assenza di chiamate backend. Nessuna azione di invio o eliminazione, nemmeno sintetica, è stata volontariamente eseguita.

## 7. Accessibilità, contrasto e leggibilità

### 7.1 Stili calcolati e contrasti

Tema scuro effettivamente osservato. Rapporti calcolati dai colori RGB campionati via stili del DOM, con formula di luminanza relativa sRGB, arrotondati a due decimali; non simulati su immagini o altri temi.

| Elemento | Primo piano RGB | Sfondo RGB | Rapporto |
|---|---|---|---:|
| Titolo avviso, 15 px, peso 650 | 240, 194, 118 | 23, 35, 46 | 9,64:1 |
| Corpo avviso, 13 px | 230, 237, 245 | 23, 35, 46 | 13,52:1 |
| Testo azione disabilitata | 184, 197, 209 | 41, 55, 69 | 6,92:1 |
| Colore focus rispetto al fondo avviso (campione di palette) | 156, 218, 255 | 23, 35, 46 | 10,55:1 |
| Bordo avviso rispetto al fondo esterno | 240, 194, 118 | 16, 24, 32 | 10,81:1 |

Il contrasto dei testi informativi campionati supera 4,5:1. L'azione disabilitata non viene valutata come controllo operabile; il rapporto è riportato per documentarne la leggibilità. Il rapporto del colore focus rispetto al fondo è un confronto cromatico indicativo, non una misurazione di ogni pixel adiacente all'indicatore in tutti gli stati.

### 7.2 Focus e semantica

- A 320 px, Tab dal campo ricerca ha raggiunto Cerca: `:focus-visible` vero, outline solido 3 px RGB(156, 218, 255), offset 2 px; indicatore realmente visibile.
- A 390 px, Tab da Annulla nell'anteprima ha raggiunto la regione nominata «Anteprima e informazioni da verificare»: `:focus-visible` vero, outline 3 px RGB(156, 218, 255), offset −3 px.
- Dialogo con focus iniziale sicuro su Annulla; pulsante definitivo disabilitato, consenso non selezionato, informazione di irreversibilità testuale, aree operative >= 44 px.
- Ignote: nome accessibile completo corrispondente all'etichetta visibile, stato selezionato verificato.
- Avviso con id `register-warning`; Nuovo SMS associato tramite `aria-describedby`. Il contenitore avviso non ha mostrato un proprio ruolo live esplicito, ma il feedback `status` separato riportava l'avviso e il totale. Rispondi risultava disabilitato senza analoga associazione esplicita, mentre l'avviso restava visibile. Questi sono riscontri semantici, non prove di mancato annuncio: non ho usato uno screen reader e non attribuisco un difetto non dimostrato.

## 8. Finding oggettivo

### UI-FULL-01 — P3, non bloccante: densità verticale transitoria dopo annullamento a 320 × 568

**Riproduzione osservata:** registro da 100 SMS, apertura di un ricevuto, anteprima eliminazione, Annulla senza consenso, ritorno in cima alla lista. La notifica di annullamento si somma legittimamente all'avviso persistente di capienza.

**Evidenza:** senza notifica, il primo SMS termina a y 558,1; con notifica temporanea in lista termina a y 614,1 (inizio y 505,3), quindi 46,1 px della prima riga sono oltre il fondo del viewport da 568 px. L'altezza aggiuntiva osservata è 56 px. A 390 × 844 lo stesso stato mantiene il primo SMS interamente visibile (fondo 564,1).

**Impatto:** riduzione temporanea dello spazio utile, non perdita di informazioni. Il messaggio di annullamento resta leggibile, il registro pieno resta evidente, gli elementi restano accessibili con scroll verticale, nessun overflow orizzontale. La chiusura della sola notifica ripristina la visibilità integrale del primo SMS senza rimuovere l'avviso di capienza. P3, nessun blocco al GO mirato. Non è una riapertura del riesame storico 5/5.

Non sono stati osservati altri difetti oggettivi nel perimetro mirato. Non si pretende l'assenza di difetti fuori dai casi provati.

## 9. Limiti e ripristino

- Chrome con viewport controllati; nessun iPhone fisico, Safari iOS, VoiceOver o TalkBack. La riproduzione a 320/390 CSS px non equivale a collaudo hardware o della tastiera virtuale di un dispositivo reale.
- Solo il tema scuro già attivo, nessuna variazione di tema; il riesame corrente non richiedeva ripetizione del precedente collaudo multi-tema.
- Nessun invio, nessuna eliminazione, nessuna accettazione del consenso e nessuna prova distruttiva; nessuna asserzione sui percorsi definitivi lato server.
- Nessuna verifica nuova di codice, commit installato, inventario, API, backend, autorizzazioni server, prestazioni o contenuto integrale dei 100 record. Commit/Core/inventario attribuiti a Dot.
- La connessione inizialmente persa è stata ripristinata ricaricando lo stesso URL; non attribuita al codice del pannello senza prova causale.
- Viewport originario ripristinato e verificato: 1512 × 805 CSS px, DPR 2. Filtro Tutti. Nessun dialogo di eliminazione lasciato aperto. Stato finale osservato: registro pieno, 100 messaggi, Nuovo SMS disabilitato.
- Nessun agente delegato, nessuna sessione aggiuntiva avviata, nessuna pubblicazione. Non ho accesso a una misurazione autonoma del consumo di quota; ho utilizzato la sessione Chrome richiesta e la disponibilità indicata dal coordinatore.

## 10. Decisione finale

**GO — grafica LAB per il commit dichiarato `718ff00a7b08eedf94aed2e549fb55d2ae388072`, limitatamente alle prove mirate e alle condizioni sopra descritte.**

Il registro pieno è segnalato in modo esplicito e conservato nel flusso di anteprima e annullamento. La composizione è bloccata nell'interfaccia, il filtro Ignote è identificabile e operativo, i dialoghi hanno conferma inizialmente disabilitata e consentono un annullamento sicuro. Il conteggio finale osservato resta 100. Il finding P3 è documentato e non invalida il risultato.

La decisione del Council sul rilascio complessivo resta distinta da questo referto individuale e compete al coordinatore e al proprietario.
