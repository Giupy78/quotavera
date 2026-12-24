"""Dal motore al sito, su dati veri.

Scarica lo storico e il calendario da football-data.co.uk, stima un modello per
campionato, calcola le statistiche di squadra e scrive i JSON che Astro legge
in fase di build.

Il motore calcola, questo script serializza, il sito disegna: nessuna logica di
modello qui dentro, altrimenti finirebbe per esistere in due posti.

    python scripts/genera_sito.py
"""

from __future__ import annotations

from collections import defaultdict
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))

from engine import chicche as motore_chicche
from engine import fra_campionati
from engine import indirizzi
from engine import minuti as minuti_dei_gol
from engine import punti_attesi as verifica_attesi
from engine import salvezza
from engine import neopromosse
from engine.dati import coppe
from engine.classifica import calcola as calcola_classifica
from engine.classifica import giornate, posizioni_attese
from engine.core.market import margine, probabilita_implicite
from engine.core.types import Fixture
from engine.dati.catalogo import CAMPIONATI, PER_SLUG
from engine.dati.football_data import CARTELLA as GREZZI
from engine.dati.football_data import PartitaFutura, calendario, carica, leggi, stagioni
from engine.dati import espn, openfootball
from engine.dati.unione import allinea_calendario, fondi
from engine.sports.football.model import ModelloCalcio
from engine.statistiche import calcola, conversione_media, precedenti

USCITA = RADICE / "sito" / "src" / "dati"

# Quante stagioni di storia per stimare. Sui dati veri le squadre cambiano, e
# la storia lontana e' rumore: tre stagioni con il decadimento predefinito sono
# il compromesso fra avere abbastanza partite e non pesare rose che non
# esistono piu'.
STORIA = stagioni(2023, 2027)

# Il confine fra una stagione e l'altra. I campionati europei girano da agosto
# a maggio: tutto cio' che e' stato giocato dopo il 1 luglio appartiene alla
# stagione in corso.
INIZIO_STAGIONE = date(2026, 7, 1)
INIZIO_STAGIONE_PRECEDENTE = date(2025, 7, 1)
NOME_STAGIONE = "2026/27"
NOME_STAGIONE_PRECEDENTE = "2025/26"

# Quante partite servono perche' una statistica di squadra significhi qualcosa.
#
# A fine agosto la stagione nuova ha una giornata giocata: una classifica su una
# partita e' comunque la classifica — e' quello che la parola vuol dire — ma
# statistiche costruite su una partita sola non sono statistiche. Per quelle si
# usa una finestra mobile che attraversa il cambio di stagione, ed e' anche il
# modo giusto di misurare una squadra: la sosta estiva non azzera come gioca.
FINESTRA = 20

# Quante partite indietro puo' guardare chi legge. Sono quattro scelte e non un
# cursore libero perche' il sito e' statico: ogni finestra e' calcolata qui e
# scritta nella pagina, e il lettore le scambia senza che parta una richiesta.
# Cinque per la forma del momento, quaranta per il fondo stagione; venti resta
# il valore predefinito, che e' il compromesso fra rumore e attualita'.
FINESTRE = (5, 10, 20, 40)

# Quanti giorni avanti guardare per le partite in programma. Dieci coprono il
# turno che viene e quello infrasettimanale senza generare una scheda per ogni
# partita di qui a maggio: il calendario completo di stagione sta gia' nella
# sua sezione, e ha un altro scopo.
ORIZZONTE = 10

# Le schede delle partite giocate restano per **tutta la stagione**, non per un
# tot di giorni.
#
# Fino a ieri la pagina spariva appena la partita si giocava: su 142 indirizzi
# nel sitemap, 88 erano schede destinate a diventare 404 nel giro di giorni.
# Google le indicizzava e le ritrovava morte, il sito non accumulava mai niente
# di stabile, e la parte piu' interessante — cosa avevamo detto prima, e com'e'
# andata — non era visibile da nessuna parte.
#
# La prima versione di questa correzione le teneva 75 giorni, il che spostava
# il problema di due mesi e mezzo invece di risolverlo. Legarle alla stagione
# toglie il gradino: nascono e restano finche' il campionato e' quello.
#
# Resta una domanda aperta per l'estate: a stagione nuova, che fine fanno
# quelle vecchie? Tenerle tutte vuol dire crescere di ottomila pagine l'anno;
# toglierle vuol dire ottomila 404 in un giorno solo. Si decide a maggio, con
# i numeri veri di quanto traffico portano.

# Dove restano i pronostici fatti **prima** della partita. Si scrivono una volta
# sola e non si riscrivono mai: riscriverli col modello di oggi vorrebbe dire
# pronosticare a cose fatte, che e' il modo piu' elegante di avere sempre
# ragione. E' anche l'archivio che rende dimostrabile il track record.
PRONOSTICI = RADICE / "dati" / "pronostici"


def arrotonda(v: float, d: int = 4) -> float:
    return round(float(v), d)


def gia_giocata_coppia(giocate: dict, casa: str, ospite: str, quando: date) -> bool:
    """Se questa partita e' gia' nello storico, non e' in programma."""
    return any(abs((d - quando).days) <= 3 for d in giocate.get((casa, ospite), ()))


def marcatori(cronaca: dict, quanti: int = 25) -> list[dict]:
    """La classifica dei marcatori, dai gol raccolti partita per partita.

    Gli autogol non contano per chi li segna — e' una classifica di marcatori,
    non di sfortunati — e il nome del giocatore e' quello di ESPN, che e'
    l'unica fonte che ce lo da'. Non c'e' niente da riconciliare: non esiste
    una seconda lista di giocatori con cui confrontarlo, quindi per una volta
    il problema dei nomi non si pone.
    """
    gol: dict[str, dict] = {}
    for dati in cronaca.values():
        for g in dati.get("gol") or []:
            chi = g.get("marcatore")
            if not chi or "own" in (g.get("tipo") or "").lower():
                continue
            voce = gol.setdefault(chi, {"nome": chi, "squadra": g.get("squadra"),
                                        "gol": 0, "rigori": 0, "assist": 0})
            voce["gol"] += 1
            if "penalty" in (g.get("tipo") or "").lower():
                voce["rigori"] += 1
        for g in dati.get("gol") or []:
            chi = g.get("assist")
            if not chi:
                continue
            voce = gol.setdefault(chi, {"nome": chi, "squadra": g.get("squadra"),
                                        "gol": 0, "rigori": 0, "assist": 0})
            voce["assist"] += 1
    fuori = [v for v in gol.values() if v["gol"] > 0 or v["assist"] > 0]
    fuori.sort(key=lambda v: (-v["gol"], -v["assist"], v["nome"]))
    return fuori[:quanti]


def id_partita(casa: str, ospite: str) -> str:
    """L'indirizzo di una partita: lo stesso che usa `PartitaFutura.id`.

    Deve restare identico prima e dopo il fischio, altrimenti la pagina
    indicizzata da Google quando la partita era in programma non e' la stessa
    che la sostituisce a partita giocata.
    """
    pulito = f"{casa}-{ospite}".lower()
    for a, b in ((" ", "-"), ("'", ""), (".", ""), ("/", "-")):
        pulito = pulito.replace(a, b)
    return pulito


def carica_pronostici(slug: str) -> dict:
    f = PRONOSTICI / f"{slug}.json"
    if not f.exists():
        return {}
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def salva_pronostici(slug: str, dati: dict) -> None:
    PRONOSTICI.mkdir(parents=True, exist_ok=True)
    (PRONOSTICI / f"{slug}.json").write_text(
        json.dumps(dati, ensure_ascii=False, indent=1, sort_keys=True),
        encoding="utf-8",
    )


def oggi_utc() -> date:
    """La data di oggi in UTC — la stessa che vede la macchina di GitHub."""
    return datetime.now(timezone.utc).date()


