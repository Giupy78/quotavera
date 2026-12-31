# Quota Vera — statistiche sportive dai dati veri

Stato al **25 ottobre 2026**. Questo file tiene decisioni, stato e prossimi
passi, come il README di CondoManager. **Va aggiornato quando cambia una
decisione**, non quando cambia un'idea: quello che non è scritto qui, la
sessione dopo non esiste.

---

## 1. Cosa stiamo facendo, e cosa no

Un sito che, ogni giorno, pubblica **le statistiche delle partite in programma
su 22 campionati europei** e lascia che sia il lettore a farsi un'idea.

Non diamo consigli di gioco, e non è prudenza: **il modello non batte il
mercato**, l'abbiamo misurato su migliaia di partite vere contro la quota di
chiusura, e pubblicarne i pronostici come vincenti vorrebbe dire vendere una
cosa che non abbiamo. Quello che abbiamo è un modello **calibrato** — quando
dice 45%, succede il 45% delle volte — e per descrivere una partita serve
esattamente quello.

Le tre cose che diamo e che nessuno dà insieme:

1. **Statistiche che significano qualcosa.** La forma misurata sui tiri in
   porta e non sui risultati; chi segna più di quanto crea; i numeri di casa e
   trasferta tenuti separati.
2. **Il confronto fra mercati.** Quanto si tiene il banco, campionato per
   campionato: impossibile da costruire guardando una lega sola.
3. **Il nostro track record pubblicato**, con la calibrazione e la sconfitta
   contro il mercato scritta a chiare lettere.

### Cosa abbiamo scartato, e perché

**Surebet e valuebet.** Misurate su 13.688 partite vere: le surebet esistono e
valgono fra lo 0 e il 3 per mille, e per raccoglierle servono venti conti gioco
che vengono limitati in settimane. Il valore richiede di battere il mercato, e
non lo battiamo.

**Il pronostico come prodotto.** Stessa ragione: sarebbe l'unica cosa che non
possiamo onestamente offrire.

### Decisioni prese il 27 agosto 2026

| Domanda | Decisione |
|---|---|
| A chi si vende | **A nessuno, per ora.** Progetto personale e vetrina tecnica. La monetizzazione si decide fra sei mesi, con i numeri in mano |
| Quali sport | **Calcio, basket e tennis.** Multi-sport dall'architettura, non come aggiunta successiva |
| Priorità | Alta: viene prima di CondoManager |
| Nome | *Quota Vera* è provvisorio. Il dominio non è registrato |

### Il nodo legale, da riprendere prima di monetizzare

Il decreto dignità vieta la pubblicità di giochi con vincita in denaro.
Finché il sito è gratuito, senza link a bookmaker e senza banner, il problema
non si pone. **Si ripone il giorno in cui si incassa qualcosa**, e le tre vie
praticabili (abbonamento analitico, mercato estero in inglese, vendita dati
B2B) cambiano il sito, non solo il listino. Prima del primo euro: mezz'ora con
un avvocato che si occupi di gioco e pubblicità.

---

## 2. Com'è fatto

Un nucleo che non sa nulla di sport, e uno sport per cartella. Tutti i modelli
espongono `fit(incontri)` e `predict(fixture)`, e restituiscono lo stesso
oggetto `Prediction`: una mappa `mercato -> {esito: probabilità}`. Il sito non
deve sapere di che sport sta parlando.

```
engine/
  core/         tipi, mercato (quote <-> probabilità), metriche
  dati/         catalogo dei campionati, lettore di football-data.co.uk
  statistiche.py  numeri di squadra: forma sui tiri, segna-vs-crea
  sports/
    football/   Dixon-Coles: due Poisson corrette sui punteggi bassi
    basketball/ margine e totale come due normali, ridge sulle forze
    tennis/     Elo per superficie, poi ricorsione dal punto al match
scripts/
  genera_sito.py     scarica, stima, scrive i JSON del sito
  track_record.py    la verifica walk-forward contro la quota di chiusura
  analisi_mercato.py quanto si tiene il banco, su partite vere
  analisi_movimento.py  il mercato impara fra apertura e chiusura?
sito/                Astro statico, 227 pagine
tests/               87 test
```

Il test che vale più di tutti è la **riprova sui parametri noti**: si inventano
delle forze vere, si simula un campionato che le rispetti, si dà al modello solo
i risultati, e si controlla che risalga ai parametri di partenza. Se un modello
non ci riesce sui dati finti, sui dati veri non ha speranza — e vale per tutti e
tre gli sport.

### Perché tre modelli diversi e non uno

Non è pigrizia architetturale: i tre sport hanno strutture statistiche
incompatibili.

- **Calcio**: pochi gol, quindi il risultato esatto conta e la distribuzione
  va tenuta intera. Da una sola matrice escono 1X2, over/under e gol/gol, e
  restano coerenti fra loro per costruzione.
- **Basket**: cento possessi per parte, quindi il margine è normale e la
  matrice non serve a nessuno. Servono invece due modelli separati — forza e
  ritmo — perché rispondono a domande diverse e hanno rumore diverso.
- **Tennis**: il punteggio non è lineare, si può vincere meno punti e vincere
  il match. Bisogna scendere al singolo punto e risalire per ricorsione.

