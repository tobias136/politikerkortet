#!/usr/bin/env python3
"""Bevakning: hittar kandidater till prövning och lägger dem i en granskningskö.

Skriptet publicerar aldrig något. Det sparar bara datum, källa, rubrik och länk,
inte artikeltexter. En redaktör går igenom kön med granska.py.

    python pipeline/bevakning.py                       # alla med profil
    python pipeline/bevakning.py --only 0222691314314  # en person
    python pipeline/bevakning.py --utan-riksdagen      # bara nyhetsflöden

Källor:
  1. Riksdagens öppna data: dokument från konstitutionsutskottet som nämner personen
     (granskningsbetänkanden, anmälningar, utfrågningar).
  2. Nyhetsflöden (RSS eller Atom) i data/bevakning_kallor.json. Kontrollera adresserna
     och varje källas villkor innan du använder dem.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from email.utils import parsedate_to_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import riksdagen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
KO = ROOT / "data" / "granskningsko"
KALLOR = ROOT / "data" / "bevakning_kallor.json"


def kid(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]


def people() -> dict[str, str]:
    """intressent_id -> namn för alla som har en profil."""
    out = {}
    for f in (ROOT / "data" / "riksdagen").glob("*.json"):
        p = json.loads(f.read_text(encoding="utf-8"))["person"]
        out[p["intressent_id"]] = p["namn"]
    for f in (ROOT / "data" / "redaktionellt").glob("*.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        if "person" in d:
            out[f.stem] = d["person"]["namn"]
    return out


def ku_dokument(namn: str, sedan: str) -> list[dict]:
    data = riksdagen.get_json("dokumentlista", sok=f'"{namn}"', organ="KU", **{"from": sedan}, sz=100, sort="datum", sortorder="desc")
    out = []
    for d in riksdagen.as_list(data.get("dokumentlista", {}).get("dokument")):
        url = d.get("dokument_url_html") or d.get("dokument_url_text") or ""
        if url.startswith("//"):
            url = "https:" + url
        if not url:
            continue
        out.append({"datum": (d.get("datum") or "")[:10], "kalla": "Riksdagen", "typ": "konstitutionsutskottet",
                    "rubrik": f'{d.get("titel", "")} ({d.get("beteckning") or d.get("doktyp", "")})'.strip(), "url": url})
    return out


def read_feed(src: str) -> list[dict]:
    """Läser RSS 2.0 eller Atom från en adress eller en lokal fil."""
    if re.match(r"https?://", src):
        req = urllib.request.Request(src, headers={"User-Agent": riksdagen.USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
    else:
        raw = Path(src).read_bytes()
    root = ET.fromstring(raw)
    items = []
    for it in root.iter("item"):
        items.append({"rubrik": (it.findtext("title") or "").strip(), "url": (it.findtext("link") or "").strip(),
                      "text": (it.findtext("description") or ""), "datum": _date(it.findtext("pubDate"))})
    atom = "{http://www.w3.org/2005/Atom}"
    for it in root.iter(f"{atom}entry"):
        link = it.find(f"{atom}link")
        items.append({"rubrik": (it.findtext(f"{atom}title") or "").strip(), "url": link.get("href") if link is not None else "",
                      "text": it.findtext(f"{atom}summary") or "", "datum": (it.findtext(f"{atom}updated") or "")[:10]})
    return items


def _date(s: str | None) -> str:
    try:
        return parsedate_to_datetime(s).date().isoformat() if s else ""
    except (TypeError, ValueError):
        return ""


def matches(namn: str, item: dict) -> bool:
    hay = f'{item["rubrik"]} {re.sub("<[^>]+>", " ", item["text"])}'
    return re.search(rf"\b{re.escape(namn)}\b", hay, re.IGNORECASE) is not None


def add(iid: str, namn: str, found: list[dict]) -> int:
    KO.mkdir(parents=True, exist_ok=True)
    path = KO / f"{iid}.json"
    ko = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"intressent_id": iid, "namn": namn, "kandidater": []}
    seen = {k["id"] for k in ko["kandidater"]}
    new = 0
    for f in found:
        i = kid(f["url"])
        if i in seen or not f["url"]:
            continue
        ko["kandidater"].append({"id": i, "datum": f["datum"], "kalla": f["kalla"], "typ": f["typ"], "rubrik": f["rubrik"],
                                 "url": f["url"], "hittad": date.today().isoformat(), "status": "ny", "anteckning": ""})
        seen.add(i)
        new += 1
    ko["kandidater"].sort(key=lambda k: k["datum"] or k["hittad"], reverse=True)
    path.write_text(json.dumps(ko, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return new


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", action="append", default=[], help="Bara detta intressent-id")
    ap.add_argument("--sedan", default="2022-01-01", help="Riksdagsdokument från detta datum")
    ap.add_argument("--utan-riksdagen", action="store_true", help="Hoppa över riksdagens dokument")
    args = ap.parse_args(argv)

    folk = people()
    if args.only:
        folk = {k: v for k, v in folk.items() if k in args.only}
    cfg = json.loads(KALLOR.read_text(encoding="utf-8")) if KALLOR.exists() else {"floden": []}
    feed_items = []
    for f in cfg.get("floden", []):
        if not f.get("aktiv", True):
            continue
        try:
            for it in read_feed(f["adress"]):
                it["kalla"], it["typ"] = f["namn"], "nyhet"
                feed_items.append(it)
        except Exception as exc:
            print(f"Kunde inte läsa {f['namn']}: {exc}", file=sys.stderr)

    total = 0
    for iid, namn in folk.items():
        found = [it for it in feed_items if matches(namn, it)]
        if not args.utan_riksdagen:
            try:
                found += ku_dokument(namn, args.sedan)
            except Exception as exc:
                print(f"Riksdagen svarade inte för {namn}: {exc}", file=sys.stderr)
        n = add(iid, namn, found)
        total += n
        if n:
            print(f"{namn}: {n} nya kandidater")
    print(f"Klart. {total} nya kandidater i {KO}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
