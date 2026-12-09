#!/usr/bin/env python3
"""Hämtar grunddata för alla tjänstgörande riksdagsledamöter och statsråd.

Skriver en fil per person till data/riksdagen/<intressent_id>.json. Redan hämtade
personer hoppas över om du inte anger --om.

    python pipeline/fetch_all.py                 # alla (tar en stund, API:et är långsamt)
    python pipeline/fetch_all.py --limit 10      # de tio första, för att testa
    python pipeline/fetch_all.py --only 0222691314314
    python pipeline/fetch_all.py --snabb         # alla, via färdiga dataset (rekommenderas)

Källa: Sveriges riksdag.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import riksdagen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "riksdagen"
EXTRA = ROOT / "data" / "extra_personer.json"

# Mandatperioder som visas under Riksdagsarbete. Lägg till nya perioder här efter val.
PERIODER = [
    ("2026–2030", "2026-09-29", date.today().isoformat()),
    ("2022–2026", "2022-09-26", "2026-09-28"),
    ("2018–2022", "2018-09-24", "2022-09-25"),
    ("2014–2018", "2014-09-29", "2018-09-23"),
]


def fetch_one(p: dict) -> dict:
    iid = p["intressent_id"]
    perioder = []
    for namn, start, slut in PERIODER:
        if start > date.today().isoformat():
            continue
        stats = riksdagen.period_stats(iid, start, slut)
        if not any(stats[k] for k in ("motioner", "fragor", "interpellationer", "anforanden")) and stats["narvaro"] is None:
            continue  # personen var inte ledamot under perioden
        stats["period"] = namn
        perioder.append(stats)
    return {"kalla": "Sveriges riksdag", "hamtat": date.today().isoformat(), "person": p, "perioder": perioder}


def var_statsrad(p: dict, start: str, slut: str) -> bool:
    return any(u.get("typ") == "Departement" and (u.get("from") or "")[:10] <= slut and (not u.get("tom") or u["tom"][:10] >= start)
               for u in p.get("uppdrag", []))


def fetch_one_snabb(p: dict) -> dict:
    """Bara personuppgifter och periodgränser. Siffrorna fylls i från dataset av sagt_och_gjort.py.
    Statsråd hämtar frågor och svar via API:et, eftersom de inte finns i datasetet."""
    perioder = []
    for namn, start, slut in PERIODER:
        if start > date.today().isoformat():
            continue
        per = {"period": namn, "from": start, "tom": slut}
        if var_statsrad(p, start, slut):
            st = riksdagen.fragor_och_svar(p["intressent_id"], start, slut).get("statsrad")
            if st:
                per["statsrad"] = st
        perioder.append(per)
    return {"kalla": "Sveriges riksdag", "hamtat": date.today().isoformat(), "person": p, "perioder": perioder}


def write_overview(people: list[dict]) -> None:
    """Riksdagen som helhet: mandat per parti och antal voteringar per riksmöte."""
    mandat: dict[str, int] = {}
    for p in people:
        mandat[p.get("parti") or "-"] = mandat.get(p.get("parti") or "-", 0) + 1
    rms = sorted({rm for _, start, slut in PERIODER for rm in riksdagen.riksmoten(start, slut)})
    voteringar = {}
    for rm in rms:
        try:
            voteringar[rm] = riksdagen.antal_voteringar(rm)
        except Exception as exc:
            print(f"  kunde inte räkna voteringar {rm}: {exc}", file=sys.stderr)
    data = {"kalla": "Sveriges riksdag", "hamtat": date.today().isoformat(), "mandat_per_parti": mandat, "voteringar": voteringar}
    (ROOT / "data" / "oversikt.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, help="Hämta bara så här många personer")
    ap.add_argument("--only", action="append", default=[], help="Hämta bara detta intressent-id (kan upprepas)")
    ap.add_argument("--om", action="store_true", help="Hämta om personer som redan finns")
    ap.add_argument("--snabb", action="store_true",
                    help="Använd riksdagens färdiga dataset för voteringar och Sagt och gjort (minuter i stället för timmar)")
    args = ap.parse_args(argv)

    OUT.mkdir(parents=True, exist_ok=True)
    people = riksdagen.list_people()
    write_overview(people)
    # Statsråd vars riksdagsmandat är ledigt finns inte bland de tjänstgörande.
    # Lägg deras intressent-id i data/extra_personer.json.
    extra = json.loads(EXTRA.read_text(encoding="utf-8")).get("intressent_id", []) if EXTRA.exists() else []
    have = {p["intressent_id"] for p in people}
    for iid in extra:
        if iid not in have and (not args.only or iid in args.only):
            people.append(riksdagen.person(iid))
    if args.only:
        wanted = set(args.only)
        people = [p for p in people if p["intressent_id"] in wanted]
        missing = wanted - {p["intressent_id"] for p in people}
        for iid in missing:  # till exempel statsråd vars mandat är ledigt
            people.append(riksdagen.person(iid))
    if args.limit:
        people = people[: args.limit]

    print(f"{len(people)} personer att hämta", file=sys.stderr)
    for n, p in enumerate(people, 1):
        target = OUT / f'{p["intressent_id"]}.json'
        if target.exists() and not args.om and not args.snabb:
            continue
        try:
            data = fetch_one_snabb(p) if args.snabb else fetch_one(p)
        except Exception as exc:  # fortsätt med nästa person
            print(f"  fel för {p.get('namn')}: {exc}", file=sys.stderr)
            continue
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  {n}/{len(people)} {p['namn']} ({p['parti']})", file=sys.stderr)
    if args.snabb:
        import sagt_och_gjort
        import voteringar
        idag = date.today().isoformat()
        rms = sorted({rm for _, start, slut in PERIODER if start <= idag for rm in riksdagen.riksmoten(start, min(slut, idag))})
        voteringar.main([x for rm in rms for x in ("--rm", rm)])
        sagt_och_gjort.main([])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
