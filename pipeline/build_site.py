#!/usr/bin/env python3
"""Bygger hela sajten i site/: startsidan, listan, partier, jämförelse, metodsidan och en profil per person.

    python pipeline/build_site.py

Indata:
  data/riksdagen/<id>.json      grunddata från fetch_all.py
  data/redaktionellt/<id>.json  granskat innehåll (beslut, händelser, prövade nyheter).
                                En fil med "person" och "attribut" används som hel profil.
  data/arendekatalog.json       vikter för beslut
  data/sajt.json                adress, ansvarig utgivare och kontakt
  templates/, static/           sidornas text, stil och skript
"""
from __future__ import annotations

import json
import math
import re
import shutil
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import score  # noqa: E402
import voteringar  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
TODAY = date.today().isoformat()

PARTIER = {
    "S": ("Socialdemokraterna", "#c8102e"), "M": ("Moderaterna", "#1b49dd"), "SD": ("Sverigedemokraterna", "#00529c"),
    "C": ("Centerpartiet", "#00843d"), "V": ("Vänsterpartiet", "#b3001b"), "KD": ("Kristdemokraterna", "#00205b"),
    "L": ("Liberalerna", "#005c99"), "MP": ("Miljöpartiet", "#3f7d20"), "-": ("Partilös", "#555555"),
}
ROLLGRUPP_PLURAL = {"Ledamot": "ledamöter", "Statsråd": "statsråd", "Talman": "talmän"}
MIN_GRUPP = 2
OVERSIKT: dict = {}  # fylls av main() från data/oversikt.json
VOTER: dict = {}  # riksmöte -> personer, från data/voteringar/*.json
KALENDER: dict = {}  # intressent_id -> kommande debatter, från data/kalender.json


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def embed(obj) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def year(s: str | None) -> str:
    return (s or "")[:4]


def normalisera(raw: dict) -> dict:
    """Lägger varje riksmöte i en enda mandatperiod.

    Riksmötet som börjar i september efter ett val hör till den nya perioden. Hämtningen
    räknade det tidigare i båda, så att nyvalda fick närvaro för en period de inte satt i.
    """
    ut = []
    for p in raw.get("perioder", []):
        m = re.match(r"(\d{4})–(\d{4})", p.get("period", ""))
        rm = alla_rm = p.get("riksmoten") or {}
        if m:
            rm = {k: v for k, v in rm.items() if int(m[1]) <= int(k[:4]) < int(m[2])}
        bort = len(rm) != len(alla_rm)
        p = {**p, "riksmoten": rm}
        if bort and any("anforanden" in v for v in alla_rm.values()):
            p["anforanden"] = sum(v.get("anforanden") or 0 for v in rm.values())
        v = [x["voteringar"] for x in rm.values() if (x.get("voteringar") or {}).get("totalt")]
        if v or bort:
            tot = sum(x["totalt"] for x in v)
            p["narvaro"] = round(sum(x["Ja"] + x["Nej"] + x["Avstår"] for x in v) / tot, 4) if tot else None
        if p.get("narvaro") is not None or p.get("statsrad") or any(p.get(k) for k in ("motioner", "fragor", "interpellationer", "anforanden")):
            ut.append(p)
    return {**raw, "perioder": ut}


def active(u: dict) -> bool:
    return not u.get("tom") or u["tom"][:10] >= TODAY


def roll_of(person: dict) -> tuple[str, str]:
    """(position, rollgrupp) utifrån pågående uppdrag."""
    for u in person.get("uppdrag", []):
        if u.get("typ") == "Departement" and active(u):
            return (u.get("roll_kod") or "Statsråd"), "Statsråd"
    for u in person.get("uppdrag", []):
        if u.get("organ_kod") == "kam" and "talman" in (u.get("roll_kod") or "").lower() and active(u):
            return u.get("roll_kod"), "Talman"
    return "Riksdagsledamot", "Ledamot"


