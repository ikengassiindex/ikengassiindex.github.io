#!/usr/bin/env python3
"""The TWO region counts, in one place, because the estate has three consumers.

RULED 8 October 2026 — C2, "BOTH, NAMED APART". A country's region figure has
two defensible readings and the estate publishes both:

    n_region_rows   rows in the regions table, the placeholder bucket INCLUDED
    n_regions       administrative regions of the country, placeholder EXCLUDED

Measured 8 October over all 39 fleets: 34 carry a placeholder row, named
"Unclassified" on 23 and "Unknown" on 11, and the two counts differ by exactly
one wherever a placeholder exists. Of the 39 published pages, 28 state the row
count and 11 state the administrative count — australia 8, czechia 14, estonia
15, greenland 5, hungary 20, iceland 8, latvia 6, lithuania 10, luxembourg 11,
slovakia 8, slovenia 12 — and every one of those eleven equals the
administrative count EXACTLY. So the two readings are exact, not vague.

WHY THIS MODULE EXISTS RATHER THAN THREE COPIES
    Three places consume this figure and each would otherwise decide for
    itself:

        scripts/check_page_data_agreement.py      the gate
        scripts/ssi_refresh_canonical_figures.py  which REWRITES pages
        scripts/extract_country_configs.py        the generator

    The third is the dangerous one: `ssi_refresh_canonical_figures.py --apply`
    rewrites `fleet.n_regions` from the config, so without this module it would
    overwrite all eleven administrative counts with row counts and silently undo
    the ruling. `FINDING_the_C_loader_treats_one_absent_metric_as_an_absent_unit.md`
    records what three divergent copies of one rule cost; this is the same shape
    caught before it was made.

THE DECLARATION IS THE CONFIG; THE MEASUREMENT IS THE DATA
    `config_counts()` reads what a country DECLARES. `data_counts()` measures
    what its records CARRY. Comparing them is a separate check and belongs to
    the caller, not here.
"""
from __future__ import annotations

import json
import pathlib

# A row that stands for "no region could be assigned". It is a real table row
# and a real record count, so it belongs in the row count and not in the
# administrative one. Measured across the cohort: only these two occur.
PLACEHOLDER_ROWS = frozenset({"Unclassified", "Unknown", "Unassigned", "N/A", ""})

ROWS_KEY = "count"                      # the pre-existing field; meaning unchanged
ADMIN_KEY = "count_admin_regions"       # added 8 October under the C2 ruling
PLACEHOLDER_KEY = "placeholder_row"     # the name, or null, so the arithmetic shows


def _l1(repo: pathlib.Path, slug: str) -> dict:
    p = repo / "intelligence" / "country-configs" / ("%s.json" % slug)
    if not p.exists():
        return {}
    return (json.loads(p.read_text(encoding="utf-8")).get("admin") or {}).get("l1") or {}


def config_counts(repo: pathlib.Path, slug: str) -> dict:
    """What the country DECLARES: {'rows': int|None, 'admin': int|None, 'placeholder': str|None}."""
    l1 = _l1(repo, slug)
    return {"rows": l1.get(ROWS_KEY),
            "admin": l1.get(ADMIN_KEY),
            "placeholder": l1.get(PLACEHOLDER_KEY)}


def region_names(root) -> list:
    """The regions table's row labels, in order, from a fleet manifest."""
    regs = (root or {}).get("regions") or []
    out = []
    for r in regs:
        out.append(r.get("region") if isinstance(r, dict) else r)
    return out


def data_counts(root) -> dict:
    """What the RECORDS carry: {'rows', 'admin', 'placeholder'}."""
    names = region_names(root)
    ph = [n for n in names if n in PLACEHOLDER_ROWS]
    return {"rows": len(names),
            "admin": len(names) - len(ph),
            "placeholder": ph[0] if ph else None}


def accepted_page_values(repo: pathlib.Path, slug: str) -> dict:
    """{value: which definition} a page may state for `fleet.n_regions`.

    A page states one key for both readings, so the gate accepts either and
    NAMES which one matched. A value that is neither still fails, which is what
    caught the Italy-clone family in August: 20 regions published on 38 pages
    against France's 102 and australia's 8.
    """
    c = config_counts(repo, slug)
    out = {}
    if c["rows"] is not None:
        out[c["rows"]] = "n_region_rows"
    if c["admin"] is not None:
        out.setdefault(c["admin"], "n_regions")
    return out
