#!/usr/bin/env python3
"""Hämtar kommande interpellationsdebatter ur riksdagens kalender och kopplar dem till
de personer som ställer eller ska besvara interpellationerna.

Kalendern anger vilka interpellationer som tas upp (dok_id i fältet XRDDATA). Vem som
ställt interpellationen och vilket statsråd den riktas till står i själva dokumentet.
Kalenderhändelser kan ändras med kort varsel, så kör gärna skriptet ofta.

    python pipeline/kalender.py                 # sex veckor framåt
    python pipeline/kalender.py --veckor 10

Skriver data/kalender.json. Källa: Sveriges riksdag.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import riksdagen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "kalender.json"


def handelser(fran: str, till: str) -> list[dict]:
    data = riksdagen.get_json("kalender", akt="ip", **{"from": fran, "tom": till})
    return riksdagen.as_list((data.get("kalenderlista") or {}).get("kalender"))


def dok_ids(h: dict) -> list[str]:
    m = re.search(r"dok_id\{([^}]*)\}", h.get("XRDDATA") or "")
    return [d.strip() for d in m.group(1).split(",") if d.strip()] if m else []


def starttid(h: dict) -> tuple[str, str | None]:
    dt = datetime.strptime(h["DTSTART"][:15], "%Y%m%dT%H%M%S")
    utan_tid = "Ingen starttid" in json.dumps(h.get("DESCRIPTION"), ensure_ascii=False) or h.get("XRDDTSTARTSTATUS")
    return dt.date().isoformat(), None if utan_tid else dt.strftime("%H.%M")


def interpellationer(rms: set[str]) -> dict[str, dict]:
    """dok_id -> interpellationen med titel och personer, för de riksmöten som berörs."""
    out = {}
    for rm in rms:
        sida = 1
        while True:
            data = riksdagen.get_json("dokumentlista", doktyp="ip", rm=rm, sz=200, p=sida)
            dl = data.get("dokumentlista") or {}
            for d in riksdagen.as_list(dl.get("dokument")):
                out[d.get("dok_id")] = d
            if sida >= int(dl.get("@sidor") or 1):
                break
            sida += 1
    return out


def bygg(hs: list[dict], ips: dict[str, dict]) -> dict[str, list[dict]]:
    per_person: dict[str, list[dict]] = {}
    for h in hs:
        datum, tid = starttid(h)
        for did in dok_ids(h):
            d = ips.get(did)
            if not d:
                continue
            url = d.get("dokument_url_html") or ""
            url = "https:" + url if url.startswith("//") else url
            for i in riksdagen.as_list((d.get("dokintressent") or {}).get("intressent")):
                roll = {"undertecknare": "Ställer interpellationen", "stalldtill": "Svarar på interpellationen"}.get(i.get("roll"))
                if not roll or not i.get("intressent_id"):
                    continue
                per_person.setdefault(i["intressent_id"], []).append({
                    "datum": datum, "tid": tid, "typ": "Interpellationsdebatt", "roll": roll,
                    "titel": d.get("titel"), "beteckning": f'{d.get("rm")}:{d.get("nummer")}', "url": url})
    for lista in per_person.values():
        lista.sort(key=lambda x: (x["datum"], x["tid"] or ""))
        # samma interpellation ska inte stå två gånger för samma person
        sett, unika = set(), []
        for x in lista:
            if (x["datum"], x["beteckning"]) not in sett:
                sett.add((x["datum"], x["beteckning"]))
                unika.append(x)
        lista[:] = unika
    return per_person


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--veckor", type=int, default=6)
    args = ap.parse_args(argv)
    fran = date.today()
    till = fran + timedelta(weeks=args.veckor)
    # API:et bryr sig inte alltid om from/tom, så händelserna filtreras här också.
    hs = [h for h in handelser(fran.isoformat(), till.isoformat())
          if dok_ids(h) and fran.isoformat() <= starttid(h)[0] <= till.isoformat()]
    rms = {h.get("XRDRM") for h in hs if h.get("XRDRM")}
    per_person = bygg(hs, interpellationer(rms))
    OUT.write_text(json.dumps({"kalla": "Sveriges riksdag", "hamtat": fran.isoformat(), "personer": per_person},
                              ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(hs)} debatter med interpellationer, {len(per_person)} personer berörda", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