def ar_ledare(person: dict) -> bool:
    """Partiledare, språkrör, gruppledare och talmän jämförs inte med övriga ledamöter i betyget."""
    return any(active(u) and ((u.get("typ") == "partiuppdrag" and u.get("roll_kod") in ("Partiledare", "Språkrör", "Gruppledare"))
                              or (u.get("typ") == "kammaruppdrag" and "talman" in (u.get("roll_kod") or "").lower())) for u in person.get("uppdrag", []))


def _dagar(u: dict, start: str, slut: str) -> int:
    a, b = max((u.get("from") or start)[:10], start), min((u.get("tom") or slut)[:10], slut)
    return max(0, (date.fromisoformat(b) - date.fromisoformat(a)).days + 1) if a <= b else 0


def statsrad_i_perioden(person: dict, p: dict) -> str | None:
    """Titeln om personen var statsråd längre tid än hen tjänstgjorde som ledamot under perioden.

    Statsråd håller många anföranden när de svarar i kammaren men röstar inte, så de jämförs inte med ledamöter.
    """
    if not p.get("from") or not p.get("tom"):
        return None
    start, slut = p["from"][:10], p["tom"][:10]
    dep = [u for u in person.get("uppdrag", []) if u.get("typ") == "Departement"]
    som_statsrad = sum(_dagar(u, start, slut) for u in dep)
    som_ledamot = sum(_dagar(u, start, slut) for u in person.get("uppdrag", [])
                      if u.get("typ") == "kammaruppdrag" and u.get("status") in ("Tjänstgörande", "Ersättare"))
    if som_statsrad and som_statsrad > som_ledamot:
        return max(dep, key=lambda u: _dagar(u, start, slut)).get("roll_kod") or "Statsråd"
    return None


UTSKOTTSROLLER = ("Ledamot", "Ordförande", "Vice ordförande", "Andre vice ordförande")


def utskott(person: dict) -> list[dict]:
    """Pågående platser i riksdagens utskott (ledamot eller presidium, inte suppleant)."""
    out = []
    for u in person.get("uppdrag", []):
        namn = u.get("uppgift") if isinstance(u.get("uppgift"), str) else ""
        if u.get("typ") == "uppdrag" and u.get("roll_kod") in UTSKOTTSROLLER and active(u) and namn.endswith("utskottet"):
            out.append({"organ": namn, "roll": u["roll_kod"]})
    return sorted(out, key=lambda x: x["organ"])


def ledighet(person: dict) -> list[dict]:
    """Ledigheter och ersättaruppdrag i kammaren, nyast först."""
    out = []
    for u in person.get("uppdrag", []):
        if u.get("typ") != "kammaruppdrag":
            continue
        status, roll = u.get("status") or "", u.get("roll_kod") or ""
        uppgift = u.get("uppgift") if isinstance(u.get("uppgift"), str) else ""
        namn = re.sub(r"\s+\d{4}-\d{2}-\d{2}.*$", "", uppgift).strip()
        if status == "Ledig" or status == "Ledig Ersättare":
            text = "Ledig från riksdagsuppdraget" if status == "Ledig" else "Ledig från uppdraget som ersättare"
            if namn:
                text += f". Ersattes av {namn}"
        elif status == "Ersättare":
            text = ("Statsrådsersättare" if roll == "Statsrådsersättare" else "Ersättare") + (f" för {namn}" if namn else "")
        else:
            continue
        out.append({"from": (u.get("from") or "")[:10], "tom": (u.get("tom") or "")[:10], "text": text,
                    "pagaende": active(u)})
    return sorted(out, key=lambda x: x["from"], reverse=True)


