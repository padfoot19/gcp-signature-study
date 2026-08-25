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

## 4. What this round got wrong

Per `docs/review_process.md` §6. Baseline to beat: 13% wrong findings on the generic pass.

**Nothing yet — but the sample is not yet complete.** Of 8 findings, 4 were adjudicated by
independent re-run (1.1, 2.2, 2.4, and 3.1's symbol check); all 4 held. The remaining 4 are
carried at `[V]`/`[A]` on the agent's evidence and have not been re-derived by the
orchestrator. **This section is not yet a measurement**, and saying so is the point of having
it — a review that reports 0% error before adjudicating everything is reporting its own
incompleteness as a result.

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
