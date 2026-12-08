#!/usr/bin/env python3
"""Poängsättning för Politikerkortet.

- Percentilbetyg 1–99 inom en rollgrupp:
      betyg = 1 + 98 * (placering - 1) / (antal - 1)
  Lika värden får medelplacering. Saknat värde (None) ger inget betyg.
- Regelefterlevnad: summan av vikter för avgjorda ärenden som fortfarande visas.
  Lägre summa ger högre placering.

Kör `python pipeline/score.py` för ett självtest med påhittade siffror.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIN_GROUP = 2


def percentile_scores(values: dict[str, float | None], higher_is_better: bool = True) -> dict[str, int | None]:
    """Placering inom gruppen omräknad till 1–99."""
    known = {k: v for k, v in values.items() if v is not None}
    out: dict[str, int | None] = {k: None for k in values}
    n = len(known)
    if n < MIN_GROUP:
        return out
    ordered = sorted(known.items(), key=lambda kv: kv[1], reverse=not higher_is_better)
    # ordered[0] är sämst, ordered[-1] är bäst
    i = 0
    while i < n:
        j = i
        while j + 1 < n and ordered[j + 1][1] == ordered[i][1]:
            j += 1
        rank = (i + j) / 2 + 1  # medelplacering för lika värden, 1 = sämst
        for k in range(i, j + 1):
            out[ordered[k][0]] = round(1 + 98 * (rank - 1) / (n - 1))
        i = j + 1
    return out


def load_catalog(path: Path = ROOT / "data" / "arendekatalog.json") -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {t["id"]: t for t in data["typer"]}


def visible_until(decided: date, years: int) -> date:
    try:
        return decided.replace(year=decided.year + years)
    except ValueError:  # 29 februari
        return decided.replace(year=decided.year + years, day=28)


def active_cases(cases: list[dict], catalog: dict[str, dict], today: date | None = None) -> list[dict]:
    today = today or date.today()
    out = []
    for c in cases:
        t = catalog[c["typ"]]
        until = visible_until(date.fromisoformat(c["datum"]), t["visas_ar"])
        if until >= today:
            out.append({**c, "vikt": t["vikt"], "visas_till": until.isoformat()})
    return out


def weighted_sum(cases: list[dict], catalog: dict[str, dict], today: date | None = None) -> int:
    return sum(c["vikt"] for c in active_cases(cases, catalog, today))


def regelefterlevnad(group: dict[str, list[dict]], catalog: dict[str, dict], today: date | None = None) -> dict[str, int | None]:
    sums = {pid: weighted_sum(cases, catalog, today) for pid, cases in group.items()}
    return percentile_scores(sums, higher_is_better=False)


def _selftest() -> None:
    catalog = load_catalog()
    card = json.loads((ROOT / "data" / "redaktionellt" / "0222691314314.json").read_text(encoding="utf-8"))
    today = date(2026, 12, 8)
    live = active_cases(card["arenden"], catalog, today)
    print("Ärenden som visas:", [(c["beteckning"], c["vikt"], c["visas_till"]) for c in live])
    print("Viktsumma:", weighted_sum(card["arenden"], catalog, today))

    # Påhittad rollgrupp, bara för att visa att räkningen fungerar.
    fake = {"A": [], "B": [{"typ": "ku_brist", "datum": "2024-06-01"}], "C": [], "D": [{"typ": "ku_allvarlig", "datum": "2025-06-01"}]}
    print("Regelefterlevnad (påhittad grupp):", regelefterlevnad(fake, catalog, today))
    print("Närvaro (påhittad grupp):", percentile_scores({"A": 0.97, "B": 0.91, "C": None, "D": 0.97}))


if __name__ == "__main__":
    _selftest()
