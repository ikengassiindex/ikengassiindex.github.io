"""_ssi_method_b — ONE home for Method B's two functions.

    from _ssi_method_b import percentile, method_b

    percentile(sorted_values, q)   q in [0, 1]; input must ALREADY be sorted
    method_b(x, p5, p95)           soft_clip((x - p5) / (p95 - p5)), or None

WHY THIS FILE EXISTS — E421, E428
---------------------------------
Measured 17 October over every script in this repository: `method_b` was
defined in **three** bodies across 10 files and `percentile` in **seven**
across 17. The estate's own documents call Method B "the" normaliser.

The three `method_b` bodies are BEHAVIOURALLY IDENTICAL and it was proved
rather than assumed: two call `engine.soft_clip` and one inlines
`max(0.0, min(1.0, ...))`, and `engine.soft_clip` IS `max(lo, min(hi, x))` with
lo=0.0, hi=1.0. Compared over 300,000 random (x, P5, P95) triples — including
spans of exactly 0, 1e-14 and 1e-6 — plus five None/degenerate edge cases:
**zero bit-level differences.**

Five of the seven `percentile` bodies share one contract, q in [0, 1] over a
pre-sorted sequence, and differ only in parameter names and tuple unpacking.
Compared over 200,000 random (array, q) pairs: **zero bit-level differences.**
Those are the ones this module replaces.

TWO OTHER CONTRACTS EXIST AND THIS MODULE DOES NOT ABSORB THEM
--------------------------------------------------------------
They are not variants, they are different functions wearing the same name, and
folding them in would be the defect rather than the fix:

  * `build_hungary_ssi.py`, `build_slovakia_ssi.py` — `percentile(arr, p)` with
    **p in 0..100**, returning **0** on empty rather than None.
  * `remediate_cross_border.py` — `percentile(values, p)` with **p in 0..100**
    which **sorts internally**.
  * `ssi_probe_poland_C_feasibility.py` — this module's contract but with **no
    empty guard**, so it raises IndexError where this returns None.

**`percentile(sv, 0.05)` under an 0..100 contract asks for the 0.05th
percentile, which is the minimum.** The hazard is silent and it is one import
away. The recommendation recorded with this module is to rename those three
`percentile_pct` so the contract is in the name; it is not done here, because
renaming a function in a builder is a change to a build path and earns its own
landing.

THE E421 GUARD IS TIGHTENED HERE — AND WHAT WK SAID IS QUOTED, NOT DELETED
---------------------------------------------------------------------------
`WK` created this module and declined to tighten the guard in the same
landing. Its reason is kept verbatim, because it is the reason this repair is
cheap:

> **WHY THE E421 GUARD IS NOT TIGHTENED HERE.** `method_b`'s guard is an exact
> comparison, `p95 <= p5`, and `E421` measured that a mathematically constant
> series reallocated by its own denominator leaves a span of **1.4e-14** — so
> the guard stays silent and Method B normalises rounding error into a full
> 0..1 range. Tightening it would change behaviour, and this landing's whole
> acceptance test is that it changes **nothing**. [...] What this module buys
> is that when the guard IS tightened, it is tightened **once** instead of ten
> times — which is the whole reason the consolidation came before the repair.

It is now tightened once. The guard has a second limb, `span <=
REL_SPAN_FLOOR * max(|P5|, |P95|)`, and **the floor was measured, not
chosen**: every `[P5, P95]` pair this estate has ever published lives in its
own manifest's append-only `meta.metric_derivations[].anchors`, and all **414
of them across 39 of 39 fleets** were read.

  * smallest **relative** span among the 414: **7.405352e-02** — luxembourg's
    `I3`, span 2.0627 over a scale of 27.8542. Not one pair is anywhere near
    arithmetic noise.
  * `REL_SPAN_FLOOR = 1e-9` therefore sits **7.4e7 times below** the smallest
    legitimate span and **4.5e6 times above** double-precision machine
    epsilon. Both margins are measurements, and the acceptance test is still
    that **nothing published moves**: 0 of 414 pairs, and 0 of the 254 live
    ones, are refused by the new limb.
  * `E421`'s own case is refused: new-zealand's 29 EDBs reallocated by their
    own customer denominator give a relative span of **1.4e-16**, one unit in
    the last place, which the old guard passed and this one refuses.

**WHAT THIS GUARD IS NOT.** It refuses a span indistinguishable from zero in
double precision. It does **not** refuse a series that is real but
tie-dominated — 29 units at 3 distinct values with a genuine span would pass —
and that remains `D-23`'s limb, counted on the artefact's own **published
strings** by `check_method_b_population.py`. The two are complementary and
neither replaces the other.

**THE ONE RESIDUE, DECLARED.** A relative test cannot see a pair that straddles
zero at a magnitude below any published precision. No such pair exists here and
it was measured rather than assumed: of the 414, **0 straddle zero, 0 have a
negative endpoint, and the smallest scale is 0.017**. If a metric is ever
published that is centred on zero, this limb is blind to it and the floor must
be re-derived.
"""
from __future__ import annotations

__all__ = ["percentile", "method_b", "PERCENTILE_CONTRACT",
           "METHOD_B_CONTRACT", "REL_SPAN_FLOOR", "span_is_degenerate",
           "REL_VARIANCE_FLOOR", "variance_is_degenerate"]

PERCENTILE_CONTRACT = "q in [0, 1]; input ALREADY sorted; None on empty"
METHOD_B_CONTRACT = ("soft_clip((x - p5) / (p95 - p5)); None when the span is not\n                     positive OR is within REL_SPAN_FLOOR of zero relatively")