def numeri_ruolo(r) -> dict:
    return {
        "partite": r.partite,
        "gol_fatti": arrotonda(r.gol_fatti_partita, 2),
        "gol_subiti": arrotonda(r.gol_subiti_partita, 2),
        "tiri": arrotonda(r.tiri_partita, 1),
        "in_porta": arrotonda(r.in_porta_partita, 1),
        "in_porta_subiti": arrotonda(r.in_porta_subiti_partita, 1),
        "tiri_subiti": arrotonda(r.tiri_subiti_partita, 1),
        "corner": arrotonda(r.corner_partita, 1),
        "corner_subiti": arrotonda(r.corner_subiti_partita, 1),
        "falli": arrotonda(r.falli_partita, 1),
        "cartellini": arrotonda(r.cartellini_partita, 1),
        "gialli": r.gialli,
        "rossi": r.rossi,
        "precisione_tiri": arrotonda(r.precisione_tiri, 3),
        "over_25": arrotonda(r.quota_over_25, 3),
        "gol_gol": arrotonda(r.quota_gol_gol, 3),
        "clean_sheet": arrotonda(r.quota_clean_sheet, 3),
        "a_secco": arrotonda(r.quota_a_secco, 3),
        # Dal tabellino ESPN. `con_avanzate` a zero significa che per questa
        # squadra non ne abbiamo ancora: il sito deve saperlo per non stampare
        # zeri che sembrano misure.
        "con_avanzate": r.con_avanzate,
        "possesso": arrotonda(r.possesso_medio, 1),
        "passaggi": arrotonda(r.passaggi_partita, 0),
        "precisione_passaggi": arrotonda(r.precisione_passaggi, 3),
        "precisione_cross": arrotonda(r.precisione_cross, 3),
        "precisione_lanci": arrotonda(r.precisione_lanci, 3),
        "contrasti": arrotonda(r.contrasti_partita, 1),
        "intercetti": arrotonda(r.intercetti_partita, 1),
        "respinte": arrotonda(r.respinte_partita, 1),
        "parate": arrotonda(r.parate_partita, 1),
        "fuorigioco": arrotonda(r.fuorigioco_partita, 1),
        "tiri_respinti": arrotonda(r.tiri_respinti_partita, 1),
    }


def incrocio(casa, ospite) -> list[dict] | None:
    """Attacco di chi gioca in casa contro difesa di chi gioca fuori.

    E' il confronto che serve davvero e che quasi nessuno fa. Mostrare i tiri
    dell'Inter accanto ai tiri del Como non dice niente: giocano contro
    avversari diversi. Mettere i tiri che l'Inter *fa in casa* accanto ai tiri
    che il Como *concede fuori* e' un incrocio, e risponde alla domanda vera —
    quanto e' probabile che questa partita produca tiri.

    Ogni riga tiene i due ruoli separati: la media complessiva di una squadra
    nasconde la differenza fra come gioca in casa e come gioca in trasferta,
    che in molti campionati e' il fattore piu' grande di tutti.
    """
    if not casa or not ospite:
        return None
    c, o = casa["casa"], ospite["trasferta"]
    righe = [
        ("Gol", c["gol_fatti"], o["gol_subiti"], 2),
        ("Tiri", c["tiri"], o["tiri_subiti"], 1),
        ("Tiri in porta", c["in_porta"], o["in_porta_subiti"], 1),
        ("Calci d'angolo", c["corner"], o["corner_subiti"], 1),
    ]
    fuori = [{"voce": v, "attacco": a, "difesa": d,
              "media": arrotonda((a + d) / 2, dec)}
             for v, a, d, dec in righe]
    # Le avanzate solo se ci sono da tutte e due le parti: mezza riga vuota
    # confonde piu' di una riga assente.
    # Con una partita sola "media possesso" e' una parola grossa: e' quel
    # singolo dato, e nell'incrocio i due valori sommerebbero a cento perche'
    # vengono dalla stessa partita. Sotto tre, meglio non dirlo.
    if c.get("con_avanzate", 0) >= 3 and o.get("con_avanzate", 0) >= 3:
        fuori.append({"voce": "Possesso", "attacco": c["possesso"],
                      "difesa": o["possesso"], "media": None})
    return fuori


def numeri_squadra(s, conv: float) -> dict:
    return {
        "squadra": s.squadra,
        "partite": s.partite,
        "gol_fatti": arrotonda(s.gol_fatti_partita, 2),
        "gol_subiti": arrotonda(s.gol_subiti_partita, 2),
        "gol_totali": s.gol_totali,
        "in_porta_totali": s.in_porta_totali,
        "attesi_dai_tiri": arrotonda(s.in_porta_totali * conv, 1),
        "scarto_conversione": arrotonda(s.scarto_dalla_conversione(conv), 1),
        "vantaggio_casa": arrotonda(s.vantaggio_casa, 2),
        "casa": numeri_ruolo(s.casa),
        "trasferta": numeri_ruolo(s.trasferta),
    }