Quello che condividono è tutto il resto: togliere il margine dalle quote,
misurare il valore, dimensionare la puntata, giudicare la calibrazione.

### Le scelte che vale la pena conoscere

**Il margine si toglie con Shin, non dividendo per la somma.** Il margine non
è distribuito uniformemente: sugli esiti improbabili è molto più alto. Toglierlo
male è il modo più comune di convincersi di avere un vantaggio che non c'è.

**Kelly è frazionario e con un tetto.** Kelly pieno è ottimo solo se le
probabilità sono giuste; le nostre sono stimate. Un quarto di Kelly, massimo
il 5% del bankroll.

**Il closing line value conta più del rendimento.** È l'unica misura di
bravura che non dipende da come è finita la partita.

**Le soglie di valore sono tarate sull'errore del modello.** Con tre stagioni
di soli gol l'incertezza su ogni probabilità è di 3-4 punti: chiedere uno
scarto di 3 punti significa giocare il proprio rumore. È il motivo per cui una
soglia bassa fa «trovare valore» nel 90% delle partite — l'errore che rende
inutili quasi tutti i siti del genere.

---

## 3. Come si usa

```bash
.venv\Scripts\python.exe -m pytest -q
```

```bash
.venv\Scripts\python.exe scripts\genera_sito.py
```

Scarica lo storico e il calendario, stima un modello per campionato, calcola le
statistiche e riscrive i JSON che il sito legge. È quello che gira ogni notte.

```bash
.venv\Scripts\python.exe scripts\controlla.py
```

La sentinella: guarda i dati **già pubblicati** e dice se hanno senso. Esce con
1 quando qualcosa non torna, e nel lavoro notturno gira come ultimo passo —
dopo la pubblicazione, non prima.

L'ordine non è un dettaglio. Un dato in ritardo non è una buona ragione per non
pubblicare: il sito con i dati di ieri vale più di nessun sito. La sentinella
serve a far diventare rosso il turno, e quindi a far partire la mail, lasciando
che il sito esca comunque.

#### Perché serviva (20 settembre 2026)

Per tre settimane il sito ha pubblicato la classifica di Serie A con **una
partita giocata**. Nel frattempo: sedici turni notturni su sedici riusciti,
nessuna mail, nessuna pagina rotta, il commit dei dati puntuale ogni notte. Il
processo *riusciva* — rigenerava sempre gli stessi numeri.

Erano due guasti sommati. Il primo nostro: `scarica()` riusava la copia su
disco quando esisteva, e finché `data/grezzi` non era versionata la macchina di
GitHub nasceva vuota e riscaricava tutto, quindi il difetto non si vedeva.
Mettendo i CSV nel repository — cosa necessaria — il file c'è sempre, e la
stagione in corso ha smesso di aggiornarsi. Il secondo di ESPN: ha smesso di
accettare gli intervalli di date (`400`), e siccome i 4xx non si ritentano la
richiesta tornava vuota senza rompere niente. Ora si chiede il mese.

Nessuno dei controlli che avevamo poteva accorgersene, perché guardavano tutti
**se il lavoro era andato a buon fine**. Anche l'avviso in fondo al sito guarda
quando abbiamo girato, non cosa abbiamo prodotto.

La sentinella è stata provata contro i dati rotti di quel giorno prima di
essere messa in produzione: li segnala tutti e due. Vale la pena sapere che il
controllo sulle partite senza risultato da solo *non* sarebbe bastato —
openfootball riempiva i buchi coi suoi dati settimanali — e che a vederlo sono
stati i controlli sulla freschezza delle fonti.

#### Natale 2026: tre turni rossi, nessun guasto nostro

Il 25 sera GitHub ha risposto `503 Backend.max_conn reached` al calendario di
openfootball e il turno è caduto senza pubblicare. Ora `_scarica` ritenta e, se
la fonte resta giù, usa la copia di ieri che sta nel repository (stampando un
avviso); un 404 invece sale, perché è una risposta e non un inciampo.

Il 26, mattina e sera, la sentinella ha gridato «nessuna fonte aggiornata per:
Ligue 1». Era la pausa invernale: niente partite dal 13 dicembre al 2 gennaio.
Prima di dichiarare ferma una fonte, la sentinella ora chiede a ESPN quante
partite c'erano in calendario dal giorno dopo l'ultima che abbiamo fino a ieri
(`espn.partite_in_calendario`): zero vuol dire pausa, ed è solo un avviso. Se
ESPN non risponde, o il campionato non lo copre, nel dubbio resta il guaio.

```bash
.venv\Scripts\python.exe scripts\track_record.py
```

La verifica onesta: cammina in avanti su nove stagioni, ristima il modello ogni
giornata **usando solo il passato**, e lo confronta con la quota di chiusura.
Ci mette una decina di minuti. Gira il lunedì, non ogni notte.

Ci sono anche `analisi_mercato.py` (quanto si tiene il banco, su 13.688 partite
vere) e `analisi_movimento.py` (se il mercato impara fra apertura e chiusura:
sì, e si misura).

---

## 4. Stato

