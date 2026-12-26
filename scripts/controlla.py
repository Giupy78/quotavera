"""La sentinella: guarda i dati pubblicati e dice se hanno senso.

Perche' esiste.
---------------
Il 20 settembre il sito pubblicava da tre settimane la classifica di Serie A
con **una partita giocata**. Nel frattempo: sedici turni notturni su sedici
riusciti, nessuna mail di errore, nessuna pagina rotta, il commit dei dati
ogni notte puntuale. Il processo *riusciva* — rigenerava semplicemente sempre
gli stessi numeri.

Nessuno dei controlli che avevamo poteva accorgersene, perche' guardavano tutti
**se il lavoro era andato a buon fine**, non **se il risultato aveva senso**.
Anche l'avviso in fondo al sito guarda quando abbiamo girato, non cosa abbiamo
prodotto: con un processo che gira due volte al giorno restava verde mentre i
dati invecchiavano di tre settimane.

Questo script fa l'unica domanda che li avrebbe scoperti: *quello che abbiamo
pubblicato somiglia a quello che e' successo in campo?*

Come va usato.
--------------
Gira **dopo** la pubblicazione, non prima. Un dato in ritardo non e' una buona
ragione per non pubblicare: il sito con i dati di ieri vale piu' di nessun
sito. Serve a far diventare rosso il turno — e quindi a far partire la mail —
lasciando che il sito esca comunque.

    python scripts/controlla.py

Esce con 1 se qualcosa non torna, con 0 se e' tutto a posto.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE))

from engine import indirizzi  # noqa: E402
from engine.dati import espn  # noqa: E402

DATI = RADICE / "sito" / "src" / "dati"
GREZZI = RADICE / "data" / "grezzi"
ESPN = RADICE / "dati" / "espn"
PRONOSTICI = RADICE / "dati" / "pronostici"

# Quanti giorni puo' restare una partita senza risultato prima di essere
# sospetta. Due bastano: football-data pubblica a turno concluso, ma ESPN entro
# pochi minuti dal fischio, e da quando ci sono tutt'e due il ritardo normale e'
# di poche ore.
GIORNI_TOLLERATI = 2

# Quante partite senza risultato tollerare in un campionato prima di dirlo.
# Una sola e' quasi sempre un rinvio vero — succede, e non e' un guasto nostro.
# Due o piu' nello stesso campionato vuol dire che manca un turno.
RINVII_PLAUSIBILI = 1

# Oltre questi giorni senza una partita nuova, una fonte e' ferma. Le soglie
# sono diverse perche' i due ritmi sono diversi: ESPN pubblica subito,
# football-data a turno concluso e con calma.
ESPN_FERMO = 5
FOOTBALL_DATA_FERMO = 12

# Il sito pubblicato dichiara qui il commit da cui è stato compilato (vedi
# `sito/src/pages/versione.txt.ts`).
VERSIONE_PUBBLICATA = "https://quotavera.it/versione.txt"

# Quanto aspettare che Cloudflare metta online l'ultimo commit. La sentinella
# gira subito dopo il push, e la build di solito arriva in un minuto e mezzo:
# dieci minuti sono un margine largo, e si aspettano tutti solo quando
# qualcosa è andato storto davvero.
ATTESA_PUBBLICAZIONE = 10 * 60
OGNI = 20


def _carica(nome: str) -> dict:
    return json.loads((DATI / nome).read_text(encoding="utf-8"))


def _ultima_partita_nel_csv(percorso: Path) -> date | None:
    """L'ultima data presente in un CSV di football-data."""
    import csv

    try:
        with percorso.open(encoding="utf-8-sig", errors="replace", newline="") as f:
            date_trovate = []
            for riga in csv.DictReader(f):
                testo = (riga.get("Date") or "").strip()
                for formato in ("%d/%m/%Y", "%d/%m/%y"):
                    try:
                        date_trovate.append(datetime.strptime(testo, formato).date())
                        break
                    except ValueError:
                        continue
        return max(date_trovate, default=None)
    except OSError:
        return None


