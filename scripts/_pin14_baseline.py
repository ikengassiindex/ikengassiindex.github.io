#!/usr/bin/env python3
"""The ratchet both Pin 14 gates answer to. One reader, so the format cannot drift.

WHY A RATCHET AND NOT A THRESHOLD
    Both Pin 14 gates run in preflight -- D#58 and D#59 -- and both end
    `return 0` unconditionally. They have never been able to fail. Between them
    they report 28 published field targets written from a name hash, up to
    91.2 % name-hash reproduction on a published field, and 2,338 records
    carrying a non-numeric value in their `modifiers` block. All of that passes
    as green today.

    A threshold would need a number, and a number needs a ruling under Pin 14
    itself. A RATCHET needs no ruling: today's measurement is the ceiling, and
    the gate fires only if the estate gets worse. It is the pattern
    land_check_citations already uses with doctrine/CITATION_BASELINE.txt --
    eleven citations that could not be fixed by refusing a landing, recorded so
    the set can only shrink.

    So the baseline is HAND-MAINTAINED, deliberately. There is no
    --write-baseline flag, because a flag that rewrites the ceiling is a flag
    that silences the gate. Lowering it is an edit that shows in a diff and
    travels in a landing.

THE VERDICT, IN TWO HALVES
    A key whose measured value EXCEEDS its baseline is a regression: more
    fabrication reached the published surface than did when the line was
    written.

    A key with NO baseline line is also a regression, and it is the half that
    matters most: it is how a new fabricator file, or a newly fabricated field,
    announces itself. A gate that only compared known keys would pass the first
    time somebody added a twenty-ninth.
"""
from __future__ import annotations
import os
import pathlib
import re

REPO = pathlib.Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASELINE = REPO / "doctrine" / "PIN14_BASELINE.txt"
# FO-038 / FO-040. The populations, the not-ratcheted keys and the population
# declarations live in a SIBLING file, so the ceiling file keeps the line shape
# eight published blocks parse. See its header.
CONTRACT = REPO / "doctrine" / "PIN14_CONTRACT.txt"


# ── FO-038 and FO-040, 6 December 2026 ────────────────────────────────────
# Three companion line forms, in doctrine/PIN14_CONTRACT.txt beside the
# ceilings. Each names its gate with a SUFFIX, and load() -- which returns
# ceilings only -- skips every suffixed gate explicitly, so a companion line
# placed in the baseline by mistake can never be read as a ceiling.
#
#   <gate>.present  <key>  <integer>
#       FO-040. The key's POPULATION -- the sweep's `present` -- recorded
#       beside its ceiling, in the same landing and at the same commit. A
#       change in it is declared in the landing that causes it.
#
#   <gate>.not_ratcheted  <key>
#       FO-038. The key is still measured and printed, with its coincidence
#       floor beside it, and it can never fail the gate. It OVERRIDES a
#       ceiling line for the same key, which is then a record and is never
#       compared; verdict() says so on every run.
#
#   <gate>.declared_population  <key> | <from> -> <to> | <YYYY-MM-DD> | <reason>
#       FO-040. The declaration, in the shape allowed_regressions uses: a
#       reason and a date. The stored <gate>.present line then rolls forward
#       to <to> in the same landing, and the declaration may then go.
#
# There is still no --write-baseline flag, for the reason in the header.
SUFFIX_PRESENT = ".present"
SUFFIX_NOT_RATCHETED = ".not_ratcheted"
SUFFIX_DECLARED = ".declared_population"
_SUFFIXES = (SUFFIX_PRESENT, SUFFIX_NOT_RATCHETED, SUFFIX_DECLARED)
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _lines(path=None, default=None):
    p = pathlib.Path(path) if path else (default or BASELINE)
    if not p.is_file():
        return
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.split("#")[0].strip()
        if line:
            yield line.split()


def _suffixed(parts):
    return bool(parts) and parts[0].endswith(_SUFFIXES)


def load(path=None):
    """{gate: {key: int}} -- the CEILINGS. Absent file -> empty."""
    out = {}
    for parts in _lines(path):
        if _suffixed(parts) or len(parts) < 3:
            continue
        gate, key, value = parts[0], " ".join(parts[1:-1]), parts[-1]
        try:
            out.setdefault(gate, {})[key] = int(value)
        except ValueError:
            continue
    return out