| Pezzo | Stato |
|---|---|
| Nucleo: tipi, mercato, metriche | fatto |
| Calcio: Dixon-Coles | fatto |
| Basket, tennis | fatti — in attesa di una fonte dati vera |
| Lettore football-data.co.uk | fatto |
| Seconda fonte: ESPN | fatto — vedi sotto |
| Statistiche di squadra | fatto |
| **Sito in linea su quotavera.it** | **fatto, 2.685 pagine** |
| **Pagine squadra, 398** | **fatte (25 ottobre)** |
| **Track record contro la chiusura** | **fatto** |
| Pipeline notturna | **gira sola due volte al giorno** |
| Sentinella sui dati pubblicati | fatta — `scripts/controlla.py` |
| Registro degli indirizzi pubblicati | fatto (9 novembre) — `dati/indirizzi.json` |
| Sentinella sul sito pubblicato (`/versione.txt`) | fatta (9 novembre) |
| **Articoli con i dati, 6** | **fatti (12 novembre)** — vedi sotto |
| In totale | 230 test |

### Gli articoli con i dati

In `/statistiche/`, uno per domanda, tutti su **tre stagioni intere** di 22
campionati (23.126 partite) e tutti rigenerati ogni notte da
`engine/fra_campionati.py` → `fra_campionati.json`. Nessun numero è scritto a
mano: ogni frase lo prende dai dati e regge qualunque campionato finisca in
testa.

