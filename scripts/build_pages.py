#!/usr/bin/env python3
"""
S110 — Phase 3 Level C Build Orchestrator
=========================================

Generates per-country HTML files from Jinja2 templates + per-country YAML configs.

Templates:    templates/{page}.html.j2
Configs:      templates/configs/{slug}.yaml
Output:       {slug}/{page}.html

CLI:
  python3 scripts/build_pages.py --all              # build all countries × all pages
  python3 scripts/build_pages.py --page map         # all countries × one page
  python3 scripts/build_pages.py --country slovenia # one country × all pages
  python3 scripts/build_pages.py --country slovenia --page map  # one × one
  python3 scripts/build_pages.py --check            # validate configs, no writes
  python3 scripts/build_pages.py --diff             # show diff vs current; no writes

Cache-busters: auto-computed via git hash-object (Q7 decision).
DOM IDs:       enforced via D#16 post-build check (Q8 decision).

Schema versioning: each config carries schema_version: "1.0" (Q2 decision).
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML is required. Install with: pip3 install pyyaml --break-system-packages")
    sys.exit(1)

try:
    from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
except ImportError:
    print("ERROR: Jinja2 is required. Install with: pip3 install jinja2 --break-system-packages")
    sys.exit(1)


REPO_ROOT = Path(__file__).parent.parent
TEMPLATES_DIR = REPO_ROOT / "templates"
CONFIGS_DIR = TEMPLATES_DIR / "configs"

# 8 page types supported by the build (Phase 3 scope)
PAGE_TYPES = ['intelligence', 'esg-report', 'data', 'methodology',
              'index', 'regional', 'map', 'dno-dashboard']

# Schema version this build expects
EXPECTED_SCHEMA_VERSION = "1.0"

# Bespoke (slug, page) pairs — skipped from --all sweeps (Lesson 9 defer-by-design).
# Always editable via explicit --country <slug> --page <page> for one-offs.
BESPOKE_PAIRS = {
    ('greenland',  'esg-report'),     # #749 — 694 lines vs 167-173 cohort, custom narrative
    ('colombia',   'methodology'),    # #746 — bespoke methodology beyond cohort scope
    ('colombia',   'esg-report'),     # #754 — Andean/ENSO/Just Energy Transition prose embedded in section subtitles
}


# ────────────────────────────────────────────────────────────────────────
# Cache-buster filter (Q7 — auto-computed from git SHA of file content)
# ────────────────────────────────────────────────────────────────────────

_cb_cache = {}

def cache_buster(rel_path):
    """First 10 chars of git hash-object of the file's current content.
    rel_path is relative to repo root (e.g. '../style.css' or 'slovenia/ssi-metadata.js')."""
    if rel_path in _cb_cache:
        return _cb_cache[rel_path]
    # Resolve to absolute path within repo
    if rel_path.startswith('../'):
        # Output context: rel_path is relative to <slug>/{page}.html
        # so '../style.css' means REPO_ROOT/style.css
        abs_path = REPO_ROOT / rel_path[3:]
    else:
        abs_path = REPO_ROOT / rel_path
    if not abs_path.exists():
        # Fallback for files that don't exist yet
        result = "00000000"
    else:
        try:
            out = subprocess.check_output(
                ['git', 'hash-object', str(abs_path)],
                cwd=REPO_ROOT, text=True, stderr=subprocess.DEVNULL
            ).strip()
            result = out[:10]
        except subprocess.CalledProcessError:
            result = "00000000"
    _cb_cache[rel_path] = result
    return result


# ────────────────────────────────────────────────────────────────────────
# Config loader + validator
# ────────────────────────────────────────────────────────────────────────

def load_config(slug):
    """Load templates/configs/<slug>.yaml + validate schema_version."""
    path = CONFIGS_DIR / f"{slug}.yaml"
    if not path.exists():
        return None, f"Config not found: {path}"
    with open(path) as f:
        cfg = yaml.safe_load(f)
    if cfg.get('schema_version') != EXPECTED_SCHEMA_VERSION:
        return None, (
            f"Schema version mismatch in {path}: "
            f"got {cfg.get('schema_version')}, expected {EXPECTED_SCHEMA_VERSION}"
        )
    return cfg, None


def list_country_configs():
    """Enumerate slug values that have a config file present."""
    return sorted(p.stem for p in CONFIGS_DIR.glob("*.yaml"))


# ────────────────────────────────────────────────────────────────────────
# Renderer
# ────────────────────────────────────────────────────────────────────────

def make_env():
    """Initialise Jinja2 environment with cache-buster filter + strict undefined."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=StrictUndefined,
        autoescape=select_autoescape(['html', 'j2']),
    )
    env.filters['cb'] = cache_buster
    env.filters['thousands'] = lambda n: f"{n:,}"
    return env


