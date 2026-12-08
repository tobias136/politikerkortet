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
                          "narvaro": narvaro}]}


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "pk"
        shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns("site", "*.zip", "__pycache__", ".venv", ".git", "riksdagen", "granskningsko"))
        rd = dst / "data" / "riksdagen"
        rd.mkdir(parents=True, exist_ok=True)
        people = [fake("T1", "Testperson Ett", "S", "Testlän", 0.97, 12), fake("T2", "Testperson Två", "M", "Testlän", 0.88, 4),
                  fake("T3", "Testperson Tre", "C", "Annat län", 0.92, 30), fake("T4", "Testperson Fyra", "KD", "Testlän", 0.5, 0, True)]
        for p in people:
            (rd / f'{p["person"]["intressent_id"]}.json').write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, "pipeline/build_site.py"], cwd=dst, capture_output=True, text=True)
        print(r.stdout, r.stderr)
        assert r.returncode == 0, "bygget misslyckades"
        site = dst / "site"
        assert (site / "index.html").exists() and (site / "settings.js").exists()
        ph = (site / "partier.html").read_text(encoding="utf-8")
        pd = json.loads(ph.split('id="parti-data">', 1)[1].split("</script>", 1)[0])
        assert pd["perioder"] and all(r["personer"] > 0 for r in pd["perioder"][0]["rader"]), pd
        assert "T4" not in json.dumps(pd)  # statsrådet räknas inte i pågående period
        pages = sorted(p.name for p in (site / "p").glob("*.html"))
        assert pages == ["0222691314314.html", "T1.html", "T2.html", "T3.html", "T4.html"], pages
        t1 = (site / "p" / "T1.html").read_text(encoding="utf-8")
        data = json.loads(t1.split('id="card-data">')[1].split("</script>")[0])
        narvaro = next(a for a in data["attribut"] if a["id"] == "narvaro")
        assert narvaro["betyg"] == 99, narvaro  # högst närvaro av tre ledamöter
        t4 = json.loads((site / "p" / "T4.html").read_text(encoding="utf-8").split('id="card-data">')[1].split("</script>")[0])
        assert t4["meta"]["rollgrupp"] == "Statsråd"
        assert next(a for a in t4["attribut"] if a["id"] == "narvaro")["status"] == "Mäts inte för statsråd"
        r = subprocess.run([sys.executable, "pipeline/admin.py", "portratt", "av"], cwd=dst, capture_output=True, text=True)
        assert "visaPortratt: false" in (site / "settings.js").read_text(encoding="utf-8")
        print("Alla kontroller gick igenom.")
    return 0





def test_bevakning() -> None:
    """Kör bevakning och granskning mot ett påhittat flöde i en tillfällig kopia."""
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "pk"
        shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns("site", "*.zip", "__pycache__", ".venv", ".git", "riksdagen", "granskningsko"))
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