def karriar(person: dict) -> list[dict]:
    """Erfarenhet ur uppdragslistan: regering, kammaren och ordförandeposter i utskott."""
    rows: dict[tuple, dict] = {}
    for u in person.get("uppdrag", []):
        typ, roll, organ = u.get("typ"), u.get("roll_kod") or "", u.get("organ_kod") or ""
        if typ == "Departement":
            titel, org = roll, "Regeringen"
        elif typ == "partiuppdrag" and roll in ("Partiledare", "Språkrör", "Partisekreterare"):
            titel, org = roll, PARTIER.get(organ, (u.get("uppgift") or organ, ""))[0]
        elif typ == "kammaruppdrag" and organ == "kam" and roll in ("Riksdagsledamot", "Talman", "Förste vice talman", "Andre vice talman", "Tredje vice talman"):
            titel, org = roll, "Sveriges riksdag"
        elif typ == "uppdrag" and roll in ("Ordförande", "Vice ordförande") and organ not in ("kam",):
            titel, org = roll, (u.get("uppgift") if isinstance(u.get("uppgift"), str) else "") or organ
        else:
            continue
        key = (titel, org)
        start, slut = year(u.get("from")), ("" if active(u) else year(u.get("tom")))
        if key not in rows:
            rows[key] = {"titel": titel, "org": org, "start": start, "slut": slut, "not": "", "kalla": [0]}
            continue
        r = rows[key]
        r["start"] = min(x for x in (r["start"], start) if x) if (r["start"] or start) else ""
        if r["slut"] != "":  # "" betyder pågående och vinner alltid
            r["slut"] = "" if slut == "" else max(r["slut"], slut)
    out = sorted(rows.values(), key=lambda r: (r["slut"] or "9999", r["start"]), reverse=True)
    for r in out:
        r["period"] = f'{r.pop("start")}–{r.pop("slut")}'
    return out[:12]


def aktivitet_value(perioder: list[dict]) -> float | None:
    if not perioder:
        return None
    p = perioder[0]
    parts = [p.get("anforanden") or 0, p.get("motioner") or 0, p.get("fragor") or 0, p.get("interpellationer") or 0]
    return sum(math.log1p(min(x, 200)) for x in parts)  # tak och logaritm mot massproduktion


def auto_card(raw: dict, catalog: dict) -> dict:
    P = raw["person"]
    iid = P["intressent_id"]
    position, grupp = roll_of(P)
    parti_kort = P.get("parti") or "-"
    parti, farg = PARTIER.get(parti_kort, (parti_kort, "#555555"))
    namn = P.get("namn") or iid
    initialer = "".join(w[0] for w in namn.split()[:2]).upper()
    riksdag_url = f"https://www.riksdagen.se/sv/ledamoter-och-partier/ledamot/_{iid}"
    kallor = [
        {"titel": f"Riksdagen: {namn} ({parti_kort}), ledamotssida", "url": riksdag_url},
        {"titel": "Riksdagens öppna data: personlista", "url": f"https://data.riksdagen.se/personlista/?iid={iid}&utformat=json"},
    ]
    sasonger = []
    for p in raw.get("perioder", []):
        n = p.get("narvaro")
        pl = partilinje_period(iid, p)
        titel = statsrad_i_perioden(P, p)
        if titel and p is not raw["perioder"][0]:
            sasonger.append({"period": p["period"], "roll": titel, "ej_tillamplig": True})
            continue
        sasonger.append({"period": p["period"], "roll": position if p is raw["perioder"][0] else "Riksdagsledamot",
                         "mot_partiet": f'{pl["avvikelser"]} av {pl["med_linje"]}' if pl and pl["med_linje"] else None,
                         "motioner": p.get("motioner"), "fragor": p.get("fragor"), "interpellationer": p.get("interpellationer"),
                         "anforanden": p.get("anforanden"), "narvaro": f"{round(n * 100)} %" if n is not None else None,
                         "talartid": f'{round(p["talartid_s"] / 60)} min' if p.get("talartid_s") else None})
    if grupp == "Statsråd":
        for s in sasonger[:1]:
            s["ej_tillamplig"] = not any(s.get(k) for k in ("motioner", "fragor", "interpellationer", "anforanden"))
    ingress = {"Statsråd": f"{position.lower()} och företräder {parti}", "Talman": f"{position.lower()} i riksdagen"}.get(
        grupp, f"riksdagsledamot för {parti} från {P.get('valkrets') or 'okänd valkrets'}")
    return {
        "meta": {"hamtat": raw.get("hamtat", TODAY), "status": "Prototyp. Inte granskad av ansvarig utgivare.",
                 "rollgrupp": grupp, "rollgrupp_antal": 0, "rollgrupp_plural": ROLLGRUPP_PLURAL.get(grupp, grupp.lower()),
                 "kommentar_not": "Politikern har inte kontaktats.", "granskad": False},
        "person": {"namn": namn, "initialer": initialer, "intressent_id": iid, "parti": parti, "parti_kort": parti_kort,
                   "partifarg": farg, "valkrets": P.get("valkrets") or "", "titel": "", "fodd_ar": P.get("fodd_ar") or "",
                   "position": position, "rubrik": f"{position}, {parti}", "ingress_roll": ingress,
                   "kalla": riksdag_url, "bild_url": P.get("bild_url")},
        "sasonger": sasonger,
        "sasonger_not": "Motioner, frågor och interpellationer räknar dokument där personen står som författare eller medförfattare. Närvaro är andelen voteringar med ja, nej eller avstår. Röster mot partiet räknar voteringar där personen röstade annorlunda än flertalet i sitt parti.",
        "sasonger_kalla": [1],
        "ledighet": ledighet(P), "utskott": utskott(P),
        "partilinje": [x for x in (partilinje_period(iid, p) for p in raw.get("perioder", [])) if x],
        "statsrad_svar": [{"period": p["period"], **p["statsrad"]} for p in raw.get("perioder", []) if p.get("statsrad")],
        "kalender": [k for k in KALENDER.get(iid, []) if k.get("datum", "") >= TODAY],
        "karriar": karriar(P), "senaste": raw.get("senaste", []), "arenden": [], "utan_anmarkning": [], "tidslinje": [], "uppdrag": [], "provningslogg": [],
        "kallor": kallor,
    }


