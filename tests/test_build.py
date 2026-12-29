#!/usr/bin/env python3
"""Självtest av byggsteget med påhittade personer. Kräver inget nätverk.

    python tests/test_build.py

Kopierar projektet till en tillfällig mapp, lägger in tre påhittade ledamöter
och bygger sajten där. Den riktiga site/-mappen påverkas inte.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def fake(iid: str, namn: str, parti: str, valkrets: str, narvaro: float, mot: int, departement: bool = False) -> dict:
    uppdrag = [{"organ_kod": "kam", "roll_kod": "Riksdagsledamot", "status": "Tjänstgörande", "typ": "kammaruppdrag",
                "from": "2018-09-24", "tom": "", "uppgift": ""}]
    if departement:
        uppdrag.append({"organ_kod": "XX", "roll_kod": "Statsråd", "status": "", "typ": "Departement",
                        "from": "2022-10-18", "tom": "", "uppgift": "Testdepartementet"})
    return {"kalla": "Påhittad testdata", "hamtat": "2026-12-08",
            "person": {"intressent_id": iid, "namn": namn, "parti": parti, "valkrets": valkrets, "fodd_ar": "1970",
                       "status": "Tjänstgörande riksdagsledamot", "bild_url": None, "uppdrag": uppdrag},
            "perioder": [{"period": "2022–2026", "motioner": mot, "fragor": 3, "interpellationer": 1, "anforanden": 40,
                          "narvaro": narvaro, "riksmoten": {"2022/23": {"anforanden": 40}}}]}


def test_voteringar() -> None:
    sys.path.insert(0, str(ROOT / "pipeline"))
    import voteringar
    rad = lambda v, iid, parti, rost: {"votering_id": v, "intressent_id": iid, "parti": parti, "rost": rost,  # noqa: E731
                                       "votering": "huvud", "avser": "sakfrågan", "systemdatum": f"2026-10-0{v[-1]}",
                                       "beteckning": "B" + v, "punkt": "1", "dok_id": "D" + v, "namn": iid}
    rader = [rad("V1", "A", "M", "Ja"), rad("V1", "B", "M", "Ja"), rad("V1", "C", "M", "Nej"),
             rad("V2", "A", "M", "Ja"), rad("V2", "B", "M", "Nej"), rad("V2", "C", "M", "Frånvarande"),
             rad("V3", "A", "M", "Ja"), rad("V3", "B", "M", "Ja"), rad("V3", "C", "M", "Ja"),
             {**rad("V3", "A", "M", "Nej"), "votering_id": "V4", "avser": "motiveringen"}]
    r = voteringar.berakna(rader, "2026/27")["personer"]
    assert (r["C"]["med_linje"], r["C"]["avvikelser"]) == (2, 1), r["C"]  # V2 saknar linje, V4 är motivering
    assert r["C"]["Frånvarande"] == 1 and r["C"]["exempel"][0]["partiets"] == "Ja"
    assert (r["A"]["med_linje"], r["A"]["avvikelser"]) == (2, 0), r["A"]
    print("Partilinjen räknas rätt.")


def test_fragor() -> None:
    sys.path.insert(0, str(ROOT / "pipeline"))
    import riksdagen
    dok = lambda nr, datum, roll: {"rm": "2026/27", "nummer": nr, "datum": datum,  # noqa: E731
                                   "dokintressent": {"intressent": [{"intressent_id": "MIN", "roll": roll}]}}
    svar = {"fr": [dok(1, "2026-11-02", "stalldtill"), dok(2, "2026-11-03", "stalldtill"), dok(3, "2026-11-04", "undertecknare")],
            "ip": [dok(1, "2026-11-05", "stalldtill")], "frs": [dok(1, "2026-11-09", "besvaradav"), dok(2, "2026-11-13", "besvaradav")]}
    original = riksdagen.get_json
    riksdagen.get_json = lambda path, **kw: {"dokumentlista": {"@sidor": "1", "dokument": svar[kw["doktyp"]]}}
    try:
        r = riksdagen.fragor_och_svar("MIN", "2026-09-29", "2026-12-08")
    finally:
        riksdagen.get_json = original
    assert r["fragor"] == 1 and r["interpellationer"] == 0, r
    assert r["statsrad"] == {"fragor_till": 2, "besvarade": 2, "svarstid_median": 10, "interpellationer_till": 1}, r
    print("Frågor till statsråd räknas rätt.")


def test_sagt_och_gjort() -> None:
    import io
    import zipfile
    sys.path.insert(0, str(ROOT / "pipeline"))
    import sagt_och_gjort
    csvtext = ("id;född;kön;valkrets;dokumenttyp;subtyp;riksmöte;dokument_id;beteckning;organ;datum;talare;parti;roll;titel;talartid;tecken;aktiviteter\n"
               "P1;1970;man;X;mot;;2026/27;A;1;;2026-10-01;;S;undertecknare;T;;;\n"
               "P1;1970;man;X;anf;;2026/27;B;1;;2026-10-02;;S;talare;T;120;;\n"
               "0A1B2C3D-0000-1111-2222-333344445555;1970;man;X;anf;;2026/27;E;1;;2026-10-04;Statsrådet Per Ett;S;anförande;U;60;;\n"
               "00000000-0000-0000-0000-000000000000;0;-;-;anf;;2026/27;F;1;;2026-10-05;Per Ett;S;anförande;V;30;;\n"
               "00000000-0000-0000-0000-000000000000;0;-;-;anf;;2026/27;G;1;;2026-10-05;Per Ett;M;anförande;V;30;;\n"
               "P1;1970;man;X;fr;;2026/27;C;1;;2026-10-03;;S;stalldtill;T;;;\n"
               "P1;1970;man;X;fr;;2022/23;D;1;;2023-01-03;;S;undertecknare;T;;;\n")
    with tempfile.TemporaryDirectory() as tmp:
        z = Path(tmp) / "s.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("sagtochgjort.csv", csvtext)
        idx = sagt_och_gjort.indexera(sagt_och_gjort.las_rader(z))
    raw = {"person": {"intressent_id": "P1", "namn": "Per Ett", "parti": "S", "bild_url": "https://x/0a1b2c3d-0000-1111-2222-333344445555_192.jpg"}, "perioder": [
        {"period": "2026–2030", "from": "2026-09-29", "tom": "2026-12-08"},
        {"period": "2022–2026", "from": "2022-09-26", "tom": "2026-09-28"},
        {"period": "2018–2022", "from": "2018-09-24", "tom": "2022-09-25"}]}
    voter = {"2026/27": {"P1": {"Ja": 8, "Nej": 1, "Avstår": 0, "Frånvarande": 1}}}
    r = sagt_och_gjort.fyll(raw, idx, voter)
    p = r["perioder"][0]
    assert (p["motioner"], p["anforanden"], p["fragor"], p["talartid_s"], p["narvaro"]) == (1, 3, 0, 210, 0.9), p
    assert [x["period"] for x in r["perioder"]] == ["2026–2030", "2022–2026"], r["perioder"]  # tom period tas bort
    assert r["senaste"][0]["titel"] == "V" and r["senaste"][0]["datum"] == "2026-10-05", r["senaste"]
    print("Sagt och gjort läses rätt.")


def test_riksmoten() -> None:
    """Riksmötet efter valet får inte räknas in i förra mandatperioden."""
    sys.path.insert(0, str(ROOT / "pipeline"))
    import build_site
    v = lambda ja, fr: {"anforanden": 1, "voteringar": {"Ja": ja, "Nej": 0, "Avstår": 0, "Frånvarande": fr, "totalt": ja + fr}}  # noqa: E731
    raw = {"perioder": [{"period": "2026–2030", "riksmoten": {"2026/27": v(18, 0)}, "narvaro": 1.0, "anforanden": 1},
                        {"period": "2022–2026", "riksmoten": {"2025/26": v(50, 50), "2026/27": v(18, 0)}, "narvaro": 0.58, "anforanden": 2}]}
    ut = build_site.normalisera(raw)["perioder"]
    assert (ut[1]["narvaro"], ut[1]["anforanden"], ut[0]["narvaro"]) == (0.5, 1, 1.0), ut
    ny = {"perioder": [{"period": "2022–2026", "riksmoten": {"2026/27": v(18, 0)}, "narvaro": 1.0, "anforanden": 1}]}
    assert build_site.normalisera(ny)["perioder"] == [], "nyvald fick en period hen inte satt i"
    print("Riksmöten hamnar i rätt mandatperiod.")


def test_voteringsfil() -> None:
    """Riksdagens fil saknar rubrikrad, och avklippta hämtningar får inte användas."""
    sys.path.insert(0, str(ROOT / "pipeline"))
    import voteringar
    g = "A1B2C3D4-0000-1111-2222-3333444455%02d"
    rad = lambda v, i, p, r: f'"2025/26","AU{v}","{g % v}","{v}","Namn, {i}","01234567890{i}","{p}","Län","{r}","sakfrågan","huvud","12","man","2025-10-1{v} 16:00:00"'  # noqa: E731
    rader = voteringar.las_csv("\r\n".join(rad(v, i, p, r) for v in range(3) for i, (p, r) in enumerate((("S", "Ja"), ("M", "Nej"), ("SD", "Frånvarande")))), "2025/26")
    res = voteringar.berakna(rader, "2025/26")
    assert res["antal_voteringar"] == 3 and res["personer"]["012345678902"]["Frånvarande"] == 3, res
    assert voteringar.komplett(res)
    res["antal_voteringar"] = 500
    assert not voteringar.komplett(res)
    print("Voteringsfilen läses rätt och avklippta data stoppas.")


def test_statsrad() -> None:
    sys.path.insert(0, str(ROOT / "pipeline"))
    import build_site
    p = {"from": "2022-09-26", "tom": "2026-09-28"}
    k = lambda a, b, s: {"typ": "kammaruppdrag", "status": s, "from": a, "tom": b}  # noqa: E731
    dep = {"typ": "Departement", "roll_kod": "Statsminister", "from": "2022-10-18", "tom": "2026-12-04"}
    assert build_site.statsrad_i_perioden({"uppdrag": [k("2022-09-26", "2022-10-18", "Tjänstgörande"), k("2022-10-18", "2026-09-28", "Ledig"), dep]}, p) == "Statsminister"
    assert build_site.statsrad_i_perioden({"uppdrag": [k("2022-09-26", "2026-09-28", "Tjänstgörande")]}, p) is None
    print("Statsrådsperioder jämförs inte.")


def test_kalender() -> None:
    sys.path.insert(0, str(ROOT / "pipeline"))
    import kalender
    h = {"DTSTART": "20261218T090200", "DESCRIPTION": ["Ingen starttid", ""], "XRDDATA": "dok_id{HE103,HE106};X-RD-TLISTA:"}
    ips = {"HE103": {"titel": "Vägar", "rm": "2026/27", "nummer": 3, "dokument_url_html": "//data.riksdagen.se/dokument/HE103.html",
                     "dokintressent": {"intressent": [{"intressent_id": "A", "roll": "undertecknare"}, {"intressent_id": "M", "roll": "stalldtill"},
                                                      {"intressent_id": "M", "roll": "besvaradav"}]}}}
    r = kalender.bygg([h], ips)
    assert r["A"][0]["roll"] == "Ställer interpellationen" and r["A"][0]["tid"] is None and r["A"][0]["url"].startswith("https:")
    assert len(r["M"]) == 1 and r["M"][0]["beteckning"] == "2026/27:3", r
    print("Kalendern kopplas rätt.")


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "pk"
        shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns("site", "*.zip", "__pycache__", ".venv", ".git", "riksdagen", "granskningsko", "voteringar", "oversikt.json"))
        rd = dst / "data" / "riksdagen"
        rd.mkdir(parents=True, exist_ok=True)
        (dst / "data" / "voteringar").mkdir(parents=True, exist_ok=True)
        (dst / "data" / "voteringar" / "2022-23.json").write_text(json.dumps({"rm": "2022/23", "antal_voteringar": 10, "personer": {
            "T1": {"med_linje": 10, "avvikelser": 2, "exempel": [{"datum": "2023-03-01", "beteckning": "FiU1", "punkt": "2",
                                                              "dok_id": "XX1", "rost": "Nej", "partiets": "Ja"}]}}}), encoding="utf-8")
        people = [fake("T1", "Testperson Ett", "S", "Testlän", 0.97, 12), fake("T2", "Testperson Två", "M", "Testlän", 0.88, 4),
                  fake("T3", "Testperson Tre", "C", "Annat län", 0.92, 30), fake("T4", "Testperson Fyra", "KD", "Testlän", 0.5, 0, True)]
        for p in people:
            (rd / f'{p["person"]["intressent_id"]}.json').write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, "pipeline/build_site.py"], cwd=dst, capture_output=True, text=True)
        print(r.stdout, r.stderr)
        assert r.returncode == 0, "bygget misslyckades"
        site = dst / "site"
        assert (site / "index.html").exists() and (site / "settings.js").exists()
        t1 = (site / "p" / "T1.html").read_text(encoding="utf-8")
        assert "2 av 10" in t1 and "FiU1" in t1, "röster mot partiet saknas"
        assert '<meta name="description"' in t1 and "Testperson Ett är riksdagsledamot" in t1  # texten finns utan JavaScript
        for f in ("politiker.html", "jamfor.html", "om.html", "assets/site.css", "assets/data.js"):
            assert (site / f).exists(), f
        ph = (site / "partier.html").read_text(encoding="utf-8")
        pd = json.loads(ph.split('id="parti-data">', 1)[1].split("</script>", 1)[0])
        assert pd["perioder"] and all(r["personer"] > 0 for r in pd["perioder"][0]["rader"]), pd
        assert "T4" not in json.dumps(pd)  # statsrådet räknas inte i pågående period
        pages = sorted(p.name for p in (site / "p").glob("*.html"))
        assert pages == ["0222691314314.html", "T1.html", "T2.html", "T3.html", "T4.html"], pages
        rows = {r["id"]: r for r in json.loads((site / "assets" / "data.js").read_text(encoding="utf-8").split("=", 1)[1].rstrip(";\n"))["personer"]}
        assert rows["T1"]["perioder"]["2022–2026"]["betyg"]["narvaro"] == 99, rows["T1"]  # högst närvaro av tre ledamöter
        assert rows["T4"]["statsrad"] and "betyg" not in rows["T4"]["perioder"]["2022–2026"]
        assert "inte prövade ännu" in t1 and 'content="noindex"' in t1  # ingen adress ifylld, alltså inte för sökmotorer
        r = subprocess.run([sys.executable, "pipeline/admin.py", "portratt", "av"], cwd=dst, capture_output=True, text=True)
        assert "visaPortratt: false" in (site / "settings.js").read_text(encoding="utf-8")
        print("Alla kontroller gick igenom.")
    return 0





def test_bevakning() -> None:
    """Kör bevakning och granskning mot ett påhittat flöde i en tillfällig kopia."""
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "pk"
        shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns("site", "*.zip", "__pycache__", ".venv", ".git", "riksdagen", "granskningsko", "voteringar", "oversikt.json"))
        p = fake("T1", "Testperson Ett", "S", "Testlän", 0.9, 1)
        (dst / "data" / "riksdagen").mkdir(parents=True, exist_ok=True)
        (dst / "data" / "riksdagen" / "T1.json").write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
        (dst / "data" / "bevakning_kallor.json").write_text(json.dumps({"floden": [{"namn": "Testflöde", "adress": str(dst / "tests" / "fixtures" / "flode.xml")}]}), encoding="utf-8")
        r = subprocess.run([sys.executable, "pipeline/bevakning.py", "--utan-riksdagen", "--only", "T1"], cwd=dst, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        ko = json.loads((dst / "data" / "granskningsko" / "T1.json").read_text(encoding="utf-8"))
        assert len(ko["kandidater"]) == 1 and ko["kandidater"][0]["url"] == "https://example.com/a", ko
        kid = ko["kandidater"][0]["id"]
        r = subprocess.run([sys.executable, "pipeline/granska.py", "logga", kid, "--utfall", "Tas inte med", "--skal", "Test."], cwd=dst, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        red = json.loads((dst / "data" / "redaktionellt" / "T1.json").read_text(encoding="utf-8"))
        assert red["provningslogg"][0]["utfall"] == "Tas inte med" and red["kallor"][0]["url"] == "https://example.com/a"
        r = subprocess.run([sys.executable, "pipeline/build_site.py"], cwd=dst, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        print("Bevakningen fungerar.")


if __name__ == "__main__":
    main()
    test_bevakning()
    test_voteringar()
    test_fragor()
    test_sagt_och_gjort()
    test_kalender()
    test_riksmoten()
    test_voteringsfil()
    test_statsrad()
