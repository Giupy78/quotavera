from datetime import date, timedelta

from engine import punti_attesi as pa
from engine.classifica import calcola
from engine.core.types import Incontro
from engine.dati.football_data import PartitaStorica, Statistiche


def partita(casa, ospite, gc, go, giorno, in_porta=(5, 5), completa=True):
    return PartitaStorica(
        incontro=Incontro(f"m{giorno}-{casa}", date(2024, 8, 1) + timedelta(days=giorno),
                          casa, ospite, gc, go, "Serie A"),
        quote={},
        stat=Statistiche(tiri=(12, 10), in_porta=in_porta, corner=(5, 4),
                         falli=(11, 12), gialli=(2, 1), rossi=(0, 0),
                         gol_primo_tempo=(0, 0), completa=completa),
    )


def test_dividi_taglia_a_meta_per_data():
    partite = [partita("A", "B", 1, 0, g) for g in (5, 1, 3, 2, 4, 6)]
    andata, ritorno = pa.dividi(partite)
    assert [p.incontro.data.day for p in andata] == [2, 3, 4]
    assert [p.incontro.data.day for p in ritorno] == [5, 6, 7]


def test_i_punti_con_statistiche_ignorano_le_partite_senza_tiri():
    c = {r.squadra: r for r in calcola([
        partita("Inter", "Como", 2, 0, 1),
        partita("Inter", "Roma", 1, 1, 2),
        partita("Inter", "Lazio", 3, 0, 3, completa=False),
    ])}
    assert c["Inter"].punti == 7
    assert c["Inter"].punti_con_statistiche == 4
    assert c["Roma"].punti_con_statistiche == 1
    assert c["Lazio"].punti_con_statistiche == 0


def _stagione_finta():
    """Quattro squadre, andata e ritorno ripetuti finche' bastano le partite.

    "Fortunata" all'andata vince tutto con un tiro in porta contro cinque; al
    ritorno perde. "Sfortunata" il contrario. Le altre due pareggiano.
    """
    squadre = ["Fortunata", "Sfortunata", "C", "D"]
    partite, g = [], 0
    for giro in range(14):
        ritorno = giro >= 7
        for i, a in enumerate(squadre):
            for b in squadre[i + 1:]:
                g += 1
                if {a, b} == {"Fortunata", "Sfortunata"}:
                    gc, go = (0, 1) if ritorno else (1, 0)
                    partite.append(partita(a, b, gc, go, g, in_porta=(1, 5)))
                elif "Fortunata" in (a, b):
                    vince = not ritorno
                    f = (1, 0) if vince else (0, 1)
                    gc, go = f if a == "Fortunata" else f[::-1]
                    tiri = (1, 5) if a == "Fortunata" else (5, 1)
                    partite.append(partita(a, b, gc, go, g, in_porta=tiri))
                elif "Sfortunata" in (a, b):
                    vince = ritorno
                    f = (1, 0) if vince else (0, 1)
                    gc, go = f if a == "Sfortunata" else f[::-1]
                    tiri = (5, 1) if a == "Sfortunata" else (1, 5)
                    partite.append(partita(a, b, gc, go, g, in_porta=tiri))
                else:
                    partite.append(partita(a, b, 1, 1, g))
    return partite


def test_chi_vince_senza_tirare_e_sopra_i_tiri_e_poi_cala():
    pa.MINIMO_PARTITE, vecchio = 50, pa.MINIMO_PARTITE
    try:
        righe = {r.squadra: r for r in pa.stagione("serie-a", "2024/25", _stagione_finta())}
    finally:
        pa.MINIMO_PARTITE = vecchio
    f, s = righe["Fortunata"], righe["Sfortunata"]
    assert f.scarto > pa.SOGLIA and f.punti_dopo < f.punti
    assert s.scarto < -pa.SOGLIA and s.punti_dopo > s.punti
    assert f.posizione == 1 and f.posizione_attesa > 1


def test_la_verifica_non_parla_con_poco_materiale():
    assert pa.verifica([]) == {}


def test_una_stagione_senza_tiri_non_entra():
    partite = [partita("A", "B", 1, 0, g, completa=False) for g in range(200)]
    assert pa.stagione("serie-a", "2015/16", partite) == []
