#!/usr/bin/env python3
"""Hämtar alla voteringar för ett eller flera riksmöten och räknar röster mot partilinjen.

Partilinjen i en votering är det röstalternativ (ja, nej eller avstår) som flest av
partiets närvarande ledamöter valde. Vid lika många saknas linje, och den voteringen
räknas inte. Bara huvudvoteringar i sakfrågan räknas, inte voteringar om motivering.

Resultatet sparas i data/voteringar/<riksmöte>.json, till exempel 2026-27.json.

    python pipeline/voteringar.py                 # pågående riksmöte
    python pipeline/voteringar.py --rm 2025/26 --rm 2024/25
    python pipeline/voteringar.py --api           # API:et i stället för färdigt dataset
    python pipeline/voteringar.py --fil rader.json --rm 2026/27   # räkna på sparade rader (test)

Källa: Sveriges riksdag.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import riksdagen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "voteringar"
PARTIER = ["S", "M", "SD", "C", "V", "KD", "L", "MP", "-"]
ROSTER = ("Ja", "Nej", "Avstår")
EXEMPEL = 8  # så många avvikelser sparas per person, nyast först


API_TAK = 10000  # API:et lämnar högst så här många rader per svar


class Ofullstandig(Exception):
    """Svaret är avklippt, så siffrorna skulle bli fel."""


def hamta_rader(rm: str) -> list[dict]:
    """Alla röster under riksmötet, ett parti i taget för att hålla svaren små."""
    rader = []
    for parti in PARTIER:
        try:
            data = riksdagen.get_json("voteringlista", rm=rm, parti=parti, sz=200000)
        except Exception as exc:  # partilösa saknas ofta, fortsätt med nästa parti
            print(f"  {rm} {parti}: hoppar över ({exc})", file=sys.stderr)
            continue
        nya = riksdagen.as_list((data.get("voteringlista") or {}).get("votering"))
        if len(nya) >= API_TAK:
            raise Ofullstandig(f"API:et klipper svaret för {parti} vid {len(nya)} rader")
        rader += nya
        print(f"  {rm} {parti}: {len(rader)} rader hittills", file=sys.stderr)
    return rader


def hamta_dataset(rm: str) -> list[dict]:
    """Hela riksmötets voteringar som ett färdigt dataset (CSV i zip). Snabbare än API:et."""
    import io
    import urllib.request
    import zipfile
    url = f"https://data.riksdagen.se/dataset/votering/votering-{rm.replace('/', '')}.csv.zip"
    req = urllib.request.Request(url, headers={"User-Agent": riksdagen.USER_AGENT})
    with urllib.request.urlopen(req, timeout=300) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    namn = next(n for n in z.namelist() if n.lower().endswith(".csv"))
    rader = las_csv(z.read(namn).decode("utf-8-sig", errors="replace"), rm)
    print(f"  {rm}: {len(rader)} rader från datasetet", file=sys.stderr)
    return rader


def las_csv(text: str, rm: str) -> list[dict]:
    """Läser voteringsfilen. Riksdagens fil saknar rubrikrad, så kolumnerna känns igen på innehållet."""
    import csv
    import io
    rows = [r for r in csv.reader(io.StringIO(text, newline="")) if r]
    if not rows:
        return []
    forsta = [c.strip().lower() for c in rows[0]]
    if "rost" in forsta and "votering_id" in forsta:
        ut = [{k: (v or "").strip() for k, v in zip(forsta, r)} for r in rows[1:]]
        for r in ut:
            r.setdefault("systemdatum", r.get("datum", ""))
        return ut
    prov = rows[:2000]

    def kolumn(namn: str, test, krav: float = 0.98, start: int = 0) -> int | None:
        for i in range(start, len(rows[0])):
            if sum(1 for r in prov if i < len(r) and test(r[i].strip())) >= krav * len(prov):
                return i
        return None

    vid = kolumn("votering_id", lambda c: bool(re.fullmatch(r"\{?[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}?", c)))
    iid = kolumn("intressent_id", lambda c: bool(re.fullmatch(r"\d{10,14}", c)))
    rost = kolumn("rost", lambda c: c in (*ROSTER, "Frånvarande"))
    parti = kolumn("parti", lambda c: c.upper() in PARTIER)
    if None in (vid, iid, rost, parti) or rows[0][0].strip() != rm:
        raise ValueError(f"Känner inte igen voteringsfilen för {rm}. Första raden: {rows[0]}")
    avser = kolumn("avser", lambda c: "fråg" in c.lower() or "motiv" in c.lower(), 0.9, rost + 1)
    typ = kolumn("votering", lambda c: c.lower() in ("huvud", "förberedande", "kontrapropositionen", "omröstning"), 0.9, rost + 1)
    dat = kolumn("datum", lambda c: bool(re.match(r"\d{4}-\d{2}-\d{2}", c)))
    cell = lambda r, i: r[i].strip() if i is not None and i < len(r) else ""  # noqa: E731
    return [{"rm": rm, "beteckning": cell(r, 1), "votering_id": cell(r, vid), "punkt": cell(r, vid + 1), "intressent_id": cell(r, iid),
             "parti": cell(r, parti).upper(), "rost": cell(r, rost), "avser": cell(r, avser), "votering": cell(r, typ).lower(),
             "systemdatum": cell(r, dat)} for r in rows]


def komplett(v: dict) -> bool:
    """Sant om de största partierna har en ledamot med (nästan) alla voteringar.

    API:et klipper långa svar. Då saknas de flesta voteringarna och närvaron blir fel.
    """
    tot = v.get("antal_voteringar") or 0
    if tot < 25:  # för få för att något parti ska nå taket
        return True
    for parti in ("S", "M", "SD"):
        mest = max((sum(p.get(k, 0) for k in (*ROSTER, "Frånvarande")) for p in v["personer"].values() if p.get("parti") == parti), default=0)
        if mest < 0.9 * tot:
            return False
    return True


def raknas(rad: dict) -> bool:
    return (rad.get("votering") or "huvud") == "huvud" and "motiv" not in (rad.get("avser") or "").lower()


def berakna(rader: list[dict], rm: str) -> dict:
    per_votering: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for r in rader:
        if raknas(r) and r.get("rost") in ROSTER:
            per_votering[(r["votering_id"], r.get("parti") or "-")][r["rost"]] += 1
    linje = {}
    for nyckel, c in per_votering.items():
        topp = c.most_common(2)
        if len(topp) == 1 or topp[0][1] > topp[1][1]:
            linje[nyckel] = topp[0][0]

    personer: dict[str, dict] = {}
    voteringar = set()
    for r in sorted(rader, key=lambda x: x.get("systemdatum") or "", reverse=True):
        iid = r.get("intressent_id")
        if not iid:
            continue
        voteringar.add(r["votering_id"])
        p = personer.setdefault(iid, {"namn": r.get("namn"), "parti": r.get("parti") or "-", "Ja": 0, "Nej": 0,
                                      "Avstår": 0, "Frånvarande": 0, "med_linje": 0, "avvikelser": 0, "exempel": []})
        rost = r.get("rost")
        if rost in p:
            p[rost] += 1
        if not raknas(r) or rost not in ROSTER:
            continue
        partiets = linje.get((r["votering_id"], r.get("parti") or "-"))
        if partiets is None or (r.get("parti") or "-") == "-":
            continue
        p["med_linje"] += 1
        if rost != partiets:
            p["avvikelser"] += 1
            if len(p["exempel"]) < EXEMPEL:
                p["exempel"].append({"datum": (r.get("systemdatum") or "")[:10], "beteckning": r.get("beteckning"),
                                     "punkt": r.get("punkt"), "dok_id": r.get("dok_id"), "rost": rost,
                                     "partiets": partiets})
    return {"kalla": "Sveriges riksdag", "hamtat": date.today().isoformat(), "rm": rm,
            "antal_voteringar": len(voteringar), "personer": personer}


def filnamn(rm: str) -> Path:
    return OUT / f"{rm.replace('/', '-')}.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rm", action="append", help="Riksmöte, till exempel 2026/27 (kan upprepas)")
    ap.add_argument("--fil", help="Räkna på rader sparade i en JSON-fil i stället för att hämta")
    ap.add_argument("--api", action="store_true", help="Hämta via API:et i stället för det färdiga datasetet")
    ap.add_argument("--om", action="store_true", help="Hämta även riksmöten som redan finns")
    args = ap.parse_args(argv)
    pagaende = riksdagen.riksmoten(date.today().isoformat(), date.today().isoformat())[-1]
    rms = args.rm or [pagaende]
    OUT.mkdir(parents=True, exist_ok=True)
    for rm in rms:
        if filnamn(rm).exists() and rm != pagaende and not (args.fil or args.om):
            if komplett(json.loads(filnamn(rm).read_text(encoding="utf-8"))):
                print(f"{rm}: redan hämtat, avslutade riksmöten ändras inte", file=sys.stderr)
                continue
        if args.fil:
            rader = json.loads(Path(args.fil).read_text(encoding="utf-8"))
        elif args.api:
            rader = hamta_rader(rm)
        else:
            try:
                rader = hamta_dataset(rm)
            except Exception as exc:
                print(f"  datasetet för {rm} gick inte att använda ({exc}), hämtar via API:et", file=sys.stderr)
                try:
                    rader = hamta_rader(rm)
                except Ofullstandig as fel:
                    print(f"  HOPPAR ÖVER {rm}: {fel}. Närvaron för riksmötet visas inte.", file=sys.stderr)
                    continue
        res = berakna(rader, rm)
        filnamn(rm).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{rm}: {res['antal_voteringar']} voteringar, {len(res['personer'])} personer", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
