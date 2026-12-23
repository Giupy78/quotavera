"""Le neopromosse: quante si salvano al primo anno, in Serie A e in Europa.

Neopromossa e' la squadra che nella stagione prima non era nel campionato;
retrocessa subito e' quella che nella stagione dopo non c'e' piu'. Tutto si
legge dalla presenza delle squadre nelle stagioni dei CSV (`data/grezzi/`),
cosi' spareggi, playoff, ripescaggi e cambi di formato contano come sono andati
davvero. Una squadra esclusa o fallita conta come retrocessa: succede di rado,
e la pagina lo dice.

L'articolo `/statistiche/neopromosse/` legge da qui e si aggiorna ogni notte.
Entrano nel confronto i campionati con almeno `MINIMO_STAGIONI` stagioni di
neopromosse: le seconde divisioni nel repository partono dal 2023/24 e per ora
restano fuori.

La posizione finale e' quella per punti: a pari punti si prende la piu' alta,
tranne fra salve e retrocesse, dove le retrocesse vanno sotto (gli scontri
diretti non sono calcolati, chi e' retrocesso si sa dalla stagione dopo).
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from engine.classifica import calcola
from engine.dati.football_data import PartitaStorica

MINIMO_STAGIONI = 5
# La stagione dopo vale solo se ha gia' quasi tutte le squadre: a inizio
# campionato qualcuna potrebbe non aver ancora giocato.
COPERTURA_MINIMA = 0.8


@dataclass
class Neopromossa:
    campionato: str
    stagione: str
    squadra: str
    punti: int
    posizione: int
    squadre: int
    retrocessa: bool
    # I punti dopo ogni partita, in ordine di data.
    cammino: list[int] = field(repr=False, default_factory=list)


def squadre(partite: list[PartitaStorica]) -> set[str]:
    return {x for p in partite for x in (p.incontro.casa, p.incontro.ospite)}


def _cammino(partite: list[PartitaStorica]) -> dict[str, list[int]]:
    cammino: dict[str, list[int]] = defaultdict(list)
    for p in sorted(partite, key=lambda p: p.incontro.data):
        i = p.incontro
        for squadra, fatti, subiti in ((i.casa, i.punti_casa, i.punti_ospite),
                                       (i.ospite, i.punti_ospite, i.punti_casa)):
            prima = cammino[squadra][-1] if cammino[squadra] else 0
            cammino[squadra].append(prima + (3 if fatti > subiti else 1 if fatti == subiti else 0))
    return dict(cammino)


def campionato(slug: str, stagioni: list[tuple[str, list[PartitaStorica] | None]]) -> list[Neopromossa]:
    """Le neopromosse delle stagioni concluse di un campionato.

    `stagioni` sono consecutive, in ordine; None dove manca il file. Una stagione
    conta se ci sono anche quella prima e quella dopo.
    """
    nomi = [squadre(p) if p else None for _, p in stagioni]
    trovate = []
    for k in range(1, len(stagioni) - 1):
        nome, partite = stagioni[k]
        prima, qui, dopo = nomi[k - 1], nomi[k], nomi[k + 1]
        if not (prima and qui and dopo) or len(dopo) < COPERTURA_MINIMA * len(qui):
            continue
        classifica = calcola(partite)
        punti = {r.squadra: r.punti for r in classifica}
        giu = qui - dopo
        cammino = _cammino(partite)
        for squadra in qui - prima:
            p = punti[squadra]
            sopra = sum(q > p for q in punti.values())
            if squadra in giu:
                sopra += sum(q == p and s not in giu for s, q in punti.items())
            trovate.append(Neopromossa(slug, nome, squadra, p, sopra + 1, len(qui),
                                       squadra in giu, cammino[squadra]))
    return trovate


def _chi(n: Neopromossa) -> dict:
    return {"stagione": n.stagione, "squadra": n.squadra, "punti": n.punti,
            "posizione": n.posizione, "retrocessa": n.retrocessa}


def _media(v: list[float]) -> float | None:
    return round(statistics.mean(v), 1) if v else None


def _riassunto(slug: str, neo: list[Neopromossa]) -> dict:
    per_stagione: dict[str, list[Neopromossa]] = defaultdict(list)
    for n in neo:
        per_stagione[n.stagione].append(n)
    giu = sum(n.retrocessa for n in neo)
    return {
        "slug": slug,
        "stagioni": len(per_stagione),
        "neopromosse": len(neo),
        "retrocesse": giu,
        "quota": round(giu / len(neo), 3),
        "tutte_giu": sum(all(n.retrocessa for n in v) for v in per_stagione.values()),
        "nessuna_giu": sum(not any(n.retrocessa for n in v) for v in per_stagione.values()),
    }


def dettaglio(neo: list[Neopromossa]) -> dict:
    """Il racconto di un campionato: l'elenco, le medie, i punti dopo n partite."""
    if not neo:
        return {}
    salve = [n for n in neo if not n.retrocessa]
    giu = [n for n in neo if n.retrocessa]
    partite = min(len(n.cammino) for n in neo)
    return {
        "elenco": [_chi(n) for n in sorted(neo, key=lambda n: (n.stagione, n.punti), reverse=True)],
        "media_punti": _media([n.punti for n in neo]),
        "media_salve": _media([n.punti for n in salve]),
        "media_retrocesse": _media([n.punti for n in giu]),
        "migliori": [_chi(n) for n in neo if n.punti == max(x.punti for x in neo)],
        "peggiori": [_chi(n) for n in neo if n.punti == min(x.punti for x in neo)],
        "dopo": [{"giornate": g,
                  "media": _media([n.cammino[g - 1] for n in neo]),
                  "media_salve": _media([n.cammino[g - 1] for n in salve]),
                  "media_retrocesse": _media([n.cammino[g - 1] for n in giu])}
                 for g in range(1, partite)],
    }


def per_il_sito(elenco: dict[str, list[tuple[str, list[PartitaStorica] | None]]],
                racconta: str = "serie-a") -> dict:
    """`elenco`: per campionato, le stagioni consecutive fino a quella in corso."""
    tutte = {slug: campionato(slug, st) for slug, st in elenco.items()}
    confronto = [_riassunto(slug, neo) for slug, neo in tutte.items() if neo]
    confronto = [c for c in confronto if c["stagioni"] >= MINIMO_STAGIONI]
    confronto.sort(key=lambda c: (-c["quota"], c["slug"]))
    stagioni = sorted({n.stagione for slug in (c["slug"] for c in confronto) for n in tutte[slug]})
    in_corso = {}
    for slug, st in elenco.items():
        if len(st) >= 2 and st[-1][1] and st[-2][1]:
            in_corso[slug] = sorted(squadre(st[-1][1]) - squadre(st[-2][1]))
    return {
        "stagioni": [stagioni[0], stagioni[-1]] if stagioni else [],
        "campionati": confronto,
        "racconto": {"campionato": racconta, **dettaglio(tutte.get(racconta, []))},
        "in_corso": in_corso,
    }
