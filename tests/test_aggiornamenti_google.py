"""Il controllo degli aggiornamenti di Google: deve avvisare una volta quando
uno parte e una volta quando finisce, e tacere per tutto il resto."""

import importlib.util
from pathlib import Path

_percorso = Path(__file__).resolve().parents[1] / "scripts" / "aggiornamenti_google.py"
_spec = importlib.util.spec_from_file_location("aggiornamenti_google", _percorso)
ag = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ag)


def riga(quando, testo, stato="SERVICE_INFORMATION"):
    return {"when": quando, "text": testo, "status": stato}


DICEMBRE = {
    "id": "AXrq",
    "external_desc": "December 2026 core update",
    "updates": [
        riga("2026-11-24T15:03:11+00:00", "Preannounced the December 2026 core update."),
    ],
}


def test_il_preannuncio_non_e_una_notizia():
    assert ag.novita([DICEMBRE]) == []


def test_la_partenza_e_la_fine_si_segnalano_una_volta_ciascuna():
    inc = dict(DICEMBRE, updates=DICEMBRE["updates"] + [
        riga("2026-12-09T17:00:00+00:00", "Released the December 2026 core update."),
        riga("2026-12-10T09:00:00+00:00", "The rollout is still ongoing, released yesterday."),
        riga("2026-12-23T12:00:00+00:00", "The rollout was complete as of December 23, 2026.",
             "AVAILABLE"),
    ])
    n = ag.novita([inc])
    assert [x["chiave"] for x in n] == ["AXrq:iniziato", "AXrq:concluso"]
    assert n[0]["titolo"] == "Google: è partito il December 2026 core update"
    assert n[1]["titolo"] == "Google: è finito il December 2026 core update"
    assert "chiave: AXrq:iniziato" in n[0]["testo"] and "@Giupy78" in n[0]["testo"]


def test_le_notizie_di_prima_del_controllo_non_si_ripetono():
    novembre = {"id": "WLx", "external_desc": "November 2026 core update", "updates": [
        riga("2026-11-10T18:07:10+00:00", "Released the November 2026 core update."),
        riga("2026-11-24T14:03:26+00:00", "The rollout was complete as of November 24, 2026.",
             "AVAILABLE"),
    ]}
    assert ag.novita([novembre]) == []


def test_le_fasi():
    assert ag.fase(riga("x", "Released the March 2027 spam update.")) == "iniziato"
    assert ag.fase(riga("x", "Preannounced the March 2027 core update, released soon.")) is None
    assert ag.fase(riga("x", "The rollout was complete as of March 20.")) == "concluso"
    assert ag.fase(riga("x", "Some other information.")) is None
