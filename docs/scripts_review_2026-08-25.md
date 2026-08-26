# `scripts/*.py` review — 2026-08-25

First review of the project's largest never-reviewed surface, and the **pilot** for the
multi-axis lens process (`docs/review_process.md`). One lens run: `review-claims`.
Branch `review/study1-scripts-diagnostics` (base `aac943c`), `main` at `7e09b04`.

## 0. Summary

18 files, 4,241 lines, **zero test coverage**, outside CI's `mypy src tests`, outside the
mutation harness's `src/gcpsig` root, outside every review branch built before this one.

The lens returned 8 findings — 1 CRITICAL, 3 HIGH, 3 MEDIUM, 1 LOW — plus a cut list of
**nine claims verified true**, which is worth as much as the findings for the next reader.

The critical one: **the harness `docs/amendments.md` names as the sole basis for the
2026-08-19 origin-restart amendment stopped measuring anything hours after it ran**, and has
been printing a hard-coded conclusion its own table contradicts ever since.

Three findings are against code whose output a binding document already cites. One is against
a registry entry written the previous day — by the same process that is now auditing it.

## 1. Tier 0 — blocking

### 1.1 The origin-defect harness compared the fix against itself [V] — FIXED

`scripts/study1_subpath_origin_defect.py` exists to demonstrate the pre-amendment defect. Its
"current" arm called `gcpsig.paths.features.subpath_expected_signature` **live**. That
function was changed to restart at the origin on 2026-08-19 — by the amendment this script is
the recorded basis for. From that moment both arms called identical code.

Reproduced before the fix: `subpath_expected_signature` and the script's
`fixed_subpath_expected_signature` were **byte-identical at every τ ∈ {2,3,5,15,60}**. The
`invariance` mode printed `4.04e+02` in the "current" column where
`docs/phase6_diagnostics.md` (2026-08-19) records `2.8×10⁻¹⁶`, kept a hard-coded `incr = τ−1`
column that no longer described the live construction, and then printed

> A translation-invariant signature cannot see the value that only sets the sub-path's
> origin, so the current construction is EXACTLY invariant to it.

directly beneath a table showing `4.04e+02`. The `lag` and `power` modes were affected
identically — both arms of every paired comparison ran the same feature map, so the recorded
lag-2 contrast `p = 0.7901 → 0.0005` could not be re-derived either.

**Fixed** by inlining and freezing `current_subpath_expected_signature`, the same treatment
`study1_phase5_instrument_comparison.py::build_subpaths` was given on 2026-08-25, and adding
an explicit `_patch_current()` so the `power` mode's "current" arm no longer inherits whatever
the library happens to import.

**Verification that the fix is right, not merely different:** the harness now reproduces the
recorded table *exactly* —

| τ_s | recorded | now | recorded (fixed) | now (fixed) |
|---|---|---|---|---|
| 2 | 3.3×10⁻¹⁶ | 3.33e-16 | 3.8×10² | 3.820e+02 |
| 3 | 2.8×10⁻¹⁶ | 2.78e-16 | 4.0×10² | 4.039e+02 |
| 5 | 3.6×10⁻¹⁵ | 3.55e-15 | 4.5×10² | 4.534e+02 |
| 15 | 2.8×10⁻¹⁴ | 2.84e-14 | 1.4×10³ | 1.365e+03 |
| 60 | 8.0×10⁻¹³ | 7.96e-13 | 8.5×10³ | 8.483e+03 |

## 2. Tier 1 — substantive