def elabora(c, storico, stagione, cal, nomi_estesi: dict | None = None,
            cronache: dict | None = None, stadi: dict | None = None) -> dict | None:
    """Tutto quello che serve al sito per un campionato.

    `stagione` sono le partite della stagione in corso — poche, a inizio anno.
    Le statistiche non si calcolano su quelle ma su una finestra mobile delle
    ultime partite giocate da ogni squadra, che scavalca la sosta estiva.
    """
    if len(storico) < 100:
        return None

    estesi = nomi_estesi or {}
    cronaca = cronache or {}
    campi = stadi or {}

    modello = ModelloCalcio().fit([p.incontro for p in storico])
    # La conversione media serve un campione ampio: si prende dallo storico
    # recente, non dalla stagione in corso che potrebbe avere dieci partite.
    conv = conversione_media(storico[-500:]) if storico else 0.31
    stat = calcola(storico, ultime=FINESTRA)
    forma = calcola(storico, ultime=6)

    # Il calendario di football-data continua a elencare partite gia' giocate
    # finche' non le sposta nel file dei risultati, e quel passaggio puo'
    # tardare giorni. Il risultato, senza questo filtro, e' un sito che mostra
    # Milan-Venezia "in programma" e due sezioni piu' sotto ne pubblica il 2-0.
    #
    # Adesso che ESPN ci dice quali sono finite, si incrociano: se una partita
    # e' nello storico, dal calendario esce. La tolleranza sulla data serve
    # perche' le due fonti non concordano sempre sul giorno.
    giocate: dict[tuple[str, str], list] = {}
    for x in storico:
        giocate.setdefault((x.incontro.casa, x.incontro.ospite), []).append(x.incontro.data)

    def gia_giocata(p) -> bool:
        return any(abs((d - p.data).days) <= 3
                   for d in giocate.get((p.casa, p.ospite), ()))

    # E una regola che non dipende da nessuna fonte: una partita di ieri non e'
    # "in programma". Serve per i due campionati scozzesi minori, che ESPN non
    # copre — li' non sappiamo il risultato, ma sappiamo che si sono giocate, e
    # tenerle fra le prossime sarebbe sbagliato comunque.
    # Il margine di un giorno evita di far sparire le partite di stasera per
    # via del fuso: il lavoro notturno gira in UTC.
    ieri = oggi_utc() - timedelta(days=1)

    partite_lega = [p for p in cal
                    if p.campionato == c.slug and not gia_giocata(p) and p.data > ieri]
    tolte = sum(1 for p in cal if p.campionato == c.slug) - len(partite_lega)
    if tolte:
        print(f"  {c.etichetta:34s} {tolte} partite tolte dal calendario: gia' giocate")

    # Il calendario di football-data copre una finestra corta e la aggiorna
    # quando gli pare: il 1 settembre, tolte le gia' giocate, restava **una**
    # partita su ventidue campionati. Un sito che dice "1 partita in programma"
    # sembra spento, e lo sembra proprio mentre funziona.
    #
    # ESPN il calendario ce l'ha completo. Da li' si prendono solo giorno, ora e
    # squadre: le quote no, anche se ci sono, perche' arrivano da un operatore
    # con tanto di link al suo sito — e questo sito si regge sul non averne.
    # Quelle di football-data, quando arrivano, si aggiungono da sole al giro
    # dopo, perche' l'abbinamento e' per squadre e data.
    # Le squadre contro cui abbinare i nomi ESPN: quelle di questa stagione,
    # dalle partite giocate e dal calendario. Non tutto lo storico, che
    # metterebbe in gara squadre retrocesse anni fa.

    # Le due fonti naturali — la stagione in corso e il calendario — vengono
    # entrambe da football-data: quando football-data e' giu' l'insieme resta
    # vuoto, ESPN non viene nemmeno interrogato, e il soccorso non parte proprio
    # nel momento in cui servirebbe. E' successo il 7 settembre.
    #
    # La terza fonte e' lo storico su disco: le squadre viste di recente. Le
    # neopromosse mancheranno, e le loro partite verranno saltate invece che
    # attribuite male — che e' il comportamento giusto — ma le altre bastano a
    # tenere in piedi il campionato.
    viste_di_recente = ({p.incontro.casa for p in storico[-400:]}
                        | {p.incontro.ospite for p in storico[-400:]})
    squadre_note = sorted(
        {p.incontro.casa for p in stagione} | {p.incontro.ospite for p in stagione}
        | {p.casa for p in cal if p.campionato == c.slug}
        | {p.ospite for p in cal if p.campionato == c.slug}
        or viste_di_recente
    )
    if squadre_note:
        note = {(p.casa, p.ospite) for p in partite_lega}
        aggiunte_cal = 0
        domani = ieri + timedelta(days=1)
        for f in espn.in_programma(c.slug, squadre_note, domani,
                                  domani + timedelta(days=ORIZZONTE)):
            if (f["casa"], f["ospite"]) in note or gia_giocata_coppia(
                    giocate, f["casa"], f["ospite"], f["data"]):
                continue
            partite_lega.append(PartitaFutura(
                campionato=c.slug, data=f["data"], ora=f["ora"],
                casa=f["casa"], ospite=f["ospite"],
                # Le quote di ESPN sono di un operatore solo. Entrano sotto una
                # chiave tutta loro, cosi' si riconoscono dopo e la pagina puo'
                # dire da dove vengono invece di farle passare per un confronto
                # fra banchi, che non sono.
                quote={"mercato_unico": tuple(f["quote"])} if f.get("quote") else {},
            ))
            aggiunte_cal += 1
        if aggiunte_cal:
            print(f"  {c.etichetta:34s} +{aggiunte_cal} in programma da ESPN")
    partite_lega.sort(key=lambda p: (p.data, p.ora))
    righe, schede = [], []

    for p in partite_lega:
        quote = p.riferimento()
        p_mkt = list(probabilita_implicite(list(quote), metodo="shin")) if quote else None

        p_mod = None
        if p.casa in modello.squadre and p.ospite in modello.squadre:
            f = Fixture(p.id, datetime.combine(p.data, datetime.min.time()),
                        p.casa, p.ospite, c.nome)
            pred = modello.predict(f)
            p_mod = [pred.probabilita("1x2", e) for e in ("1", "X", "2")]
            dettaglio = {
                "gol_attesi_casa": arrotonda(pred.dettaglio["gol_attesi_casa"], 2),
                "gol_attesi_ospite": arrotonda(pred.dettaglio["gol_attesi_ospite"], 2),
                "matrice": [[arrotonda(v, 5) for v in riga[:6]]
                            for riga in pred.dettaglio["matrice"][:6]],
                "risultati_probabili": [
                    {"risultato": r["risultato"], "p": arrotonda(r["p"], 4)}
                    for r in pred.dettaglio["risultati_probabili"]
                ],
                "mercati": {n: {k: arrotonda(v, 4) for k, v in m.items()}
                            for n, m in pred.mercati.items()},
            }
        else:
            dettaglio = None

        riga = {
            "id": p.id,
            "casa": p.casa,
            "ospite": p.ospite,
            "data": p.data.isoformat(),
            "ora": p.ora,
            "quote": {k: list(v) for k, v in p.quote.items()},
            "p_mercato": [arrotonda(x) for x in p_mkt] if p_mkt else None,
            "p_modello": [arrotonda(x) for x in p_mod] if p_mod else None,
            "margine": arrotonda(margine(list(quote)), 4) if quote else None,
            "margine_migliore": (arrotonda(margine(list(p.quote["massimo"])), 4)
                                 if "massimo" in p.quote else None),
            # Da dove vengono le quote di questa riga: il confronto fra otto
            # operatori di football-data, oppure il singolo banco di ESPN.
            "quote_da": ("unico" if set(p.quote) == {"mercato_unico"}
                         else ("confronto" if p.quote else None)),
        }
        righe.append(riga)

        sc = stat.get(p.casa)
        so = stat.get(p.ospite)
        schede.append({
            **riga,
            "campionato": c.slug,
            "casa_esteso": estesi.get(p.casa),
            "ospite_esteso": estesi.get(p.ospite),
            "stadio": campi.get((p.casa, p.ospite)),
            "dettaglio": dettaglio,
            "stat_casa": numeri_squadra(sc, conv) if sc else None,
            "stat_ospite": numeri_squadra(so, conv) if so else None,
            "forma_casa": numeri_squadra(forma[p.casa], conv) if p.casa in forma else None,
            "forma_ospite": numeri_squadra(forma[p.ospite], conv) if p.ospite in forma else None,
            "incrocio": incrocio(numeri_squadra(sc, conv) if sc else None,
                                 numeri_squadra(so, conv) if so else None),
            "precedenti": [
                {"data": x.incontro.data.isoformat(), "casa": x.incontro.casa,
                 "ospite": x.incontro.ospite, "gol_casa": x.incontro.punti_casa,
                 "gol_ospite": x.incontro.punti_ospite}
                for x in precedenti(storico, p.casa, p.ospite, quante=6)
            ],
        })

    # --- l'archivio dei pronostici ---------------------------------------
    #
    # Si scrive quello che il modello dice **prima** della partita, una volta
    # sola. Chi c'e' gia' non si tocca: aggiornarlo col modello di oggi
    # vorrebbe dire pronosticare a cose fatte.
    archivio = carica_pronostici(c.slug)
    nuovi = 0
    for sc_ in schede:
        if sc_["id"] in archivio:
            continue
        archivio[sc_["id"]] = {
            "data": sc_["data"], "ora": sc_["ora"],
            "casa": sc_["casa"], "ospite": sc_["ospite"],
            "p_modello": sc_["p_modello"], "p_mercato": sc_["p_mercato"],
            "quote": sc_["quote"], "margine": sc_["margine"],
            "salvato_il": oggi_utc().isoformat(),
        }
        nuovi += 1
    if nuovi:
        salva_pronostici(c.slug, archivio)

    # --- le schede delle partite gia' giocate -----------------------------
    #
    # La pagina resta al suo indirizzo anche dopo il fischio finale, con il
    # risultato, le statistiche della gara e — se lo avevamo archiviato — cosa
    # dicevamo prima. E' la parte piu' onesta del sito: un pronostico scritto
    # prima e lasciato li' accanto a com'e' andata.
    for x in stagione:
        i = x.incontro
        # `>` e non `>=`: una partita giocata **oggi** il risultato ce l'ha
        # gia', e saltarla lasciava la sua pagina senza nessuna delle due
        # versioni — usciva dalle partite in programma (il punteggio era
        # arrivato) e non entrava fra le giocate (la data era di oggi). Spariva
        # per tutto il giorno e tornava alle 02:00: un 404 proprio nelle ore in
        # cui quella partita la cercano.
        if i.data > oggi_utc():
            continue
        chiave = id_partita(i.casa, i.ospite)
        if chiave in {y["id"] for y in schede}:
            continue          # gia' presente come partita in programma
        prima = archivio.get(chiave)
        st_ = x.stat
        schede.append({
            "id": chiave,
            "campionato": c.slug,
            "casa": i.casa, "ospite": i.ospite,
            "casa_esteso": estesi.get(i.casa),
            "ospite_esteso": estesi.get(i.ospite),
            "stadio": campi.get((i.casa, i.ospite)),
            "data": i.data.isoformat(), "ora": "",
            "giocata": True,
            "gol_casa": i.punti_casa, "gol_ospite": i.punti_ospite,
            "statistiche": ({
                "tiri": list(st_.tiri), "in_porta": list(st_.in_porta),
                "corner": list(st_.corner), "falli": list(st_.falli),
                "gialli": list(st_.gialli), "rossi": list(st_.rossi),
                "primo_tempo": list(st_.gol_primo_tempo),
                "possesso": list(st_.possesso) if st_.avanzate else None,
                "passaggi": list(st_.passaggi) if st_.avanzate else None,
                "parate": list(st_.parate) if st_.avanzate else None,
            } if st_.completa else None),
            "quote_chiusura": {k: list(v) for k, v in x.quote.items()},
            **{k: v for k, v in (cronaca.get((i.casa, i.ospite)) or
                 {"gol": [], "cartellini": [], "formazioni": {}}).items()
               if k != "data"},
            # Quello che dicevamo prima, se c'eravamo.
            "pronostico": prima,
            "p_modello": None, "p_mercato": None, "quote": {},
            "margine": None, "margine_migliore": None, "dettaglio": None,
            "stat_casa": None, "stat_ospite": None,
            "forma_casa": None, "forma_ospite": None, "incrocio": None,
            "precedenti": [
                {"data": y.incontro.data.isoformat(), "casa": y.incontro.casa,
                 "ospite": y.incontro.ospite, "gol_casa": y.incontro.punti_casa,
                 "gol_ospite": y.incontro.punti_ospite}
                for y in precedenti(storico, i.casa, i.ospite, quante=6)
            ],
        })

    # --- gli indirizzi pubblicati che nessuna delle due liste copre -------
    #
    # Una partita la cui data e' passata senza che il risultato arrivi esce da
    # tutte e due: non e' "in programma" (la data e' vecchia) e non e'
    # "giocata" (il punteggio non c'e'). Succede nei due campionati scozzesi
    # minori, che ESPN non copre, e in National League, dove football-data a
    # volte si ferma per giorni. La pagina pero' l'abbiamo pubblicata e Google
    # l'ha indicizzata: farla sparire e' un 404 su un indirizzo nostro.
    #
    # L'archivio dei pronostici e' l'elenco esatto degli indirizzi pubblicati
    # in questa stagione, ed e' li' che si guarda chi e' rimasto fuori. La
    # pagina resta in piedi con quello che avevamo scritto prima e dice che il
    # risultato non ce l'abbiamo — che e' vero, e vale piu' di un indirizzo
    # morto.
    presenti = {y["id"] for y in schede}
    orfane = 0
    for chiave, v in archivio.items():
        if chiave in presenti or not v.get("data"):
            continue
        schede.append({
            "id": chiave,
            "campionato": c.slug,
            "casa": v["casa"], "ospite": v["ospite"],
            "casa_esteso": estesi.get(v["casa"]),
            "ospite_esteso": estesi.get(v["ospite"]),
            "stadio": campi.get((v["casa"], v["ospite"])),
            "data": v["data"], "ora": v.get("ora") or "",
            "giocata": False,
            # Solo se la data e' davvero passata: fra le orfane ci sono anche
            # partite future uscite dal calendario, e a quelle l'avviso "la data e'
            # passata" raccontava una cosa falsa.
            "senza_risultato": v["data"] <= ieri.isoformat(),
            "quote": v.get("quote") or {},
            "p_mercato": v.get("p_mercato"),
            "p_modello": v.get("p_modello"),
            "margine": v.get("margine"),
            "margine_migliore": None,
            "quote_da": "confronto" if v.get("quote") else None,
            "dettaglio": None,
            "stat_casa": None, "stat_ospite": None,
            "forma_casa": None, "forma_ospite": None, "incrocio": None,
            "precedenti": [
                {"data": y.incontro.data.isoformat(), "casa": y.incontro.casa,
                 "ospite": y.incontro.ospite, "gol_casa": y.incontro.punti_casa,
                 "gol_ospite": y.incontro.punti_ospite}
                for y in precedenti(storico, v["casa"], v["ospite"], quante=6)
            ],
        })
        orfane += 1
    if orfane:
        print(f"  {c.etichetta:34s} {orfane} pagin{'a' if orfane == 1 else 'e'} tenut{'a' if orfane == 1 else 'e'} in piedi senza risultato")

    # Chi milita nel campionato *adesso*: la finestra mobile guarda indietro tre
    # stagioni, quindi senza questo filtro comparirebbero le retrocesse. Sono
    # quelle che hanno giocato in questa stagione, piu' quelle che compaiono nel
    # calendario — le neopromosse che non hanno ancora esordito.
    attuali = {p.incontro.casa for p in stagione} | {p.incontro.ospite for p in stagione}
    for p in cal:
        if p.campionato == c.slug:
            attuali |= {p.casa, p.ospite}

    squadre = sorted(
        (numeri_squadra(s, conv) for nome, s in stat.items() if nome in attuali),
        key=lambda s: s["scarto_conversione"], reverse=True,
    )

    # Le stesse statistiche su piu' profondita', perche' la domanda "come sta
    # questa squadra" non ha una sola risposta giusta: cinque partite dicono il
    # momento e sono quasi tutto rumore, quaranta dicono il valore e non si
    # accorgono di un cambio di allenatore. Darle tutte e lasciare scegliere e'
    # piu' onesto che sceglierne una e presentarla come la verita'.
    finestre = {}
    for n_finestra in FINESTRE:
        st = calcola(storico, ultime=n_finestra)
        finestre[str(n_finestra)] = sorted(
            (numeri_squadra(x, conv) for nome, x in st.items() if nome in attuali),
            key=lambda s: s["scarto_conversione"], reverse=True,
        )

    # Quanto della finestra e' di questa stagione. A inizio anno la risposta e'
    # "quasi niente", e va detto: chi legge deve sapere che sta guardando in
    # buona parte il campionato scorso. Il numero si calcola, non si scrive a
    # mano — cosi' l'avviso sparisce da solo quando smette di essere vero.
    per_squadra = defaultdict(list)
    for p_st in sorted(storico, key=lambda x: x.incontro.data):
        per_squadra[p_st.incontro.casa].append(p_st)
        per_squadra[p_st.incontro.ospite].append(p_st)
    composizione = {}
    for n_finestra in FINESTRE:
        dentro = fuori_stagione = 0
        for nome in attuali:
            for p_st in per_squadra.get(nome, [])[-n_finestra:]:
                if p_st.incontro.data >= INIZIO_STAGIONE:
                    dentro += 1
                else:
                    fuori_stagione += 1
        totale = dentro + fuori_stagione
        composizione[str(n_finestra)] = {
            "di_questa_stagione": dentro,
            "di_prima": fuori_stagione,
            "quota_stagione": arrotonda(dentro / totale, 3) if totale else 0.0,
        }

    # La classifica invece e' della stagione in corso e basta: sommare i punti
    # dell'anno scorso a quelli di quest'anno non sarebbe una classifica.
    tabella = calcola_classifica(stagione, conv)
    attese = posizioni_attese(tabella)
    n_giornate = max((r.giocate for r in tabella), default=0)
    classifica = [
        {
            "posizione": n,
            "squadra": r.squadra,
            "giocate": r.giocate,
            "vinte": r.vinte,
            "pareggiate": r.pareggiate,
            "perse": r.perse,
            "fatti": r.fatti,
            "subiti": r.subiti,
            "differenza": r.differenza,
            "punti": r.punti,
            "porta_inviolata": r.porta_inviolata,
            "porta_inviolata_casa": r.porta_inviolata_casa,
            "giocate_casa": r.giocate_casa,
            "punti_attesi": arrotonda(r.punti_attesi, 1),
            "con_statistiche": r.con_statistiche,
            "punti_con_statistiche": r.punti_con_statistiche,
            "scarto_punti": arrotonda(r.scarto_punti, 1),
            "posizione_attesa": attese[r.squadra],
            "salto": attese[r.squadra] - n,
        }
        for n, r in enumerate(tabella, start=1)
    ]

    # I risultati raggruppati per giornata, dalla piu' recente. Un elenco piatto
    # di partite non si legge: chi guarda vuole vedere il turno, come su
    # qualsiasi sito di risultati.
    #
    # Se la stagione e' appena cominciata si mostrano anche le ultime giornate
    # di quella precedente, altrimenti la sezione sarebbe quasi vuota.
    numeri = giornate(stagione)
    per_giornata: dict[int, list] = defaultdict(list)
    for p in stagione:
        per_giornata[numeri[p.incontro.id]].append(p)

    if len(per_giornata) < 3:
        # Solo la stagione precedente, non tutto lo storico: le giornate si
        # contano dentro una stagione, altrimenti il contatore arriva a 120.
        precedente = [
            p for p in storico
            if INIZIO_STAGIONE_PRECEDENTE <= p.incontro.data < INIZIO_STAGIONE
        ]
        numeri_prec = giornate(precedente)
        ultime = sorted({numeri_prec[p.incontro.id] for p in precedente})[-3:]
        for p in precedente:
            n = numeri_prec[p.incontro.id]
            if n in ultime:
                per_giornata[n - 1000].append(p)      # negative: stagione scorsa

    def riga_risultato(p):
        i = p.incontro
        # I marcatori col minuto, dal tabellino ESPN. La cronaca e' indicizzata
        # per casa-ospite senza data, quindi per le righe della stagione scorsa
        # la stessa coppia potrebbe essere la partita di quest'anno: si prende
        # solo se il giorno torna. Il lato di ogni gol lo decide il sito
        # confrontando `squadra` con `casa_espn`, e se i conti non tornano col
        # punteggio non mostra niente.
        cr = cronaca.get((i.casa, i.ospite)) or {}
        stessa = bool(cr.get("data")) and abs(
            (date.fromisoformat(cr["data"]) - i.data).days) <= 3
        casa_espn = (((cr.get("formazioni") or {}).get("home") or {})
                     .get("squadra") or estesi.get(i.casa) or i.casa)
        return {
            "data": i.data.isoformat(),
            "casa": i.casa,
            "ospite": i.ospite,
            "gol_casa": i.punti_casa,
            "gol_ospite": i.punti_ospite,
            "in_porta_casa": p.stat.in_porta[0] if p.stat.completa else None,
            "in_porta_ospite": p.stat.in_porta[1] if p.stat.completa else None,
            "casa_espn": casa_espn if stessa else None,
            "gol": [
                {k: g.get(k) for k in ("minuto", "marcatore", "squadra", "tipo")}
                for g in cr.get("gol") or []
            ] if stessa else [],
        }

    risultati = [
        {
            "giornata": n if n > 0 else n + 1000,
            "stagione_scorsa": n < 0,
            "partite": sorted(
                (riga_risultato(p) for p in gruppo), key=lambda r: r["data"]
            ),
        }
        for n, gruppo in sorted(per_giornata.items(), reverse=True)
    ][:8]

    return {
        "slug": c.slug, "nome": c.nome, "paese": c.paese, "bandiera": c.bandiera,
        "livello": c.livello, "principale": c.principale,
        "partite_storico": len(storico),
        "partite_stagione": len(stagione),
        "stagione": NOME_STAGIONE,
        "stagione_precedente": NOME_STAGIONE_PRECEDENTE,
        "giornate_giocate": n_giornate,
        "finestra_statistiche": FINESTRA,
        "conversione": arrotonda(conv, 4),
        "vantaggio_casa": arrotonda(modello.vantaggio_casa, 4),
        "squadre": squadre,
        "finestre": finestre,
        "composizione_finestre": composizione,
        "calendario": righe,
        "schede": schede,
        "classifica": classifica,
        "risultati": risultati,
        "sorprese": sorprese(stagione, c),
        "stagione_completa": stagione_completa(c, set(stat) | attuali, stagione),
        "marcatori": marcatori(cronaca),
        "chicche": [x.come_dizionario()
                    for x in motore_chicche.per_campionato(storico, c, attuali,
                                                           INIZIO_STAGIONE)],
    }


