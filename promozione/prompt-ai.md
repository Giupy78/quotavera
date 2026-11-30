# Prompt pronti per le AI web (Gemini, Kimi, DeepSeek, claude.ai)

Servono a preparare i testi per X, Telegram e i forum di statistica senza
consumare Claude Code. Si copiano così come sono, si incolla il testo della
pagina dove c'è scritto **[INCOLLA QUI]** e si pubblica il risultato dopo
averlo riletto.

## Come si usano, in tre passi

1. Apra la pagina giusta di quotavera.it (una partita, un articolo, la pagina
   del modello).
2. Selezioni tutto il testo della pagina (**Ctrl+A**, poi **Ctrl+C**) e lo
   incolli al posto di **[INCOLLA QUI]**. Meglio il testo che il link: non
   tutte le AI leggono bene le pagine, e con il testo davanti non possono
   inventare numeri.
3. Incolli anche l'indirizzo della pagina dove c'è scritto **[LINK]**.

**Quale AI per cosa.** Per i testi brevi (X, Telegram) va bene Gemini. Per i
testi lunghi e le pagine intere da incollare vanno meglio Kimi e DeepSeek, che
reggono testi molto lunghi. Il controllo finale (prompt 6) si può fare con una
qualsiasi; claude.ai è la più precisa, ma se il suo abbonamento Claude vale sia
per claude.ai sia per Claude Code, i consumi si sommano: usarla solo per i
controlli.

## Le regole, che sono dentro ogni prompt

Il decreto dignità vieta la pubblicità del gioco con vincita in denaro. Quota
Vera pubblica statistiche, e i testi devono restare statistiche:

- mai inviti a scommettere, mai "giocata", "pronostico sicuro", "quota da
  prendere", "value bet", "bonus", "schedina";
- mai nomi o link di bookmaker, mai le loro quote;
- solo i numeri che ci sono nel testo incollato, nessuno inventato;
- le probabilità del modello si possono citare come **stima statistica**, mai
  come consiglio;
- niente hashtag di scommesse (#scommesse, #betting, #pronostici).

---

## 1. Anteprima di una partita per X (il giorno della partita)

```
Sei un divulgatore di statistica sportiva. Scrivi un thread di 3 post per X
sulla partita descritta nel testo qui sotto. Ogni post al massimo 270
caratteri, in italiano, tono curioso e preciso.

Regole obbligatorie:
- Usa SOLO i numeri presenti nel testo. Se un dato non c'è, non nominarlo.
- È analisi statistica, non un consiglio: niente inviti a scommettere, niente
  parole come "giocata", "pronostico sicuro", "quota da prendere", "value",
  "bonus", "schedina". Niente nomi o quote di bookmaker.
- Le probabilità del modello, se le citi, scrivile come "il modello stima".
- Niente hashtag di scommesse. Al massimo 2 hashtag con i nomi delle squadre
  o del campionato.
- Primo post: il confronto più interessante fra le due squadre (gol, tiri in
  porta, forma). Secondo post: un dato curioso. Terzo post: dove trovare tutti
  i numeri, con questo link: [LINK]

Testo della pagina:
[INCOLLA QUI]
```

## 2. Anteprima di una partita per Telegram

```
Scrivi un messaggio per un canale Telegram di statistica calcistica sulla
partita descritta nel testo qui sotto. Fra 600 e 900 caratteri, in italiano.

Struttura: una riga di titolo con le due squadre, campionato, giorno e ora;
poi 4 punti brevi con i numeri più utili per capire la partita (gol fatti e
subiti, tiri in porta, forma, precedenti); infine una riga "Tutti i numeri:"
seguita da questo link: [LINK]

Regole obbligatorie:
- Usa SOLO i numeri presenti nel testo; non inventare nulla.
- Nessun invito a scommettere, nessun nome o quota di bookmaker, nessuna
  parola come "giocata", "pronostico", "value", "bonus", "schedina".
- Le probabilità del modello, se le citi, come "stima del modello".
- Emoji al massimo 3, niente maiuscolo urlato.

Testo della pagina:
[INCOLLA QUI]
```

## 3. Post per un forum di statistica sportiva

```
Scrivi un post per un forum di statistica sportiva, in italiano, fra 1.200 e
1.800 caratteri, sul tema del testo qui sotto (una partita o un articolo con
i dati).

Tono: discorsivo, da appassionato di numeri che apre una discussione, non da
pubblicità. Spiega un dato, mostra come si legge e dove può ingannare (per
esempio un campione piccolo). Chiudi con una domanda aperta per chi legge.
Metti il link alla fonte una sola volta, alla fine: [LINK]

Regole obbligatorie:
- Usa SOLO i numeri presenti nel testo; non inventare nulla.
- Nessun invito a scommettere, nessun nome o quota di bookmaker, nessuna
  parola come "giocata", "pronostico", "value", "bonus", "schedina".
- Niente toni promozionali ("il miglior sito", "imperdibile").

Testo:
[INCOLLA QUI]
```

Prima di pubblicare in un forum ne legga il regolamento: molti vietano i link
nei primi messaggi, e un post che sembra pubblicità viene cancellato.

## 4. Post settimanale da un articolo con i dati

Gli articoli sono in https://quotavera.it/statistiche/ (minuti dei gol,
capocannonieri, migliori attacchi e difese, cartellini, risultati più
frequenti e gli altri). Quelli della stagione in corso cambiano ogni
settimana.

