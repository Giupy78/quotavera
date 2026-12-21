"""Quota salvezza: quanti punti servono davvero per restare in Serie A.

"Con quaranta punti ci si salva" e' il luogo comune. Qui si conta, sulle stagioni
concluse che stanno nel repository (dal 2015/16), quanti punti aveva l'ultima
squadra salva e quanti la prima retrocessa, con quanti punti si e' retrocessi e
con quanti no, e com'era la classifica dopo lo stesso numero di giornate della
stagione in corso. L'articolo `/statistiche/quota-salvezza-serie-a/` legge da qui
e si aggiorna ogni notte.

Chi e' retrocesso non si deduce dalla classifica ricalcolata ma dalla stagione
dopo: e' retrocessa la squadra che nella Serie A successiva non c'e'. Cosi' gli
arrivi a pari punti (scontri diretti, spareggi) vanno come sono andati davvero.
Solo per l'ultima stagione conclusa, finche' quella nuova non ha ancora le sue
venti squadre, si usano le ultime tre posizioni.

I punti invece sono ricalcolati dai risultati: eventuali penalizzazioni non ci
sono. "Dopo n giornate" vuol dire dopo le prime n partite di ogni squadra, cosi'
una partita rinviata conta quando e' stata giocata.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from engine.classifica import calcola
from engine.dati.football_data import PartitaStorica

SQUADRE = 20
RETROCESSE = 3


@dataclass
class Stagione:
    nome: str
    punti: dict[str, int]
    retrocesse: set[str]
    campione: str
    # Per ogni squadra, dopo ogni partita: (punti, differenza reti, gol fatti).
    cammino: dict[str, list[tuple[int, int, int]]] = field(repr=False)

    @property
    def quota(self) -> int:
        """I punti dell'ultima squadra salva."""
        return min(p for s, p in self.punti.items() if s not in self.retrocesse)

    @property
    def retrocessa_max(self) -> int:
        """I punti della prima retrocessa."""
        return max(self.punti[s] for s in self.retrocesse)

    def dopo(self, n: int) -> list[str]:
        """La classifica dopo le prime `n` partite di ogni squadra."""
        return sorted(self.cammino, key=lambda s: self.cammino[s][n - 1], reverse=True)


def _cammino(partite: list[PartitaStorica]) -> dict[str, list[tuple[int, int, int]]]:
    cammino: dict[str, list[tuple[int, int, int]]] = defaultdict(list)
    for p in sorted(partite, key=lambda p: p.incontro.data):
        i = p.incontro
        for squadra, fatti, subiti in ((i.casa, i.punti_casa, i.punti_ospite),
                                       (i.ospite, i.punti_ospite, i.punti_casa)):
            pt, dr, gf = cammino[squadra][-1] if cammino[squadra] else (0, 0, 0)
            punti = 3 if fatti > subiti else 1 if fatti == subiti else 0
            cammino[squadra].append((pt + punti, dr + fatti - subiti, gf + fatti))
    return dict(cammino)


def stagione(nome: str, partite: list[PartitaStorica], successiva: set[str] | None,
             squadre: int = SQUADRE, retrocesse: int = RETROCESSE) -> Stagione | None:
    """Una stagione conclusa, o None se non e' completa.

    `successiva` sono le squadre della stagione dopo, se ci sono gia' tutte.
    """
    classifica = calcola(partite)
    if len(classifica) != squadre or any(r.giocate != 2 * (squadre - 1) for r in classifica):
        return None
    nomi = {r.squadra for r in classifica}
    giu = nomi - successiva if successiva and len(successiva) >= squadre else set()
    if len(giu) != retrocesse:
        giu = {r.squadra for r in classifica[-retrocesse:]}
    return Stagione(nome, {r.squadra: r.punti for r in classifica}, giu,
                    classifica[0].squadra, _cammino(partite))