def stagione_completa(c, nostre_squadre: set[str], storico=()) -> dict | None:
    """Il calendario dell'intera stagione, giornata per giornata.

    Viene da openfootball, che pubblica il calendario ufficiale con il numero
    di giornata scritto. football-data ne da' solo una settimana, quindi senza
    questa fonte il sito non potrebbe dire quando gioca una squadra fra un mese.

    I nomi delle due fonti non coincidono ("FC Internazionale Milano" contro
    "Inter") e vanno riconciliati, altrimenti il calendario non si collega ne'
    alle statistiche ne' alle schede partita.

    **I punteggi pero' non si prendono da openfootball.** Loro aggiornano una
    volta a settimana, e il 6 settembre la terza giornata era ancora tutta a
    trattini nonostante avessimo i risultati da due giorni: la stessa pagina
    mostrava Inter-Napoli 3-2 nella sezione Risultati e Inter — Napoli qui
    sotto. Il calendario e' loro, il risultato e' nostro: si prende da
    `storico`, che tiene insieme football-data ed ESPN, e da openfootball resta
    solo la struttura delle giornate.
    """
    partite, alias = openfootball.carica(c.slug)
    if not partite:
        return None

    # Dalla forma canonica al nome che usiamo noi ovunque nel sito.
    verso_nostro = {
        openfootball.normalizza(n, alias): n for n in nostre_squadre
    }

    def nostro(nome: str) -> str | None:
        return verso_nostro.get(openfootball.normalizza(nome, alias))

    # I nostri risultati, indicizzati per coppia di squadre. La data si
    # confronta dopo con tolleranza: le fonti non concordano sempre sul giorno.
    nostri: dict[tuple[str, str], list] = defaultdict(list)
    for x in storico:
        i = x.incontro
        nostri[(i.casa, i.ospite)].append((i.data, i.punti_casa, i.punti_ospite))

    def risultato(casa, ospite, quando):
        for data, gc, go in nostri.get((casa, ospite), ()):
            if abs((data - quando).days) <= 3:
                return gc, go
        return None, None

    per_giornata: dict[int, list] = defaultdict(list)
    non_risolte = 0
    for p in partite:
        casa, ospite = nostro(p.casa), nostro(p.ospite)
        if not casa or not ospite:
            non_risolte += 1

        # Prima i nostri, che sono freschi; openfootball come riserva per le
        # partite piu' vecchie di quanto arrivi il nostro storico.
        gc, go = (risultato(casa, ospite, p.data) if casa and ospite else (None, None))
        if gc is None:
            gc, go = p.gol_casa, p.gol_ospite

        per_giornata[p.giornata].append({
            "data": p.data.isoformat(),
            "ora": p.ora,
            # Il nome nostro quando lo conosciamo, quello di openfootball
            # altrimenti: meglio una riga con un nome diverso che una mancante.
            "casa": casa or p.casa,
            "ospite": ospite or p.ospite,
            "collegabile": bool(casa and ospite),
            "gol_casa": gc,
            "gol_ospite": go,
            "giocata": gc is not None,
        })

    giornate_ordinate = sorted(per_giornata)
    # La giornata "corrente" e' la prima che non sia interamente giocata.
    corrente = next(
        (n for n in giornate_ordinate
         if any(not x["giocata"] for x in per_giornata[n])),
        giornate_ordinate[-1] if giornate_ordinate else 1,
    )
    return {
        "giornate": [
            {"numero": n,
             "partite": sorted(per_giornata[n], key=lambda x: (x["data"], x["ora"]))}
            for n in giornate_ordinate
        ],
        "corrente": corrente,
        "totale": len(giornate_ordinate),
        "non_risolte": non_risolte,
    }