# E448. The floor at which a span stops being a span and becomes arithmetic
# noise, expressed RELATIVE to the pair's own magnitude because the metrics
# are in minutes, GWh, EUR and ratios and no absolute figure could serve all
# four. Measured against all 414 published [P5, P95] anchor pairs: the
# smallest legitimate relative span is 7.405352e-02, so this floor is 7.4e7
# times below it, and it is 4.5e6 times above machine epsilon. See the
# module docstring for the measurement and for the residue it declares.
REL_SPAN_FLOOR = 1e-9

# E454. THE SAME QUESTION AS REL_SPAN_FLOOR's, ASKED OF A VARIANCE INSTEAD OF A
# SPAN, and it lives here for the reason E428 gave: one answer to "is this
# series distinguishable from constant in double precision" rather than one per
# caller. The hash-affinity detectors in ssi_derive_component_V.py and
# ssi_derive_component_T.py guard on `vv <= 0`, which E421 proved is not a
# guard; this is their second limb.
#
# MEASURED, not chosen, over every series those two detectors actually read -
# V_socio and the three `transition` sub-metrics, across 39 of 39 fleets:
#   smallest LEGITIMATE relative variance   2.882e-03  (austria V_socio)
#   largest  DEGENERATE  relative variance  1.446e-27  (netherlands DER_ratio)
# 1e-15 sits 2.9e12 below the first and 6.9e11 above the second - the two
# margins within one order of magnitude of each other, which is where a floor
# between two measured populations belongs.
REL_VARIANCE_FLOOR = 1e-15


def span_is_degenerate(p5, p95):
    """True when [p5, p95] cannot carry a Method B normalisation.

    E456. THIS IS method_b's OWN GUARD, LIFTED OUT SO THAT IT HAS ONE BODY.
    Sixteen call sites across the estate re-implemented it as `p95 <= p5` -
    the comparison E448 withdrew - each one a CALLER-SIDE pre-check that
    refuses a run before reaching the normaliser. Each was correct about the
    first limb and silent about the second, so a series method_b refuses was
    let through to be refused one layer down, more quietly.

    `method_b` calls this, so there is no second opinion anywhere: if this
    returns True the normaliser returns None, by construction rather than by
    agreement.
    """
    if p5 is None or p95 is None:
        return True
    span = p95 - p5
    if span <= 0:
        return True
    # E448's second limb. `span <= 0` is an exact comparison on computed
    # floats, which E421 proved is not a guard: a mathematically constant
    # series leaves a span of one ULP and sails through it. THE SPAN MUST BE
    # LARGE RELATIVE TO ITS OWN MAGNITUDE, not merely positive.
    return span <= REL_SPAN_FLOOR * max(abs(p5), abs(p95))


def variance_is_degenerate(values, variance=None):
    """True when `values` is not distinguishable from a constant series.

    `variance` is the caller's own already-computed SUM of squared deviations,
    passed in so this never recomputes an arithmetic the caller has already
    done differently. It is scaled by n and by the series' own magnitude,
    because a variance is in the square of the unit and these detectors read
    ratios, indices and minutes.

    THE FIRST LIMB IS KEPT AND RUNS FIRST: a variance of exactly zero, or a
    series too short to have one, is degenerate by arithmetic rather than by
    tolerance. The second limb is E454's, and it is the one E421 showed a
    guard of this shape needs.
    """
    n = len(values)
    if n < 2:
        return True
    if variance is None:
        m = sum(values) / n
        variance = sum((x - m) ** 2 for x in values)
    if variance <= 0:
        return True
    scale = max(abs(x) for x in values) or 1.0
    return variance <= REL_VARIANCE_FLOOR * n * scale * scale


def percentile(sorted_values, q):
    """Linear-interpolated quantile of an ALREADY SORTED sequence.

    `q` is a fraction in [0, 1], NOT a percentage. Returns None on empty.
    The index is `q * (n - 1)`, which is why a small n puts P5 and P95 nowhere
    near the observed extremes — see D-23 and E403.
    """
    if not sorted_values:
        return None
    i = q * (len(sorted_values) - 1)
    lo = int(i)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (i - lo)


def method_b(x, p5, p95):
    """Method B's normalisation, clipped into [0, 1], or None.

    N(x) = soft_clip((x - P5) / (P95 - P5)), over THAT COUNTRY'S OWN fleet.
    Returns None when either percentile is missing, when the span is not
    positive, or when the span is within `REL_SPAN_FLOOR` of zero relative to
    the pair's own magnitude (`E448`): a within-fleet constant has no
    percentile, which is the Class D finding, and a series that is constant in
    arithmetic but not in floating point has none either, which is `E421`.

    The clip is written out rather than imported from
    `pipeline.scoring.engine.soft_clip` for one reason: this module must be
    importable by a script that does not put the repository root on sys.path,
    and nine of the ten call sites it replaces did their own clip anyway. It is
    the SAME arithmetic — engine.soft_clip is `max(lo, min(hi, x))` — and that
    equivalence is asserted by this module's own test and by the measurement in
    the docstring above. **If engine.soft_clip ever stops being max/min, this
    function is wrong and the assertion in
    check_method_b_single_definition.py is what will say so.**
    """
    # E456: the guard is span_is_degenerate's, and it has ONE body. The two
    # limbs and the reason they are two are documented there.
    if span_is_degenerate(p5, p95):
        return None
    return max(0.0, min(1.0, (x - p5) / (p95 - p5)))
