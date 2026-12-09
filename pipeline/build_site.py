#!/usr/bin/env python3
"""Bygger hela sajten i site/: startsidan, en profilsida per person och inställningsfilen.

    python pipeline/build_site.py

Indata:
  data/riksdagen/<id>.json      grunddata från fetch_all.py
  data/redaktionellt/<id>.json  granskat innehåll (beslut, händelser, prövade nyheter).
                                En fil med "person" och "attribut" används som hel profil.
  data/arendekatalog.json       vikter för beslut
"""
from __future__ import annotations

import json
import math
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score  # noqa: E402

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
        "attribut": [],  # fylls i av score_group
        "_varden": {"narvaro": raw["perioder"][0].get("narvaro") if raw.get("perioder") else None,
                    "aktivitet": aktivitet_value(raw.get("perioder", []))},
        "_ra": raw["perioder"][0] if raw.get("perioder") else {},
        "sasonger": sasonger,
        "sasonger_not": "Motioner, frågor och interpellationer räknar dokument där personen står som författare eller medförfattare. Närvaro är andelen voteringar med ja, nej eller avstår. Röster mot partiet räknar voteringar där personen röstade annorlunda än flertalet i sitt parti.",
        "sasonger_kalla": [1],
        "ledighet": ledighet(P), "utskott": utskott(P),
        "partilinje": [x for x in (partilinje_period(iid, p) for p in raw.get("perioder", [])) if x],
        "statsrad_svar": [{"period": p["period"], **p["statsrad"]} for p in raw.get("perioder", []) if p.get("statsrad")],
        "kalender": [k for k in KALENDER.get(iid, []) if k.get("datum", "") >= TODAY],
        "karriar": karriar(P), "arenden": [], "utan_anmarkning": [], "tidslinje": [], "uppdrag": [], "provningslogg": [],
        "kallor": kallor,
    }


ATTR = [
    ("narvaro", "Närvaro", "Andel voteringar i riksdagen där ledamoten röstat"),
    ("aktivitet", "Aktivitet", "Anföranden, motioner, skriftliga frågor och interpellationer i riksdagen"),
    ("transparens", "Transparens", "Anmälan av ekonomiska intressen och gåvor i tid"),
    ("faktasakerhet", "Faktasäkerhet", "Andel påståenden som etablerade faktagranskare bedömt som korrekta"),
    ("regelefterlevnad", "Regelefterlevnad", "beslut som visas just nu, viktade efter hur allvarliga de är"),
]


def _plats(key: str, card: dict, members: list[dict]) -> tuple[int, int, bool]:
    """Placering räknad uppifrån: 1 = högst värde. Lika värden delar placering."""
    vals = [m.get("_varden", {}).get(key) for m in members]
    vals = [v for v in vals if v is not None]
    mine = card["_varden"][key]
    return 1 + sum(v > mine for v in vals), len(vals), sum(v == mine for v in vals) > 1


def _antal(n: int, en: str, flera: str) -> str:
    return f"{n} {en if n == 1 else flera}"


MANADER = ["januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober", "november", "december"]


def datum_text(iso: str) -> str:
    y, m, d = (int(x) for x in iso[:10].split("-"))
    return f"{d} {MANADER[m - 1]} {y}"