def sorprese(storico, c, quante: int = 40) -> list[dict]:
    """I risultati recenti che il gioco non spiega.

    Non e' cronaca: della partita sappiamo solo i numeri, e arrivano con un
    paio di giorni di ritardo. Ma il taglio che possiamo dare e' quello che
    nessuno da', perche' richiede di guardare i tiri invece del tabellino:
    **quella vittoria era meritata o e' stata varianza?**

    Chi vince tirando in porta molto meno dell'avversario ha vinto contro il
    gioco, e quel risultato tende a non ripetersi. Chi perde dominando ai tiri
    tende a raddrizzarla. Sono le due situazioni che il pubblico legge sempre
    al contrario, perche' la classifica registra solo il punteggio.
    """
    recenti = [p for p in storico if p.stat.completa][-quante:]
    fuori = []
    for p in recenti:
        i = p.incontro
        casa_p, ospite_p = p.stat.in_porta
        esito = p.esito
        if esito == 1:
            continue                       # un pareggio non sorprende nessuno
        vincitore_casa = esito == 0
        tiri_vincitore = casa_p if vincitore_casa else ospite_p
        tiri_perdente = ospite_p if vincitore_casa else casa_p
        scarto = tiri_perdente - tiri_vincitore
        if scarto < 3:
            continue                       # ha vinto chi ha creato di piu': normale

        fuori.append({
            "campionato": c.nome, "bandiera": c.bandiera, "slug": c.slug,
            "data": i.data.isoformat(),
            "casa": i.casa, "ospite": i.ospite,
            "gol_casa": i.punti_casa, "gol_ospite": i.punti_ospite,
            "in_porta_casa": casa_p, "in_porta_ospite": ospite_p,
            "vincitore": i.casa if vincitore_casa else i.ospite,
            "perdente": i.ospite if vincitore_casa else i.casa,
            "scarto_tiri": scarto,
        })
    fuori.sort(key=lambda x: (x["scarto_tiri"], x["data"]), reverse=True)
    return fuori[:3]