| Articolo | La domanda | Il dato forte (12 novembre) |
|---|---|---|
| `campionati-con-piu-gol` | dove si segna di più | Bundesliga 3,20 gol, Serie A 19ª |
| `fattore-campo` | quanto conta giocare in casa | LaLiga 2 in testa, Serie A 21ª |
| `primo-tempo-e-rimonte` | chi è avanti all'intervallo vince? | 73%; una rimonta ogni 19 partite |
| `risultati-piu-frequenti` | come finiscono le partite | 1-1 al 12,2%, poi 1-0 e 2-1 |
| `cartellini` | dove si ammonisce di più | ospiti più ammoniti in tutti i 22 |
| `calci-d-angolo-e-tiri` | più angoli vuol dire più gol? | **no**: 2,76 gol con 7 angoli o meno, 2,70 con 14 o più; i tiri in porta invece vanno da 1,39 a 4,15 |
| `minuti-dei-gol` (26 nov) | in che minuto si segna? | 56% dei gol nel secondo tempo, 23% dal 76', uno su 12 nel recupero |
| `capocannonieri-europa` (26 nov) | chi segna di più in Europa | classifica unica di 20 campionati, ogni notte |
| `migliori-attacchi-e-difese` (26 nov) | chi segna e chi subisce di più | gol a partita, squadre con almeno 8 partite |
| `campionati-con-piu-pareggi` (17 dic) | dove si pareggia di più | **Serie B 1ª (32,4%), Serie A 2ª** ma in calo da tre stagioni; le seconde divisioni pareggiano più delle prime; in fondo, chi pareggia di più oggi in Serie A e B |
| `squadre-che-non-prendono-gol` (17 dic) | chi chiude senza subire gol | Serie A e Serie B squadra per squadra, prime 20 in Europa; **chi non prende gol fa 2,48 punti a partita, chi ne prende uno 0,97**; Serie A prima fra i massimi campionati |
| `classifica-punti-attesi` (17 dic) | chi ha più punti di quanti ne dicono i tiri? e serve saperlo? | punti attesi di Serie A, Serie B ed Europa; **la prova su 11 stagioni concluse (2.497 squadre, andata contro ritorno): i punti attesi dell'andata sbagliano il ritorno di 0,28 punti a partita, i punti veri di 0,32; chi è 0,4 punti a partita sopra i tiri cala l'87% delle volte**. Da `engine/punti_attesi.py` → `punti_attesi.json`, rifatta ogni notte dai CSV dal 2015/16 in `data/grezzi/` |
| `quota-salvezza-serie-a` (22 dic) | quanti punti servono per salvarsi in Serie A? | **in media 35,9 (l'ultima salva, 11 stagioni dal 2015/16); con 39 o più non è mai retrocesso nessuno, con 36-37 si sono salvate tutte e 12, con 38 retrocesse 2 su 7**; dopo N giornate (N della stagione in corso) chi è nelle ultime tre si salva una volta su tre; la parte bassa di oggi con i punti che mancano. Da `engine/salvezza.py` → `salvezza.json`: le retrocesse sono le squadre assenti dalla Serie A dell'anno dopo, i punti ricalcolati dai risultati (senza penalizzazioni) |
| `neopromosse` (22 dic) | quante neopromosse si salvano al primo anno? | **in Serie A 15 su 30 tornate subito giù (2016/17-2025/26), solo la Premier fa peggio (16 su 30); LaLiga 33%, Bundesliga 29%, Ligue 1 28%**; ogni anno in Serie A ne è retrocessa almeno una, mai tutte; dove sono oggi le neopromosse di 11 campionati. Da `engine/neopromosse.py` → `neopromosse.json`: neopromossa = assente la stagione prima, retrocessa = assente la stagione dopo; le seconde divisioni entrano quando avranno 5 stagioni |

Gli ultimi tre parlano della **stagione in corso**, non di tre stagioni intere, e
cambiano dopo ogni giornata. `minuti-dei-gol` viene da `engine/minuti.py` →
`minuti.json` (tabellini ESPN, l'unica fonte con il minuto): un campionato entra
solo con almeno il 95% di tabellini completi, quindi le due divisioni scozzesi
minori restano fuori; del tipo di gol si usano solo rigori e autogol, perché
ESPN segna i colpi di testa una volta su tre. I marcatori vengono da
`marcatori()` in `genera_sito.py`; attacchi e difese da `classifiche.json`. I
nomi delle squadre non vanno mai preceduti da un articolo nel testo ("del
Roma"): le frasi sono scritte per non averne bisogno.

Le regole, scritte qui perché la prossima sessione non le riscopra:

- **Uno zero può essere un buco.** Il lettore di football-data mette 0 dove una
  colonna manca. Copertura verificata sui CSV grezzi il 12 novembre: primo
  tempo, tiri, angoli, falli e cartellini al 100% in 21 campionati; la National
  League ha primo tempo e cartellini ma non tiri, angoli e falli. Le partite
  arrivate solo da ESPN non hanno il primo tempo. Ogni misura conta solo le
  partite che hanno quel dato (`_ha_intervallo`, `_ha_cartellini`, `_ha_campo`).
- **I campionati scozzesi minori contano i tiri diversamente** (19 a partita e
  43% di precisione contro 24 e 35%): stanno nelle tabelle ma non nella
  classifica di chi spreca meno, dove sarebbero primi per un artefatto.
- **I numeri cambiano ogni notte, l'italiano deve reggere.** `ilp()` scrive
  "l'11%" e "il 18%", `ilRisultato()` "l'1-1" e "lo 0-0", `chiaro()` "Super
  League greca": stanno in `sito/src/lib/testo.ts`.
- **Un articolo nuovo** va aggiunto in `components/AltriArticoli.astro` (il
  "Leggi anche" in fondo a tutti), in `statistiche/index.astro` e in
  `lib/lastmod.ts`. La pagina di ogni campionato ha già un rimando a ciascuno.

### Il sito

```bash
python scripts/genera_sito.py    # scarica, stima, scrive i JSON
npm --prefix sito run dev        # http://localhost:4321
```

Astro statico, senza JavaScript nel browser. Niente Tailwind: il sistema visivo
sta in `sito/src/styles/global.css` come token CSS.

**Ventidue divisioni in undici paesi** (`engine/dati/catalogo.py`), 2.685
pagine: le partite del giorno, una pagina per campionato con calendario e
statistiche, **la scheda di ogni partita** (2.233, che restano al loro
indirizzo per tutta la stagione), **una pagina per ogni squadra** (398), gli
articoli, il confronto fra mercati, come si leggono le quote, il modello, il
track record.

`scripts/genera_sito.py` è la cerniera: il motore calcola, lo script serializza,
il sito disegna. È quello che il cron chiama a mezzanotte UTC — le 02:00
italiane d'estate — con un secondo giro a mezzogiorno UTC come rete di
sicurezza, perché il cron di GitHub può ritardare di ore.

**L'ultimo passo del turno è `scripts/controlla.py`**, e non è un test: i test
dicono se il programma gira, la sentinella dice se quello che abbiamo appena
pubblicato ha senso. Nasce dal difetto che si è ripetuto più volte — turni che
finivano verdi pubblicando dati fermi. Distingue i **guai** (esce con errore) dagli
**avvisi** (resta verde), perché una sentinella che grida sempre non la guarda
più nessuno.

**L'ultimo controllo della sentinella guarda il sito vero, non il repository.**
Il sito pubblica in `/versione.txt` il commit da cui è stato compilato (lo dà
Cloudflare durante la build), e la sentinella lo confronta con l'ultimo commit di
`main`, aspettando fino a dieci minuti che la build arrivi. Nasce dal 9 novembre
2026: un push con nove rinvii nuovi non ha mai avuto la sua build, e per mezz'ora
quegli indirizzi hanno risposto 404 mentre il repository — e la sentinella, che
guardava solo il file — li davano per fatti. Sito fermo a un commit vecchio è un
guaio; sito che non si riesce a leggere (rete, o Cloudflare che tratta la
macchina di GitHub da robot) è solo un avviso.

**L'anteprima social** (`og:image`) e' un PNG per campionato piu' uno
generale, in `sito/public/sociale*.png`. Si rifanno a mano con `node
scripts/immagine-sociale.mjs`: non dipendono dai risultati, rigenerarle ogni
notte sarebbe lavoro per niente. I social non seguono un SVG, e il font va
preso fra quelli di sistema — sono Georgia e Arial, cioe' i ripieghi che i
token del sito gia' dichiarano dopo Newsreader e Archivo.

**`dati/pronostici/` sta nel repository.** È l'archivio di quello che il modello
diceva *prima* di ogni partita, e serve a due cose: mostrarlo accanto al
risultato sulla scheda, e tenere in piedi la pagina di una partita uscita da
tutte le liste invece di lasciarla diventare un 404.

**`dati/indirizzi.json` è il registro di ogni indirizzo di partita mai
pubblicato**, e cresce soltanto: ogni giro di `genera_sito.py` aggiunge quelli
nuovi e non ne toglie nessuno. Serve perché le pagine sono sparite tre volte,
sempre per una squadra scritta in due modi ("Sheffield Utd" e "Sheffield
United", "Oxford Utd" e "Oxford", "KV Mechelen" e "Mechelen"): uniformato il
nome, cambia l'indirizzo, e quello vecchio diventa un 404 che scopre Google.
L'archivio dei pronostici non bastava come elenco, perché il 6 novembre è stato
ripulito a mano proprio dei doppioni. Ogni indirizzo del registro deve avere la
sua pagina oppure un rinvio in `sito/public/_redirects` che arrivi a una pagina
viva; se no `genera_sito.py` lo stampa e la sentinella lo dichiara guaio, così
parte la mail. Quando la pagina giusta è ovvia — stesso campionato, stessa data,
nome riconosciuto come variante — il messaggio contiene già la riga da copiare
nei rinvii; scriverla resta una decisione di una persona. Ricostruito il 9
novembre da tutte le versioni di `schede.json` dal 1 ottobre: **2.471
indirizzi, 2.458 pagine vive, 13 rinvii, nessuno perso**. Sulle 13 pagine
perse, la proposta automatica coincide con tutti e 13 i rinvii scritti a mano.
Si rifà con `python scripts/ricostruisci_indirizzi.py`.

**Le coppe europee ci sono dal 6 novembre 2026**, in `/coppe/`: Champions, Europa
e Conference League, da ESPN, gratis. Per mesi questo file ha detto che servisse
una fonte a pagamento: era vero prima di ESPN, ed è rimasto scritto per inerzia.
Risultati, classifica, 28 statistiche, formazioni, gol e cartellini. Niente
probabilità, perché il modello stima un campionato alla volta, e niente confronto
fra operatori, perché football-data non le copre. L'archivio è `dati/coppe/` e non
perde mai una partita; gli indirizzi si assegnano una volta sola. Le squadre si
riconoscono dal **codice ESPN**, non dal nome: "AEK Larnaca" assomiglia al nostro
AEK e "Red Star Belgrade" al nostro Red Star. Le statistiche di coppa non entrano
in quelle di campionato. Le coppe nazionali non ci sono: da provare, è lo stesso
endpoint.

### I dati, e quanto costano

| Cosa | Da dove | Costo |
|---|---|---|
| Storico, quote di chiusura e di apertura | football-data.co.uk | gratis |
| Calendario e quote pre-partita | `fixtures.csv`, stessa fonte | gratis |
| Calendario completo di stagione | openfootball | gratis |
| **Risultati del giorno e tabellini** | **ESPN** | **gratis** |
| **Coppe europee** | **ESPN** | **gratis** |
| Quote in tempo reale | serve un'API | 20-30 €/mese |

Trent'anni di risultati, dieci di quote di chiusura, senza una chiave né un
account.

#### Perché è entrato ESPN (31 agosto 2026)

football-data pubblica i risultati **a turno concluso**, e le intestazioni HTTP
dei suoi file dicono quanto: il 31 agosto, di lunedì, i file di Serie A, Premier
e Ligue 1 erano fermi al 24 — una settimana, con un turno intero giocato in
mezzo. Il sito si rigenerava ogni notte e restava giustamente identico, il che
è il modo peggiore di funzionare: sembra rotto proprio mentre non lo è.

ESPN ha un endpoint pubblico senza chiave con i risultati entro pochi minuti dal
fischio. Copre **20 dei nostri 22 campionati** (mancano le due serie scozzesi
minori) e porta in regalo **27 statistiche per squadra** contro le 7 di
football-data: possesso, passaggi, cross, contrasti, intercetti, respinte,
parate.

Tre cose imparate, che non si indovinano:

- **Non si manda uno `User-Agent`.** Qualunque valore, anche quello di un
  browser, fa rispondere `403`. Con quello predefinito di urllib la stessa
  richiesta passa.
- **I nomi delle squadre vanno abbinati con cura.** ESPN dice «Wolverhampton
  Wanderers», football-data dice «Wolves». Togliendo gli orpelli societari si
  arriva al 99%, ma togliere «City» e «Rovers» renderebbe *Bristol City* e
  *Bristol Rovers* lo stesso nome: l'abbinamento accetta solo accoppiate
  **univoche da entrambi i lati**, e chi resta fuori viene saltato. Un
  abbinamento sbagliato non si vede — i gol finiscono nella squadra sbagliata e
  la classifica mente in silenzio.
- **`dati/espn/` sta nel repository.** È la memoria dei tabellini scaricati: la
  macchina di GitHub nasce e muore ogni notte, e senza archivio rifarebbe una
  richiesta per partita su tutta la stagione, ogni volta.
- **Marcatori col minuto negli elenchi dei risultati** (23 dic), nella pagina
  di ogni campionato e di ogni coppa, oltre che nella scheda della partita.
  Li raggruppa `sito/src/lib/reti.ts`; ESPN mette ogni gol dalla parte della
  squadra che lo incassa a favore, autogol compresi (su 3.286 partite i conti
  tornano sempre). Se i gol del tabellino non tornano col punteggio non si
  mostra nessun nome. Restano senza le due divisioni scozzesi minori.

Incrociando le due fonti è saltato fuori un difetto che c'era da sempre:
`fixtures.csv` continua a elencare le partite già giocate finché non le sposta
nei risultati. Il 31 agosto **8 delle 10 partite di Serie A «in programma»
erano già finite**, e il sito ne pubblicava il risultato due sezioni più sotto.
Ora chi è nello storico esce dal calendario, e una partita con data passata non
è «in programma» comunque — regola che serve per i due campionati scozzesi che
ESPN non copre.

### Cosa ha detto la verifica sui dati veri (28 agosto 2026)

Il modello ristimato ogni giornata usando **solo il passato**, confrontato con
la quota di chiusura del Betfair Exchange (o Pinnacle dove manca), su nove
stagioni e undici campionati — **27.474 partite fuori campione**:

| | Modello | Mercato | Scarto |
|---|---|---|---|
| Brier | 0,58543 | **0,56802** | +0,01741 |
| Log-loss | 0,98594 | **0,95723** | +0,02871 |
| Errore di calibrazione | 0,01215 | 0,00993 | |

**Il mercato vince, in tutti e undici i campionati.** La regolarità del
distacco dice che non è rumore: è il risultato.

Non è un difetto da correggere. Battere la quota di chiusura è difficile per i
fondi che ci lavorano a tempo pieno; un modello sui soli gol non ci arriva. Il
modello resta però **calibrato** — errore 0,012, sotto la soglia dei 0,02 — e
per descrivere una partita serve esattamente quello. Sono due asticelle
diverse: per informare serve essere corretti, per guadagnare serve essere
*migliori*.

**È la ragione per cui il sito non dà consigli di gioco, ed è scritta sulla
pagina `/track-record/` perché chiunque possa verificarla invece di crederci.**

---

## 5. Dove siamo con Google (25 ottobre 2026)

I numeri veri, da Search Console, perché la sessione dopo non se li inventi:

| | Valore | Periodo |
|---|---|---|
| Impressioni | 217 | tre mesi |
| Clic | 1 | tre mesi |
| Posizione media | 44,6 | tre mesi |
| Pagine indicizzate | ~1.320 → **1.650** | dal 22 al 27 ottobre |
| Pagine non indicizzate | ~676 → 617 | dal 22 al 27 ottobre |

**Il totale conta meno della forma della curva.** Fino all'11 ottobre le
impressioni erano piatte a zero; dal 13 stanno fra le 15 e le 32 al giorno.
Quasi tutte le 217 sono arrivate negli ultimi dieci giorni. L'inflessione cade
circa tre settimane dopo il 20 settembre, il giorno in cui le schede partita
hanno smesso di sparire dopo il fischio finale: è il tempo che Google impiega a
ripassare e a convincersi che un indirizzo non evapora.

**Posizione 44 vuol dire quarta pagina: invisibili, non penalizzati.** Il clic
singolo non è un segnale negativo, è assenza di segnale — a quella profondità
non ci arriva nessuno. Il numero da guardare sono le impressioni; i clic
cominciano quando la posizione scende sotto 15-20. Attenzione a non leggere la
posizione media come un voto: quando nuove pagine cominciano a comparire,
entrano in fondo e tirano giù la media **mentre** la visibilità cresce.

### Cosa è stato riparato il 25 ottobre

- **`location` mancante** sui dati strutturati delle partite: errore critico,
  introdotto tre giorni prima. Lo stadio lo dà ESPN nella stessa risposta.
- **Il 404 di giornata.** Una partita giocata *oggi* non aveva pagina: usciva
  dalle partite in programma appena arrivava il risultato, e il giro delle
  giocate la saltava per un `>=` che doveva essere `>`. Spariva per tutto il
  giorno e tornava alle 02:00 — un 404 nelle ore in cui quella partita si
  cerca. Il difetto era attivo da settimane, e la salita delle impressioni è
  avvenuta nonostante quello.
- **Le partite senza risultato** (le due scozzesi minori, National League)
  uscivano da tutte le liste per sempre. Ora la pagina resta, e dice che il
  punteggio non ce l'abbiamo.

### Il seguito, il 26 ottobre

Search Console ha riportato due avvisi **non critici**: `url` mancante in
`organizer`, `address` mancante in `location`. Sono comparsi solo perché il
primo errore era stato chiuso — Google non può lamentarsi di un campo dentro
un oggetto che non esiste — ed è la conferma che le pagine erano già state
ripassate nel giro di diciassette ore. Chiusi tutti e due: l'organizzatore
punta alla pagina del campionato, e l'indirizzo c'è sempre, con il paese del
campionato (codice ISO, `GB` più `addressRegion` per Inghilterra e Scozia) e la
città quando lo stadio ce l'ha dato ESPN. Le due squadre ora portano anche
l'indirizzo della loro pagina: 4.466 collegamenti nel markup, tutti verso
pagine che esistono.

### Il 27 ottobre: i quattro motivi, letti

Dei 617 indirizzi non indicizzati:

- **582 «rilevati, ma non ancora indicizzati»**: Google li conosce e non è
  ancora passato a leggerli. È la coda, non un errore — su un dominio di due
  mesi Google scansiona poco per volta. Ci sono dentro quasi certamente le
  pagine squadra.
- **31 «scansionati, ma non indicizzati»**: tutte pagine partita, tutte lette
  il 24 ottobre, quasi tutte di partite ancora lontane. Un'anteprima somiglia
  molto alle altre mille; di solito entra quando arriva il risultato e la pagina
  diventa unica. Niente da correggere.
- **3 in 404**: uno (wigan-mansfield) risponde già 200. Gli altri due erano un
  residuo: partite pubblicate come «in programma» e uscite da tutte le liste
  **prima** che `dati/pronostici/` fosse salvato nel repository, quindi senza
  archivio da cui ripescarle. Passando al setaccio tutte le 126 versioni di
  `schede.json` dal 28 agosto: **2.258 indirizzi partita pubblicati, 4 persi**.
  Rimessi nell'archivio con i dati che avevano allora (campo `ricostruita_il`),
  senza pronostico — non ce l'abbiamo, e scriverlo adesso sarebbe inventarlo.
  Oggi ne esistono 2.258 su 2.258.
- **1 reindirizzamento**: normale.

L'avviso sulle pagine senza risultato diceva «la partita risulta giocata». Non
lo sappiamo — può essere stata rinviata, ed è probabilmente il caso di tutte e
quattro, cadute a ridosso della sosta per le nazionali. Ora dice tutte e due le
possibilità.

**Bing Webmaster Tools dal 4 novembre.** Ecosia aveva cominciato a mandare
visite, ed Ecosia mostra i risultati di Bing: il sito c'era già senza essere
registrato. Verificato con il meta tag `msvalidate.01` in `Base.astro` (non
con l'importazione da Search Console, che avrebbe dato a Microsoft l'accesso
all'account Google) e con la sitemap `sitemap-index.xml` inviata. Copre Bing,
Ecosia, DuckDuckGo e Yahoo.

**Web Analytics di Cloudflare è acceso dal 27 ottobre.** Prima non lo era: il
token non era mai stato impostato, quindi di pagine viste non esiste nessun
dato precedente. La sezione Web Analytics di Cloudflare non propone quotavera.it
fra i siti disponibili, anche se il dominio è una zona Cloudflare (i nameserver
sono i loro): si accende dal progetto Pages, scheda *Metriche*. Si attiva al primo
rilascio successivo.

**I robot delle intelligenze artificiali, deciso il 6 novembre.** Entrano quelli
che leggono per citare il sito nelle risposte (OAI-SearchBot, ChatGPT-User,
PerplexityBot, Claude-SearchBot, Claude-User), restano fuori quelli che raccolgono
testo per l'addestramento (GPTBot e ClaudeBot rispondono 403). Il blocco lo fa
Cloudflare, sulla rete e con un suo `robots.txt` aggiunto davanti al nostro: è già
il criterio giusto, quindi l'impostazione è rimasta com'è. Vedi `robots.txt.ts`.

---

## 5b. L'aggiornamento di Google di novembre 2026

**Dal 24 novembre le impressioni sono crollate**: da 22-97 al giorno a 1-9, zero
clic, anche l'articolo sui gol sparito dalla prima pagina. Il 24 novembre è il
giorno in cui Google ha chiuso l'aggiornamento principale di novembre (dal 10
al 24, status.search.google.com); un altro è annunciato per dicembre.
Verificato il 3 dicembre che non è un guasto nostro: pagine indicizzate
invariate (2.640), nessuna azione manuale, robots.txt e server regolari,
nessuna modifica al sito fra il 20 e il 25 novembre.

Lettura: Google ha rivalutato il sito nel suo insieme, e il sito è fatto per
lo più di pagine generate in serie. Non c'è una riparazione rapida: di solito
si recupera all'aggiornamento successivo, se nel frattempo il sito è migliore.
Deciso il 3 dicembre, e fatto:

- **fuori dall'indice e dalla sitemap** (restano sul sito, `noindex, follow`)
  i 22 pezzi del giorno riscritti ogni notte (2 impressioni in due mesi), il
  pezzo della giornata e le partite con la data passata e senza risultato.
  Interruttore: `indicizza={false}` in `layouts/Base.astro`; elenco per la
  sitemap: `fuoriDallIndice()` in `lib/lastmod.ts`;
- **chi c'è dietro**: "Cos'è" racconta come nascono i numeri, cosa si può
  verificare, l'indipendenza e come segnalare un errore; la home dichiara
  l'organizzazione (Organization e WebSite). Il nome del titolare non c'è:
  si aggiunge solo se lo decide lui;
- **articoli con la data vera** ("aggiornato il 2 dicembre 2026",
  `components/Aggiornato.astro`) al posto di "aggiornato ogni notte";
- **niente nuove pagine fatte in serie** finché non si vede l'effetto: l'attività
  pianificata di Claude "Quota Vera – pagine statistiche di notte" è sospesa, e
  le sue 6 pagine (pareggi, Over 2,5, clean sheet, difese più battute) restano
  sul branch locale `notte/statistiche`, non pubblicate. Due si sovrappongono
  ad articoli esistenti. Se riparte, lavora nella copia separata
  `QuotaVera-notte` e non cambia più il branch della cartella principale.
  Il 17 dicembre quella sui pareggi fra campionati è stata riscritta e pubblicata
  (la bozza diceva che pareggiare tanto non vuol dire segnare poco: i dati
  dicono il contrario). Lo stesso giorno le squadre che non prendono gol, rifatte
  sulla stagione in corso invece che sulle "ultime 20 partite": le porte inviolate
  (`porta_inviolata`, `porta_inviolata_casa`, `giocate_casa`) le conta
  `engine/classifica.py` dalle stesse partite della classifica. Le altre quattro
  bozze restano fuori: due ripetono articoli esistenti, e "Over 2,5" è il nome
  di una scommessa.

**Deciso il 16 dicembre, prima dell'aggiornamento di dicembre** (annunciato, non
ancora partito): **fuori dall'indice le pagine partita di sette campionati** —
National League, League One, League Two, LaLiga 2 e le tre divisioni scozzesi
sotto la Premiership. Erano 1.243 pagine, il 28% della sitemap, con 31
impressioni e nessun clic da settembre; le 160 della Serie A ne hanno avute 214.
Intanto Google lasciava fuori per conto suo 1.692 pagine ("rilevata, ma
attualmente non indicizzata"): 275 di coppe, quasi tutte le altre partite di
campionato. Le pagine restano sul sito, e restano nell'indice quelle dei sette
campionati e delle loro squadre. La sitemap scende da 4.467 a 3.224 indirizzi.
Elenco e regola stanno solo in `sito/src/lib/indice.ts`, letto sia dalla pagina
partita sia dalla sitemap: per tornare indietro si toglie il campionato da lì.
Search Console manderà mail su "Esclusa in base al tag noindex": è previsto.

Da guardare all'aggiornamento di dicembre: se le impressioni tornano, quali
pagine tornano per prime.

**L'avviso arriva da solo.** Dal 6 dicembre `.github/workflows/google.yml` legge
ogni giorno l'elenco ufficiale (status.search.google.com/incidents.json) con
`scripts/aggiornamenti_google.py`: quando un aggiornamento di Google parte, e
quando finisce, apre una segnalazione (issue) sul repository, e GitHub la manda
per mail al proprietario. Nessun commit, nessuna build, nessun consumo di Claude.
Alla segnalazione "è finito", si guarda Search Console.

## 5c. Pareri di altre AI (31 dicembre 2026)

Sentiti Muse (prodotto) e Gemini (testi legali). Accolti: note legali, privacy e
18+; in Mercati si dichiara su quanti campionati ci sono le quote e il confronto
fra operatori compare solo quando ce n'è più d'uno; un solo riquadro di You On
The Pitch per pagina; caratteri serviti da noi (`@fontsource`) e non da Google
Fonts. Scartati: «il modello batte il mercato di poco» (è falso, vedi track
record) e «mancano le pagine squadra» (esistono). Il titolare sta in
`sito/src/lib/titolare.ts`. La privacy promette di cancellare le email entro 12
mesi dall'ultimo messaggio: va fatto davvero.

## 6. Prossimi passi, in ordine

1. **Aspettare e misurare.** Le pagine squadra sono nuove: tre settimane prima
   di capire se Google le prende. Il segnale è impressioni in salita **e**
   posizione media che scende sotto 30. Non i clic.
2. **Guardare gli altri tre motivi** delle pagine non indicizzate. Il 404 è
   chiuso; gli altri tre non si vedono senza aprire Search Console.
3. **Scrivere qualche approfondimento.** Il pezzo del giorno lo genera il
   programma; gli articoli che restano validi oltre la giornata no.
4. **Risultati in diretta.** Richiedono JavaScript nel browser e una chiamata
   diretta a ESPN, che può rifiutarla per via dell'origine. Da provare quando
   il resto è assestato, sapendo che su questo terreno Diretta e Flashscore
   sono irraggiungibili: ha senso solo come complemento alla scheda, non come
   prodotto.
5. **Portare visitatori da fuori Google** (piano del 30 novembre 2026). Le AI web
   (Gemini, Kimi, DeepSeek, claude.ai) preparano i testi per X e Telegram il
   giorno della partita e per i forum di statistica, con i prompt pronti in
   `promozione/prompt-ai.md`: solo statistica, mai inviti a scommettere né
   bookmaker. Claude Code si occupa del sito: il 30 novembre titoli e
   descrizioni delle pagine partita ("Lecce-Atalanta: … (Serie A)"),
   SportsEvent completo (immagine, descrizione, casa e trasferta), percorso
   (BreadcrumbList) su partite e campionati, "Le altre partite" della giornata
   e i precedenti collegati alle loro pagine.
6. **Niente fonti a pagamento finché non c'è un incasso.** Vincolo esplicito,
   non una preferenza tecnica: le quote in tempo reale restano fuori. Prima di dire
   che un dato richiede una fonte a pagamento, provare l'endpoint gratuito: per le
   coppe abbiamo sbagliato per mesi.

---

## 7. Riferimenti

- Dixon & Coles, *Modelling Association Football Scores and Inefficiencies in
  the Football Betting Market*, Applied Statistics 46(2), 1997
- Shin, *Measuring the Incidence of Insider Trading in a Market for
  State-Contingent Claims*, Economic Journal 103, 1993
- Barnett & Clarke, *Combining player statistics to predict outcomes of tennis
  matches*, IMA Journal of Management Mathematics 16(2), 2005
