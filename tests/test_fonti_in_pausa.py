"""Le due cadute di Natale 2026: una fonte sovraccarica e un campionato in pausa."""
import urllib.error
from datetime import date

from engine.dati import espn, openfootball


def test_openfootball_sovraccarico_usa_la_copia_su_disco(tmp_path, monkeypatch):
    monkeypatch.setattr(openfootball, "CARTELLA", tmp_path)
    monkeypatch.setattr(openfootball.time, "sleep", lambda s: None)
    (tmp_path / "of-prova.txt").write_text("calendario di ieri", encoding="utf-8")

    def sovraccarico(*a, **k):
        raise urllib.error.HTTPError("u", 503, "Backend.max_conn reached", {}, None)

    monkeypatch.setattr(openfootball.urllib.request, "urlopen", sovraccarico)
    assert openfootball._scarica("x/prova.txt", "of-prova.txt") == "calendario di ieri"


def test_openfootball_404_non_si_nasconde(tmp_path, monkeypatch):
    monkeypatch.setattr(openfootball, "CARTELLA", tmp_path)
    (tmp_path / "of-prova.txt").write_text("vecchio", encoding="utf-8")

    def manca(*a, **k):
        raise urllib.error.HTTPError("u", 404, "Not Found", {}, None)

    monkeypatch.setattr(openfootball.urllib.request, "urlopen", manca)
    try:
        openfootball._scarica("x/prova.txt", "of-prova.txt")
    except urllib.error.HTTPError as e:
        assert e.code == 404
    else:
        raise AssertionError("un 404 deve salire")


def test_partite_in_calendario_conta_solo_la_finestra(monkeypatch):
    mese = {"events": [{"date": "2026-12-13T20:00Z"}, {"date": "2027-01-02T16:00Z"}]}
    monkeypatch.setattr(espn, "_chiedi", lambda url: mese)
    assert espn.partite_in_calendario("fra.1", date(2026, 12, 14), date(2026, 12, 25)) == 0
    assert espn.partite_in_calendario("fra.1", date(2026, 12, 13), date(2026, 12, 25)) == 1
    monkeypatch.setattr(espn, "_chiedi", lambda url: None)
    assert espn.partite_in_calendario("fra.1", date(2026, 12, 14), date(2026, 12, 25)) is None