def articolo_campionato(l: dict) -> dict | None:
    """Il pezzo del giorno di un singolo campionato.

    Ventidue articoli invece di uno. Non e' quantita' per la quantita': chi
    guarda la Ligue 2 non ha nessun motivo di leggere un riassunto in cui la
    Ligue 2 compare in una riga su venti, e un pezzo per campionato e' anche
    l'unica forma che un motore di ricerca sa indicizzare per "Ligue 2".

    Il testo si costruisce dai numeri, sempre. Dove non c'e' un numero non c'e'
    una frase: preferiamo un articolo corto a uno gonfiato con aggettivi.
    """
    risultati = l.get("risultati") or []
    ultima = next((g for g in risultati if not g.get("stagione_scorsa")), None)
    classifica = l.get("classifica") or []
    if not classifica:
        return None

    sezioni = []

    if ultima and ultima["partite"]:
        partite = ultima["partite"]
        gol = sum(p["gol_casa"] + p["gol_ospite"] for p in partite)
        goleada = max(partite, key=lambda p: abs(p["gol_casa"] - p["gol_ospite"]))
        scarto = abs(goleada["gol_casa"] - goleada["gol_ospite"])
        righe = [
            f"Nella {ultima['giornata']}ª giornata sono stati segnati {gol} gol "
            f"in {len(partite)} partite, {gol / len(partite):.1f} a incontro."
        ]
        if scarto >= 3:
            vince = goleada["casa"] if goleada["gol_casa"] > goleada["gol_ospite"] else goleada["ospite"]
            righe.append(
                f"Il risultato più netto è stato {goleada['casa']} "
                f"{goleada['gol_casa']}-{goleada['gol_ospite']} {goleada['ospite']}: "
                f"{vince} ha vinto con {scarto} gol di scarto."
            )
        sezioni.append({"titolo": f"La {ultima['giornata']}ª giornata", "righe": righe})

    def punti(n: int) -> str:
        return f"{n} punto" if n == 1 else f"{n} punti"

    def partite_n(n: int) -> str:
        return f"{n} partita" if n == 1 else f"{n} partite"

    prima = classifica[0]
    righe = [
        f"In testa c'è {prima['squadra']} con {punti(prima['punti'])} in "
        f"{partite_n(prima['giocate'])}."
    ]
    # Chi sta raccogliendo molto piu' o molto meno di quanto il gioco direbbe.
    fortunata = max(classifica, key=lambda r: r["scarto_punti"])
    sfortunata = min(classifica, key=lambda r: r["scarto_punti"])
    if fortunata["scarto_punti"] >= 2:
        righe.append(
            f"{fortunata['squadra']} ha {punti(fortunata['punti'])} ma i tiri in "
            f"porta ne direbbero {fortunata['punti_attesi']}: è la squadra che "
            f"sta raccogliendo di più rispetto a quanto crea."
        )
    if sfortunata["scarto_punti"] <= -2:
        righe.append(
            f"All'opposto {sfortunata['squadra']}, ferma a "
            f"{punti(sfortunata['punti'])} contro i {sfortunata['punti_attesi']} "
            f"attesi dal gioco."
        )
    sezioni.append({"titolo": "La classifica, e quella del gioco", "righe": righe})

    return {
        "slug": l["slug"], "campionato": l["nome"], "bandiera": l["bandiera"],
        "paese": l["paese"],
        "titolo": f"{l['nome']}: cosa dicono i numeri",
        "sommario": (
            f"{prima['squadra']} in testa con {punti(prima['punti'])}"
            + (f", {ultima['giornata']}ª giornata archiviata" if ultima else "")
            + "."
        ),
        "sezioni": sezioni,
        "chicche": l.get("chicche", []),
        "sorprese": l.get("sorprese", []),
        "giornate_giocate": l.get("giornate_giocate", 0),
    }


def articolo(leghe: list[dict]) -> dict:
    """L'articolo del giorno, costruito dai numeri e non dalle opinioni.

    Non contiene consigli di gioco: contiene fatti misurati e il perche'
    meritano attenzione. E' la differenza fra una rubrica statistica e un sito
    di pronostici, e sta tutta nel modo in cui sono scritte queste righe.
    """
    tutte = [(l, s) for l in leghe for s in l["squadre"] if s["in_porta_totali"] > 40]
    sopra = sorted(tutte, key=lambda x: x[1]["scarto_conversione"], reverse=True)[:5]
    sotto = sorted(tutte, key=lambda x: x[1]["scarto_conversione"])[:5]

    partite = [(l, p) for l in leghe for p in l["calendario"]
               if p["margine"] is not None]
    care = sorted(partite, key=lambda x: x[1]["margine"], reverse=True)[:5]
    convenienti = sorted(partite, key=lambda x: x[1]["margine"])[:5]

    def voce(l, s):
        return {"campionato": l["nome"], "bandiera": l["bandiera"], **s}

    def voce_partita(l, p):
        return {"campionato": l["nome"], "bandiera": l["bandiera"], "slug": l["slug"],
                "id": p["id"], "casa": p["casa"], "ospite": p["ospite"],
                "data": p["data"], "ora": p["ora"], "margine": p["margine"]}

    tutte_sorprese = [s for l in leghe for s in l.get("sorprese", [])]
    tutte_sorprese.sort(key=lambda x: x["scarto_tiri"], reverse=True)

    return {
        "data": date.today().isoformat(),
        "partite_in_programma": sum(len(l["calendario"]) for l in leghe),
        "campionati": len(leghe),
        "sorprese": tutte_sorprese[:6],
        "segnano_piu_di_quanto_creano": [voce(l, s) for l, s in sopra],
        "segnano_meno_di_quanto_creano": [voce(l, s) for l, s in sotto],
        "partite_piu_care": [voce_partita(l, p) for l, p in care],
        "partite_meno_care": [voce_partita(l, p) for l, p in convenienti],
    }


