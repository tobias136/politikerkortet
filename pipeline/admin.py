#!/usr/bin/env python3
"""Administratörsinställningar för hela sajten.

    python pipeline/admin.py portratt av    # döljer alla porträtt direkt, utan ombyggnad
    python pipeline/admin.py portratt pa    # visar dem igen
    python pipeline/admin.py annonser pa    # visar annonsplatserna (av från början)
    python pipeline/admin.py status

Inställningen ligger i site/settings.js, som varje sida läser när den öppnas.
Ladda upp den ändrade filen till webbservern så gäller det alla sidor.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SETTINGS = Path(__file__).resolve().parent.parent / "site" / "settings.js"
DEFAULT = "window.PK_SETTINGS = {\n  visaPortratt: true,\n  visaAnnonser: false\n};\n"


def main(argv: list[str]) -> int:
    text = SETTINGS.read_text(encoding="utf-8") if SETTINGS.exists() else DEFAULT
    if len(argv) >= 3 and argv[1] == "portratt" and argv[2] in ("av", "pa", "på"):
        value = "false" if argv[2] == "av" else "true"
        text = re.sub(r"visaPortratt:\s*(true|false)", f"visaPortratt: {value}", text)
        SETTINGS.write_text(text, encoding="utf-8")
        print(f"Porträtt {'dolda' if value == 'false' else 'visas'} på alla sidor ({SETTINGS})")
        return 0
    if len(argv) >= 3 and argv[1] == "annonser" and argv[2] in ("av", "pa", "på"):
        value = "false" if argv[2] == "av" else "true"
        if "visaAnnonser" not in text:
            text = re.sub(r"(visaPortratt:\s*\w+)", r"\1,\n  visaAnnonser: false", text)
        text = re.sub(r"visaAnnonser:\s*(true|false)", f"visaAnnonser: {value}", text)
        SETTINGS.write_text(text, encoding="utf-8")
        print(f"Annonsplatser {'dolda' if value == 'false' else 'visas'} ({SETTINGS})")
        return 0
    if len(argv) >= 2 and argv[1] == "status":
        m = re.search(r"visaPortratt:\s*(true|false)", text)
        print("Porträtt visas" if m and m.group(1) == "true" else "Porträtt dolda")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
