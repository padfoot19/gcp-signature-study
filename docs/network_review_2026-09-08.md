# `network/` code-review round — 2026-09-08

**Surface:** `src/gcpsig/network/{__init__,matrix,statistics,phase5}.py` + `tests/network/`
(1,416 lines src+tests at round start, 2,478 at close).
**Base:** `9166295`. **Close:** the ten commits listed in §8.
**Instruments:** all eight lenses of the `review_process.md` roster, run **serially**, plus the
mutation harness. Every precondition fired — the first time all six precondition-gated lenses
have on one surface.

**Result: 55 findings, 3 E1.** §6.7 reconciled; `E1_SURFACE_CEILING` 34 → 33.

---

## 1. Why this surface, ahead of five larger ones

`network/` was 9th by size. It was scheduled first for a reason that was not about `network/`:
it was the cheapest surface that could settle `review-conformance`'s probation. That lens had
**never fired** in the project's history, and its trigger had just been changed (2026-09-08)
from a surface *count* to a surface *property*, because the count-based rule would have retired
it on `streaming/`, `l2/` and `clustering/` — which carry 0, 4 and 2 uncited method-shaped
functions between them.

**The scheduling paid.** Conformance fired, returned five findings including an E1, and stays.

## 2. Findings by instrument

| # | lens | findings | E1 | notable |
|---|---|---|---|---|
| 1 | `review-commitments` | 6 | 0 | §6.7 had **zero** registry entries of any status |
| 2 | `review-claims` | 8 | 0 | one was a defect in round 1's fix |
| 3 | `review-invariants` | 8 | 2 | primary verdict at its p-floor on null data |
| — | *(protocol decision)* | 1 amendment | — | §6.7 D² amended, user-approved |
| 4 | `review-seams` | 6 | 0 | round 3b's fix was worse than the defect at N = 65 |
| 5 | `review-reuse` | 5 of 17 | 0 | a naming bug impersonating a §7.5 calibration failure |
| 6 | `review-conformance` | 5 | 1 | **first firing ever** |
| — | mutation harness | 2 | 0 | 196 mutants, 112 killed, 57.7% |
| 7 | `review-test-vacuity` | 8 | 0 | 6 of 14 suspicions retracted under measurement |
| 8 | `review-linear` | 7 | 0 | none changes a reported number |

## 3. The three E1s

**E1-1 — coverage contamination of the spectral summaries (open, deferred to §9).**
`PR = N / (1 + (N−1)·(c·T)⁻¹)` on null data, exact to four significant figures. §6.7 fixes `N`
via the exact-active-egg-set preference and says nothing about `c`, so a coverage imbalance of
0.08 — **inside §4.5 criterion 5's own ±0.10** — drives the joint-RBF primary verdict to
`1/(B+1)` at N = 30 and N = 65 with both arms pure null. §4.5's tolerance is justified on the
§5.1 network average dividing by the pre-imputation `√N(t)`; Phase 5 never forms that average.
The 2026-09-02 §6.9.3 amendment made this exact observation and cascaded it into band power
only. **No cut moved.** Filed `s1-phase5-coverage-matching`; disclosure shipped as
`Phase5Result.event_coverage` / `baseline_coverage`; measured onset band 0.002–0.010 recorded as
§9's starting point.

**E1-2 — D²'s imputation artefact (closed by amendment).** `u_i(t) = −⟨z_i²⟩` at every imputed
second, and an archive gap is a whole missing second, so the same value lands on every egg at
once: a rank-1 common factor, which is what generator (iv) injects. §6.7 reads *M_b null + D²
present* as purely-nonlinear coupling, and M_b's off-diagonal mean is coverage-unbiased — so an
archive gap manufactured Outcome 8's nonlinear signature by itself. At a **1%** gap, one tenth
of the allowance, D² was already at its floor. Amended (`amendments.md` 2026-09-08, second
entry) to exclude unmeasured cells. Byte-identical at full coverage, which is what makes all
four prior D² measurements `unaffected` rather than merely argued to be.