| # | Defect | Status | Authority |
|---|---|---|---|
| 2.1 | `study2_l2_sample_validation.py` calls `derive_bin_status` without `slice_file_present`, required since `8b1b0f2` (2026-08-08). `STREAM_ORDER` puts `events` first, so it survives one loop iteration and raises `ValueError`. The script's documented `Usage::` cannot produce the numbers `docs/study2_l2_diagnostics.md` attributes to it. | **open** [V] | `binning/index.py:552`; `bin_manifest.derive_bin_status` |
| 2.2 | `make_init_lazy.py --verify` claims to compare exports "against HEAD" / "the *pre-rewrite* tree". It compares the tree to itself — the only `HEAD` in the file is the help string. Falsified with a probe package whose `alpha` resolves to `beta`: reports "2 exports resolve identically", exits 0. **18 of 23 `__init__.py` under `src/gcpsig/` were rewritten by this tool, and this is the only stated check on the transform.** | **open** [V] | `make_init_lazy.py:20,149,172` |
| 2.3 | Two scripts' documented `Usage::` invocations abort with `ProtocolViolationError`: the `B ≥ 10,000` floor landed `9ed5540` (2026-07-29), after both ran at B = 200 and B = 1,000. Their sub-floor numbers are recorded at `phase6_diagnostics.md:962` and `:681-683`. The remedy exists — `study1_level_share_directional.py` passes `exploratory_reason` — and the guard's design point is that sub-floor runs stay *visible*; these are the project's own, unmarked. | **open** [V] | `mmd/permutation.py`; `phase6_diagnostics.md:962` |
| 2.4 | `commitment_registry.yaml`'s `s1-path-lift-single-implementation` said "**every** construction of a §5.1 path routes through it", unqualified. Three lifts outside `lift_to_path` exist in non-test code, all in `scripts/`. Written 2026-08-25; false when committed. | **FIXED** [V] | `grep -rn "lead_lag(time_augment" src/ scripts/` |
| 2.5 | `study1_phase5_instrument_comparison.py` discloses one frozen pre-amendment lift but contains **two**; the second (line 246, whole-window per-egg) produced `C1_whole` in `phase5_diagnostics.md:488`. The frozen rationale plausibly covers it — the file's own standard is to say so. | **open** [A] | `phase5_diagnostics.md:488` |

## 3. Tier 2 — completeness

| # | Gap | Status |
|---|---|---|
| 3.1 | `study2_geometric_grid_measurement.py:11-12` names `uniform_lattice()` as **both** the geometric 80-point grid and the uniform 250-point grid — self-contradictory, and the first half is false (`default_lattice() == geometric_lattice(80)`). `amendments.md:159` and the script's own line 142 are right. | open [V] |
| 3.2 | `study1_subpath_signature_exploration.py:5` cites `event_set_calibration._subpath_mean_signature`, which does not exist — renamed to `paths.features.subpath_expected_signature`. | open [M] |

## 3b. Generic pass — `/code-review max`, 15 findings, all adjudicated `[V]`

Ran after the claim lens, briefed to skip what the lens already found and pointed at the
boundary/invariant class no lens covers. Its ten parallel finder agents were killed by a
session limit and never reported; **all 15 findings are the orchestrator's own passes.** It
also ran `mypy --strict` on `scripts/` for the first time (15 errors, two load-bearing).

**Every one of the 15 was independently re-verified and confirmed. Error rate 0%.**

### Tier 0 — blocking

**3b.1 Two harnesses seed from `hash(cell.label)`, which Python salts per process.**
`study1_level_share_directional.py:109` and `study1_xor_ablation_subpath_reverification.py:91`
build `SeedSequence([cell.seed, hash(cell.label) & 0xFFFFFFFF, sim_index])`. Measured across
three interpreters: **4073632705 / 3444751376 / 370299166**. `PYTHONHASHSEED` is pinned
nowhere in the repo. So `--seed` does not determine the draws.

`pre_registration.md:717` sets the locked §7.6 **directional cut — level-5 ≳ 0.45 ∧ level-2
≲ 0.10** — from the first script's output. A binding pre-registered threshold currently rests
on a measurement that cannot be re-derived from its stated seed. This also violates CLAUDE.md's
"One reproducibility seed … all randomness flows through it".

Second-order, on spawn/forkserver (macOS, Windows, Python 3.14 on Linux): each pool worker
salts independently, so replicates of one cell are seeded from different streams *within* a
run, breaking the paired design the xor-ablation script exists to measure.

