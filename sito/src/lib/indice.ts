/**
 * Quali pagine partita chiediamo a Google di tenere nell'indice.
 *
 * Deciso il 16 dicembre 2026, con i numeri davanti. Da settembre le pagine
 * partita di questi sette campionati — 1.243, piu' di un quarto del sito —
 * hanno avuto in tutto 31 impressioni e nessun clic; quelle della Serie A, 160,
 * ne hanno avute 214. Intanto Google lasciava fuori dall'indice circa 1.400
 * pagine partita per conto suo, e l'aggiornamento di novembre ha penalizzato i
 * siti fatti di pagine in serie (README, sezione 5b).
 *
 * Le pagine restano sul sito e raggiungibili, con "noindex, follow"; restano
 * nell'indice le pagine del campionato e delle squadre. Per rimettere un
 * campionato nell'indice basta toglierlo da questo elenco: la pagina partita e
 * la sitemap leggono entrambe da qui, quindi non possono dirsi il contrario.
 */
export const CAMPIONATI_FUORI_INDICE = new Set([
  'national-league',
  'league-one',
  'league-two',
  'laliga-2',
  'championship-scozia',
  'league-one-scozia',
  'league-two-scozia',
]);

/** Una partita va nell'indice se il suo campionato ci va e se ha qualcosa da
 *  dire: quelle con la data passata e senza risultato no. */
export const partitaNellIndice = (p: { campionato: string; senza_risultato?: boolean }) =>
  !CAMPIONATI_FUORI_INDICE.has(p.campionato) && !p.senza_risultato;
