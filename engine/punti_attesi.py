"""I punti attesi dai tiri in porta servono a qualcosa? La verifica sul passato.

La classifica del sito ha da sempre una colonna che nessun altro pubblica: i
punti che ogni squadra avrebbe fatto se ogni tiro in porta, suo e degli
avversari, valesse quanto vale in media nel suo campionato
(`engine/classifica.py`). E' un bel numero, ma un numero bello non basta: la
domanda e' se dice qualcosa che i punti veri non dicono.

La prova e' quella classica. Ogni stagione conclusa di ogni campionato si taglia
a meta', per data: le partite giocate prima sono "l'andata", le altre "il
ritorno". Si guarda poi quale dei due numeri dell'andata — i punti veri o i
punti attesi — si avvicina di piu' ai punti del ritorno.

Il 17 dicembre 2026, su dieci stagioni di 22 campionati, vincevano i punti
attesi: errore medio 0,28 punti a partita contro 0,32. E le squadre con molti
piu' punti di quanti ne dicessero i tiri calavano quasi tutte. Il risultato
pero' si ricalcola ogni notte, e l'articolo che lo racconta
(`/statistiche/classifica-punti-attesi/`) legge da qui: se un giorno smettesse
di essere vero, l'articolo lo direbbe.

Tutto per partita giocata, e i punti veri contati solo sulle partite che hanno
i tiri in porta, le stesse dei punti attesi: altrimenti una partita senza
statistiche alzerebbe i punti senza alzare gli attesi.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

from engine.classifica import calcola
from engine.dati.football_data import PartitaStorica
from engine.statistiche import conversione_media

# Una stagione entra se ha abbastanza partite e quasi tutte con i tiri in porta:
# le prime stagioni di alcuni campionati, su football-data, non li hanno.
MINIMO_PARTITE = 150
COMPLETEZZA_MINIMA = 0.9
# Una squadra entra se ha giocato almeno tante partite in tutte e due le meta'.
MINIMO_PER_META = 10
# "Molto sopra i tiri": punti a partita in piu' (o in meno) degli attesi.
SOGLIA = 0.4
# "Molto piu' in alto in classifica di quanto dicano i tiri": posti di scarto.
POSTI = 5
# Quanti casi della Serie A tenere, i piu' sopra e i piu' sotto i tiri.
CASI = 6


@dataclass
class Meta:
    """Una squadra in una stagione: andata (a meta' stagione) e ritorno."""

    campionato: str
    stagione: str
    squadra: str
    punti: float            # punti a partita all'andata, sulle partite con i tiri
    attesi: float           # punti attesi a partita all'andata
    posizione: int          # posizione a meta' stagione, per punti a partita
    posizione_attesa: int   # posizione per punti attesi a partita
    punti_dopo: float       # punti a partita nel ritorno
    posizione_dopo: int     # posizione nella classifica del solo ritorno

    @property
    def scarto(self) -> float:
        return self.punti - self.attesi


def dividi(partite: list[PartitaStorica]) -> tuple[list[PartitaStorica], list[PartitaStorica]]:
    """Andata e ritorno: la prima meta' delle partite per data, e il resto."""
    ordinate = sorted(partite, key=lambda p: p.incontro.data)
    meta = len(ordinate) // 2
    return ordinate[:meta], ordinate[meta:]


def _punti_con_tiri(partite: list[PartitaStorica]) -> dict[str, tuple[int, int]]:
    """Punti e partite di ogni squadra, solo sulle partite con i tiri in porta."""
    conto: dict[str, list[int]] = {}
    for p in partite:
        if not p.stat.completa:
            continue
        i = p.incontro
        for squadra, fatti, subiti in ((i.casa, i.punti_casa, i.punti_ospite),
                                       (i.ospite, i.punti_ospite, i.punti_casa)):
            c = conto.setdefault(squadra, [0, 0])
            c[0] += 3 if fatti > subiti else 1 if fatti == subiti else 0
            c[1] += 1
    return {s: (c[0], c[1]) for s, c in conto.items()}


def stagione(campionato: str, nome: str, partite: list[PartitaStorica]) -> list[Meta]:
    """Le squadre di una stagione conclusa, andata contro ritorno."""
    if len(partite) < MINIMO_PARTITE:
        return []
    if sum(p.stat.completa for p in partite) < COMPLETEZZA_MINIMA * len(partite):
        return []
    andata, ritorno = dividi(partite)
    conv = conversione_media(andata)
    prima = {r.squadra: r for r in calcola(andata, conv)}
    dopo = {r.squadra: r for r in calcola(ritorno, conv)}
    con_tiri = _punti_con_tiri(andata)

    buone = [
        s for s, r in prima.items()
        if s in dopo and s in con_tiri
        and con_tiri[s][1] >= MINIMO_PER_META and dopo[s].giocate >= MINIMO_PER_META
        and r.con_statistiche == con_tiri[s][1]
    ]
    punti = {s: con_tiri[s][0] / con_tiri[s][1] for s in buone}
    attesi = {s: prima[s].punti_attesi / prima[s].con_statistiche for s in buone}
    ritorno_pp = {s: dopo[s].punti_partita for s in buone}

    def posti(valori: dict[str, float]) -> dict[str, int]:
        ordine = sorted(valori, key=lambda s: (-valori[s], s))
        return {s: n for n, s in enumerate(ordine, start=1)}

    pos, pos_att, pos_dopo = posti(punti), posti(attesi), posti(ritorno_pp)
    return [
        Meta(campionato, nome, s, punti[s], attesi[s], pos[s], pos_att[s], ritorno_pp[s], pos_dopo[s])
        for s in buone
    ]


def _gruppo(righe: list[Meta]) -> dict:
    if not righe:
        return {"squadre": 0}
    return {
        "squadre": len(righe),
        "prima": round(statistics.mean(r.punti for r in righe), 2),
        "dopo": round(statistics.mean(r.punti_dopo for r in righe), 2),
        "calano": round(sum(r.punti_dopo < r.punti for r in righe) / len(righe), 3),
        "salgono": round(sum(r.punti_dopo > r.punti for r in righe) / len(righe), 3),
    }


def _caso(r: Meta) -> dict:
    return {
        "campionato": r.campionato, "stagione": r.stagione, "squadra": r.squadra,
        "punti": round(r.punti, 2), "attesi": round(r.attesi, 2),
        "posizione": r.posizione, "posizione_attesa": r.posizione_attesa,
        "punti_dopo": round(r.punti_dopo, 2), "posizione_dopo": r.posizione_dopo,
    }


def verifica(righe: list[Meta]) -> dict:
    """Il riassunto che legge l'articolo. Vuoto se non c'e' abbastanza materiale."""
    if len(righe) < 100:
        return {}
    veri = [r.punti for r in righe]
    attesi = [r.attesi for r in righe]
    dopo = [r.punti_dopo for r in righe]
    errore = lambda previsti: statistics.mean(abs(a - b) for a, b in zip(previsti, dopo))  # noqa: E731
    sopra = [r for r in righe if r.scarto >= SOGLIA]
    sotto = [r for r in righe if r.scarto <= -SOGLIA]
    in_alto = [r for r in righe if r.posizione_attesa - r.posizione >= POSTI]
    stagioni = sorted({r.stagione for r in righe})
    serie_a = sorted((r for r in righe if r.campionato == "serie-a"), key=lambda r: r.scarto)
    return {
        "stagioni": [stagioni[0], stagioni[-1]],
        "numero_stagioni": len(stagioni),
        "campionati": len({r.campionato for r in righe}),
        "campionati_stagione": len({(r.campionato, r.stagione) for r in righe}),
        "squadre": len(righe),
        "errore_punti": round(errore(veri), 3),
        "errore_attesi": round(errore(attesi), 3),
        "correlazione_punti": round(statistics.correlation(veri, dopo), 3),
        "correlazione_attesi": round(statistics.correlation(attesi, dopo), 3),
        "soglia": SOGLIA,
        "sopra": _gruppo(sopra),
        "sotto": _gruppo(sotto),
        "posti": POSTI,
        "in_alto": {
            **_gruppo(in_alto),
            "peggiorano": round(sum(r.posizione_dopo > r.posizione for r in in_alto) / len(in_alto), 3)
            if in_alto else 0,
            "posizione_prima": round(statistics.mean(r.posizione for r in in_alto), 1) if in_alto else 0,
            "posizione_dopo": round(statistics.mean(r.posizione_dopo for r in in_alto), 1) if in_alto else 0,
        },
        # Gli scarti di tutte, per dire dove si colloca una squadra di oggi.
        "scarti": sorted(round(r.scarto, 2) for r in righe),
        "europa_sopra": [_caso(r) for r in sorted(righe, key=lambda r: -r.scarto)[:CASI]],
        "serie_a_sopra": [_caso(r) for r in serie_a[::-1][:CASI]],
        "serie_a_sotto": [_caso(r) for r in serie_a[:CASI]],
    }


def per_il_sito(stagioni_concluse: list[tuple[str, str, list[PartitaStorica]]]) -> dict:
    """Da (campionato, "2025/26", partite) per ogni stagione conclusa al riassunto."""
    righe: list[Meta] = []
    for campionato, nome, partite in stagioni_concluse:
        righe.extend(stagione(campionato, nome, partite))
    return verifica(righe)