def forklaring(key: str, card: dict, members: list[dict]) -> str:
    plats, n, delad = _plats(key, card, members)
    ra = card.get("_ra", {})
    period = f"sedan {datum_text(ra['from'])}" if ra.get("from") else "under pågående mandatperiod"
    if key == "narvaro":
        tot = sum((r.get("voteringar") or {}).get("totalt", 0) for r in (ra.get("riksmoten") or {}).values())
        nar = sum((r.get("voteringar") or {}).get(k, 0) for r in (ra.get("riksmoten") or {}).values() for k in ("Ja", "Nej", "Avstår"))
        fakta = (f"Röstade i {nar} av {tot} voteringar {period} ({round(card['_varden']['narvaro'] * 100)} procent)."
                 if tot else f"Röstade i {round(card['_varden']['narvaro'] * 100)} procent av voteringarna {period}.")
        alla = sum(OVERSIKT.get("voteringar", {}).get(rm, 0) for rm in (ra.get("riksmoten") or {}))
        if alla > tot:
            fakta += (f" Riksdagen har haft {alla} voteringar under samma tid. De övriga hölls när personen inte"
                      " tjänstgjorde, till exempel innan hen kom in som ersättare, och räknas inte som frånvaro.")
        elif alla:
            fakta += f" Det är alla {alla} voteringar som riksdagen har haft under perioden."
        if 0 < tot < 100:
            fakta += " Underlaget är litet än så länge, så betyget kan ändras mycket."
    else:
        delar = [_antal(ra.get("anforanden") or 0, "anförande", "anföranden"),
                 _antal(ra.get("motioner") or 0, "motion", "motioner"),
                 _antal(ra.get("fragor") or 0, "skriftlig fråga", "skriftliga frågor"),
                 _antal(ra.get("interpellationer") or 0, "interpellation", "interpellationer")]
        fakta = (f"{period[0].upper() + period[1:]}: {', '.join(delar[:-1])} och {delar[-1]}. "
                 "Varje slag räknas för sig och höga antal väger mindre, så bredd ger mer än många av samma sort.")
    return (f"{fakta} Det är {'delad ' if delad else ''}plats {plats} av {n} bland de ledamöter som finns på sajten hittills. "
            "Betyget visar placeringen på en skala från 1 (lägst i gruppen) till 99 (högst).")


def score_group(cards: list[dict], catalog: dict) -> None:
    """Räknar percentilbetyg inom varje rollgrupp och fyller i attributen."""
    groups: dict[str, list[dict]] = {}
    for c in cards:
        groups.setdefault(c["meta"]["rollgrupp"], []).append(c)
    for grupp, members in groups.items():
        for c in members:
            c["meta"]["rollgrupp_antal"] = max(len(members), c["meta"].get("rollgrupp_antal") or 0)
        measurable = grupp == "Ledamot" and len(members) >= MIN_GRUPP
        scores = {}
        for key in ("narvaro", "aktivitet"):
            vals = {c["person"]["intressent_id"]: c.get("_varden", {}).get(key) for c in members}
            scores[key] = score.percentile_scores(vals) if measurable else {}
        all_reviewed = all(c["meta"].get("granskad") for c in members)
        regel = score.regelefterlevnad({c["person"]["intressent_id"]: c["arenden"] for c in members}, catalog) if all_reviewed and len(members) >= MIN_GRUPP else {}
        for c in members:
            if c.get("attribut") and not c.get("_auto_attr"):
                continue  # redaktionell profil med egna attribut
            iid = c["person"]["intressent_id"]
            out = []
            for key, namn, mater in ATTR:
                a = {"id": key, "namn": namn, "underlag": mater, "betyg": None}
                if key in ("narvaro", "aktivitet") and grupp == "Statsråd":
                    a.update(status="Mäts inte för statsråd", orsak="Statsråd röstar inte i riksdagen och skriver inte motioner. En ersättare har deras plats i kammaren. Hur statsrådet svarar på riksdagens frågor visas under Riksdagsarbete.")
                elif key in ("narvaro", "aktivitet"):
                    b = scores[key].get(iid)
                    if b is None:
                        a.update(status="Väntar på jämförelse", orsak=f"Betyget räknas fram när minst {MIN_GRUPP} i rollgruppen har underlag.")
                    else:
                        a.update(betyg=b, orsak=forklaring(key, c, members))
                elif key == "regelefterlevnad":
                    b = regel.get(iid)
                    if b is None:
                        a.update(status="Väntar på jämförelse", orsak="Räknas fram när alla i rollgruppen är redaktionellt granskade.")
                    else:
                        a.update(betyg=b, orsak="Placering inom rollgruppen. Färre och lindrigare beslut ger högre betyg.")
                else:
                    a.update(status="Inte inläst ännu", orsak="Källan är inte kopplad i prototypen.")
                out.append(a)
            c["attribut"] = out
            c["_auto_attr"] = True