**E1-3 — D²'s estimator convention (open).** §6.7 calls D² a cross-egg *correlation*. Under
missingness the implementation is available-case estimation with **marginal** denominators, so
it returns a correlation × the coverage: measured ratio `0.9498 / 0.8498 / 0.7000` at
`c = 0.95 / 0.85 / 0.70`, against a pairwise-complete estimator that is flat in `c`. Under the
**alternative**, two arms with identical true coupling and a 0.10 imbalance separate at
**5.6 sd**. §6.7 does not state the estimator. Filed `s1-phase5-d2-estimator-convention`; pinned
by a characterisation test and an `xfail(strict=True)`.

## 4. What the round got wrong

**Thirteen of the 55 findings were errors in this round's own fixes**, each caught by the next
lens in sequence. The two that matter most both *read* as correct:

- **A guard that could never fire.** The `build_kernel_matrices` key-collapse check compared
  `len(egg_ids)` against `len(set(per_egg_paths))` — but `egg_ids` keeps duplicates, so the two
  are equal exactly when the collapse happens. It was decoration. Caught only by writing the
  perturbation, not by reading the code.
- **A remedy worse than the defect.** Round 3b's D² fix excluded whole *seconds*. The archive's
  gaps are per-egg (cell coverage 0.9171 on the one real day, fully-measured seconds 0.7007
  against ∏ᵢcᵢ = 0.7057, and **zero** seconds lacking every egg), so retention is `cᴺ`: at
  N = 65 it kept **6 of 900 seconds** and returned `+0.0187` against `−0.000002` unfixed.

Others: a false disclosure (the shortfall flag echoed only on a count mismatch, so the result
object asserted *no shortfall was taken* when one was); a false claim in a record written the
same day (D² "gates no outcome" — `phase5_passed` demotes Outcomes 1/6/8); an overflow guard
unreachable because NumPy's warning preempts it under `filterwarnings=error`; an amendment field
with a blank line after its marker, read as empty by the extractor; a test asserting a bound
that sampling noise alone exceeded, with the residual pointing the *wrong way* for
contamination; four D² coverage tests **doubly** blind to the estimator bias (whole-second gaps
*and* a null generator); a fix made without the test its own lens had explicitly asked for; an
anti-vacuity pin that closed only half the coupling it named; and an arithmetic claim
contradicted by its own quoted measurement two sentences later.

**A labelling error, uncorrected in history:** commit subjects for rounds 1–4 say "round N/6".
The roster is eight lenses plus the mutation harness. Recorded rather than rewritten.

## 5. The generalisable rule this round produced

The `audit/` round's *measure the remedy, not just the defect* was necessary and **not
sufficient**. This round measured every remedy it shipped and still shipped two wrong ones, one
level apart, in the same way:

- Round 3 diagnosed the contamination under **shared** gaps and measured its fix there. Round 4
  found the fix collapses under **per-egg** gaps.
- Round 4 corrected it and measured on **null** data. Round 6 found the estimator distorts under
  the **alternative**.

Each correction repeated the structure of the error it corrected, and both times the
disconfirming evidence was already in the repository. **Ask the producer, not the defect** —
now `review_process.md` §3.

## 6. What no earlier instrument could have found

- **Conformance's finding was unreachable without naming the alternative convention** — and the
  project had already frozen that convention itself, for the other study
  (`gcp3_exploratory_design_notes.md`: "Frozen default: pairwise-complete estimation").
- **The mutation harness caught a fix made without a test**, which no reading lens had noticed
  because the code was *correct*; only its pin was missing.
- **The vacuity lens's retraction rate is its calibration:** 6 of 14 suspicions died under
  measurement, including three tolerance bands assumed to be chosen-to-pass that turned out to
  be real bounds.

## 7. Standing caveats

- The mutation survivor list is a **worklist, not a verdict**. Without a coverage map,
  `select_tests` falls back to the mirror test file; one reported survivor was killed on a
  direct run because its killing tests lived in the sibling file.
- Two protocol decisions remain **open by decision, not omission**: the spectral coverage
  tolerance and the D² estimator convention. Both filed `absent`, both pinned, both deferred to
  §9 — and both archive-gated as to whether real matched baselines can meet any tolerance chosen.

## 8. Commits

`9994dec` commitments · `cc50519` claims · `a897636` invariants · `c5e82ad` §6.7 D² amendment ·
`4408edf` seams · `8ddc7ab` reuse · `67570f4` conformance · `816fe62` mutation ·
`2caace9` vacuity · `c316eab` linear · plus this close.
