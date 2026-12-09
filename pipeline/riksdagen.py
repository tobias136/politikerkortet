#!/usr/bin/env python3
"""Hämtar en ledamots uppgifter från riksdagens öppna data (data.riksdagen.se).

Källa: Sveriges riksdag. Datan får användas fritt med källangivelse.
Den som använder datan ansvarar själv för att personuppgifterna behandlas lagligt.

Exempel:
    python pipeline/riksdagen.py --iid 0222691314314 \
        --period 2014-10-04:2018-09-23 --period 2018-09-24:2022-10-18 \
        --out data/riksdagen-0222691314314.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import date

BASE = "https://data.riksdagen.se"
USER_AGENT = "Politikerkortet-prototyp/0.2"
PAUSE_S = 0.5  # var snäll mot API:et

DOKTYPER = {"mot": "motioner", "fr": "fragor", "ip": "interpellationer"}


def get_json(path: str, **params) -> dict:
    """GET mot riksdagens API med tre försök."""
    params.setdefault("utformat", "json")
    url = f"{BASE}/{path}/?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.load(resp)
            time.sleep(PAUSE_S)
            return data
        except Exception as exc:  # nätverksfel, timeout, felaktig JSON
            if attempt == 2:
                raise RuntimeError(f"Misslyckades: {url}") from exc
            time.sleep(2 * (attempt + 1))
    raise AssertionError("unreachable")


def as_list(value) -> list:
    """API:et ger ett objekt när det finns en träff och en lista när det finns flera."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


# Dagar då riksmötet öppnade efter val. Andra år räknas 10 september som start (ungefär).
OPENING_AFTER_ELECTION = {2010: date(2010, 10, 4), 2014: date(2014, 9, 29), 2018: date(2018, 9, 24), 2022: date(2022, 9, 26)}


def _rm_start_year(d: date) -> int:
    opening = OPENING_AFTER_ELECTION.get(d.year, date(d.year, 9, 10))
    return d.year if d >= opening else d.year - 1


def riksmoten(start: str, end: str) -> list[str]:
    """Riksmöten som överlappar perioden (start och slut ingår)."""
    first = _rm_start_year(date.fromisoformat(start))
    last = _rm_start_year(date.fromisoformat(end))
    return [f"{y}/{str(y + 1)[-2:]}" for y in range(first, last + 1)]


def person(iid: str) -> dict:
    data = get_json("personlista", iid=iid, rdlstatus="samtliga")
    people = as_list(data.get("personlista", {}).get("person"))
    if not people:
        raise SystemExit(f"Ingen person med intressent_id {iid}")
    return person_record(people[0])


def person_record(p: dict) -> dict:
    """Plockar ut de fält sajten använder ur en post i personlistan."""
    uppdrag = as_list((p.get("personuppdrag") or {}).get("uppdrag"))
    return {
        "intressent_id": p.get("intressent_id"),
        "namn": f'{p.get("tilltalsnamn", "")} {p.get("efternamn", "")}'.strip(),
        "parti": p.get("parti"),
        "valkrets": p.get("valkrets"),
        "fodd_ar": p.get("fodd_ar"),
        "status": p.get("status"),
        # Officiellt porträtt. Ska märkas "Foto: Sveriges riksdag". Kontrollera bildrätten före publicering.
        "bild_url": p.get("bild_url_192") or p.get("bild_url_max") or p.get("bild_url_80"),
        "uppdrag": [
            {**{k: u.get(k) for k in ("organ_kod", "roll_kod", "status", "typ", "from", "tom")}, "uppgift": _text(u.get("uppgift"))}
            for u in uppdrag
        ],
    }


def list_people() -> list[dict]:
    """Tjänstgörande riksdagsledamöter.

    Utan rdlstatus svarar API:et med dem som tjänstgör nu. Statusen kontrolleras ändå,
    så att tidigare ledamöter aldrig hamnar i listan.
    """
    data = get_json("personlista")
    people = [person_record(p) for p in as_list(data.get("personlista", {}).get("person"))]
    return [p for p in people if (p.get("status") or "").startswith("Tjänstgörande")]


def _text(value) -> str:
    """Fältet uppgift kan vara en sträng, en lista med strängar eller en lista med tomma objekt."""
    if isinstance(value, list):
        return ", ".join(v for v in value if isinstance(v, str) and v)
    return value if isinstance(value, str) else ""


def count_documents(iid: str, doktyp: str, start: str, end: str) -> int:
    """Antal dokument där personen är författare eller medförfattare."""
    data = get_json("dokumentlista", iid=iid, doktyp=doktyp, sz=1, **{"from": start, "tom": end})
    return int(data.get("dokumentlista", {}).get("@traffar", 0) or 0)


def count_speeches(iid: str, rm: str) -> int:
    data = get_json("anforandelista", iid=iid, rm=rm, sz=10000)
    return len(as_list((data.get("anforandelista") or {}).get("anforande")))