def registry_count(slug):
    """Rows in <slug>/ssi-metadata.js's DATA_SOURCES, or None if it has none.

    ADDED 15 Dec 2026 under FO-062 phase 2 (GL). methodology.html states "N data
    sources" twice; the count now FOLLOWS THE REGISTRY instead of being typed, so
    a register row and the numeral it moves land together. Counted the way the
    [QZM] and FS blocks count: one `{ id:` line per row between
    `const DATA_SOURCES = [` and the closing `\n  ];`.
    """
    path = REPO_ROOT / slug / "ssi-metadata.js"
    if not path.exists():
        return None
    s = path.read_text(encoding="utf-8", errors="replace")
    i = s.find("const DATA_SOURCES = [")
    if i < 0:
        return None
    j = s.find("\n  ];", i)
    if j < 0:
        return None
    return len(re.findall(r"^\s*\{\s*id:", s[i:j + 5], re.M))


def edition_label():
    """rotation[active_edition_key].edition_label from intelligence/edition-config.json.

    ADDED 17 Dec 2026 under FO-068 (GV). The same source intelligence-loader.js
    reads for SSI_EDITION.label, so the static <title> and the runtime hooks state
    one edition. Refuses (raises) if the label is absent or disagrees with
    current_edition, rather than rendering a number nobody derived."""
    cfg = json.loads((REPO_ROOT / "intelligence" / "edition-config.json")
                     .read_text(encoding="utf-8"))
    label = cfg["rotation"][cfg["active_edition_key"]]["edition_label"]
    if label != "%03d" % int(cfg["current_edition"]):
        raise ValueError("edition-config: rotation label %r != current_edition %r"
                         % (label, cfg["current_edition"]))
    return label


def render_page(env, slug, page, config):
    """Render templates/{page}.html.j2 with slug + page + config context."""
    template_path = f"{page}.html.j2"
    template = env.get_template(template_path)
    ctx = {
        'slug': slug,
        'page': page,
        **config,  # spread config so country_name, fleet_count, admin etc. are top-level
    }
    # FO-062 phase 2 (GL): derived, never typed. A config may not supply it.
    ctx['data_source_count'] = registry_count(slug)
    # FO-068 (GV, 17 Dec 2026): the <title>'s edition number, derived the way
    # intelligence-loader.js derives SSI_EDITION.label, never typed in a config.
    ctx['edition_label'] = edition_label()
    return template.render(**ctx)