def _chi(s: Stagione, squadra: str, punti: int) -> dict:
    return {"stagione": s.nome, "squadra": squadra, "punti": punti}


def _dopo(stagioni: list[Stagione], n: int, salve: int) -> dict:
    in_zona = salve_in_zona = ultimi_salvi = cadute = con_cadute = capolista = 0
    al_limite, campioni, piu_alte = [], [], []
    for s in stagioni:
        ordine = s.dopo(n)
        zona = ordine[salve:]
        in_zona += len(zona)
        salve_in_zona += sum(x not in s.retrocesse for x in zona)
        ultimi_salvi += ordine[-1] not in s.retrocesse
        giu = sum(x in s.retrocesse for x in ordine[:salve])
        cadute += giu
        con_cadute += giu > 0
        capolista += ordine[0] == s.campione
        al_limite.append(s.cammino[ordine[salve - 1]][n - 1][0])
        campioni.append(s.cammino[s.campione][n - 1][0])
        piu_alte += [_chi(s, x, s.cammino[x][n - 1][0]) for x in s.retrocesse]
    massimo = max(r["punti"] for r in piu_alte)
    return {
        "giornate": n,
        "media_ultima_salva": round(statistics.mean(al_limite), 1),
        "in_zona": in_zona,
        "salve_in_zona": salve_in_zona,
        "ultimi_salvi": ultimi_salvi,
        "cadute": cadute,
        "stagioni_con_cadute": con_cadute,
        "capolista_campione": capolista,
        "media_campione": round(statistics.mean(campioni), 1),
        "retrocesse_piu_alte": [r for r in piu_alte if r["punti"] == massimo],
    }


def riassunto(stagioni: list[Stagione], squadre: int = SQUADRE,
              retrocesse: int = RETROCESSE) -> dict:
    if not stagioni:
        return {}
    salve = squadre - retrocesse
    quote = [s.quota for s in stagioni]
    giu_max = max(s.retrocessa_max for s in stagioni)
    finali = [(s, x, p) for s in stagioni for x, p in s.punti.items()]
    da, a = min(quote) - 3, giu_max + 2
    campioni = [_chi(s, s.campione, s.punti[s.campione]) for s in stagioni]
    return {
        "stagioni": [stagioni[0].nome, stagioni[-1].nome],
        "numero_stagioni": len(stagioni),
        "squadre": squadre,
        "retrocesse": retrocesse,
        "quota_media": round(statistics.mean(quote), 1),
        "quota_min": min(quote),
        "quota_max": max(quote),
        "retrocessa_max": giu_max,
        "retrocesse_piu_alte": [_chi(s, x, p) for s, x, p in finali
                                if p == giu_max and x in s.retrocesse],
        "per_punti": [{"punti": p,
                       "squadre": sum(q == p for _, _, q in finali),
                       "retrocesse": sum(q == p and x in s.retrocesse for s, x, q in finali)}
                      for p in range(da, a + 1)],
        "campione_media": round(statistics.mean(c["punti"] for c in campioni), 1),
        "campione_min": min(campioni, key=lambda c: c["punti"]),
        "campione_max": max(campioni, key=lambda c: c["punti"]),
        "elenco": [{"stagione": s.nome, "quota": s.quota,
                    "retrocesse": sorted(({"squadra": x, "punti": s.punti[x]} for x in s.retrocesse),
                                         key=lambda r: -r["punti"]),
                    "campione": s.campione, "punti_campione": s.punti[s.campione]}
                   for s in reversed(stagioni)],
        "dopo": [_dopo(stagioni, n, salve) for n in range(1, 2 * (squadre - 1))],
    }


def per_il_sito(elenco: list[tuple[str, list[PartitaStorica], set[str] | None]]) -> dict:
    """`elenco`: (nome della stagione, partite, squadre della stagione dopo)."""
    stagioni = [s for s in (stagione(*e) for e in elenco) if s]
    return riassunto(stagioni)