def betyg(index: list[dict]) -> None:
    """Betyg 1–99 för närvaro och aktivitet per mandatperiod, bland inlästa ledamöter."""
    for per in {k for r in index for k in r["perioder"]}:
        med = [r for r in index if per in r["perioder"] and not r["ledare"] and not (r["statsrad"] and per == r["senaste"])]
        if len(med) < MIN_GRUPP:
            continue
        nar = score.percentile_scores({r["id"]: r["perioder"][per].get("narvaro") for r in med})
        akt = score.percentile_scores({r["id"]: aktivitet_value([r["perioder"][per]]) for r in med})
        for r in med:
            r["perioder"][per]["betyg"] = {k: v[r["id"]] for k, v in (("narvaro", nar), ("aktivitet", akt)) if v.get(r["id"]) is not None}


def merge_editorial(card: dict, ed: dict) -> dict:
    """Lägger in granskat innehåll. En fullständig redaktionell profil vinner över automatiska fält."""
    if "person" in ed and "attribut" in ed:
        full = dict(ed)
        full["person"] = {**ed["person"], "bild_url": card["person"].get("bild_url") or ed["person"].get("bild_url")}
        full["meta"] = {**card["meta"], **ed["meta"], "granskad": True}
        for k in ("ledighet", "utskott", "partilinje", "statsrad_svar", "kalender", "senaste"):
            full.setdefault(k, card.get(k, []))
        full["meta"].setdefault("rollgrupp_plural", ROLLGRUPP_PLURAL.get(full["meta"].get("rollgrupp"), "personer"))
        # Fyll i anföranden och närvaro från API:et där den redaktionella filen saknar dem
        fetched = {s["period"]: s for s in card.get("sasonger", [])}
        for s in full.get("sasonger", []):
            f = fetched.get(s["period"])
            if f and not s.get("ej_tillamplig"):
                for k in ("anforanden", "narvaro", "mot_partiet"):
                    if s.get(k) is None:
                        s[k] = f.get(k)
        return full
    out = dict(card)
    offset = len(out["kallor"])
    out["kallor"] = out["kallor"] + ed.get("kallor", [])
    shift = lambda items: [{**x, "kalla": [i + offset for i in x.get("kalla", [])]} for x in items]  # noqa: E731
    for k in ("arenden", "utan_anmarkning", "tidslinje", "uppdrag", "provningslogg"):
        out[k] = shift(ed.get(k, []))
    out["meta"] = {**out["meta"], "granskad": bool(ed.get("granskad", True)), **ed.get("meta", {})}
    out["person"] = {**out["person"], **ed.get("person_tillagg", {}), "egen_ingress": "person_tillagg" in ed}
    return out


