from datetime import date, timedelta

from engine import salvezza as sv
from engine.core.types import Incontro
from engine.dati.football_data import PartitaStorica, Statistiche

SQUADRE = ["A", "B", "C", "D"]


def partita(casa, ospite, gc, go, giorno):
    return PartitaStorica(
        incontro=Incontro(f"{giorno}-{casa}", date(2024, 8, 1) + timedelta(days=giorno),
                          casa, ospite, gc, go, "Serie A"),
        quote={},
        stat=Statistiche(tiri=(10, 10), in_porta=(4, 4), corner=(5, 5), falli=(10, 10),
                         gialli=(1, 1), rossi=(0, 0), gol_primo_tempo=(0, 0), completa=True),
    )


def campionato(risultati):
    """Quattro squadre, andata e ritorno: `risultati[(casa, ospite)]` = gol."""
    partite, g = [], 0
    for giro in range(2):
        for i, a in enumerate(SQUADRE):
            for b in SQUADRE[i + 1:]:
                casa, ospite = (a, b) if giro == 0 else (b, a)
                g += 1
                gc, go = risultati.get((casa, ospite), (0, 0))
                partite.append(partita(casa, ospite, gc, go, g))
    return partite


# A vince tutto, B batte C e D, C e D pareggiano fra loro: A 18, B 12, C 2, D 2.
NORMALE = {**{("A", x): (1, 0) for x in "BCD"}, **{(x, "A"): (0, 1) for x in "BCD"},
           ("B", "C"): (2, 0), ("C", "B"): (0, 2), ("B", "D"): (1, 0), ("D", "B"): (0, 1)}


def test_le_retrocesse_vengono_dalla_stagione_dopo():
    # C e D hanno gli stessi punti: decide la stagione successiva, non la classifica.
    s = sv.stagione("2024/25", campionato(NORMALE), {"A", "B", "D", "E"}, squadre=4, retrocesse=1)
    assert s.retrocesse == {"C"}
    assert s.quota == 2 and s.retrocessa_max == 2 and s.campione == "A"


def test_senza_la_stagione_dopo_contano_le_posizioni():
    s = sv.stagione("2024/25", campionato(NORMALE), None, squadre=4, retrocesse=1)
    assert len(s.retrocesse) == 1 and s.retrocesse <= {"C", "D"}


def test_una_stagione_incompleta_non_entra():
    assert sv.stagione("2024/25", campionato(NORMALE)[:-1], None, squadre=4, retrocesse=1) is None


def test_la_classifica_dopo_n_giornate():
    # Dopo 5 partite C e' ultimo a zero punti, D ne ha 3. All'ultima C vince lo
    # scontro diretto, arriva a pari punti e si salva: retrocede D.
    risultati = {**NORMALE, ("C", "D"): (0, 1), ("D", "C"): (0, 2)}
    s = sv.stagione("2024/25", campionato(risultati), {"A", "B", "C", "E"}, squadre=4, retrocesse=1)
    r = sv.riassunto([s], squadre=4, retrocesse=1)
    assert r["quota_media"] == s.quota
    assert [p["punti"] for p in r["per_punti"]] == list(range(s.quota - 3, s.retrocessa_max + 3))
    assert sum(p["retrocesse"] for p in r["per_punti"]) == 1
    dopo = {d["giornate"]: d for d in r["dopo"]}
    assert set(dopo) == set(range(1, 6))
    assert dopo[5]["in_zona"] == 1 and dopo[5]["salve_in_zona"] == 1
    assert dopo[5]["ultimi_salvi"] == 1 and dopo[5]["cadute"] == 1
    assert dopo[5]["retrocesse_piu_alte"] == [{"stagione": "2024/25", "squadra": "D", "punti": 3}]
    assert dopo[5]["capolista_campione"] == 1


def test_niente_stagioni_niente_numeri():
    assert sv.riassunto([]) == {}