def vote_tally(iid: str, rm: str) -> dict:
    """Röster per riksmöte. Närvaro = andel voteringar med ja, nej eller avstår."""
    data = get_json("voteringlista", iid=iid, rm=rm, sz=100000)
    rows = as_list((data.get("voteringlista") or {}).get("votering"))
    tally = {"Ja": 0, "Nej": 0, "Avstår": 0, "Frånvarande": 0}
    for row in rows:
        rost = row.get("rost")
        if rost in tally:
            tally[rost] += 1
    total = sum(tally.values())
    present = tally["Ja"] + tally["Nej"] + tally["Avstår"]
    return {**tally, "totalt": total, "narvaro": round(present / total, 4) if total else None}


def antal_voteringar(rm: str) -> int:
    """Hur många voteringar riksdagen har haft under ett riksmöte."""
    data = get_json("voteringlista", rm=rm, gruppering="votering_id", sz=100000)
    vl = data.get("voteringlista") or {}
    return len(as_list(vl.get("votering")))


def list_documents(iid: str, doktyp: str, start: str, end: str, sz: int = 200) -> list[dict]:
    """Alla dokument av en typ där personen förekommer, med roller (dokintressent)."""
    out, sida = [], 1
    while True:
        data = get_json("dokumentlista", iid=iid, doktyp=doktyp, sz=sz, p=sida, **{"from": start, "tom": end})
        dl = data.get("dokumentlista") or {}
        out += as_list(dl.get("dokument"))
        if sida >= int(dl.get("@sidor") or 1):
            return out
        sida += 1


def roller(dok: dict, iid: str) -> set[str]:
    intressenter = as_list(((dok.get("dokintressent") or {}).get("intressent")))
    return {i.get("roll") for i in intressenter if i.get("intressent_id") == iid}


def _datum(d: dict) -> date | None:
    try:
        return date.fromisoformat((d.get("datum") or "")[:10])
    except ValueError:
        return None


def fragor_och_svar(iid: str, start: str, end: str) -> dict:
    """Skilj på frågor och interpellationer personen ställt och sådana som ställts till personen.

    För statsråd räknas också svar på skriftliga frågor och tiden från fråga till svar.
    Frågan och svaret har samma riksmöte och nummer.
    """
    fr = list_documents(iid, "fr", start, end)
    ip = list_documents(iid, "ip", start, end)
    res = {"fragor": sum("undertecknare" in roller(d, iid) for d in fr),
           "interpellationer": sum("undertecknare" in roller(d, iid) for d in ip)}
    till_fr = [d for d in fr if "stalldtill" in roller(d, iid)]
    till_ip = [d for d in ip if "stalldtill" in roller(d, iid)]
    if not till_fr and not till_ip:
        return res
    svar = {(d.get("rm"), str(d.get("nummer"))): d for d in list_documents(iid, "frs", start, end)}
    dagar = []
    for f in till_fr:
        s = svar.get((f.get("rm"), str(f.get("nummer"))))
        if s and _datum(f) and _datum(s):
            dagar.append((_datum(s) - _datum(f)).days)
    dagar.sort()
    res["statsrad"] = {"fragor_till": len(till_fr), "besvarade": len(svar),
                       "svarstid_median": dagar[len(dagar) // 2] if dagar else None,
                       "interpellationer_till": len(till_ip)}
    return res


def period_stats(iid: str, start: str, end: str) -> dict:
    stats: dict = {"from": start, "tom": end}
    stats["motioner"] = count_documents(iid, "mot", start, end)
    stats.update(fragor_och_svar(iid, start, end))
    per_rm = {}
    for rm in riksmoten(start, end):
        per_rm[rm] = {"anforanden": count_speeches(iid, rm), "voteringar": vote_tally(iid, rm)}
    stats["riksmoten"] = per_rm
    stats["anforanden"] = sum(v["anforanden"] for v in per_rm.values())
    totals = [v["voteringar"] for v in per_rm.values() if v["voteringar"]["totalt"]]
    total = sum(t["totalt"] for t in totals)
    present = sum(t["Ja"] + t["Nej"] + t["Avstår"] for t in totals)
    stats["narvaro"] = round(present / total, 4) if total else None
    # Obs: riksmöten som bara delvis ligger i perioden räknas helt. Filtrera på datum
    # i voteringslistan om exakt periodgräns behövs.
    return stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--iid", required=True, help="Intressent-id i riksdagens data")
    ap.add_argument("--period", action="append", default=[], help="START:SLUT i formatet ÅÅÅÅ-MM-DD:ÅÅÅÅ-MM-DD")
    ap.add_argument("--out", help="Fil att skriva JSON till (annars stdout)")
    args = ap.parse_args(argv)

    result = {"kalla": "Sveriges riksdag", "hamtat": date.today().isoformat(), "person": person(args.iid), "perioder": []}
    for p in args.period:
        start, end = p.split(":")
        result["perioder"].append(period_stats(args.iid, start, end))

    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
