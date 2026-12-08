#!/usr/bin/env python3
"""Gå igenom granskningskön och för in utfallet i prövningsloggen.

    python pipeline/granska.py lista                    # alla nya kandidater
    python pipeline/granska.py lista --iid 0222691314314 --alla
    python pipeline/granska.py avfarda <id> "Dubblett"  # ingen nyhet att pröva
    python pipeline/granska.py logga <id> --utfall "Tas inte med" --skal "Politiskt vägval (prövningsfråga 3)." --nyhet "Kort rubrik"

"logga" lägger till en rad i prövningsloggen i data/redaktionellt/<id>.json och
källan i källistan. Beslut och händelser skriver du fortfarande in för hand, eftersom
de kräver en egen formulering enligt kriterierna.
"""
from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KO = ROOT / "data" / "granskningsko"
RED = ROOT / "data" / "redaktionellt"
UTFALL = ("Avgjort ärende", "Faktahändelse", "Avvaktar", "Tas inte med")
MANADER = ["jan", "feb", "mars", "april", "maj", "juni", "juli", "aug", "sept", "okt", "nov", "dec"]


def load_all() -> list[tuple[Path, dict]]:
    return [(p, json.loads(p.read_text(encoding="utf-8"))) for p in sorted(KO.glob("*.json"))]


def find(kid: str) -> tuple[Path, dict, dict]:
    for path, ko in load_all():
        for k in ko["kandidater"]:
            if k["id"] == kid:
                return path, ko, k
    raise SystemExit(f"Hittar ingen kandidat med id {kid}")


def save(path: Path, ko: dict) -> None:
    path.write_text(json.dumps(ko, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_lista(a) -> None:
    n = 0
    for _, ko in load_all():
        if a.iid and ko["intressent_id"] != a.iid:
            continue
        rows = [k for k in ko["kandidater"] if a.alla or k["status"] == "ny"]
        if not rows:
            continue
        print(f'\n{ko["namn"]} ({ko["intressent_id"]})')
        for k in rows:
            print(f'  {k["id"]}  {k["datum"] or "—":10}  {k["status"]:9}  {k["kalla"]}: {k["rubrik"]}\n              {k["url"]}')
            n += 1
    print(f"\n{n} kandidater")


def cmd_avfarda(a) -> None:
    path, ko, k = find(a.id)
    k["status"], k["anteckning"] = "avfärdad", a.skal
    save(path, ko)
    print(f"Avfärdad: {k['rubrik']}")


def cmd_logga(a) -> None:
    if a.utfall not in UTFALL:
        raise SystemExit(f"Utfall måste vara ett av: {', '.join(UTFALL)}")
    path, ko, k = find(a.id)
    red = RED / f'{ko["intressent_id"]}.json'
    data = json.loads(red.read_text(encoding="utf-8")) if red.exists() else {"granskad": True, "kallor": [], "provningslogg": []}
    data.setdefault("kallor", [])
    data.setdefault("provningslogg", [])
    urls = [s["url"] for s in data["kallor"]]
    if k["url"] in urls:
        idx = urls.index(k["url"])
    else:
        data["kallor"].append({"titel": f'{k["kalla"]}: {k["rubrik"]}', "url": k["url"]})
        idx = len(data["kallor"]) - 1
    d = date.fromisoformat(k["datum"]) if k["datum"] else date.today()
    data["provningslogg"].insert(0, {"datum_text": f"{MANADER[d.month - 1].capitalize()} {d.year}", "nyhet": a.nyhet or k["rubrik"],
                                     "utfall": a.utfall, "skal": a.skal, "kalla": [idx]})
    red.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    k["status"], k["anteckning"] = "loggad", f"{a.utfall}: {a.skal}"
    save(path, ko)
    print(f"Loggad i {red.name}: {a.utfall}")
    if a.utfall in ("Avgjort ärende", "Faktahändelse"):
        print("Skriv nu in beslutet eller händelsen i samma fil (arenden eller tidslinje) med egen formulering.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("lista")
    s.add_argument("--iid")
    s.add_argument("--alla", action="store_true", help="Visa även hanterade kandidater")
    s.set_defaults(fn=cmd_lista)
    s = sub.add_parser("avfarda")
    s.add_argument("id")
    s.add_argument("skal")
    s.set_defaults(fn=cmd_avfarda)
    s = sub.add_parser("logga")
    s.add_argument("id")
    s.add_argument("--utfall", required=True)
    s.add_argument("--skal", required=True)
    s.add_argument("--nyhet", help="Kort rubrik för loggen. Annars används källans rubrik.")
    s.set_defaults(fn=cmd_logga)
    a = ap.parse_args()
    a.fn(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
