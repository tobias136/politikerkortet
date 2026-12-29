#!/usr/bin/env python3
"""Ritar sajtens sidor som färdig HTML.

Allt innehåll på profilerna skrivs in i sidan när den byggs, så att sökmotorer och
skärmläsare får hela texten direkt. JavaScript står bara för sök, följ, jämför och diagram.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date

MANADER = ["januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober", "november", "december"]
RAKNEORD = ["inga", "ett", "två", "tre", "fyra", "fem", "sex", "sju", "åtta", "nio", "tio", "elva", "tolv"]
BRAND = ('<svg viewBox="0 0 34 20" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="3">'
         '<path d="M2 19a15 15 0 0 1 30 0"/><path d="M7.5 19a9.5 9.5 0 0 1 19 0"/><path d="M13 19a4 4 0 0 1 8 0"/></g></svg>')
SOKFALT = ('<div class="cb" data-oppna><label class="sr" for="{id}">Sök politiker</label>'
           '<input id="{id}" type="search" placeholder="{ph}" autocomplete="off" role="combobox" aria-expanded="false" '
           'aria-controls="{id}-l" aria-autocomplete="list"><ul id="{id}-l" role="listbox" aria-label="Förslag" hidden></ul></div>')


def e(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def tal(v, d: int = 0) -> str:
    if v is None:
        return "–"
    s = f"{v:,.{d}f}".replace(",", "\u00a0").replace(".", ",")
    return s.rstrip("0").rstrip(",") if d and "," in s else s


def datum(iso: str | None) -> str:
    if not iso:
        return ""
    y, m, d = (int(x) for x in iso[:10].split("-"))
    return f"{d} {MANADER[m - 1]} {y}"


def ord_(n: int) -> str:
    return RAKNEORD[n] if n < len(RAKNEORD) else str(n)


def ant(n: int, en: str, flera: str) -> str:
    return f"{tal(n)} {en if n == 1 else flera}"


def lista(delar: list[str]) -> str:
    return delar[0] if len(delar) == 1 else ", ".join(delar[:-1]) + " och " + delar[-1]


def pk(kort: str) -> str:
    return "p-" + (kort if kort in ("S", "V", "MP", "C", "L", "KD", "M", "SD") else "X")


def embed(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def kortad(s: str, n: int = 158) -> str:
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",.") + " …"


# ---------- Skal ----------

def sida(*, titel: str, besk: str, innehall: str, sajt: dict, aktiv: str = "", rot: str = "", fil: str = "",
         skript: str = "", huvud: str = "", sokfalt: bool = True, data: bool = True, hamtat: str = "") -> str:
    adress = (sajt.get("adress") or "").rstrip("/")
    seo = (f'<link rel="canonical" href="{e(adress)}/{e(fil)}">\n<meta property="og:url" content="{e(adress)}/{e(fil)}">'
           if adress else '<meta name="robots" content="noindex">')
    meny = "".join(f'<a href="{rot}{f}"{" aria-current=page" if a == aktiv else ""}>{n}</a>' for a, f, n in (
        ("politiker", "politiker.html", "Politiker"), ("partier", "partier.html", "Partier"),
        ("jamfor", "jamfor.html", "Jämför"), ("om", "om.html", "Så arbetar vi")))
    return f"""<!DOCTYPE html>