# ────────────────────────────────────────────────────────────────────────
# CLI
# ────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="S110 Phase 3 build orchestrator")
    parser.add_argument('--country', help='Slug of country (or "all")')
    parser.add_argument('--page', help=f'Page type ({", ".join(PAGE_TYPES)}) or "all"')
    parser.add_argument('--all', action='store_true', help='Build all countries × all pages')
    parser.add_argument('--check', action='store_true', help='Validate configs only, no writes')
    parser.add_argument('--diff', action='store_true', help='Show diff vs current; no writes')
    parser.add_argument('--write', action='store_true', help='Write outputs (default: dry-run)')
    args = parser.parse_args()

    # Determine country scope
    if args.all or args.country == 'all':
        countries = list_country_configs()
    elif args.country:
        countries = [args.country]
    else:
        print("ERROR: Specify --country <slug> or --all")
        return 1

    # Determine page scope
    if args.all or args.page == 'all':
        pages = PAGE_TYPES
    elif args.page:
        if args.page not in PAGE_TYPES:
            print(f"ERROR: unknown page type '{args.page}'. Choose from: {PAGE_TYPES}")
            return 1
        pages = [args.page]
    else:
        print("ERROR: Specify --page <name> or --all")
        return 1

    env = make_env()
    written = 0
    errors = 0

    for slug in countries:
        cfg, err = load_config(slug)
        if err:
            print(f"  ✗ {slug:<14} CONFIG: {err}")
            errors += 1
            continue
        if args.check:
            print(f"  ✓ {slug:<14} schema {cfg.get('schema_version')} OK")
            continue

        for page in pages:
            # Skip bespoke pairs (Lesson 9 defer-by-design) on --all sweeps, but allow
            # explicit single-page builds via --country <slug> --page <page>.
            sweep_mode = (args.all or args.country == 'all' or args.page == 'all')
            if sweep_mode and (slug, page) in BESPOKE_PAIRS:
                print(f"  · {slug}/{page:<16} BESPOKE (defer-by-design — skipped from sweep)")
                continue
            template_file = TEMPLATES_DIR / f"{page}.html.j2"
            if not template_file.exists():
                print(f"  - {slug}/{page:<16} (template not built yet)")
                continue
            try:
                html = render_page(env, slug, page, cfg)
            except Exception as e:
                print(f"  ✗ {slug}/{page} RENDER FAIL: {e}")
                errors += 1
                continue

            out_path = REPO_ROOT / slug / f"{page}.html"
            if args.diff:
                if out_path.exists():
                    current = out_path.read_text()
                    if current == html:
                        print(f"  = {slug}/{page} (identical)")
                    else:
                        print(f"  Δ {slug}/{page} (would change: {abs(len(html)-len(current))} bytes)")
                else:
                    print(f"  + {slug}/{page} (new)")
                continue

            if not args.write:
                print(f"  ⟶ {slug}/{page} DRY-RUN ({len(html)} bytes; pass --write to commit)")
                continue

            # ── Regression guard (added 24 Aug 2026) ───────────────────
            # The deployed pages advanced to v4.2; this generator did not.
            # All 39 templates/configs/*.yaml still declare v4.0.2 and "95
            # variables", and no .j2 emits the data-canonical-content hooks
            # the live pages carry. A `--all --write` therefore REWRITES the
            # cohort backwards: measured on turkey/index.html it restored
            # "Turkey" over "Türkiye", 95 variables over 101, 30 sources over
            # 31, dropped both data-canonical-content attributes, and reverted
            # 15 v4.2 references to v4.0.2.
            #
            # Refusing the write is the honest behaviour: the generator is not
            # currently authoritative for these files, and silently downgrading
            # a page is exactly the "several writers" failure the estate is
            # trying to end. Remove this guard only once the configs and
            # templates are brought to v4.2 and a rebuild is byte-identical.
            if out_path.exists():
                current = out_path.read_text(encoding="utf-8", errors="replace")
                regressions = []
                if "v4.2" in current and "v4.0.2" in html and "v4.2" not in html:
                    regressions.append("version v4.2 -> v4.0.2")
                lost = (current.count("data-canonical-content")
                        - html.count("data-canonical-content"))
                if lost > 0:
                    regressions.append(f"{lost} data-canonical-content hook(s) dropped")
                # TIGHTENED BY FT, 11 Dec 2026 (E753). Nothing above is relaxed.
                # Once the 39 intelligence partials are re-extracted (FO-061,
                # AF-043 phase 1) the two tests above stop firing on
                # intelligence: its body renders byte-identical from <main>.
                # Its HEAD does not - the shell lacks the W2.5
                # SSI_CANONICAL_LITERALS block the committed pages carry on 39
                # of 39, so without this test a --write would drop it silently
                # on every fleet. The head classes are reserved to the flag
                # officer (FO-060/FO-061).
                if ("SSI_CANONICAL_LITERALS" in current
                        and "SSI_CANONICAL_LITERALS" not in html):
                    regressions.append("SSI_CANONICAL_LITERALS block dropped")
                # ADDED 14 Dec 2026 under FO-063 (phase 2a). The template now
                # renders the W2.5 block from the fleet's config, but the
                # VALUES in it are still written onto the committed page by
                # refresh_country_counts.py / ssi_refresh_canonical_figures.py.
                # Until those writers are retargeted at the config, a --write
                # must never replace the page's values with the config's
                # snapshot: refuse unless the two blocks are identical.
                _lit = re.compile(r"<!-- W2\.5 SSI_CANONICAL_LITERALS -->.*?</script>", re.S)
                _c, _h = _lit.search(current), _lit.search(html)
                if _c and _h and _c.group(0) != _h.group(0):
                    regressions.append("SSI_CANONICAL_LITERALS values differ from the "
                                       "committed page (bring the config to the page first)")
                if regressions:
                    print(f"  ✗ {slug}/{page} REFUSED — rebuild would regress: "
                          + "; ".join(regressions))
                    errors += 1
                    continue

            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(html)
            written += 1
            print(f"  ✓ {slug}/{page} written ({len(html)} bytes)")

    print()
    if args.check:
        print(f"Validated {len(countries)} configs, {errors} errors")
    elif args.diff:
        print(f"Diff mode: {len(countries)} countries × {len(pages)} pages compared")
    else:
        print(f"Wrote {written} files, {errors} errors")
    return 0 if errors == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
