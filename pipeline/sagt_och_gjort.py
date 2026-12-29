#!/usr/bin/env python3
"""Fyller i riksdagsarbetet för alla personer från två färdiga dataset i stället för
tusentals API-anrop:

* Sagt och gjort (anföranden, motioner, skriftliga frågor och interpellationer från 2010/11)
* Voteringar per riksmöte, som pipeline/voteringar.py redan har räknat ihop

Uppdaterar data/riksdagen/<intressent_id>.json på plats. Talartid läggs till som ny uppgift.

    python pipeline/sagt_och_gjort.py                      # laddar ned datasetet
    python pipeline/sagt_och_gjort.py --zip Sagtochgjort.csv.zip

Källa: Sveriges riksdag.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import riksdagen  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
URL = "https://data.riksdagen.se/dataset/person/Sagtochgjort.csv.zip"
CACHE = ROOT / "data" / "cache" / "Sagtochgjort.csv.zip"
TYPER = {"mot": "motioner", "fr": "fragor", "ip": "interpellationer", "anf": "anforanden"}
INTE_FORFATTARE = {"stalldtill", "besvaradav", "ställd till", "besvarad av"}
FALT = {  # vårt namn -> möjliga kolumnnamn i datasetet
    "iid": ("id", "intressent_id"), "typ": ("dokumenttyp", "doktyp"), "datum": ("datum",),
    "roll": ("roll",), "talartid": ("talartid",),
    "titel": ("titel",), "dok": ("dokument_id", "dok_id"), "talare": ("talare",), "parti": ("parti",),
}
RUBRIK = {"motioner": "Motion", "fragor": "Skriftlig fråga", "interpellationer": "Interpellation", "anforanden": "Anförande"}


def hamta(path: Path) -> Path:
    if not path.exists() or time.time() - path.stat().st_mtime > 20 * 3600:  # högst en hämtning per dygn
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"Laddar ned {URL}", file=sys.stderr)
        req = urllib.request.Request(URL, headers={"User-Agent": riksdagen.USER_AGENT})
        with urllib.request.urlopen(req, timeout=300) as r:
            path.write_bytes(r.read())
    return path


def las_rader(path: Path):
    with zipfile.ZipFile(path) as z:
        namn = next(n for n in z.namelist() if n.lower().endswith((".csv", ".txt")))
        text = io.TextIOWrapper(z.open(namn), encoding="utf-8-sig", newline="")
        forsta = text.readline()
        delim = ";" if forsta.count(";") > forsta.count(",") else ","
        kolumner = [k.strip().strip('"').lower() for k in next(csv.reader([forsta], delimiter=delim))]
        karta = {}
        for vart, alternativ in FALT.items():
            hit = next((kolumner.index(a) for a in alternativ if a in kolumner), None)
            if hit is None and vart in ("iid", "typ", "datum"):
                raise SystemExit(f"Hittar inte kolumnen {vart} i datasetet. Kolumner: {kolumner}")
            karta[vart] = hit
        for rad in csv.reader(text, delimiter=delim):
            yield {k: (rad[i].strip() if i is not None and i < len(rad) else "") for k, i in karta.items()}


TOMT_ID = "00000000-0000-0000-0000-000000000000"


def namnnyckel(namn: str, parti: str) -> str:
    return f"namn:{namn.strip().lower()}|{parti.strip().upper()}"


def bildkod(person: dict) -> str | None:
    """Anföranden i datasetet har inte intressent-id utan koden som också står i porträttets adress."""
    m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", (person.get("bild_url") or "").lower())
    return m[1] if m else None


def indexera(rader) -> dict[str, list[tuple[str, str, int, str, str]]]:
    """intressent_id -> [(datum, nyckel, talartid i sekunder, titel, dokument-id)]"""
    idx: dict[str, list] = defaultdict(list)
    for r in rader:
        nyckel = TYPER.get(r["typ"].lower())
        if not nyckel or (nyckel != "anforanden" and r["roll"].lower() in INTE_FORFATTARE):
            continue
        try:
            sek = int(float(r["talartid"] or 0))
        except ValueError:
            sek = 0
        iid = r["iid"].lower()
        if not iid or iid == TOMT_ID:  # några procent av anförandena saknar id, para ihop på namn och parti
            iid = namnnyckel(r.get("talare", ""), r.get("parti", ""))
        idx[iid].append((r["datum"][:10], nyckel, sek, r.get("titel", ""), r.get("dok", "")))
    return idx


def ladda_voteringar() -> dict[str, dict]:
    import voteringar
    out = {}
    for f in sorted((ROOT / "data" / "voteringar").glob("*.json")):
        v = json.loads(f.read_text(encoding="utf-8"))
        if voteringar.komplett(v):
            out[v["rm"]] = v["personer"]
        else:
            print(f"  {v['rm']}: voteringarna är ofullständiga och används inte. Kör voteringar.py --rm {v['rm']}", file=sys.stderr)
    return out


def senaste(egna: list[tuple], antal: int = 8) -> list[dict]:
    """Det senaste personen gjort i riksdagen, en rad per dokument och debatt."""
    ut, sedda = [], set()
    for d, n, _, titel, dok in sorted(egna, key=lambda x: x[0], reverse=True):
        if not titel or (d, n, titel) in sedda:
            continue
        sedda.add((d, n, titel))
        ut.append({"datum": d, "typ": RUBRIK[n], "titel": titel,
                   "url": f"https://data.riksdagen.se/dokument/{dok}.html" if dok and n != "anforanden" else None})
        if len(ut) == antal:
            break
    return ut


def fyll(raw: dict, idx: dict, voter: dict) -> dict:
    """Räknar om perioderna för en person. Perioder utan någon aktivitet tas bort."""
    iid = raw["person"]["intressent_id"]
    person = raw["person"]
    egna = list(idx.get(iid.lower(), [])) + idx.get(bildkod(person) or "-", []) + idx.get(namnnyckel(person.get("namn", ""), person.get("parti") or ""), [])
    nya = []
    for p in raw.get("perioder", []):
        start, slut = p["from"], p["tom"][:10]
        for k in TYPER.values():
            p[k] = sum(1 for d, n, *_ in egna if n == k and start <= d <= slut)
        p["talartid_s"] = sum(s for d, n, s, *_ in egna if n == "anforanden" and start <= d <= slut)
        per_rm = {}
        for rm in riksdagen.riksmoten(start, slut):
            v = voter.get(rm, {}).get(iid)
            if v:
                tot = sum(v.get(k, 0) for k in ("Ja", "Nej", "Avstår", "Frånvarande"))
                per_rm[rm] = {"voteringar": {k: v.get(k, 0) for k in ("Ja", "Nej", "Avstår", "Frånvarande")} | {
                    "totalt": tot, "narvaro": round((tot - v.get("Frånvarande", 0)) / tot, 4) if tot else None}}
            else:
                per_rm[rm] = {}
        p["riksmoten"] = per_rm
        p["voteringar_saknas"] = [rm for rm in per_rm if rm not in voter]
        tot = sum(r.get("voteringar", {}).get("totalt", 0) for r in per_rm.values())
        fr = sum(r.get("voteringar", {}).get("Frånvarande", 0) for r in per_rm.values())
        p["narvaro"] = round((tot - fr) / tot, 4) if tot else None
        if any(p[k] for k in TYPER.values()) or p["narvaro"] is not None or p.get("statsrad"):
            nya.append(p)
    raw["perioder"] = nya
    raw["senaste"] = senaste(egna)
    raw["kalla_aktivitet"] = "Sveriges riksdag, dataset Sagt och gjort och voteringar"
    return raw


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", help="Lokal kopia av Sagtochgjort.csv.zip")
    ap.add_argument("--ny", action="store_true", help="Ladda ned datasetet på nytt")
    args = ap.parse_args(argv)
    if args.ny and CACHE.exists():
        CACHE.unlink()
    idx = indexera(las_rader(Path(args.zip) if args.zip else hamta(CACHE)))
    voter = ladda_voteringar()
    if not any(n == "anforanden" for f in (ROOT / "data" / "riksdagen").glob("*.json") for n in [x[1] for x in idx.get(bildkod(json.loads(f.read_text(encoding="utf-8"))["person"]) or "-", [])]):
        print("VARNING: inga anföranden kunde kopplas till någon person. Riksdagen kan ha ändrat filen.", file=sys.stderr)
    filer = sorted((ROOT / "data" / "riksdagen").glob("*.json"))
    for f in filer:
        raw = fyll(json.loads(f.read_text(encoding="utf-8")), idx, voter)
        f.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Uppdaterade {len(filer)} personer. {len(voter)} riksmöten med voteringar.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
