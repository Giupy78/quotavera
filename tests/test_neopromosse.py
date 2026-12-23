from datetime import date, timedelta

from engine import neopromosse as neo
from engine.core.types import Incontro
from engine.dati.football_data import PartitaStorica, Statistiche

STAT = Statistiche(tiri=(10, 10), in_porta=(4, 4), corner=(5, 5), falli=(10, 10),
                   gialli=(1, 1), rossi=(0, 0), gol_primo_tempo=(0, 0), completa=True)


def stagione(squadre, vince=None):
    """Andata e ritorno fra `squadre`; `vince` batte tutti, le altre pareggiano."""
    partite, g = [], 0
    for giro in range(2):
        for i, a in enumerate(squadre):
            for b in squadre[i + 1:]:
                casa, ospite = (a, b) if giro == 0 else (b, a)
                g += 1
                gc, go = (1, 0) if casa == vince else (0, 1) if ospite == vince else (0, 0)
                partite.append(PartitaStorica(
                    incontro=Incontro(f"{g}", date(2024, 8, 1) + timedelta(days=g), casa, ospite, gc, go, "x"),
                    quote={}, stat=STAT))
    return partite


def test_neopromossa_e_retrocessa_si_leggono_dalle_stagioni_vicine():
    st = [("2023/24", stagione(["A", "B", "C", "D"])),
          ("2024/25", stagione(["A", "B", "C", "N"], vince="A")),   # N sale
          ("2025/26", stagione(["A", "B", "C", "M"]))]              # N torna giu'
    [n] = neo.campionato("x", st)
    assert (n.squadra, n.stagione, n.retrocessa) == ("N", "2024/25", True)
    # B, C e N hanno gli stessi punti: la retrocessa va sotto le salve.
    assert n.posizione == 4 and len(n.cammino) == 6


def test_senza_la_stagione_prima_o_dopo_non_si_conta():
    st = [("2023/24", None),
          ("2024/25", stagione(["A", "B", "C", "N"])),
          ("2025/26", stagione(["A", "B", "C", "N"]))]
    assert neo.campionato("x", st) == []


def test_a_inizio_stagione_la_successiva_incompleta_non_vale():
    st = [("2023/24", stagione(["A", "B", "C", "D"])),
          ("2024/25", stagione(["A", "B", "C", "N"])),
          ("2025/26", stagione(["A", "B"]))]                        # una partita sola
    assert neo.campionato("x", st) == []


def test_il_confronto_vuole_abbastanza_stagioni_e_conta_le_neopromosse_in_corso():
    st = [("2023/24", stagione(["A", "B", "C", "D"])),
          ("2024/25", stagione(["A", "B", "C", "N"])),
          ("2025/26", stagione(["A", "B", "C", "M"]))]
    v = neo.per_il_sito({"x": st}, racconta="x")
    assert v["campionati"] == []                                    # una stagione sola
    assert v["in_corso"] == {"x": ["M"]}
    assert v["racconto"]["media_retrocesse"] == v["racconto"]["media_punti"]
    assert [d["giornate"] for d in v["racconto"]["dopo"]] == [1, 2, 3, 4, 5]