def controlla() -> tuple[list[str], list[str]]:
    """Restituisce (guai, avvisi).

    La distinzione e' costata cara per impararla. La prima versione trattava
    tutto allo stesso modo, e dal 25 settembre ha fatto fallire **trentatre'
    turni di fila** per una cosa che non toccava nessun lettore: football-data
    aveva smesso di pubblicare, ma ESPN copriva tutto e il sito era aggiornato
    al giorno prima.

    Trentatre' mail identiche equivalgono a nessuna mail. E infatti, nascosto
    dietro quel rumore, c'era un guasto vero che nessuno ha guardato per tre
    settimane: l'archivio dei pronostici non veniva committato, quindi ogni
    notte veniva scritto e buttato via.

    Da qui la regola: **si fallisce su cio' che il lettore vede**, e si avvisa
    su cio' che potrebbe diventare un problema. Una fonte ferma mentre l'altra
    copre e' un avviso. Tutt'e due ferme, o i risultati che non arrivano in
    pagina, sono un guaio.
    """
    guai: list[str] = []
    avvisi: list[str] = []
    oggi = date.today()

    campionati = _carica("campionati.json")
    nomi = {c["slug"]: c["nome"] for c in campionati["campionati"]}

    # --- 1. i risultati stanno dietro al calendario? ----------------------
    #
    # E' il controllo che avrebbe scoperto i due guasti di settembre: le partite
    # c'erano nel calendario di stagione, erano passate da settimane, e il
    # punteggio non arrivava mai.
    limite = (oggi - timedelta(days=GIORNI_TOLLERATI)).isoformat()
    stagione = _carica("stagione.json")["campionati"]
    in_ritardo: dict[str, list[str]] = defaultdict(list)
    for slug, dati in stagione.items():
        for giornata in dati["giornate"]:
            for p in giornata["partite"]:
                if p["data"] < limite and not p["giocata"]:
                    in_ritardo[slug].append(f"{p['data']} {p['casa']}-{p['ospite']}")
    for slug, elenco in sorted(in_ritardo.items()):
        if len(elenco) > RINVII_PLAUSIBILI:
            guai.append(
                f"{nomi.get(slug, slug)}: {len(elenco)} partite chiuse da oltre "
                f"{GIORNI_TOLLERATI} giorni senza risultato "
                f"(es. {elenco[0]})"
            )

    # --- 2. le fonti stanno producendo? -----------------------------------
    #
    # Una fonte ferma non e' di per se' un guaio: ne abbiamo due apposta. Lo
    # diventa quando si fermano tutte e due, perche' allora siamo ciechi.
    fonti_ferme: dict[str, list[str]] = {"espn": [], "football-data": []}
    # Da quando ogni fonte tace, campionato per campionato: serve per chiedere
    # a ESPN se in quei giorni c'era davvero qualcosa da raccontare.
    tace_da: dict[tuple[str, str], date] = {}
    for slug in nomi:
        archivio = ESPN / f"{slug}.json"
        if not archivio.exists():
            continue
        try:
            dati = json.loads(archivio.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            guai.append(f"{nomi[slug]}: l'archivio ESPN non si legge")
            continue
        ultima = max((v["data"] for v in dati.values()), default=None)
        if ultima and (oggi - date.fromisoformat(ultima)).days > ESPN_FERMO:
            fonti_ferme["espn"].append(nomi[slug])
            tace_da[("espn", nomi[slug])] = date.fromisoformat(ultima)

    stagione_corrente = max(
        (p.name.rsplit("-", 1)[1][:4] for p in GREZZI.glob("*-*.csv")
         if p.stem.rsplit("-", 1)[-1].isdigit()),
        default=None,
    )
    if stagione_corrente:
        for slug in nomi:
            f = GREZZI / f"{slug}-{stagione_corrente}.csv"
            if not f.exists():
                continue
            ultima = _ultima_partita_nel_csv(f)
            if ultima and (oggi - ultima).days > FOOTBALL_DATA_FERMO:
                fonti_ferme["football-data"].append(nomi[slug])
                tace_da[("football-data", nomi[slug])] = ultima

    # Una fonte che tace mentre il campionato e' in pausa non e' ferma: non ha
    # niente da dire. Natale 2026: Ligue 1 ferma dal 13 dicembre al 2 gennaio,
    # e il turno falliva due volte al giorno per "nessuna fonte aggiornata".
    # Si chiede a ESPN quante partite c'erano in calendario dal giorno dopo
    # l'ultima che abbiamo fino a ieri: zero vuol dire pausa. Se ESPN non
    # risponde, o il campionato non lo copre, resta tutto com'era: nel dubbio
    # si avvisa.
    slug_di = {v: k for k, v in nomi.items()}
    in_pausa: set[str] = set()
    for (fonte, nome), dal in tace_da.items():
        lega = espn.LEGHE.get(slug_di.get(nome, ""))
        if not lega:
            continue
        previste = espn.partite_in_calendario(
            lega, dal + timedelta(days=1), oggi - timedelta(days=1))
        if previste == 0:
            fonti_ferme[fonte].remove(nome)
            in_pausa.add(nome)
    if in_pausa:
        avvisi.append(f"in pausa, senza partite da giocare: {', '.join(sorted(in_pausa))}")

    # Il verdetto sulle fonti: ferme tutte e due vuol dire che non arrivera'
    # piu' niente, e quello e' un guaio. Una sola, con l'altra che copre, e'
    # una cosa da sapere e basta.
    # Ciechi si e' su **un campionato**, non in generale: ESPN fermo sulla Pro
    # League e football-data fermo sulla Ligue 2 sono due avvisi, non un guaio,
    # perche' su ciascuno dei due l'altra fonte sta lavorando. La prima versione
    # confrontava le due liste senza intersecarle e gridava al disastro ogni
    # volta che c'era un ritardo da una parte e uno dall'altra.
    al_buio = sorted(set(fonti_ferme["espn"]) & set(fonti_ferme["football-data"]))
    if al_buio:
        guai.append(
            f"nessuna fonte aggiornata per: {', '.join(al_buio[:4])}"
            + (f" e altri {len(al_buio) - 4}" if len(al_buio) > 4 else "")
            + ". Li' non arriva piu' niente."
        )
    for fonte, elenco in fonti_ferme.items():
        restanti = [x for x in elenco if x.split(" (")[0] not in al_buio]
        if restanti:
            avvisi.append(
                (f"{fonte} fermo sulla {restanti[0]} - l'altra fonte sta coprendo"
                 if len(restanti) == 1 else
                 f"{fonte} fermo su {len(restanti)} campionati "
                 f"(es. {restanti[0]}) - l'altra fonte sta coprendo")
            )

    # --- i pronostici tornano a casa? -------------------------------------
    #
    # Questo controllo nasce dal guasto che il rumore aveva nascosto: l'archivio
    # dei pronostici veniva scritto ogni notte sulla macchina di GitHub e perso
    # subito dopo, perche' non era fra i file da committare. Il codice
    # funzionava, il file esisteva, semplicemente non tornava a casa.
    #
    # Il modo per accorgersene non e' guardare se il processo riesce, ma se le
    # partite in programma hanno davvero un pronostico messo da parte.
    in_programma = [
        (slug, q)
        for slug, elenco in _carica("calendario.json")["campionati"].items()
        for q in elenco
    ]
    if in_programma:
        coperte = 0
        for slug, q in in_programma:
            archivio = PRONOSTICI / f"{slug}.json"
            if not archivio.exists():
                continue
            try:
                dati_arch = json.loads(archivio.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if q["id"] in dati_arch:
                coperte += 1
        quota = coperte / len(in_programma)
        if quota < 0.5:
            guai.append(
                f"solo {coperte} partite in programma su {len(in_programma)} hanno "
                f"un pronostico archiviato: l'archivio non sta tornando a casa"
            )
        elif quota < 0.9:
            avvisi.append(
                f"{coperte} partite in programma su {len(in_programma)} hanno "
                f"un pronostico archiviato"
            )

    # --- quante partite hanno un prezzo? ----------------------------------
    #
    # Le quote vengono solo da football-data, e solo dal suo file del
    # calendario, che copre due o tre giorni. Puo' restare magro anche quando i
    # risultati arrivano regolarmente: sono due file diversi. Il sito regge lo
    # stesso, ma meta' di cio' che ha di particolare — il confronto col mercato
    # — sparisce senza che niente lo dica.
    quotate = sum(
        1
        for elenco in _carica("calendario.json")["campionati"].values()
        for q in elenco
        if q.get("quote")
    )
    if in_programma and quotate / len(in_programma) < 0.1:
        avvisi.append(
            f"solo {quotate} {'partita' if quotate == 1 else 'partite'} su "
            f"{len(in_programma)} in programma ha le quote"
            if quotate == 1 else
            f"solo {quotate} partite su {len(in_programma)} in programma hanno "
            f"le quote"
        )

    # --- 3. le classifiche tornano? ---------------------------------------
    #
    # Aritmetica pura: se non torna, si e' rotto qualcosa nella fusione delle
    # fonti — una partita contata due volte, o attribuita alla squadra
    # sbagliata. Sono errori che sulla pagina non si vedono.
    for slug, tabella in _carica("classifiche.json")["campionati"].items():
        for r in tabella:
            if r["punti"] != 3 * r["vinte"] + r["pareggiate"]:
                guai.append(f"{nomi.get(slug, slug)}: i punti di {r['squadra']} non tornano")
            if r["giocate"] != r["vinte"] + r["pareggiate"] + r["perse"]:
                guai.append(f"{nomi.get(slug, slug)}: le partite di {r['squadra']} non tornano")
        fatti = sum(r["fatti"] for r in tabella)
        subiti = sum(r["subiti"] for r in tabella)
        if fatti != subiti:
            guai.append(
                f"{nomi.get(slug, slug)}: {fatti} gol fatti contro {subiti} subiti "
                f"(devono pareggiare: ogni gol e' fatto da uno e subito dall'altro)"
            )

    # --- 4. c'e' ancora un sito dentro i dati? ----------------------------
    squadre = _carica("squadre.json")["campionati"]
    vuoti = [nomi.get(s, s) for s, v in squadre.items() if not v]
    if vuoti:
        guai.append(f"campionati senza statistiche: {', '.join(vuoti)}")

    # --- 5. il calendario guarda avanti? ----------------------------------
    passate = [
        f"{nomi.get(slug, slug)} {p['data']} {p['casa']}-{p['ospite']}"
        for slug, elenco in _carica("calendario.json")["campionati"].items()
        for p in elenco
        if p["data"] < oggi.isoformat()
    ]
    if passate:
        guai.append(
            f"{len(passate)} partite gia' giocate ancora fra quelle in programma "
            f"(es. {passate[0]})"
        )

    # --- 6. i dati sono di stanotte? --------------------------------------
    generato = datetime.fromisoformat(campionati["generato_il"])
    ore = (datetime.now(timezone.utc) - generato).total_seconds() / 3600
    if ore > 30:
        guai.append(f"i dati sono stati generati {ore:.0f} ore fa")

    # --- 7. gli indirizzi già pubblicati portano ancora a qualcosa? --------
    guai += controlla_indirizzi(_carica("schede.json")["partite"])

    # Le coppe. Il guasto tipico e' lo stesso dei campionati: ESPN smette di
    # rispondere, il turno finisce verde e le partite restano "in programma" con
    # la data passata. Una o due possono essere rinvii veri; di piu' no.
    try:
        coppe = _carica("coppe.json")["coppe"]
    except (OSError, KeyError, json.JSONDecodeError):
        guai.append("le coppe non si leggono")
    else:
        for c in coppe:
            ferme = [p for p in c["partite"] if p.get("senza_risultato")]
            if len(ferme) > 3:
                guai.append(f"{c['nome']}: {len(ferme)} partite con la data passata e senza risultato")
            elif ferme:
                avvisi.append(f"{c['nome']}: {len(ferme)} partite con la data passata e senza risultato")
            senza = [p for p in c["partite"] if p.get("giocata") and not p.get("statistiche")]
            if len(senza) > 5:
                avvisi.append(f"{c['nome']}: {len(senza)} partite giocate senza tabellino")
            if not c["partite"]:
                guai.append(f"{c['nome']}: nessuna partita")

    # --- 8. quello che è online è l'ultimo commit? ------------------------
    #
    # Per ultimo, perché è l'unico che può dover aspettare.
    g, a = controlla_pubblicazione()
    guai += g
    avvisi += a

    return guai, avvisi


def _leggi_versione() -> tuple[str | None, str]:
    """Il commit dichiarato dal sito pubblicato, oppure (None, il perché).

    Un 404 non è un sito illeggibile: è un sito compilato prima che esistesse
    `/versione.txt`, quindi di sicuro non l'ultimo commit. Torna come stringa
    vuota, e la sentinella lo aspetta come un commit vecchio. Il primo collaudo
    dal vivo, il 9 novembre, l'ha trattato da sito illeggibile e ha rinunciato
    dopo tre tentativi, mentre la build era a metà.

    Con curl e non con urllib: Cloudflare risponde 403 al client di Python,
    mentre lascia passare curl. Il parametro in coda serve solo a non ricevere
    una copia tenuta in cache da prima della pubblicazione.
    """
    try:
        r = subprocess.run(
            ["curl", "-sS", "--max-time", "20", "-w", "\n%{http_code}",
             f"{VERSIONE_PUBBLICATA}?t={int(time.time())}"],
            capture_output=True, text=True, timeout=40,
        )
    except (OSError, subprocess.SubprocessError) as errore:
        return None, f"curl non parte ({errore})"
    if r.returncode != 0:
        return None, f"curl esce con {r.returncode}: {r.stderr.strip()[:120]}"
    corpo, _, codice = r.stdout.rpartition("\n")
    if codice == "404":
        return "", "risposta 404"
    if codice != "200":
        return None, f"risposta {codice}"
    sha = corpo.strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        return None, f"contenuto inatteso: {sha[:40]!r}"
    return sha, ""


def _ultimo_commit() -> str | None:
    """L'ultimo commit di main, chiesto al repository su GitHub.

    Non `HEAD` per prima cosa: se mentre la sentinella aspetta qualcuno spinge
    un commit nuovo, l'ultimo diventa quello, ed è quello che deve finire
    online. `HEAD` resta il ripiego quando GitHub non risponde.
    """
    for comando in (["git", "ls-remote", "origin", "refs/heads/main"],
                    ["git", "rev-parse", "HEAD"]):
        try:
            r = subprocess.run(comando, cwd=RADICE, capture_output=True,
                               text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.split()[0]
    return None


def controlla_pubblicazione(leggi=_leggi_versione, ultimo=_ultimo_commit,
                            attesa: float = ATTESA_PUBBLICAZIONE, ogni: float = OGNI,
                            dormi=time.sleep, orologio=time.monotonic
                            ) -> tuple[list[str], list[str]]:
    """Restituisce (guai, avvisi) sul confronto fra il sito e l'ultimo commit.

    Il 9 novembre 2026 un push con nove rinvii nuovi non ha mai avuto la sua
    build su Cloudflare: il repository diceva che erano a posto, e la
    sentinella lo confermava guardando il file, mentre il sito vero rispondeva
    ancora 404. Per mezz'ora, finché un altro push non se li è portati dietro.
    Nessun controllo poteva accorgersene, perché tutti guardavano il
    repository e nessuno il sito.

    Un sito fermo a un commit vecchio è un guaio: quello che c'è nel commit —
    dati, rinvii, correzioni — i lettori non lo vedono. Un sito che non si
    riesce a leggere è solo un avviso: può essere la rete, o Cloudflare che
    tratta la macchina di GitHub da robot, e gridare ogni notte per quello
    renderebbe la mail inutile.
    """
    scadenza = orologio() + attesa
    letture_fallite = 0
    while True:
        atteso = ultimo()
        if atteso is None:
            return [], ["non so quale sia l'ultimo commit: non controllo cosa è online"]
        pubblicato, perche = leggi()
        if pubblicato == atteso:
            return [], []
        if pubblicato is None:
            letture_fallite += 1
            if letture_fallite >= 3:
                return [], [f"non riesco a leggere {VERSIONE_PUBBLICATA} ({perche}): "
                             f"non so se online c'è l'ultimo commit"]
        if orologio() >= scadenza:
            break
        dormi(ogni)
    if pubblicato is None:
        return [], [f"non riesco a leggere {VERSIONE_PUBBLICATA} ({perche}): "
                    f"non so se online c'è l'ultimo commit"]
    minuti = round(attesa / 60)
    fermo = (f"al commit {pubblicato[:7]}" if pubblicato else
             "a una versione senza /versione.txt, precedente al 9 novembre 2026")
    return [
        f"il sito pubblicato è fermo {fermo}, l'ultimo su main è "
        f"{atteso[:7]}: dopo {minuti} minuti Cloudflare non l'ha ancora messo "
        f"online, e quello che c'è dentro (dati, rinvii, correzioni) i lettori "
        f"non lo vedono"
    ], []


def controlla_indirizzi(partite: list[dict], registro_su_disco: Path = indirizzi.REGISTRO,
                        rinvii: Path = indirizzi.RINVII) -> list[str]:
    """I guai sugli indirizzi pubblicati. Vuota se è tutto a posto.

    Una pagina di partita pubblicata non deve sparire. È successo tre volte, e
    ogni volta l'ha scoperto Google: un nome di squadra uniformato cambia
    l'indirizzo, e quello vecchio diventa un 404 senza che niente lo dica.
    Qui si guarda il registro di tutti gli indirizzi mai pubblicati: ognuno
    deve avere ancora la sua pagina, o un rinvio in `_redirects` che arrivi a
    una pagina che c'è. Se la pagina giusta è ovvia la riga da aggiungere è
    già scritta nel messaggio — ma la aggiunge una persona.

    Due controlli in più, per i modi in cui il registro stesso può guastarsi
    senza rumore — lo stesso guasto che a settembre si è mangiato tre
    settimane di pronostici: che contenga le pagine di oggi (cioè che
    `genera_sito.py` lo stia aggiornando) e che non resti fuori dal commit.
    """
    try:
        registro = indirizzi.carica(registro_su_disco)
    except (OSError, ValueError) as errore:
        return [f"il registro degli indirizzi non si legge: {errore}"]

    guai = []
    oggi = indirizzi.pagine(partite)
    fuori_registro = sorted(set(oggi) - set(registro))
    if fuori_registro:
        guai.append(
            f"{len(fuori_registro)} pagine di partita su {len(oggi)} non sono nel "
            f"registro degli indirizzi (es. {fuori_registro[0]}): "
            f"genera_sito.py non lo sta aggiornando"
        )

    righe = indirizzi.racconta(
        indirizzi.persi(registro, partite, indirizzi.carica_rinvii(rinvii)))
    if righe:
        guai.append("\n".join(righe))

    # Il file deve tornare a casa. Fuori da un repository git, o senza git, il
    # controllo semplicemente non si fa.
    try:
        stato = subprocess.run(
            ["git", "status", "--porcelain", "--", str(registro_su_disco)],
            cwd=RADICE, capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        stato = None
    if stato is not None and stato.returncode == 0 and stato.stdout.strip():
        guai.append(
            "dati/indirizzi.json su disco non è quello committato: se succede nel "
            "turno notturno, il registro non è nella riga `git add` di aggiorna.yml "
            "e ogni notte riparte da quello vecchio"
        )
    return guai


def main() -> int:
    guai, avvisi = controlla()
    dati = _carica("campionati.json")
    print(f"Generato il {dati['generato_il']}, risultati fino al {dati['dati_fino_al']}.")
    if avvisi:
        quante = "1 cosa" if len(avvisi) == 1 else f"{len(avvisi)} cose"
        print(f"\n{quante} da sapere (il turno resta verde):\n")
        for a in avvisi:
            print(f"  . {a}")

    if not guai:
        print("\nNiente di rotto." if avvisi else "Tutto in ordine.")
        return 0
    quanti = "1 cosa non torna" if len(guai) == 1 else f"{len(guai)} cose non tornano"
    print(f"\n{quanti}:\n")
    for g in guai:
        print(f"  - {g}")
    print(
        "\nIl sito e' pubblicato lo stesso: un dato in ritardo non e' una buona\n"
        "ragione per non pubblicare. Questo turno risulta fallito apposta, per\n"
        "far partire la mail."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