def load_present(path=None):
    """{gate: {key: int}} -- the population recorded beside each ceiling (FO-040)."""
    out = {}
    for parts in _lines(path, CONTRACT):
        if len(parts) < 3 or not parts[0].endswith(SUFFIX_PRESENT):
            continue
        try:
            n = int(parts[-1])
        except ValueError:
            continue
        out.setdefault(parts[0][:-len(SUFFIX_PRESENT)], {})[" ".join(parts[1:-1])] = n
    return out


def load_not_ratcheted(path=None):
    """{gate: set(key)} -- keys measured and reported, never ratcheted (FO-038)."""
    out = {}
    for parts in _lines(path, CONTRACT):
        if len(parts) >= 2 and parts[0].endswith(SUFFIX_NOT_RATCHETED):
            out.setdefault(parts[0][:-len(SUFFIX_NOT_RATCHETED)], set()).add(
                " ".join(parts[1:]))
    return out


def load_declarations(path=None):
    """{gate: {key: [(from, to, date, reason)]}} -- FO-040 declarations.

    A malformed declaration comes back with from/to None, so verdict() can
    refuse it by name rather than ignore it."""
    out = {}
    for parts in _lines(path, CONTRACT):
        if len(parts) < 2 or not parts[0].endswith(SUFFIX_DECLARED):
            continue
        cells = [c.strip() for c in " ".join(parts[1:]).split("|")]
        frm = to = None
        if len(cells) > 1 and "->" in cells[1]:
            x, y = cells[1].split("->", 1)
            try:
                frm = int(x.strip().replace(",", ""))
                to = int(y.strip().replace(",", ""))
            except ValueError:
                frm = to = None
        date = cells[2] if len(cells) > 2 else ""
        reason = cells[3] if len(cells) > 3 else ""
        out.setdefault(parts[0][:-len(SUFFIX_DECLARED)], {}).setdefault(
            cells[0], []).append((frm, to, date, reason))
    return out