```
Dal testo qui sotto (un articolo di statistica calcistica) scrivi:
A) un post per X di massimo 270 caratteri con il dato più sorprendente;
B) un messaggio per Telegram di 400-600 caratteri con 3 dati e il link.
In italiano. Link da usare: [LINK]

Regole obbligatorie:
- Usa SOLO i numeri presenti nel testo; non inventare nulla.
- Nessun riferimento alle scommesse o ai bookmaker.
- Al massimo 2 hashtag, mai di scommesse.

Testo dell'articolo:
[INCOLLA QUI]
```

## 5. La pagina "Come calcoliamo la quota vera"

Questo testo poi lo metto io sul sito: me lo passi così com'è.

Incolli il testo di queste tre pagine, una dopo l'altra:
https://quotavera.it/modello/ ("Il modello" nel menu),
https://quotavera.it/quote/ ("Come si leggono") e
https://quotavera.it/cosa-facciamo/ ("Cos'è").

```
Con i testi qui sotto scrivi una pagina divulgativa dal titolo "Come
calcoliamo la quota vera", in italiano, fra 700 e 1.000 parole, per un
lettore che ama il calcio ma non la matematica.

Struttura con titoletti:
1. Cos'è una quota e cosa c'è dentro (il margine del banco).
2. Come si toglie il margine e si arriva alla probabilità "pulita".
3. Cosa fa il nostro modello: da dove prende i dati e cosa stima.
4. Perché a volte il modello e il mercato non sono d'accordo.
5. Cosa questi numeri NON sono: non sono consigli né certezze.

Regole obbligatorie:
- Spiega solo ciò che è scritto nei testi; non aggiungere metodi o numeri che
  non ci sono. Se un passaggio non è chiaro nei testi, non inventarlo.
- Esempi numerici solo se presenti nei testi.
- Nessun invito a scommettere, nessun nome di bookmaker.
- Frasi brevi, niente formule, al massimo un esempio di calcolo semplice.
- Restituisci il testo in Markdown.

Testi:
[INCOLLA QUI]
```

## 6. Controllo finale, prima di pubblicare

```
Controlla il testo qui sotto, destinato ai social di un sito di statistiche
calcistiche italiano, rispetto a queste regole (decreto dignità):
1. nessun invito, diretto o indiretto, a scommettere;
2. nessun nome, link o quota di bookmaker;
3. nessuna parola come "giocata", "pronostico sicuro", "value", "bonus",
   "schedina", "quota da prendere";
4. nessun numero che non compaia nel TESTO FONTE;
5. nessun tono pubblicitario.
Elenca i problemi trovati e restituisci il testo corretto. Se è tutto a
posto, scrivi solo "OK".

TESTO DA CONTROLLARE:
[INCOLLA QUI IL TESTO PRODOTTO]

TESTO FONTE:
[INCOLLA QUI IL TESTO DELLA PAGINA]
```

---

## Quali partite scegliere

Le partite principali del giorno: quelle di Serie A, le grandi sfide europee e
le partite di coppa delle squadre italiane. Le trova nella pagina "Oggi" del
sito. Meglio poche partite curate che tante scritte in fretta: un post per X
la mattina della partita e uno per Telegram qualche ora prima del fischio
d'inizio.
