"""Gli aggiornamenti di Google, letti ogni giorno dalla pagina ufficiale.

Il 24 novembre 2026, a fine dell'aggiornamento principale di novembre, il sito
e' quasi sparito dai risultati (README, sezione 5b). Il prossimo aggiornamento
e' quello da guardare: e' li' che si vede se le correzioni hanno funzionato.
Questo programma lo dice da solo, senza consumare Claude: legge l'elenco
pubblicato da Google e, quando un aggiornamento parte o finisce, apre una
segnalazione (issue) su GitHub. GitHub manda una mail al proprietario, come fa
con gli avvisi della sentinella.

Come Google racconta un aggiornamento, visto su quelli del 2026: una riga
"Preannounced ..." quando lo annuncia, una "Released ..." quando parte davvero,
una "The rollout was complete ..." quando finisce. Le ultime due sono le
notizie; il preannuncio no.

    python scripts/aggiornamenti_google.py          # stampa cosa segnalerebbe
    python scripts/aggiornamenti_google.py --apri   # apre le segnalazioni (gh)
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.request

FONTE = "https://status.search.google.com/incidents.json"
PAGINA = "https://status.search.google.com/products/rGHU1u87FJnkP6W2GwMi/history"
SEARCH_CONSOLE = (
    "https://search.google.com/search-console/performance/search-analytics"
    "?resource_id=sc-domain%3Aquotavera.it"
)

# Solo le novita' da quando questo controllo esiste: il preannuncio di
# dicembre e la fine di novembre sono gia' noti, segnalarli sarebbe rumore.
DAL = "2026-12-06T00:00:00+00:00"

_INIZIO = re.compile(r"\b(released|began|has started|started|is rolling out|now rolling out)\b", re.I)
_FINE = re.compile(r"\b(rollout was complete|rollout is complete|has completed|completed rolling out)\b", re.I)
_ANNUNCIO = re.compile(r"\bpreannounc", re.I)


def fase(aggiornamento: dict) -> str | None:
    """"iniziato", "concluso", oppure None per tutto il resto."""
    testo = aggiornamento.get("text") or ""
    if _FINE.search(testo) or aggiornamento.get("status") == "AVAILABLE":
        return "concluso"
    if _INIZIO.search(testo) and not _ANNUNCIO.search(testo):
        return "iniziato"
    return None


def novita(incidenti: list[dict], dal: str = DAL) -> list[dict]:
    """Le segnalazioni da aprire: una per incidente e per fase, mai due volte.

    La chiave sta nel testo della segnalazione: e' quella che impedisce di
    riaprirla il giorno dopo, quando la riga di Google e' ancora li'.
    """
    fuori = []
    for inc in incidenti:
        nome = inc.get("external_desc") or "aggiornamento di Google"
        viste = set()
        for agg in sorted(inc.get("updates") or [], key=lambda a: a.get("when", "")):
            if (agg.get("when") or "") < dal:
                continue
            f = fase(agg)
            if not f or f in viste:
                continue
            viste.add(f)
            quando = (agg.get("when") or "")[:10]
            if f == "iniziato":
                titolo = f"Google: è partito il {nome}"
                cosa = (
                    "Da oggi le posizioni su Google possono muoversi, di solito per circa due "
                    "settimane. Durante il rilascio meglio non cambiare niente di importante sul "
                    "sito: i numeri si leggono alla fine, quando arriva la seconda segnalazione."
                )
            else:
                titolo = f"Google: è finito il {nome}"
                cosa = (
                    "È il momento di guardare Search Console: se le impressioni sono tornate, "
                    "le correzioni del 3 dicembre hanno funzionato. Basta scrivere a Claude "
                    "«guarda Search Console»."
                )
            testo = (
                f"@Giupy78 {cosa}\n\n"
                f"**Cosa dice Google** ({quando}): {agg.get('text', '').strip()}\n\n"
                f"- Pagina ufficiale: {PAGINA}\n"
                f"- Search Console di quotavera.it: {SEARCH_CONSOLE}\n\n"
                f"Segnalazione automatica di `scripts/aggiornamenti_google.py`, che legge "
                f"ogni giorno {FONTE}.\n\n"
                f"<!-- chiave: {inc.get('id')}:{f} -->"
            )
            fuori.append({"chiave": f"{inc.get('id')}:{f}", "titolo": titolo, "testo": testo})
    return fuori


def _scarica() -> list[dict]:
    richiesta = urllib.request.Request(FONTE, headers={"User-Agent": "quotavera-controllo/1.0"})
    with urllib.request.urlopen(richiesta, timeout=30) as r:
        return json.load(r)


def _gia_aperte() -> str:
    """Il testo di tutte le segnalazioni del repository, aperte e chiuse."""
    r = subprocess.run(
        ["gh", "issue", "list", "--state", "all", "--limit", "300", "--json", "body",
         "--jq", ".[].body"],
        capture_output=True, text=True, check=True)
    return r.stdout


def main() -> int:
    try:
        incidenti = _scarica()
    except Exception as errore:
        # Una pagina di Google irraggiungibile per una notte non e' una notizia:
        # si riprova domani. Il turno resta verde.
        print(f"Pagina di Google non raggiungibile ({errore}): riprovo domani.")
        return 0
    da_aprire = novita(incidenti)
    if "--apri" not in sys.argv:
        print(json.dumps(da_aprire, ensure_ascii=False, indent=1))
        return 0
    esistenti = _gia_aperte() if da_aprire else ""
    for n in da_aprire:
        if f"chiave: {n['chiave']}" in esistenti:
            print(f"già segnalato: {n['titolo']}")
            continue
        subprocess.run(["gh", "issue", "create", "--title", n["titolo"], "--body", n["testo"]],
                       check=True)
        print(f"segnalato: {n['titolo']}")
    if not da_aprire:
        print("Nessuna novità sugli aggiornamenti di Google.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