<html lang="sv" data-root="{rot}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titel)}</title>
<meta name="description" content="{e(kortad(besk))}">
{seo}
<meta property="og:type" content="website">
<meta property="og:site_name" content="{e(sajt.get('namn') or 'Politikerkortet')}">
<meta property="og:title" content="{e(titel)}">
<meta property="og:description" content="{e(kortad(besk))}">
<meta property="og:locale" content="sv_SE">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 34 34'%3E%3Cg fill='none' stroke='%2347204f' stroke-width='4'%3E%3Cpath d='M3 26a14 14 0 0 1 28 0M10 26a7 7 0 0 1 14 0'/%3E%3C/g%3E%3C/svg%3E">
<link rel="stylesheet" href="{rot}assets/site.css">
{huvud}</head>
<body>
<a class="skip" href="#main">Hoppa till innehållet</a>
<header class="top"><div class="w"><a class="brand" href="{rot}index.html">{BRAND}Politikerkortet</a>
<nav class="menu" aria-label="Huvudmeny">{meny}</nav>{SOKFALT.format(id="topp-q", ph="Sök politiker") if sokfalt else ""}</div></header>
<main id="main">
{innehall}
</main>
<footer class="foot"><div class="w">
<div><b>Politikerkortet</b><p>Sajten är fristående och drivs inte av riksdagen, regeringen eller något parti. Källa för riksdagsdata: Sveriges riksdag{f', hämtad {datum(hamtat)}' if hamtat else ''}.</p></div>
<ul><li><a href="{rot}politiker.html">Politiker</a></li><li><a href="{rot}partier.html">Partier</a></li><li><a href="{rot}jamfor.html">Jämför två politiker</a></li></ul>
<ul><li><a href="{rot}om.html#siffror">Så räknas siffrorna</a></li><li><a href="{rot}om.html#granskning">Så prövas nyheter</a></li><li><a href="{rot}om.html#rattelser">Rätta en uppgift</a></li><li><a href="{rot}om.html#integritet">Dina uppgifter</a></li></ul>
</div></footer>
<script src="{rot}settings.js"></script>
{f'<script src="{rot}assets/data.js"></script>' if data else ''}
<script src="{rot}assets/site.js"></script>
{skript}</body>
</html>
"""


# ---------- Profil ----------

MATT = [
    ("narvaro", "Närvaro vid voteringar", "Andel voteringar där ledamoten röstade ja, nej eller avstod."),
    ("aktivitet", "Aktivitet totalt", "Alla anföranden, motioner, skriftliga frågor och interpellationer."),
    ("anforanden", "Anföranden", "Inlägg i kammarens debatter, även repliker."),
    ("motioner", "Motioner", "Förslag till riksdagen, även sådana som skrivits tillsammans med andra."),
    ("fragor", "Skriftliga frågor", "Frågor till ett statsråd som besvaras skriftligt."),
    ("interpellationer", "Interpellationer", "Frågor till ett statsråd som debatteras i kammaren."),
    ("mot_partiet", "Röster mot partiet", "Andel voteringar där ledamoten röstade annorlunda än flertalet i partiet. Varken bra eller dåligt i sig."),
]
PANDEMI = "Under pandemin 2020–2021 kom partierna överens om att bara en del av ledamöterna skulle rösta. Därför är närvaron låg för nästan alla den här perioden."
KVITTNING = "Frånvaro kan vara överenskommen mellan partierna, så kallad kvittning, eller bero på sjukdom, resor eller andra uppdrag."


def varde(key: str, r: dict) -> str:
    v = r.get(key)
    if v is None:
        return "–"
    return f"{tal(v * 100)} %" if key == "narvaro" else f"{tal(v * 100, 1)} %" if key == "mot_partiet" else tal(v)


def valj_period(index: dict) -> str | None:
    """Senaste perioden med tillräckligt underlag, annars den senast avslutade."""
    per = [p for p in index["perioder"] if not (index["statsrad"] and p == index.get("senaste"))]
    return next((p for p in per if (index["perioder"][p].get("mojliga") or 0) >= 100), per[1] if len(per) > 1 and per[0] == index.get("senaste") else per[0] if per else None)


def _kallor(card: dict):
    K = card["kallor"]

    def srcs(ix) -> str:
        seen: dict[str, int] = {}
        out = []
        for i in ix or []:
            if i >= len(K):
                continue
            n = K[i]["titel"].split(":")[0].strip()
            seen[n] = seen.get(n, 0) + 1
            out.append(f'<a href="{e(K[i]["url"])}">{e(n)}{f" ({seen[n]})" if seen[n] > 1 else ""}</a>')
        return ", ".join(out)
    return srcs


def nyckeltal(index: dict, alla: list[dict]) -> str:
    """En panel per mandatperiod: värde, läge bland alla andra och betyg där det finns."""
    perioder = [p for p in index["perioder"] if not (index["statsrad"] and p == index.get("senaste"))]
    if not perioder:
        return ""
    vald = valj_period(index)
    flikar = "".join(f'<button type="button" data-p="{i}" aria-pressed="{str(p == vald).lower()}">{e(p)}{" (pågår)" if p == index.get("senaste") else ""}</button>' for i, p in enumerate(perioder))
    paneler = []
    for i, per in enumerate(perioder):
        r = index["perioder"][per]
        rader = []
        for key, namn, vad in MATT:
            v = r.get(key)
            if v is None:
                continue
            andra = [x["perioder"][per][key] for x in alla if x["id"] != index["id"] and per in x["perioder"]
                     and x["perioder"][per].get(key) is not None and not (x["statsrad"] and per == x.get("senaste"))]
            under, lika = sum(a < v for a in andra), sum(a == v for a in andra)
            if not andra:
                lage = "Ingen att jämföra med ännu."
            elif lika == len(andra):
                lage = f"Samma som alla {len(andra)} andra ledamöter på sajten."
            else:
                lage = f"Högre än {under} av {len(andra)} andra ledamöter på sajten" + (f", samma som {lika}." if lika else ".")
            extra = ""
            if key == "narvaro" and r.get("mojliga"):
                extra = f'<small class="num">{tal(r["rostade"])} av {tal(r["mojliga"])} voteringar</small>'
            if key == "mot_partiet" and r.get("med_linje"):
                extra = f'<small class="num">{tal(r["avvikelser"])} av {tal(r["med_linje"])} röster</small>'
            if key == "anforanden" and r.get("talartid"):
                extra = f'<small class="num">{tal(r["talartid"])} minuters talartid</small>'
            b = (r.get("betyg") or {}).get(key)
            betyg = f'<span class="bt">Betyg <b class="num">{b}</b> av 99</span>' if b is not None else ""
            not_ = ""
            if key == "narvaro":
                if 0 < (r.get("mojliga") or 0) < 100:
                    not_ = f"Bara {r['mojliga']} voteringar hittills, så siffran kan ändras mycket. "
                not_ += PANDEMI if per == "2018–2022" else KVITTNING
            if key == "aktivitet" and index.get("ledare"):
                not_ = "Partiledare, gruppledare och talmän får inget betyg, eftersom deras uppdrag skiljer sig från andra ledamöters."
            elif key == "aktivitet" and b is not None:
                not_ = "I betyget väger höga antal av samma slag mindre, så att bredd lönar sig."
            rader.append(f'<div class="kt"><div class="kn"><h3>{namn}</h3><p>{vad}</p></div><div class="kv num">{varde(key, r)}{extra}</div>'
                         f'<div class="ks"><div class="strip" data-k="{key}" data-per="{e(per)}" aria-hidden="true"></div><p>{lage} {betyg}</p>{f"<p>{e(not_)}</p>" if not_ else ""}</div></div>')
        paneler.append(f'<div class="panel" data-panel="{i}"{"" if per == vald else " hidden"}>{"".join(rader)}</div>')
    return (f'<section id="nyckeltal"><h2>Nyckeltal</h2><p class="lead">Varje streck är en ledamot på sajten. Det tjocka strecket är {e(index["namn"])}.</p>'
            f'<div class="seg" id="kt-per" role="group" aria-label="Mandatperiod">{flikar}</div>{"".join(paneler)}'
            f'<p class="fine">{"" if index.get("ledare") else "Betyget går från 1 till 99 och visar placeringen bland ledamöterna på sajten under samma mandatperiod. "}<a href="../om.html#siffror">Så räknas siffrorna</a></p></section>')


def sammanfattning(card: dict, index: dict, beslut: list[dict]) -> list[str]:
    P = card["person"]
    ut = [f"{P['namn']} är {P['ingress_roll']}."]
    if index.get("sedan") and not index["statsrad"] and not P.get("egen_ingress"):
        ut[0] = ut[0][:-1] + f", i riksdagen första gången {index['sedan']}."
    per = valj_period(index)
    if per:
        r = index["perioder"][per]
        s = f"Under mandatperioden {per}: " + lista([ant(r[k], a, b) for k, a, b in (("anforanden", "anförande", "anföranden"), ("motioner", "motion", "motioner"),
                                                      ("fragor", "skriftlig fråga", "skriftliga frågor"), ("interpellationer", "interpellation", "interpellationer")) if r.get(k)] or ["inga registrerade insatser"])
        if r.get("narvaro") is not None:
            s += f". Närvaron vid voteringar var {tal(r['narvaro'] * 100)} procent"
        ut.append(s + ".")
    if card["meta"].get("granskad"):
        vikt = [b for b in beslut if b["vikt"] > 0]
        ut.append(f"{ord_(len(beslut)).capitalize()} beslut från domstol eller myndighet med kritik eller konstaterad brist finns på profilen." if beslut and len(vikt) == len(beslut) else
                  (f"{ord_(len(beslut)).capitalize()} beslut från domstol eller myndighet finns på profilen" + (f", varav {ord_(len(vikt))} med kritik eller konstaterad brist." if vikt else ", inget med kritik."))
                  if beslut else "Inga beslut från domstol eller myndighet finns registrerade.")
        n = len(card["tidslinje"])
        if n:
            ut.append(f"{ord_(n).capitalize() if n > 1 else 'En'} {'uppmärksammad händelse' if n == 1 else 'uppmärksammade händelser'} har klarat prövningen.")
    return ut


def profil(card: dict, index: dict, alla: list[dict], katalog: dict, sajt: dict) -> str:
    P, M = card["person"], card["meta"]
    G = bool(M.get("granskad"))
    srcs = _kallor(card)
    idag = date.today()
    typer = {t["id"]: t for t in katalog["typer"]}
    beslut = []
    for a in card.get("arenden", []):
        t = typer.get(a["typ"], {"namn": a["typ"], "vikt": 0, "visas_ar": 0})
        y, m, d = (int(x) for x in a["datum"].split("-"))
        till = date(y + t["visas_ar"], m, min(d, 28) if m == 2 else d)
        if till >= idag:  # utgångna beslut visas inte
            beslut.append({**a, "vikt": t["vikt"], "till": till, "typnamn": t["namn"]})
    beslut.sort(key=lambda x: x["datum"], reverse=True)
    TL, LOG, utan = card.get("tidslinje", []), card.get("provningslogg", []), card.get("utan_anmarkning", [])
    S = []  # (id, rubrik, html, faktarutans värde, faktarutans förklaring)

    summ = sammanfattning(card, index, beslut)
    S.append(("sammanfattning", "Sammanfattning", f'<section id="sammanfattning"><h2>Sammanfattning</h2>{"".join(f"<p>{e(x)}</p>" for x in summ)}</section>', None, ""))

    nt = nyckeltal(index, alla)
    if nt:
        per = valj_period(index)
        r = index["perioder"][per]
        S.append(("nyckeltal", "Nyckeltal", nt, f'{varde("narvaro", r)} närvaro' if r.get("narvaro") is not None else ant(r["anforanden"], "anförande", "anföranden"), f"Mandatperioden {per}"))

    if G:
        rader = "".join(
            f'<article class="it"><p class="wh"><time datetime="{e(c["datum"])}">{e(c["datum_text"])}</time> {e(c["instans"])}, {e(c["beteckning"])}</p>'
            f'<h3>{e(c["amne"])}</h3><p>{e(c["kort"])}</p><blockquote>{e(c["beslut"])}</blockquote>'
            f'<p class="sr1"><span class="tag">{"Kritik eller konstaterad brist, vikt " + str(c["vikt"]) if c["vikt"] else "Uttalande utan kritik"}</span> Visas till {MANADER[c["till"].month - 1]} {c["till"].year}. Källa: {srcs(c["kalla"])}</p></article>' for c in beslut)
        nk = ("<h3 class=\"u\">Granskningar utan kritik</h3><ul class=\"pl\">" + "".join(f'<li><b>{e(u["beteckning"])}.</b> {e(u["text"])} <span class="fine">Källa: {srcs(u["kalla"])}</span></li>' for u in utan) + "</ul>") if utan else ""
        S.append(("beslut", "Beslut", f'<section id="beslut"><h2>Beslut</h2><p class="lead">Bara avgöranden från domstol eller myndighet, återgivna så nära instansens egna ord som möjligt. Varje beslut visas i två till tio år, beroende på slag, och tas sedan bort. Konstitutionsutskottet granskar bara statsråd, så den som inte suttit i regeringen har sällan några beslut här.</p>{rader or "<p>Inga beslut registrerade.</p>"}{nk}</section>',
                  str(len(beslut)), f'{sum(c["vikt"] > 0 for c in beslut)} med kritik eller brist, {len(utan)} granskningar utan kritik'))
        rader = "".join(
            f'<article class="it"><p class="wh"><time datetime="{e(t["datum"])}">{e(t["datum_text"])}</time></p><h3>{e(t.get("rubrik"))}</h3><p>{e(t.get("kort") or t["text"])}</p>'
            f'<details><summary>Läs hela beskrivningen</summary><p>{e(t["text"])}</p>{"<p>" + e(t["offentlig_kommentar"]) + "</p>" if t.get("offentlig_kommentar") else ""}<p>Politikerns kommentar till sajten är inte inhämtad.</p></details>'
            f'<p class="sr1">Källa: {srcs(t["kalla"])}</p></article>' for t in TL)
        S.append(("handelser", "Händelser", f'<section id="handelser"><h2>Händelser</h2><p class="lead">Belagda händelser som klarat prövningen men saknar beslut från domstol eller myndighet. De påverkar inget betyg.</p>{rader or "<p>Inga händelser registrerade.</p>"}</section>', str(len(TL)), "Påverkar inget betyg"))
        grupper = [("med", "Med på profilen", ("Avgjort ärende", "Faktahändelse")), ("avvaktar", "Avvaktar", ("Avvaktar",)), ("ute", "Tas inte med", ("Tas inte med",))]
        gh, antal = "", []
        for gid, gn, utf in grupper:
            rr = [r for r in LOG if r["utfall"] in utf]
            antal.append(f'{len(rr)} {gn.lower()}')
            if rr:
                gh += f'<h3 class="u" id="grp-{gid}">{gn} ({len(rr)})</h3><div class="lg">' + "".join(
                    f'<details><summary><span class="wh">{e(r["datum_text"])}</span><span>{e(r["nyhet"])}</span></summary><p>{e(r["skal"])}</p><p class="sr1">Källa: {srcs(r["kalla"])}</p></details>' for r in rr) + "</div>"
        S.append(("provade", "Prövade nyheter", f'<section id="provade"><h2>Prövade nyheter</h2><p class="lead">Varje uppmärksammad nyhet prövas mot samma frågor. Öppna en rad för att se varför den togs med eller inte.{" " + e(M["granskning_not"]) if M.get("granskning_not") else ""}</p>{gh or "<p>Inga prövade nyheter.</p>"}</section>', str(len(LOG)), ", ".join(antal)))
    else:
        S.append(("nyheter", "Nyheter och beslut", '<section id="nyheter"><h2>Nyheter och beslut</h2><p class="note">Nyheter, beslut och händelser om den här personen är inte prövade ännu. Tills dess visar profilen bara uppgifter från riksdagen. Att avsnittet är tomt säger alltså inget om personen. <a href="../om.html#granskning">Så prövas nyheter</a></p></section>', "Inte prövade ännu", ""))

    # Riksdagsarbete
    delar = []
    if card.get("senaste"):
        delar.append('<h3 class="u">Senast i riksdagen</h3><ul class="pl">' + "".join(
            f'<li><span class="wh">{datum(x["datum"])}</span> {e(x["typ"])}: ' + (f'<a href="{e(x["url"])}">{e(x["titel"])}</a>' if x.get("url") else e(x["titel"])) + "</li>" for x in card["senaste"]) + "</ul>")
    if card.get("kalender"):
        delar.append('<h3 class="u">Kommande i kammaren</h3><ul class="pl">' + "".join(
            f'<li><span class="wh">{datum(k["datum"])}{" kl. " + e(k["tid"]) if k.get("tid") else ""}</span> {e(k["typ"])}. {e(k["roll"])} <a href="{e(k["url"])}">{e(k["titel"])} ({e(k["beteckning"])})</a></li>' for k in card["kalender"]) + "</ul>")
    if card.get("utskott"):
        delar.append('<h3 class="u">Utskott just nu</h3><ul class="pl">' + "".join(f'<li>{e(u["roll"])} i {e(u["organ"][0].lower() + u["organ"][1:])}</li>' for u in card["utskott"]) + "</ul>")
    if card.get("statsrad_svar"):
        dag = lambda n: "–" if n is None else ant(n, "dag", "dagar")  # noqa: E731
        delar.append('<h3 class="u">Frågor till statsrådet</h3><p class="fine">Svarstiden räknas från att frågan lämnades in till att svaret kom. Ett svar kan också vara ett besked om att frågan inte besvaras.</p><div class="sc"><table><thead><tr><th>Mandatperiod</th><th>Skriftliga frågor</th><th>Svar</th><th>Typisk svarstid</th><th>Interpellationer</th></tr></thead><tbody>' + "".join(
            f'<tr><th>{e(x["period"])}</th><td>{x["fragor_till"]}</td><td>{x["besvarade"]}</td><td>{dag(x["svarstid_median"])}</td><td>{x["interpellationer_till"]}</td></tr>' for x in card["statsrad_svar"]) + "</tbody></table></div>")
    sas = card.get("sasonger", [])
    if sas:
        c = lambda v: "–" if v is None else e(v)  # noqa: E731
        visa_mot = any(s.get("mot_partiet") for s in sas)
        rr = "".join(
            f'<tr><th>{e(s["period"])}<small>{e(s["roll"])}</small></th>' + (f'<td colspan="{6 if visa_mot else 5}" class="na">Mäts inte för statsråd</td>' if s.get("ej_tillamplig") else
            "".join(f"<td>{c(s.get(k))}</td>" for k in ("narvaro", "anforanden", "motioner", "fragor", "interpellationer") + (("mot_partiet",) if visa_mot else ()))) + "</tr>" for s in sas)
        not_ = "Statsråd röstar inte i riksdagen och skriver inte motioner. En ersättare har deras plats i kammaren. " if index["statsrad"] else ""
        delar.append(f'<h3 class="u">Per mandatperiod</h3><div class="sc"><table><thead><tr><th>Mandatperiod</th><th>Närvaro</th><th>Anföranden</th><th>Motioner</th><th>Skriftliga frågor</th><th>Interpella&shy;tioner</th>{"<th>Röster mot partiet</th>" if visa_mot else ""}</tr></thead><tbody>{rr}</tbody></table></div>'
                     f'<p class="fine">{not_}{"Ett streck betyder att uppgiften inte är hämtad. " if any(not s.get("ej_tillamplig") and s.get(k) is None for s in sas for k in ("narvaro", "anforanden")) else ""}Källa: {srcs(card["sasonger_kalla"])}</p>')
    pl = next((x for x in card.get("partilinje", []) if x.get("med_linje")), None)
    if pl:
        ex = "".join(f'<li><span class="wh">{datum(x.get("datum"))}</span> Röstade {e(x["rost"].lower())}, partiet {e(x["partiets"].lower())}. <a href="https://data.riksdagen.se/dokument/{e(x.get("dok_id") or "")}.html">{e(x.get("beteckning") or x.get("dok_id"))}{", punkt " + e(x["punkt"]) if x.get("punkt") not in (None, "", "0") else ""}</a></li>' for x in pl.get("exempel", []))
        delar.append(f'<h3 class="u">Röster mot partiet {e(pl["period"])}</h3><p class="fine">{pl["avvikelser"]} av {pl["med_linje"]} röster gick mot det som flest i partiet röstade.</p>' + (f'<ul class="pl">{ex}</ul>' if ex else ""))
    if card.get("ledighet"):
        delar.append('<details class="dl"><summary>Ledigheter och ersättaruppdrag (' + str(len(card["ledighet"])) + ')</summary><p class="fine">Voteringar under en ledighet räknas inte som frånvaro.</p><ul class="pl">' + "".join(
            f'<li><span class="wh">{datum(x["from"])} – {"pågår" if x["pagaende"] else datum(x["tom"])}</span> {e(x["text"])}</li>' for x in card["ledighet"]) + "</ul></details>")
    if delar:
        S.append(("riksdagsarbete", "Riksdagsarbete", f'<section id="riksdagsarbete"><h2>Riksdagsarbete</h2>{"".join(delar)}</section>',
                  ant(len(sas), "mandatperiod", "mandatperioder"), (", ".join(u["organ"] for u in card.get("utskott", [])[:2]))))
    if card.get("karriar"):
        S.append(("erfarenhet", "Erfarenhet", '<section id="erfarenhet"><h2>Erfarenhet</h2><ol class="ex">' + "".join(
            f'<li><span class="wh num">{e(k["period"])}</span><div><h3>{e(k["titel"])}</h3><p>{e(k["org"])}</p>{"<p class=fine>" + e(k["not"]) + "</p>" if k.get("not") else ""}</div></li>' for k in card["karriar"]) + "</ol></section>",
            P["position"], f'I riksdagen första gången {index["sedan"]}' if index.get("sedan") else ""))
    if card.get("uppdrag"):
        S.append(("uppdrag", "Uppdrag", '<section id="uppdrag"><h2>Uppdrag</h2><ul class="pl">' + "".join(
            f'<li>{e(u["text"])}, {e(u["period"])}. <span class="fine">Källa: {srcs(u["kalla"])}</span></li>' for u in card["uppdrag"]) + "</ul></section>", str(len(card["uppdrag"])), "Belagda uppdrag"))
    S.append(("kallor", "Källor", f'<section id="kallor"><h2>Källor</h2><ol class="src">' + "".join(f'<li><a href="{e(k["url"])}">{e(k["titel"])}</a></li>' for k in card["kallor"]) + "</ol></section>",
              str(len(card["kallor"])), f'Uppgifter hämtade {datum(M["hamtat"])}'))

    fakta = "".join(f'<tr><th scope="row"><a href="#{i}">{n}</a></th><td><a href="#{i}">{e(v)}</a>{f"<small>{e(x)}</small>" if x else ""}</td></tr>' for i, n, _, v, x in S if v is not None)
    nav = "".join(f'<a href="#{i}">{n}</a>' for i, n, *_ in S)
    kv = [("Parti", f'<span class="pt"><span class="sw"></span>{e(P["parti"])}</span>'), ("Valkrets", e(P.get("valkrets"))), ("Född", e(P.get("fodd_ar"))), ("Yrke", e(P.get("titel"))),
          ("Officiell sida", f'<a href="{e(P["kalla"])}">riksdagen.se</a>')]
    uppg = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in kv if v)
    status = (f'<p class="st">{e(M.get("status"))} {e(M.get("kommentar_not"))}</p>' if G else "")
    bild = f' data-bild="{e(P["bild_url"])}" data-alt="Porträtt av {e(P["namn"])}"' if P.get("bild_url") else ""
    ld = {"@context": "https://schema.org", "@type": "ProfilePage", "dateModified": M["hamtat"], "mainEntity": {
        "@type": "Person", "name": P["namn"], "jobTitle": P["position"], "affiliation": {"@type": "Organization", "name": P["parti"]}, "sameAs": [P["kalla"]]}}
    forsta = P["namn"].split()[0]
    innehall = f"""<div class="hd {pk(P['parti_kort'])}"><div class="w">