def merge_editorial(card: dict, ed: dict) -> dict:
    """Lägger in granskat innehåll. En fullständig redaktionell profil vinner över automatiska fält."""
    if "person" in ed and "attribut" in ed:
        full = dict(ed)
        full["person"] = {**ed["person"], "bild_url": card["person"].get("bild_url") or ed["person"].get("bild_url")}
        full["meta"] = {**card["meta"], **ed["meta"], "granskad": True}
        for k in ("ledighet", "utskott", "partilinje", "statsrad_svar", "kalender"):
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
    out["meta"] = {**out["meta"], "granskad": bool(ed.get("granskad", True))}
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
        VOTER[v["rm"]] = v["personer"]
    cards: dict[str, dict] = {}
    raws = []
    raw_by_iid: dict[str, dict] = {}
    for f in sorted((ROOT / "data" / "riksdagen").glob("*.json")):
        raw = read_json(f)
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

    score_group(list(cards.values()), catalog)

    tpl = (ROOT / "templates" / "profil.html").read_text(encoding="utf-8")
    katalog_js = embed(catalog)
    (SITE / "p").mkdir(parents=True, exist_ok=True)
    index = []
    for iid, c in cards.items():
        c.pop("_varden", None)
        c.pop("_auto_attr", None)
        c.pop("_ra", None)
        html = tpl.replace("__CARD_DATA__", embed(c)).replace("__KATALOG__", katalog_js)
        (SITE / "p" / f"{slug(iid)}.html").write_text(html, encoding="utf-8")
        P = c["person"]
        index.append({"id": slug(iid), "namn": P["namn"], "initialer": P.get("initialer", ""), "parti": P.get("parti", ""),
                      "parti_kort": P.get("parti_kort", ""), "farg": P.get("partifarg", "#555"), "valkrets": P.get("valkrets", ""),
                      "position": P.get("position", ""), "rollgrupp": c["meta"].get("rollgrupp", ""), "bild_url": P.get("bild_url"),
                      "granskad": bool(c["meta"].get("granskad")),
                      "beslut": sum(1 for a in c.get("arenden", []) if catalog_weight(catalog, a) > 0),
                      "handelser": len(c.get("tidslinje", [])),
                      "statsrad": c["meta"].get("rollgrupp") == "Statsråd",
                      "utskott": [u["organ"] for u in c.get("utskott", [])],
                      "perioder": index_perioder(raw_by_iid.get(iid))})
    index.sort(key=lambda r: (r["namn"].split()[-1], r["namn"]))
    alla_perioder = sorted({k for r in index for k in r["perioder"]}, reverse=True)
    idx = (ROOT / "templates" / "index.html").read_text(encoding="utf-8").replace("__INDEX_DATA__", embed({"hamtat": TODAY, "personer": index, "perioder": alla_perioder}))
    (SITE / "index.html").write_text(idx, encoding="utf-8")
    partier = (ROOT / "templates" / "partier.html").read_text(encoding="utf-8").replace("__PARTI_DATA__", embed(partier_data(raws)))
    (SITE / "partier.html").write_text(partier, encoding="utf-8")
    settings = SITE / "settings.js"
    if not settings.exists():
        settings.write_text(SETTINGS_DEFAULT, encoding="utf-8")
    print(f"Byggde {len(cards)} profiler, startsidan och partisidan i {SITE}")
    return 0


def index_perioder(raw: dict | None) -> dict[str, dict]:
    """Nyckeltal per mandatperiod för sortering på startsidan."""
    out = {}
    for p in (raw or {}).get("perioder", []):
        rost = moj = 0
        for rm in (p.get("riksmoten") or {}).values():
            v = rm.get("voteringar") or {}
            rost += sum(v.get(k, 0) for k in ("Ja", "Nej", "Avstår"))
            moj += v.get("totalt", 0)
        pl = partilinje_period(raw["person"]["intressent_id"], p)
        out[p["period"]] = {"narvaro": round(rost / moj, 4) if moj else None, "rostade": rost, "mojliga": moj,
                            "mot_partiet": pl["andel"] if pl else None, "avvikelser": pl["avvikelser"] if pl else None,
                            "med_linje": pl["med_linje"] if pl else None,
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
            if statsrad and p["period"] == senaste:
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
  visaPortratt: true
};
"""

if __name__ == "__main__":
    raise SystemExit(main())