def registra_indirizzi(partite: list[dict]) -> None:
    """Aggiunge al registro gli indirizzi di stanotte e dice se ne manca qualcuno.

    Il registro cresce soltanto: un indirizzo pubblicato una volta resta
    dentro per sempre, e da lì si vede quando la sua pagina sparisce senza un
    rinvio. Vedi `engine/indirizzi.py` per le tre volte in cui è successo.

    Qui si avvisa e basta: il guaio, quello che fa diventare rosso il turno,
    lo dichiara la sentinella dopo la pubblicazione. Un registro che non si
    legge non si sovrascrive — riscriverlo con le sole pagine di oggi vorrebbe
    dire dimenticare tutte le altre.
    """
    try:
        registro = indirizzi.carica()
    except (OSError, ValueError) as errore:
        print(f"  ! dati/indirizzi.json non si legge, non lo tocco: {errore}")
        return
    nuovi = indirizzi.aggiungi(registro, partite, oggi_utc().isoformat())
    indirizzi.salva(registro)
    print(f"  {indirizzi.REGISTRO.relative_to(RADICE)}  "
          f"({len(registro):,} indirizzi, {nuovi} nuovi)")
    righe = indirizzi.racconta(
        indirizzi.persi(registro, partite, indirizzi.carica_rinvii()))
    for n, riga in enumerate(righe):
        print(f"  {'! ' if n == 0 else ''}{riga}")