def verdict(gate, measured, baseline=None, present=None, path=None, contract=None):
    """(rc, lines) for one gate. rc is 0 or 1; the lines explain either way.

    `present` is the gate's population per key, {key: int}, as the sweep
    measured it (FO-040). A caller that passes none gets the one-dimensional
    comparison this function always made, so every older caller is unchanged.
    The FO-038 and FO-040 lines are read from the CONTRACT file (`contract`,
    default doctrine/PIN14_CONTRACT.txt) even when `baseline` is passed as a
    dict, because they are the ratchet's contract and not ceilings.
    """
    base = (baseline if baseline is not None else load(path)).get(gate, {})
    unrat = load_not_ratcheted(contract).get(gate, set())
    stored_present = load_present(contract).get(gate, {})
    declared = load_declarations(contract).get(gate, {})
    lines = []
    if not base:
        lines.append("  ! no baseline for gate '%s' in %s" % (gate, BASELINE.name))
        lines.append("    A gate with no ceiling cannot ratchet. Record today's")
        lines.append("    figures there, in a landing, and this gate starts biting.")
        return 1, lines

    # FO-038. A key named NOT RATCHETED is measured and reported by its gate,
    # never compared here. A ceiling line for the same key is a record only.
    retained = sorted(k for k in unrat if k in base)
    measured = {k: v for k, v in measured.items() if k not in unrat}
    base = {k: v for k, v in base.items() if k not in unrat}

    worse, appeared, better = [], [], []
    for key in sorted(measured):
        now = measured[key]
        if key not in base:
            appeared.append((key, now))
        elif now > base[key]:
            worse.append((key, base[key], now))
        elif now < base[key]:
            better.append((key, base[key], now))

    gone = [k for k in sorted(base) if k not in measured]

    # FO-040. The comparison is two-dimensional when the caller supplies the
    # population. A fall in a key's value that comes with a change in its
    # population is NOT an improvement: it is POPULATION CHANGED, and it must
    # be declared in the landing that causes it.
    established, pop_undeclared, pop_declared, bad_decl = [], [], [], []
    if present is not None:
        for key in sorted(measured):
            if key not in present or key not in base:
                continue
            n = present[key]
            was = stored_present.get(key)
            if was is None:
                established.append((key, n))
                continue
            if n == was:
                continue
            decl = [d for d in declared.get(key, []) if d[0] == was and d[1] == n]
            good = [d for d in decl if _DATE.match(d[2] or "") and (d[3] or "").strip()]
            if good:
                pop_declared.append((key, was, n, good[0][2], good[0][3]))
            else:
                pop_undeclared.append((key, was, n))
                if decl:
                    bad_decl.append(key)
        moved = {k for k, _, _ in pop_undeclared} | {d[0] for d in pop_declared}
        better = [b for b in better if b[0] not in moved]
    for key, decls in sorted(declared.items()):
        for frm, to, date, reason in decls:
            if frm is None or to is None or not _DATE.match(date or "") \
                    or not (reason or "").strip():
                bad_decl.append(key)

    refuse = False
    for key, was, now in worse:
        lines.append("  ! %s rose from %s to %s" % (key, "{:,}".format(was),
                                                    "{:,}".format(now)))
    for key, now in appeared:
        lines.append("  ! %s is NEW (%s) and has no baseline line"
                     % (key, "{:,}".format(now)))
    if worse or appeared:
        lines.append("")
        lines.append("    REFUSING — the Pin 14 surface got larger. Either the")
        lines.append("    change is wrong, or it is right and the baseline moves")
        lines.append("    DOWN in the same landing with the reason recorded.")
        refuse = True
    if pop_undeclared:
        if worse or appeared:
            lines.append("")
        for key, was, now in pop_undeclared:
            v = measured[key]
            lines.append("  ! POPULATION CHANGED: %s present %s -> %s (value %s, ceiling %s)"
                         % (key, "{:,}".format(was), "{:,}".format(now),
                            "{:,}".format(v), "{:,}".format(base[key])))
        lines.append("")
        lines.append("    REFUSING — FO-040. A value measured over a different")
        lines.append("    population is not comparable with its ceiling, and a fall")
        lines.append("    that comes from a narrower population is not a repair.")
        lines.append("    Declare it in the landing that causes it, one line each:")
        for key, was, now in pop_undeclared:
            lines.append("      %s%s  %s | %d -> %d | YYYY-MM-DD | <reason>"
                         % (gate, SUFFIX_DECLARED, key, was, now))
        lines.append("    and roll the %s%s line forward to the new figure."
                     % (gate, SUFFIX_PRESENT))
        refuse = True
    for key in sorted(set(bad_decl)):
        lines.append("  ! a %s%s line for %s lacks a from -> to, a date or a reason"
                     % (gate, SUFFIX_DECLARED, key))
        refuse = True
    if refuse:
        return 1, lines

    lines.append("  ratchet holds: %d key%s at or under baseline"
                 % (len(measured), "" if len(measured) == 1 else "s"))
    if present is not None:
        held = len([k for k in measured if k in present and k in base]) \
            - len(established) - len(pop_declared)
        if held:
            lines.append("  and %d population%s unchanged (FO-040)"
                         % (held, "" if held == 1 else "s"))
    for key, was, now, date, reason in pop_declared:
        lines.append("  POPULATION CHANGED, DECLARED %s: %s present %s -> %s -- %s"
                     % (date, key, "{:,}".format(was), "{:,}".format(now), reason))
    if pop_declared:
        lines.append("    roll the %s%s lines forward to the new figures; a declared"
                     % (gate, SUFFIX_PRESENT))
        lines.append("    change is not an improvement and lowers no ceiling.")
    if established:
        lines.append("  present baseline established, no comparison this cycle:"
                     " %d key%s no %s%s line"
                     % (len(established), " carries" if len(established) == 1
                        else "s carry",
                        gate, SUFFIX_PRESENT))
        for key, n in established:
            lines.append("      %s%s  %s  %d" % (gate, SUFFIX_PRESENT, key, n))
        lines.append("    Record them in a landing; until then a change in these")
        lines.append("    populations cannot be seen (FO-040, cost accepted once).")
    if unrat:
        lines.append("  %d key%s NOT RATCHETED (FO-038), reported by the gate with"
                     " their floors: %s" % (len(unrat), "" if len(unrat) == 1 else "s",
                                            ", ".join(sorted(unrat))))
        if retained:
            lines.append("    their ceiling line%s in %s %s kept as a record and"
                         " NOT compared: %s" % (
                             "" if len(retained) == 1 else "s", BASELINE.name,
                             "is" if len(retained) == 1 else "are",
                             ", ".join(retained)))
    if better:
        lines.append("  and %d improved -- lower the baseline to lock it in:"
                     % len(better))
        for key, was, now in better[:12]:
            lines.append("      %-44s %s -> %s" % (key, "{:,}".format(was),
                                                   "{:,}".format(now)))
    if gone:
        lines.append("  %d baseline keys no longer measured (also an improvement,"
                     % len(gone))
        lines.append("  and the line can go): %s" % ", ".join(gone[:6]))
    return 0, lines