<div class="av big"{bild}><span aria-hidden="true">{e(P.get('initialer'))}</span></div>
<div class="who"><h1>{e(P['namn'])}</h1><p class="ro">{e(P['rubrik'] if G else P['position'])}</p><dl>{uppg}</dl>
<div class="act"><button type="button" class="b f" data-folj="{e(index['id'])}" aria-pressed="false" aria-label="Följ {e(P['namn'])}"><span>Följ</span></button><a class="b" href="../jamfor.html#{e(index['id'])}">Jämför med någon</a><button type="button" class="b" id="dela"><span>Kopiera länk</span></button></div>
<p class="fine" data-fotokredit hidden>Foto: Sveriges riksdag</p></div></div></div>
<div class="sec"><nav class="w" aria-label="Avsnitt på sidan">{nav}</nav></div>
<div class="w pg {pk(P['parti_kort'])}">
<aside class="fr" aria-label="Faktaruta"><h2>Faktaruta</h2><table><tbody>{fakta}</tbody></table>{status}</aside>
<div class="ct">{"".join(x[2] for x in S)}
<section class="mer" id="mer"><h2>Fler från {e(P.get('valkrets') or P['parti'])}</h2><div id="mer-l"></div></section></div>
</div>"""
    return sida(titel=f"{P['namn']} ({P['parti_kort']}): närvaro, motioner och uppdrag | Politikerkortet", besk=" ".join(summ[:2]), innehall=innehall, sajt=sajt,
                aktiv="politiker", rot="../", fil=f"p/{index['id']}.html", hamtat=M["hamtat"],
                huvud=f'<link rel="stylesheet" href="../assets/profil.css">\n<script type="application/ld+json">{embed(ld)}</script>\n',
                skript=f'<script>window.PK_ID={json.dumps(index["id"])}</script>\n<script src="../assets/profil.js"></script>\n')


def fyll_mall(text: str, **v) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(v[m.group(1)]), text)