def scrivi(nome: str, dati) -> None:
    USCITA.mkdir(parents=True, exist_ok=True)
    percorso = USCITA / nome
    percorso.write_text(json.dumps(dati, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  {percorso.relative_to(RADICE)}  ({percorso.stat().st_size:,} byte)")


def main() -> int:
    print("Scarico il calendario…")
    cal = calendario()
    print(f"  {len(cal)} partite in programma\n")

    leghe = []
    # Il materiale per i confronti fra campionati: (catalogo, partite). Si
    # raccoglie qui perche' le chicche trasversali — dove si segna di piu', dove
    # l'arbitro estrae di piu' — hanno senso solo guardando tutti i tornei
    # insieme, e a quel punto lo storico di ciascuno e' gia' stato caricato.
    materiale_chicche: list[tuple] = []
    oggi = date.today()
    for c in CAMPIONATI:
        storico = carica(c.slug, STORIA)
        cal = allinea_calendario(cal, c.slug,
                                 {p.incontro.casa for p in storico[-400:]}
                                 | {p.incontro.ospite for p in storico[-400:]})

        # Il buco che ESPN riempie: football-data pubblica a turno concluso e
        # puo' arrivare con giorni di ritardo, cosi' il sito resta fermo mentre
        # il campionato va avanti. Qui si prendono da ESPN le partite gia'
        # giocate che football-data non ha ancora, e le statistiche avanzate
        # che non avra' mai.
        #
        # I nomi contro cui abbinare sono quelli della *stagione in corso* —
        # dalle partite gia' giocate e dal calendario. Usare tutto lo storico
        # metterebbe in gara squadre retrocesse anni fa, e una somiglianza di
        # troppo e' precisamente il modo in cui i gol finiscono nella squadra
        # sbagliata.
        nomi_estesi: dict[str, str] = {}
        cronache: dict[tuple, dict] = {}
        stadi: dict[tuple, dict] = {}
        in_corso = [p for p in storico if p.incontro.data >= INIZIO_STAGIONE]
        # Stesso ripiego di `elabora`: senza, con football-data giu' l'insieme
        # e' vuoto e ESPN non viene interrogato.
        viste = ({p.incontro.casa for p in storico[-400:]}
                 | {p.incontro.ospite for p in storico[-400:]})
        squadre_note = sorted(
            {p.incontro.casa for p in in_corso} | {p.incontro.ospite for p in in_corso}
            | {p.casa for p in cal if p.campionato == c.slug}
            | {p.ospite for p in cal if p.campionato == c.slug}
            or viste
        )
        if squadre_note:
            recenti, _, estesi = espn.aggiorna(c.slug, squadre_note, INIZIO_STAGIONE, oggi)
            nomi_estesi.update(estesi)
            # La cronaca, indicizzata per squadre e data: serve a `elabora` per
            # attaccarla alle schede delle partite giocate.
            # Lo stadio delle partite ancora da giocare. `elabora` rifara' la
            # stessa chiamata per il calendario, ma la risposta e' in cache nel
            # modulo per questo giro: non sono due richieste.
            for f in espn.in_programma(c.slug, squadre_note, oggi,
                                       oggi + timedelta(days=ORIZZONTE + 1)):
                if f.get("stadio"):
                    stadi[(f["casa"], f["ospite"])] = f["stadio"]
            for r in recenti:
                if r.stadio:
                    stadi[(r.casa, r.ospite)] = r.stadio
                if r.gol or r.formazioni:
                    # Chiave senza data: ESPN e football-data non concordano
                    # sempre sul giorno, e cercando la corrispondenza esatta non
                    # si trovava mai niente. Una coppia casa-ospite si ripete al
                    # massimo una volta a stagione in quest'ordine, quindi basta.
                    cronache[(r.casa, r.ospite)] = {
                        "data": r.data.isoformat(),
                        "gol": r.gol, "cartellini": r.cartellini,
                        "formazioni": r.formazioni,
                    }
            storico, arricchite, aggiunte = fondi(storico, recenti, c.slug)
            if aggiunte or arricchite:
                print(f"  {c.etichetta:34s} ESPN: +{aggiunte} partite,"
                      f" {arricchite} arricchite")

        stagione = [p for p in storico if p.incontro.data >= INIZIO_STAGIONE]
        dati = elabora(c, storico, stagione, cal, nomi_estesi, cronache, stadi)
        if not dati:
            print(f"  {c.etichetta:34s} dati insufficienti, salto")
            continue
        leghe.append(dati)
        materiale_chicche.append((c, storico))
        print(f"  {c.etichetta:34s} {len(storico):5d} storico ·"
              f" {dati['giornate_giocate']:2d} giornate {NOME_STAGIONE} ·"
              f" {len(dati['calendario']):2d} in programma ·"
              f" campo {dati['vantaggio_casa']:+.3f}")

    # La protezione che conta: non pubblicare un sito impoverito.
    #
    # Il 6 settembre football-data rispondeva 503 su tutto. La generazione
    # moriva subito, e per una volta ci ha salvati: se fosse arrivata in fondo
    # avrebbe scritto un sito con zero campionati e l'avrebbe committato,
    # cancellando quello buono. Ora che le fonti che cadono non fermano piu' il
    # lavoro, quel paracadute involontario non c'e' piu' e va messo apposta.
    #
    # Il confronto e' con quello che sta gia' nel repository: se questo giro ha
    # prodotto molto meno, qualcosa e' andato storto a monte e il sito di ieri
    # vale piu' di quello di oggi.
    prima = USCITA / "campionati.json"
    if prima.exists():
        try:
            quanti_prima = len(json.loads(prima.read_text(encoding="utf-8"))["campionati"])
        except (json.JSONDecodeError, KeyError):
            quanti_prima = 0
        if quanti_prima and len(leghe) < quanti_prima * 0.75:
            print()
            print(f"Mi fermo: {len(leghe)} campionati contro i {quanti_prima} di prima.")
            print("Le fonti devono essere in difficolta'. Meglio il sito di ieri")
            print("che uno dimezzato: non scrivo niente.")
            return 1

    # Contare i campionati non basta, e l'ho scoperto provandolo: con le fonti
    # a terra escono ventidue campionati **vuoti**, la guardia li conta tutti e
    # ventidue ed e' contenta, e si pubblica un sito senza una classifica
    # dentro. Quello che va pesato e' il contenuto.
    adesso = sum(len(l.get("squadre") or []) for l in leghe)
    vecchio = USCITA / "squadre.json"
    if vecchio.exists():
        try:
            precedenti = json.loads(vecchio.read_text(encoding="utf-8"))["campionati"]
            quante_prima = sum(len(v) for v in precedenti.values())
        except (json.JSONDecodeError, KeyError, AttributeError):
            quante_prima = 0
        if quante_prima and adesso < quante_prima * 0.75:
            print()
            print(f"Mi fermo: {adesso} squadre con statistiche contro le "
                  f"{quante_prima} di prima, su {len(leghe)} campionati.")
            print("Le fonti devono essere in difficolta'. Meglio il sito di ieri")
            print("che uno svuotato: non scrivo niente.")
            return 1

    print()
    indice = [{k: v for k, v in l.items()
               if k not in ("squadre", "calendario", "schede", "sorprese",
                            "classifica", "risultati", "stagione_completa",
                            "finestre", "chicche", "marcatori")}
              for l in leghe]
    # Due date diverse, e tenerle separate e' il punto.
    #
    # `generato_il` dice quando abbiamo guardato. `dati_fino_al` dice fin dove
    # arrivano i risultati che abbiamo trovato. Le fonti pubblicano a turno
    # concluso, un paio di volte a settimana: fra il venerdi' e la domenica si
    # gioca e non esce niente, e un sito che mostra solo "ultimo aggiornamento:
    # stanotte" sembra rotto proprio quando sta funzionando. Con tutt'e due si
    # legge la differenza fra "il nostro processo si e' inceppato" e "il turno
    # non e' ancora finito", che per chi guarda non e' la stessa cosa.
    giocate = [p["data"] for l in leghe for g in l["risultati"] for p in g["partite"]]
    scrivi("campionati.json", {"generato_il": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "dati_fino_al": max(giocate) if giocate else None,
                               "fonte": "football-data.co.uk",
                               "campionati": indice})
    scrivi("calendario.json", {"campionati": {l["slug"]: l["calendario"] for l in leghe}})
    scrivi("squadre.json", {"campionati": {l["slug"]: l["squadre"] for l in leghe}})
    scrivi("finestre.json", {
        "disponibili": list(FINESTRE),
        "predefinita": FINESTRA,
        "campionati": {l["slug"]: {"dati": l["finestre"],
                                   "composizione": l["composizione_finestre"]}
                       for l in leghe},
    })
    scrivi("classifiche.json", {"campionati": {l["slug"]: l["classifica"] for l in leghe}})
    scrivi("risultati.json", {"campionati": {l["slug"]: l["risultati"] for l in leghe}})
    scrivi("stagione.json", {"campionati": {
        l["slug"]: l["stagione_completa"] for l in leghe if l["stagione_completa"]
    }})
    partite = [s for l in leghe for s in l["schede"]]
    scrivi("schede.json", {"partite": partite})
    scrivi("articolo.json", articolo(leghe))

    pezzi = [a for a in (articolo_campionato(l) for l in leghe) if a]
    scrivi("articoli.json", {"data": date.today().isoformat(), "pezzi": pezzi})
    scrivi("marcatori.json", {
        "campionati": {l["slug"]: l.get("marcatori", []) for l in leghe},
    })
    scrivi("chicche.json", {
        "data": date.today().isoformat(),
        "confronti": [x.come_dizionario()
                      for x in motore_chicche.confronti(materiale_chicche, INIZIO_STAGIONE.year)],
        "per_campionato": {l["slug"]: l.get("chicche", []) for l in leghe},
    })
    # Il materiale degli articoli con i dati: stagioni intere, non la finestra
    # delle ultime venti partite. Vedi `engine/fra_campionati.py` per il perche'.
    scrivi("fra_campionati.json", {
        "generato_il": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **fra_campionati.per_campionato(materiale_chicche, INIZIO_STAGIONE.year),
    })
    # I minuti dei gol: solo la stagione in corso, dai tabellini ESPN, che sono
    # l'unica fonte con il minuto. Protetto come le coppe: se si rompe resta
    # il file di ieri, e l'articolo con i numeri di ieri.
    try:
        scrivi("minuti.json", {
            "generato_il": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **minuti_dei_gol.per_il_sito(partite, INIZIO_STAGIONE, CAMPIONATI),
        })
    except Exception as errore:
        print(f"  ! minuti dei gol: {errore!r}")

    # La verifica dei punti attesi sulle stagioni concluse: andata contro
    # ritorno, dieci stagioni dai CSV che stanno nel repository. Protetta come
    # i minuti: se si rompe resta il file di ieri.
    try:
        concluse = []
        for c in CAMPIONATI:
            for s in stagioni(2015, INIZIO_STAGIONE.year):
                csv = GREZZI / f"{c.slug}-{s}.csv"     # solo quelle gia' su disco
                if csv.exists():
                    concluse.append((c.slug, f"20{s[:2]}/{s[2:]}", leggi(csv, c.slug)))
        scrivi("punti_attesi.json", {
            "generato_il": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **verifica_attesi.per_il_sito(concluse),
        })
    except Exception as errore:
        print(f"  ! punti attesi: {errore!r}")

    # La quota salvezza della Serie A sulle stagioni concluse, dagli stessi CSV.
    # Le retrocesse sono le squadre che la stagione dopo non ci sono piu'.
    try:
        anni = stagioni(2015, INIZIO_STAGIONE.year + 1)    # l'ultima e' quella in corso
        storia = []
        for s, dopo in zip(anni, anni[1:]):
            csv, poi = GREZZI / f"serie-a-{s}.csv", GREZZI / f"serie-a-{dopo}.csv"
            if not csv.exists():
                continue
            nomi = None
            if poi.exists():
                nomi = {x for p in leggi(poi, "serie-a") for x in (p.incontro.casa, p.incontro.ospite)}
            storia.append((f"20{s[:2]}/{s[2:]}", leggi(csv, "serie-a"), nomi))
        scrivi("salvezza.json", {
            "generato_il": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **salvezza.per_il_sito(storia),
        })
    except Exception as errore:
        print(f"  ! quota salvezza: {errore!r}")

    # Le neopromosse, in tutti i campionati: chi sale e chi torna subito giu',
    # dalla presenza delle squadre nelle stagioni dei CSV, fino a quella in corso.
    try:
        anni = stagioni(2015, INIZIO_STAGIONE.year + 1)
        per_campionato = {}
        for c in CAMPIONATI:
            file = [(f"20{s[:2]}/{s[2:]}", GREZZI / f"{c.slug}-{s}.csv") for s in anni]
            per_campionato[c.slug] = [(nome, leggi(f, c.slug) if f.exists() else None) for nome, f in file]
        scrivi("neopromosse.json", {
            "generato_il": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **neopromosse.per_il_sito(per_campionato),
        })
    except Exception as errore:
        print(f"  ! neopromosse: {errore!r}")

    # Le coppe sono un di piu': un guasto qui non deve fermare i campionati. Se
    # ESPN e' giu', `coppe` costruisce dall'archivio; se va storto qualcos'altro
    # resta il file di ieri, e la sentinella se ne accorge dalle partite ferme.
    try:
        nomi = {l["slug"]: [s["squadra"] for s in l["squadre"]] for l in leghe}
        scrivi("coppe.json", coppe.aggiorna_tutte(nomi, INIZIO_STAGIONE.year))
    except Exception as errore:
        print(f"  ! coppe: {errore}")

    # Il registro degli indirizzi per ultimo, e protetto come le coppe: è una
    # sorveglianza, e un suo guasto non deve fermare la pubblicazione dei dati.
    # Se si rompe, si rompe anche la sentinella che usa le stesse funzioni, e
    # il turno diventa rosso.
    try:
        registra_indirizzi(partite)
    except Exception as errore:
        print(f"  ! registro degli indirizzi: {errore!r}")

    print("\nFatto: dati veri, nessuna simulazione.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