def slug(s: str) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", s)


def main() -> int:
    catalog = read_json(ROOT / "data" / "arendekatalog.json")
    oversikt = ROOT / "data" / "oversikt.json"
    OVERSIKT.clear()
    OVERSIKT.update(read_json(oversikt) if oversikt.exists() else {})
    kal = ROOT / "data" / "kalender.json"
    KALENDER.clear()
    KALENDER.update(read_json(kal).get("personer", {}) if kal.exists() else {})
    VOTER.clear()
    for f in sorted((ROOT / "data" / "voteringar").glob("*.json")):
        v = read_json(f)
        if voteringar.komplett(v):
            VOTER[v["rm"]] = v["personer"]
        else:
            print(f"{v['rm']}: ofullständiga voteringar, visas inte. Kör: python pipeline/voteringar.py --rm {v['rm']}", file=sys.stderr)
    cards: dict[str, dict] = {}
    raws = []
    raw_by_iid: dict[str, dict] = {}
    alla_raw = [read_json(f) for f in sorted((ROOT / "data" / "riksdagen").glob("*.json"))]
    nyast = max((r.get("hamtat", "") for r in alla_raw), default="")
    for raw in alla_raw:
        # filer som inte uppdaterats i senaste hämtningen gäller personer som lämnat riksdagen
        if raw.get("hamtat") and (date.fromisoformat(nyast) - date.fromisoformat(raw["hamtat"])).days > 14:
            print(f"Hoppar över {raw['person'].get('namn')}: inte med i den senaste hämtningen", file=sys.stderr)
            continue
        raw = normalisera(raw)
        raws.append(raw)
        raw_by_iid[raw["person"]["intressent_id"]] = raw
        cards[raw["person"]["intressent_id"]] = auto_card(raw, catalog)
    editorial = {f.stem: read_json(f) for f in sorted((ROOT / "data" / "redaktionellt").glob("*.json"))}
    for iid, ed in editorial.items():
        base = cards.get(iid)
        if base is None and "person" not in ed:
            print(f"Hoppar över {iid}: redaktionell fil utan grunddata", file=sys.stderr)
            continue
        base = base or {"person": {}, "meta": {}, "sasonger": [], "kallor": []}
        cards[iid] = merge_editorial(base, ed)

    sajt = read_json(ROOT / "data" / "sajt.json") if (ROOT / "data" / "sajt.json").exists() else {}
    hamtat = max((r.get("hamtat", "") for r in raws), default="") or TODAY
    index = [index_rad(iid, c, raw_by_iid.get(iid), catalog) for iid, c in cards.items()]
    index.sort(key=lambda r: (r["namn"].split()[-1], r["namn"]))
    perioder = sorted({k for r in index for k in r["perioder"]}, reverse=True)
    for r in index:
        r["senaste"] = perioder[0] if perioder else None
    betyg(index)

    shutil.copytree(ROOT / "static", SITE / "assets", dirs_exist_ok=True)
    (SITE / "p").mkdir(parents=True, exist_ok=True)

    per_iid = {r["iid"]: r for r in index}
    for iid, c in cards.items():
        r = per_iid[iid]
        (SITE / "p" / f'{r["id"]}.html').write_text(render.profil(c, r, index, catalog, sajt), encoding="utf-8")

    publik = [{k: v for k, v in r.items() if k not in ("iid", "senaste") and v not in (None, "", [], {}, False)} for r in index]
    data = {"hamtat": hamtat, "perioder": perioder, "mandat": OVERSIKT.get("mandat_per_parti", {}),
            "voteringar": OVERSIKT.get("voteringar", {}), "personer": publik}
    (SITE / "assets" / "data.js").write_text(f"window.PK_DATA={render.embed(data)};\n", encoding="utf-8")
    skriv_sidor(index, partier_data(raws), sajt, hamtat)

    settings = SITE / "settings.js"
    if not settings.exists():
        settings.write_text(SETTINGS_DEFAULT, encoding="utf-8")
    elif "visaAnnonser" not in settings.read_text(encoding="utf-8"):
        settings.write_text(re.sub(r"(visaPortratt:\s*\w+)", r"\1,\n  visaAnnonser: false", settings.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"Byggde {len(cards)} profiler och sajtens övriga sidor i {SITE}")
    saknas = [k for k in ("adress", "ansvarig_utgivare", "utgivningsbevis", "epost") if not sajt.get(k)]
    if saknas:
        print(f"Före lansering: fyll i {', '.join(saknas)} i data/sajt.json", file=sys.stderr)
    return 0


def index_rad(iid: str, c: dict, raw: dict | None, catalog: dict) -> dict:
    """Det som listan, jämförelsen och startsidan behöver veta om en person."""
    P = c["person"]
    ar = [int(k["period"][:4]) for k in c.get("karriar", []) if k["org"] == "Sveriges riksdag" and k["period"][:4].isdigit()]
    return {"iid": iid, "id": slug(iid), "namn": P["namn"], "initialer": P.get("initialer", ""), "parti": P.get("parti", ""),
            "parti_kort": P.get("parti_kort", ""), "valkrets": P.get("valkrets", ""), "position": P.get("position", ""),
            "fodd": str(P.get("fodd_ar") or ""), "sedan": min(ar) if ar else None, "bild_url": P.get("bild_url"),
            "granskad": bool(c["meta"].get("granskad")), "beslut": sum(1 for a in c.get("arenden", []) if catalog_weight(catalog, a) > 0),
            "handelser": len(c.get("tidslinje", [])), "statsrad": c["meta"].get("rollgrupp") == "Statsråd", "ledare": ar_ledare((raw or {}).get("person", {})),
            "utskott": [u["organ"] for u in c.get("utskott", [])], "perioder": index_perioder(raw)}


def skriv_sidor(index: list[dict], partier: dict, sajt: dict, hamtat: str) -> None:
    mall = lambda n: (ROOT / "templates" / n).read_text(encoding="utf-8")  # noqa: E731
    e = render.e
    mandat = sum(OVERSIKT.get("mandat_per_parti", {}).values())
    inlasta = sum(1 for r in index if not r["statsrad"])
    lank = "".join(f'<li><a href="p/{e(r["id"])}.html">{e(r["namn"])}</a>, {e(r["position"])}, {e(r["parti"])}{", " + e(r["valkrets"]) if r["valkrets"] else ""}</li>' for r in index)
    gr = [r for r in index if r["granskad"]]
    exempel = "Granskade profiler hittills: " + render.lista([f'<a href="p/{e(r["id"])}.html#provade">{e(r["namn"])} ({e(r["parti_kort"])})</a>' for r in gr]) + "." if gr else ""
    voter = OVERSIKT.get("voteringar", {})
    v = {"antal": len(index), "inlasta": inlasta, "mandat": mandat or 349, "hamtat": render.datum(hamtat), "lista": lank, "exempel": exempel,
         "delvis": f"Hittills finns {inlasta} av {mandat} ledamöter med. Resten är på väg in." if mandat and inlasta < mandat * .95 else "",
         "hero_sok": render.SOKFALT.format(id="hero-q", ph="Namn eller valkrets"),
         "parti_data": render.embed(partier), "voteringar": render.tal(max(voter.items())[1]) if voter else "",
         **{k: e(sajt.get(k)) or "Läggs till före lansering" for k in ("ansvarig_utgivare", "utgivningsbevis", "epost")}}
    sidor = [
        ("index.html", "", "Politikerkortet: se vad din politiker gör i riksdagen", "Närvaro, motioner, anföranden och uppdrag för Sveriges riksdagsledamöter och statsråd. Sök, följ och jämför, med källa till varje uppgift.", "index", "", False),
        ("politiker.html", "politiker", "Alla politiker i riksdagen: närvaro och aktivitet | Politikerkortet", "Lista över riksdagsledamöter och statsråd. Sortera på närvaro, motioner och anföranden, och filtrera på parti, valkrets och utskott.", "lista", "", False),
        ("partier.html", "partier", "Partierna i riksdagen jämförda | Politikerkortet", "Närvaro vid voteringar, motioner, anföranden och frågor per ledamot för varje riksdagsparti.", "partier", "", True),
        ("jamfor.html", "jamfor", "Jämför två politiker | Politikerkortet", "Ställ två riksdagsledamöter bredvid varandra: närvaro, anföranden, motioner och frågor per mandatperiod.", "jamfor", "", False),
        ("om.html", "om", "Så arbetar vi | Politikerkortet", "Så räknas siffrorna, så prövas nyheter, så rättas fel och så hanterar Politikerkortet dina uppgifter.", "", "", True)]
    sok = ('<meta name="claude:search" content="Startsida för en sajt om svenska riksdagsledamöter och statsråd. Besökaren klickar i en ritad riksdagskammare, söker på namn, ser sin valkrets, följer och jämför politiker. Vit och plommonfärgad med partifärger. Liknar ett politikerregister eller en tjänst för att följa riksdagen.">\n')
    for fil, aktiv, titel, besk, js, _, falt in sidor:
        css = f'<link rel="stylesheet" href="assets/{js}.css">\n' if js and (ROOT / "static" / f"{js}.css").exists() else ""
        (SITE / fil).write_text(render.sida(
            titel=titel, besk=besk, innehall=render.fyll_mall(mall(fil), **v), sajt=sajt, aktiv=aktiv, fil="" if fil == "index.html" else fil,
            hamtat=hamtat, sokfalt=falt, huvud=(sok if fil == "index.html" else "") + css,
            skript=f'<script src="assets/{js}.js"></script>\n' if js else ""), encoding="utf-8")
    adress = (sajt.get("adress") or "").rstrip("/")
    if adress:
        urls = [""] + [s[0] for s in sidor[1:]] + [f'p/{r["id"]}.html' for r in index]
        (SITE / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
            f"<url><loc>{e(adress)}/{u}</loc><lastmod>{hamtat}</lastmod></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
        (SITE / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {adress}/sitemap.xml\n", encoding="utf-8")


def index_perioder(raw: dict | None) -> dict[str, dict]:
    """Nyckeltal per mandatperiod för sortering på startsidan."""
    out = {}
    for p in (raw or {}).get("perioder", []):
        if statsrad_i_perioden(raw["person"], p):
            continue
        rost = moj = 0
        for rm in (p.get("riksmoten") or {}).values():
            v = rm.get("voteringar") or {}
            rost += sum(v.get(k, 0) for k in ("Ja", "Nej", "Avstår"))
            moj += v.get("totalt", 0)
        pl = partilinje_period(raw["person"]["intressent_id"], p)
        out[p["period"]] = {"narvaro": round(rost / moj, 4) if moj else p.get("narvaro"), "rostade": rost, "mojliga": moj,
                            "mot_partiet": pl["andel"] if pl else None, "avvikelser": pl["avvikelser"] if pl else None,
                            "med_linje": pl["med_linje"] if pl else None,
                            "talartid": round(p["talartid_s"] / 60) if p.get("talartid_s") else None,
                            "aktivitet": sum(p.get(k) or 0 for k in ("anforanden", "motioner", "fragor", "interpellationer")),
                            **{k: p.get(k) or 0 for k in ("anforanden", "motioner", "fragor", "interpellationer")}}
    return out


def partilinje_period(iid: str, period: dict) -> dict | None:
    """Röster mot partilinjen för en person under en mandatperiod, om voteringsdata finns."""
    med = avv = 0
    exempel = []
    hittad = False
    for rm in (period.get("riksmoten") or {}):
        p = VOTER.get(rm, {}).get(iid)
        if p is None:
            continue
        hittad = True
        med += p.get("med_linje", 0)
        avv += p.get("avvikelser", 0)
        exempel += p.get("exempel", [])
    if not hittad:
        return None
    exempel.sort(key=lambda e: e.get("datum") or "", reverse=True)
    return {"period": period["period"], "med_linje": med, "avvikelser": avv,
            "andel": round(avv / med, 4) if med else None, "exempel": exempel[:8]}


NYCKLAR = ("motioner", "anforanden", "fragor", "interpellationer")


def partier_data(raws: list[dict]) -> dict:
    """Summerar riksdagsarbetet per parti och mandatperiod för de personer som är inlästa."""
    perioder: dict[str, dict[str, dict]] = {}
    senaste = max((p["period"] for r in raws for p in r.get("perioder", [])), default=None)
    for raw in raws:
        parti = raw["person"].get("parti") or "-"
        statsrad = roll_of(raw["person"])[1] == "Statsråd"
        for p in raw.get("perioder", []):
            if (statsrad and p["period"] == senaste) or statsrad_i_perioden(raw["person"], p):
                continue  # statsråd röstar inte; ersättaren räknas i stället
            rad = perioder.setdefault(p["period"], {}).setdefault(parti, {
                "personer": 0, "rostade": 0, "mojliga": 0, **{k: 0 for k in NYCKLAR}})
            rad["personer"] += 1
            pl = partilinje_period(raw["person"]["intressent_id"], p)
            if pl:
                rad["med_linje"] = rad.get("med_linje", 0) + pl["med_linje"]
                rad["avvikelser"] = rad.get("avvikelser", 0) + pl["avvikelser"]
            for k in NYCKLAR:
                rad[k] += p.get(k) or 0
            for rm in (p.get("riksmoten") or {}).values():
                v = rm.get("voteringar") or {}
                rad["rostade"] += sum(v.get(k, 0) for k in ("Ja", "Nej", "Avstår"))
                rad["mojliga"] += v.get("totalt", 0)
    mandat = OVERSIKT.get("mandat_per_parti", {})
    ut = []
    for period in sorted(perioder, reverse=True):
        rader = []
        for kort, r in perioder[period].items():
            namn, farg = PARTIER.get(kort, (kort, "#555555"))
            rader.append({"kort": kort, "namn": namn, "farg": farg, "personer": r["personer"],
                          "mandat": mandat.get(kort) if period == max(perioder) else None,
                          "narvaro": round(r["rostade"] / r["mojliga"], 4) if r["mojliga"] else None,
                          "rostade": r["rostade"], "mojliga": r["mojliga"],
                          "linje": round(1 - r["avvikelser"] / r["med_linje"], 4) if r.get("med_linje") else None,
                          "med_linje": r.get("med_linje", 0), "avvikelser": r.get("avvikelser", 0),
                          **{k: r[k] for k in NYCKLAR},
                          **{f"{k}_per": round(r[k] / r["personer"], 1) for k in NYCKLAR}})
        rader.sort(key=lambda x: -(x["mandat"] or x["personer"]))
        ut.append({"period": period, "rader": rader})
    return {"hamtat": TODAY, "perioder": ut, "voteringar": OVERSIKT.get("voteringar", {}),
            "mandat_totalt": sum(mandat.values()) or None}


def catalog_weight(catalog: dict, a: dict) -> int:
    t = {x["id"]: x for x in catalog["typer"]}.get(a.get("typ"), {})
    return t.get("vikt", 0)


SETTINGS_DEFAULT = """// Gemensamma inställningar för hela sajten. Ändra med: python pipeline/admin.py portratt av|pa
window.PK_SETTINGS = {
  visaPortratt: true,
  visaAnnonser: false
};
"""

if __name__ == "__main__":
    raise SystemExit(main())
