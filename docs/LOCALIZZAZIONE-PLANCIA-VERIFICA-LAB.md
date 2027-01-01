# Localizzazione della plancia — verifica LAB

1 gennaio 2027. Proprietario: Vittorio Zacca; coordinatore: Dot. Candidato `4121c1f8556371483ab9c7be7746adf2a86286b3`. Non release e non installazione fisica.

Codex ha sviluppato 178 chiavi IT e 178 EN, con fallback inglese e cambio lingua a runtime, in copia separata da Q02. [Referto individuale](LOCALIZZAZIONE-PLANCIA-REFERTO-CODEX.md). La prima consegna `034d206ad260e26078e1f99cdd03c53b931af768` aveva 107/108 scenari: il test di iniezione errore durante cleanup della conferma cercava il vecchio titolo tradotto, non attivava il fallimento. Dot ha aggiornato il trigger per usare il codice stabile e verificare il vero testo nel DOM, preservando la prova di sicurezza; nessuna modifica al codice prodotto.

Gate Chromium locale, dati sintetici, 108/108 (100 precedenti + 8 nuovi), zero errori: 848/848 linee, 1198/1198 istruzioni, 168/168 funzioni, 928/928 rami. Nessuna esclusione. Controllo parità chiavi e placeholder, negative controls stringa hardcoded/key mancante/placeholder/titolo, prove di cambio lingua durante la preparazione e conferma, preservazione dei dati e della lease. Matrice render IT, EN, fallback DE, pseudo-locale solo di test, 320/390/1280, chiaro/scuro e font più ampio. Dot ha osservato direttamente le schermate italiane e inglesi di elenco e conferma.

![Registro in inglese, 390 px, sintetico](img/i18n-lab/390-en-register.png)

![Conferma invio in inglese, 320 px, sintetico](img/i18n-lab/320-en-consent.png)

![Registro in italiano, locale it-CH, 390 px, sintetico](img/i18n-lab/390-it-register.png)

Dati completamente sintetici. Il riesame indipendente è in corso. Localizzazione degli errori/servizi nativi HA, contratto WS per i reason code, manuali bilingue, integrazione con Q02, package e test HA renderizzato reale ancora in corso. Nessun iPhone fisico collaudato durante questa fase. Nessun SMS reale, nessuna modifica a Raspberry/router.