**Fixing it changes the numbers**, so the §7.6 directional cut must be re-measured. The
pre-registration already flags that arm for re-measurement on precision grounds (15 replicates
against the correlational arm's 200); the two now bundle.

### Tier 1 — substantive

| # | Defect | Authority |
|---|---|---|
| 3b.2 | `level_share` degenerate replicates pooled into the §7.6 median. `test_b.py:380-387` returns all-zero shares when `obs_total <= 0`, commenting "only hit under H₀" — an assumption the caller must not violate. `study1_level_share_directional.py:131` reads it unconditionally, `:152` medians, and never counts degenerates. At weak cells a majority can be degenerate, giving a "profile" of zeros — which is what §7.6 concludes ("level-1 share ≈ 0"). | `supervised/test_b.py:380` |
| 3b.3 | `verify_gpw_raster.py` computes a SHA-256 and never compares it. Checks accept **any** raster with EPSG:4326, 8640×4320, float32, 2.5-arcmin and a global sum in `[6.5e9, 8.0e9]` — which admits the GPW 2010 (6.9e9) and 2020 (7.8e9) rasters. The one discriminating datum is computed and discarded; the digest is already in the provenance doc. **The two lenses disagreed here and both were right on their own question:** the docstring is literally accurate ("Exits 0 iff every check passes", SHA not listed among them), so the claim lens correctly found no false claim; the capability defect is real regardless. | `verify_gpw_raster.py:96`; provenance doc line 29 |
| 3b.4 | Phase-5 type-I column draws event and baseline independently from the **same** null pool. Expected **6 of 30** event rows are byte-identical duplicates of baseline rows, straddling the observed split while permutations may co-locate them — so `obs` is biased low and the recorded type-I rates understate. | `study1_phase5_instrument_comparison.py:487` |
| 3b.5 | `knee()` returns `FLOORS[-1]` when **no** floor passes, and `main()` prints it as though it did — a failure reported as a pass, on the recorded provenance for the locked `MIN_PERIODS = 12`. Also returns the first passing floor, not the first sustained one. | `study2_min_periods_calibration.py:169` |
| 3b.6 | Tier-1 k-floor is `.min()` over a boolean mask — the smallest k passing *anywhere*, not the smallest above which the criterion holds; and it raises `ValueError` on empty. The sibling `study2_standardisation_calibration.py:102 _sustained_floor` does it correctly and returns `None`. | `study2_analytic_tier1_validation.py:98` |
| 3b.7 | `study1_event_set_calibration.py` writes a `result: null` sentinel on the phase5-floor skip path; the `path.exists()` resume guard then skips that stage **permanently**, including after the curve is recomputed and does find a crossing. Checkpoints are also written non-atomically (`path.write_text`) while resume trusts mere existence, so a kill mid-write leaves a truncated JSON that the next run treats as complete. `gcpsig.study2.gdelt.streaming.atomicio` already provides the pattern. | `:211`, `:106` |

### Tier 2

`_GEOM` populated in the parent with a pool created without `initializer` (`:531` vs the
correct `:380-381` in the same file) — works only under `fork`; the τ grid written twice
(`:530`, `:556`) while the printer indexes the worker's row positionally; `--seed` never
reaching `default_rng(7)` in `study2_geometric_grid_measurement.py`; the `lag` mode drawing
its null from Binomial and its alternative from Gaussian-MA, so any rejection is not
attributable to lag structure alone; `make_init_lazy._verify` raising `NameError` for any
importer (`importlib` imported only under `__main__`); and six Study-2 scripts defaulting
`--seed` to a literal while all five Study-1 scripts use `RNG_SEED`.

## 3c. Disposition — all 23 findings closed 2026-08-27

Every finding from both lenses is now fixed or disclosed. Commits `60a461e`, `4cc53e8`,
`44f6843`, `ca8f449` and this one.

**Fixed (14).** The origin-defect harness comparing the fix against itself; the registry's
unqualified "every construction"; `hash(label)` seeding in two harnesses; all-zero shares
medianed into the §7.6 cut and again in `_median_shares`; `--verify` comparing the tree to
itself; `importlib` scoped under `__main__`; `knee()` reporting a failure as a pass; the
Tier-1 k-floor taking the first pass rather than the sustained one; the GPW SHA computed and
discarded; type-I duplicate rows; `derive_bin_status` missing `slice_file_present`; two
B-floor aborts; non-atomic checkpoints plus a permanently-skipping sentinel; `_GEOM`
fork-dependence and the twice-written τ grid; `--seed` not reaching the permutation RNG; two
dangling or self-contradictory doc references.

**Disclosed rather than changed (3), each because changing it would stop a harness
reproducing a recorded table:**

* the `lag` mode's null drawn from `BinomialNullGenerator` against a Gaussian-MA
  alternative — the recorded reading is the arm-to-arm contrast at a **common** null, which
  a shared mismatch cannot manufacture, and lag-2-current does not reject (p = 0.7901),
  which is what a mismatch-driven rejection would have to;
* the second frozen pre-amendment lift in the phase5 harness, which produced the recorded
  `C1_whole`;
* six Study-2 `--seed` defaults pinned to literals rather than `RNG_SEED`, each the value
  its recorded calibration ran under.

**Two fixes were designed to preserve reproduction rather than merely be correct:** the
`--seed` threading in the grid measurement uses `seed + 7`, so the default reproduces
`default_rng(7)` byte-for-byte while the flag now works; and `knee()` reproduces the
recorded knee = 8.

### One item this round opened and did not close

With the heterogeneity sweep runnable again it no longer reproduces the 2026-07-29 claim
"every MMD² came out positive" — two negatives at f = 0.125 where the record shows +1.68e3.
Status: **unmeasured**, not refuted (`docs/phase6_diagnostics.md` 2026-08-25 third entry).
That entry's conclusion is defended by a variance argument this does not overturn, and the
comparison is not like-for-like.

This is the **third** recorded conclusion whose harness was amended underneath it, after the
route-(c) Phase-5 primary and the lag table. The 2026-08-19 §5.1 amendment moved a
construction that at least three dated measurements depend on, and none was re-run at the
time. That is the pattern worth carrying forward, not the individual items.

**Closed 2026-08-27, as a disclosure rule** (`tests/audit/test_measurement_cascade.py`;
amendment 2026-08-27). Every entry from 2026-08-19 on now carries a `**Measurements
affected:**` field with a per-measurement disposition, and any dated diagnostics entry cited
*anywhere* in an amendment must appear in it — prose is where this failure hid. `unmeasured`
is an accepted verdict, so the rule cannot pressure an author into claiming `unaffected`.

Two things this closure is not. It does **not** check that the list is complete — that is the
analysis, and both mechanical discovery routes were rejected, import closure because it would
have missed the sharpest case (the Phase-5 harness inlines its own lift rather than importing
it). And it would **not** have caught the 2026-08-19 error, which would have been written as
`unaffected`; what it changes is that the claim sits in a field a reviewer walks. The three
items themselves stay open at their honest status: two `unmeasured`, one disclosed.

Backfilling also surfaced the entry's sharpest sentence, which nobody had read against the
change it sits in: *"the Phase-5 question is answered 'no' there and **is independent of this
entry**"*. Route (c) **is** the amended construction. A false discharge, same shape as the
2026-07-08 document failure that motivated the other gate — the work was booked as not needing
doing, which is what stops anyone looking again.

## 4. What this round got wrong





Per `docs/review_process.md` §6. Baseline to beat: 13% wrong findings on the generic pass.

**Measured: 0 of 23 findings wrong.** Baseline from the `paths/` round was 2 of 15 = 13%.

Claim lens: 8 findings, 4 re-run independently, all held; 4 carried on the agent's evidence.
Generic pass: 15 findings, **all 15 independently re-verified, all confirmed**.

Two caveats that stop this being a clean win for the process. First, the generic pass was
briefed with everything the claim lens had already found and everything already fixed — a
reviewer told where not to look has an easier job than the `paths/` reviewer had. Second, one
finding (3b.3) is a genuine disagreement between the two lenses rather than an error by
either: they answered different questions about the same code, and both answers were right.
That is an argument for running both, not for scoring one.

The `paths/` round's 13% both came from proposing a change without checking dependents. The
`Dependents checked:` field introduced afterwards was carried by the claim lens; the generic
pass proposed fixes without it and still scored 0, so the field is not yet demonstrated to be
what made the difference.

One process note the lens raised about its own brief: it read governance documents from the
`main` checkout, where they are simply present, so the `git show <sha>:` discipline was
provenance rather than necessity on this assignment. That framing assumed the branch workflow
and should be conditioned on it.

## 5. What the lens found that a diff review could not

The four highest-severity findings are all **claims made true at one date and falsified later
by a change elsewhere** — three of them by amendments this project itself made:

- 1.1 falsified by the 2026-08-19 amendment the script is the basis for.
- 2.1 falsified by the 2026-08-08 missing-vs-empty fix.
- 2.3 falsified by the 2026-07-29 permutation floor.
- 2.4 false on the day it was written.

None is visible in a diff, because none of them changed. That is the argument for this lens,
and the pilot's actual result.

## 6. Scope

`scripts/prepare_review_branch.py` is **excluded** — it contains the secret-detection regex
and trips its own scanner. It needs a round of its own; that is a real gap, not a finding
about it. `scripts/mutation/`, `scripts/hpc/` and `scripts/diagnostics/` are separate
surfaces, unreviewed.

The cut list — nine claims **verified true**, including the `R_L1(τ_s = 2) ≡ M_b` identity
(`4.441e-16`), the `level_share` permutation-independence argument (shares bit-identical at
B = 100/1,000/5,000 while p moved 0.1683 → 0.0994), and the `PureLagInterEggGenerator`
contemporaneous-null claim — is in `.review-wip/` and is the cheapest way for the next reader
to avoid redoing that work.
