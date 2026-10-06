# `controls/runners/` review — 2026-09-24

The surface gates Phases 3–5 on the real archive: the Phase-6 controls, the §9 calibration and the
lock-in aggregator. It is 18,281 lines in six chunks, chunked along the import graph. The opening
entry, with the chunking and each chunk's lens preconditions, is in `docs/review_process.md`,
"OPEN: `controls/runners/`".

Findings carry `E-class · stake · reach` (`docs/review_process.md` §5a).

---

## Chunk 1 — `power_sweep` + `_verdict` (3,491 lines)

**Stake: `actual` is live.** The pre-registration names `power_sweep` in §9.1 as the c-selection
rule's implementation, and the §9 provisional pre-lock values run through it.

### Round 1 — commitments lens (at `34810b2`)

Eight findings: **3 E1 and 5 E2**. By stake, 4 are `verdict` (1 actual, 3 latent) and 4 are
`record` (all actual). Every finding was reproduced before disposition: K1 and K5 were replayed
on the recorded `results/study1_sec9_2026-08-24/selection.json`, the agent's aggregator probe was
re-run for K2, and the rest were checked by execution or against the text.

**The three E1s go to the owner, with evidence and options, before any edit**
(`docs/review_process.md`; memory rule "Protocol findings: consult the owner"). No protocol text
and no code on their path has been changed.

| # | finding | class | disposition |
|---|---|---|---|
| K1 | **§9.1 says Type-I must "remain below 0.05"; the code admits `≤ 0.05`** (`power_sweep.py:1817`, since `cc2354b`, 2026-05-13). The selected c = 0.5 sits at **exactly 0.0500**: 100 rejections in 2,000, and `0.05 == 100/2000` in float. Replayed on the record: `≤` selects **c = 0.5**, and `<` selects **c = 1.0**. The pre-registration disagrees with itself here: the rule says "below", and its own result block says c = 0.5 passes "a `≤ 0.05` gate by one rejection". Under the strict reading these all move: ρ\*, the §9.2 threshold, the §7.6 cuts derived at c = 0.5, and the §6.8(v) record (at c = 1, job 989811 read the clean O8 window as present, by a 0.3 % margin) | `E1 · verdict · actual` | **owner** |
| K2 | **The lock-in aggregator's §9.1, §9.2 and §6.8.3 gates read the legacy per-small-set sweep. The amended event-set calibration, which produced every provisional §9 value, has no route into lock-in.** Replayed: the legacy sweep alone gives lock-in permitted. Adding an event-set verdict whose §9.1 selection *failed* still permits it. A sweep configured at the amended point (ρ = 4.59×10⁻⁴, N = 30) is *refused*, because `PREREGISTERED_DEFAULTS` still pins the retired ρ = 0.1 and N = 5. `event_set_calibration` has no verdict writer, and its `CONTROL_ID` is absent from `KNOWN_CONTROL_IDS` | `E2 · verdict · latent` (no lock-in CLI exists) | **carried to chunk 2**, where the aggregator lives, with the verdict writer in `event_set_calibration` (chunk 4). Recorded in the new registry entries' notes |
| K3 | **The §9.1 rule, the §9.2 threshold and the §9 lock record had no registry entry**, although §9, §9.1 and §9.2 are classified `reconciled` on incidental citations. That is why K1, K2 and K6 were invisible to the gate | `E2 · record · actual` | **registered**: `s1-phi-selection-rule`, `s1-effect-size-threshold`, `s1-calibration-lock-record` (absent; lock-time by design) |
| K4 | **§6.8.3's "power monotone in *each* generator's magnitude" is measured for (ii) and (v) only.** `run_power_sweep` raises `ValueError` for (iii) and (iv) (replayed). (i) is runnable only as a verdict the aggregator refuses | `E2 · verdict · latent`, with a protocol question inside it | **registered** `s1-synthetic-injection-monotone-each-generator` (absent). **Owner:** for (iii) and (iv), which test's power, at what geometry? |
| K5 | **"Within 2 standard errors" does not say which SE.** The code uses the independent-binomial SE of the difference, but the draws are paired. At n = 200, p_max = 0.80 against 0.74, the three readings give a 2-SE band of 0.084 (tied), 0.057 and 0.039 (not tied), against a 0.06 gap. They select different c. The recorded n = 2,000 result is unaffected | `E1 · verdict · latent` | **owner** |
| K6 | **§9.1 requires power *and its standard error* at every c to be reported; no SE is reported anywhere.** The recorded `selection.json` has no SE key | `E2 · record · actual` | **registered** `s1-phi-selection-power-se-reporting` (absent). The code fix belongs in `SelectionResult` (chunk 4) and waits on K5's answer |
| K7 | **Two restatements of the §9.1 result disagree with the record.** `proposal_v2.tex:370` gives the tie set as {0.5, 1.0}; the record, and pre-registration §9.1 itself, say {0.5}. The pre-registration's "Type-I arm at n = 2,000, not the 200 used for power" is also wrong: both arms ran at n = 2,000 (`selection.json`; `phase6_diagnostics.md`'s table header) | `E2 · record · actual` | **held until K1 is decided**: under K1's strict reading both sentences are rewritten anyway, and `proposal_v2.pdf` is then rebuilt once |
| K8 | **§6.8(v)(b) says Test A stays null on (v) at "Type-I ≤ 0.05"; the code uses a 0.10 visibility bar** (`DEFAULT_OUTCOME8_DEFLATION_VISIBILITY`), which §7.4 calls "locked", with no Appendix A row. The verdict is robust: Test A's rate on (v) is already 0.09 at the first grid point, so "clean window ABSENT" stands under either bar. What moves is the recorded upper bound | `E1 · record · actual` | **owner**. Also **registered** `s1-outcome8-positive-detection-control` |

All six new entries pass `check_registry()` (0 violations) and `tests/audit/test_commitment_registry.py` (84 passed).

**Chunk 1 pauses here** until the owner answers K1, K5, K8 and K4's question. The claims lens
would otherwise read docstrings and tests around a selection rule that may change.

**Carried to later chunks:**
- **chunk 2:**
  - K2's aggregator wiring;
  - the aggregator treats a §9.3 failure as BLOCKING, where §10 bullet 2 makes Phase-4 enrichment descriptive with a caveat;
  - unknown `control_id`s are silently ignored.
- **chunk 4:**
  - `run_event_set_calibration`, the only function that computes the §6.8.3 gate boolean, is called only from tests; the production driver never computes it;
  - the checkpoint JSONs carry no git commit.

**The agent's cut list for the remaining chunk-1 lenses:**
- **claims:**
  - "pseudorandom-null" Type-I at `power_sweep.py:12,150`;
  - the budget at `:49` and `:56`;
  - "20/20 matches §4.5" at `:420`;
  - `selected_c` "locked into registered.yaml" at `:272`;
  - `_verdict`'s `--rerun` CLI and committed `results/calibration/` at `:19-26,117,155` and `:50`;
  - `DEFAULT_MAGNITUDE_GRID` "locked per §6.8.3".
- **invariants:**
  - `_require_in_grid`'s 1e-12 tolerance against exact key lookups at `:542,550,1920`;
  - a dead `p_curr == p_prev` branch;
  - seed-slot collisions.
- **seams:** private helpers imported by `event_set_calibration` and `level_locus_*`.
- **reuse:**
  - α as two names;
  - two 80 %-crossing interpolators.
- **conformance:** the paired against the independent SE; a plug-in SE with a 1/n floor against Wilson CIs elsewhere; the interpolated crossing.
- **vacuity:**
  - `test_tie_break_picks_smallest_c` pins `≤` by accident, since its fixture puts c = 1.5 at exactly 0.05;
  - the end-to-end tests run at `alpha_type_i = 0.20`.

### The owner's decisions, and what landed (2026-09-24)

The four questions went to the owner with evidence and options, and were decided the same day.
Amendment: `docs/amendments.md` 2026-09-24. Design log: `docs/preregistration_design_notes.md`
2026-09-24.

| # | decision | what landed |
|---|---|---|
| K1 | **`≤`, by dated amendment.** c = 0.5 stands | §9.1 reads "at or below 0.05", and the proposal's Calibration Steps follow. The amendment says plainly that it follows the result, and that the code's `≤` predates it by four months. Code unchanged. A test now pins the boundary explicitly (Type-I exactly at α is admitted), where before it was pinned only by a fixture's accident |
| K5 | **the paired SE of the difference** | `run_c_selection` keeps each replicate's decision per c. `_select_c_with_tie_break` uses the matched-pairs band `_paired_se_of_difference` and refuses decisions that disagree with the powers. The legacy sweep keeps the independent band, which is correct for its independent per-c seeds. The recorded selection is provably unchanged: 2 SE ≤ 0.030 under any correlation, against a 0.1005 lead |
| K6 | follows K5 | `SelectionResult.power_se_by_c`. The recorded result's SEs are derived from its p and n into §9.1's result block. Registry entry → `implemented` |
| K7 | record corrections | §9.1's result block now says "both arms at n = 2,000"; the proposal's tie set is {0.5}. `proposal_v2.pdf` rebuilt |
| K8 | **0.10, by amendment** | §6.8(v)(b) states the 0.10 bar, and Appendix A gains its row. The verdict does not move |
| K4 | **the full battery, at set level** | reading recorded in the design log. **The build is owed:** a set-level (iii)/(iv) runner (chunk 4), grids committed before runs, Atlas runs, and a verdict route (chunk 2) |

**Verification.**
- **Tests:** five new cases in `test_power_sweep.py`, with the matched-pairs variance computed by
  hand from cell counts as the oracle. In `test_event_set_calibration.py`, the tiny
  `run_c_selection` run now checks the decisions and SEs, and a spy confirms the tie rule receives
  the paired decisions.
- **Power:** six reverts, each caught (control 136 passed):
  - the caller dropping the pairing;
  - the rule ignoring it;
  - a wrong variance;
  - no consistency guard;
  - a strict `<`;
  - a wrong SE.
- **Protocol gates:** `test_amendment_cascade`, `test_measurement_cascade` and `test_appendix_a`
  pass. My first draft cited §9.1 and §6.8 beside the proposal's name, so the gate read them as
  proposal sections; it also cited a `###` sub-entry by its date. Both are corrected.

**Chunk 1 resumes** with the claims lens.

### Round 2 — claims lens (at `5a09c92`)

Eight findings, **0 E1**. The agent stopped once on an API rate limit and was resumed; no incident.
Each finding was checked before repair. C1 was reproduced independently with the sweep's own
`_run_cell` on a fresh seed; the others by grep, `git check-ignore`, and short runs.

**The theme:** most of the module's text described the **legacy per-small-set sweep as the §9.1,
§9.2 and §6.8.3 implementation.** The amended forms live in `event_set_calibration`, which produced
every provisional §9 value. The fixes relabel; nothing here changes what the sweep computes.

| # | finding | class | disposition |
|---|---|---|---|
| C1 | **The legacy sweep's Test A is §5.1's whole-window m = 1 echo, and its "healthy" target magnitude goes undetected.** Its features equal the m = 1 echo byte for byte, not the τ_s\* = 3 s headline feature. At the defaults (T = 900, L = 5, 20/20, N = 5), power at ρ = 0.5 is near α at every c: the agent measured 0.03–0.10, and I measured 0.025 and 0.175 at c = 0.5 and 1.0 (n = 40, seed 29). So "this healthy magnitude checks the pipeline detects at all" was false, and a run at the defaults reports its §6.8.3 gate failed | `E2 · verdict · latent`, through K2 | docs corrected at `_generate_paths` and `DEFAULT_TARGET_MAGNITUDE`. **This bears on K2** (carried to chunk 2): kept as a lock-in gate, the legacy verdict would refuse lock-in although the event-set calibration passed |
| C2 | **The module, `selected_c` and the verdict's criterion called the legacy sweep the §9.1/§9.2/§6.8.3 implementation, and its `selected_c` "the c locked into `registered.yaml`"**. The locked c came from `run_c_selection`, and nothing writes `registered.yaml`. "Pseudorandom-null" named §9.1's null source as it stood before 2026-07-10 | `E2 · record · latent` | module docstring, `selected_c`, the α comment and the verdict criterion relabelled. Each rule now says "LEGACY FORM, not §x as amended". Nothing reads those strings (checked) |
| C3 | **`_verdict.py` promised verdicts "committed to git" and a `--rerun` CLI.** `results/` is gitignored, CLAUDE.md forbids committing it, and no CLI exists | `E5 · record · latent` | docs state the guards that exist. Whether verdicts get a committed carve-out at lock-in is the **owner's policy**, recorded under `s1-calibration-lock-record`. `test_verdict`'s `match="--rerun"` was dropped; the exception type stays asserted |
| C4 | **The recorded commit is "pinned to a specific source-tree state"; a dirty tree records the clean HEAD** (measured) | `E5 · record · latent` | docs corrected. **The code route**, a `git_dirty` field, is carried to chunk 2, where the event-set verdict writer is built and the aggregator can decide whether to refuse dirty-tree verdicts |
| C5 | **"All keyword arguments are validated at entry"; `T_seconds` is never validated** (T = 7 returned), and `depth` and `B` are checked only at the first cell | `E5 · record · latent` | docs corrected. The tests rely on short windows. The aggregator's audit pins none of T, depth, B or `n_simulations`, which is **carried to chunk 2** |
| C6 | **`DEFAULT_MAGNITUDE_GRID` "per §6.8.3" and "locked"**: the pre-registration names no ρ grid | `E5 · record · actual` | comment corrected; the test is split into the c grid (pre-registered) and the legacy magnitude grid (pinned, not pre-registered). `aggregator.py:254` auditing it as a "pre-registered default" is **carried to chunk 2** |
| C7 | **The budget assumed the pre-2026-07-11 four-value c grid and omitted the Phase-5 arm.** It is about 6.7 h, not 1.5–3 h (measured per-call rates) | `E5 · none · actual` | corrected |
| C8 | **"20/20 matches the median … budget per §4.5"**: §4.5 fixes ten baselines per event and names no such budget | `E5 · none · actual` | corrected |

**Also fixed**, verified false by the agent but past its 8-finding cap:
- "no §6.8 generator injects" Outcome 8's content — generator (v) does;
- the unit-test budget claim;
- `_verdict.py`'s "the tests assert this verbatim". A mutant dropping two fields survived. The test now restates the exact set, and the mutant is killed;
- two test docstrings calling the independent band the one that decides the locked c;
- a tie-rule comment giving a single proportion's SE;
- a test citing `freeze_provenance.md` for verdicts;
- **a missing c in `rejections_by_c` raised `KeyError`, not the documented `ValueError`**. Fixed in code, with a case added.

**Power:** the two behavioural fixes, reverted, are each caught (control 69 passed). The rest are
text, and each has a grep prediction in the agent's report.

**Carried:**
- **chunk 2:**
  - C1's consequence for K2;
  - C4's `git_dirty`;
  - C5's unpinned T/depth/B/`n_simulations`;
  - C6's `aggregator.py:254`.
- **chunk 3:** `uniformity` reuses `_generate_paths`, so **§6.8.1/§6.8.2 calibrate the whole-window Test A, not §5.1's headline feature**. This may be a real calibration gap, to be tested there.
- **`scripts/` surface:** `study1_phase5_instrument_comparison.py:253` carries a fifth copy of the lift, with no origin restart.

### Round 3 — invariants lens (at `ab69003`)

Eight findings: **2 E1s went to the owner** (I2 wholly, I4 in part), and the rest are E3. None
moves a recorded number:
- the recorded §9.1 selection has a unique maximum (0.918);
- the recorded set-level O8 curve has no Test-A rate of exactly 0.10;
- no verdict file from this chunk's writers exists.

Every finding was reproduced before disposition: I1 at the defaults, I2, I3 and I5 by replay, I4
at B = 19, I6 through the crossing helper, I7 against a scratch repository, I8 on a floor curve.

| # | finding | class | disposition |
|---|---|---|---|
| I1 | **The Outcome-8 control failed at its own defaults.** At the inherited N = 5, (ii)'s aggregate variance ratio 1 + (N−1)ρ is 1.40 at ρ = 0.1, below the 1.5 visibility cut. Routes came out `{ii: None, iii: 6, v: None}`, and the aggregator would report that as an Outcome-8 finding | `E3 · verdict · latent` | the control's own default is `DEFAULT_OUTCOME8_N_EGGS = 16`, the recorded pass's geometry (`phase5_diagnostics.md` 2026-06-25). The routes are then correct on three seeds. When the model ratio sits under the cut, a failure now names the geometry. The cuts are unchanged. The aggregator's warning wording is **carried to chunk 2** |
| I2 | **At tied maxima the paired band had no defined partner**, so the tie set depended on the grid's order | `E1 · verdict · latent` | **owner: tied if within 2 paired SE of any maximiser.** Amended (second entry of 2026-09-24) and implemented |
| I3 | **`_require_in_grid` accepted `0.3*3` for 0.9, then the exact lookups failed.** The result was a silently failed gate, or a `KeyError` after the whole Phase-3 grid (~3.4 h at defaults) | `E3 · verdict · latent` | the guard is exact, like its sibling in the Outcome-8 control, so the input is refused at entry |
| I4 | **A selection that cannot reject "succeeded".** At B = 19 every power and Type-I rate was 0.0, and the smallest c was selected. c = 0 was admitted and won ties | `E1 + E3 · verdict · latent` | **owner: an uninformative selection fails**, when no admissible c's power exceeds 0.05. Amended and implemented. c > 0 is enforced at both entry points. Two orchestrator tests whose tiny fixture had "selected" on powers of 0.0 now use an informative grid |
| I5 | **At exactly 2 SE, floating-point rounding decided whether a c was tied.** 18 of 75 such configurations at n = 100 came out untied, depending on a count the rule never references. The independent band had the same flaw | `E3 · verdict · latent` | both comparisons are decided in exact integer arithmetic on the counts |
| I6 | **The deflation bound treated a Test-A rate of exactly 0.10 as visible (`>=`)**, while amended §6.8(v)(b) calls "at or below 0.10" null. So a window that the invisibility check called open was closed | `E3 · verdict · latent` | `_interp_threshold_crossing(strict=True)` for that bound. The same `>=` in `event_set_calibration.interpolate_crossing` is **carried to chunk 4** |
| I7 | **The verdict's `git_commit` was read from the output directory's repository**, so a verdict written elsewhere recorded another repository's HEAD | `E3 · record · latent` | resolved at the code's own location, `_CODE_ROOT`. Its test now pins that |
| I8 | **A crossing already past its target at the first grid point was reported as measured.** Both bounds at the floor read as "no clean window", not as "unresolved below the grid" | `E3 · record · latent` | `detection_at_grid_floor` and `deflation_at_grid_floor` on the result, with a distinct reason |

**Verification:**
- **Cases:** 83 new, 75 of them the parametrised I5 boundary family.
- **Entry points:** each fix is tested through its real entry point: `run_outcome8_control` with
  stubbed cells for I6 and I8, `run_power_sweep` for I3 and I4, `run_c_selection` for I4.
- **Power:** eleven reverts, each caught; control 267 passed.
  - My first revert of the paired integer comparison survived. It compared `|e|/n`, which
    happens to round consistently, where the original code compared `|p − p_max|` with p taken
    as count/n. Reverted faithfully, it fails exactly the 18 of 75 boundary cases the agent
    measured.
  - A revert that is not the code it replaces reads as a gap. `review_process.md` records the
    same trap for power checks aimed at the wrong test.
- **Protocol gates:** the amendment, measurement-cascade, Appendix A and registry gates pass
  (188). `proposal_v2.pdf` was rebuilt.

**Carried:**
- **chunk 2:** I1's aggregator warning; I7 alongside C4's `git_dirty`.
- **chunk 4:**
  - I6 in `interpolate_crossing`;
  - `power_se_by_c` has no floor at p ∈ {0, 1};
  - `run_c_selection` checks neither α against 1/(B+1) nor B ≥ 10,000.
- **Remaining lenses:** the seams, reuse, conformance, vacuity and linear items in the agent's cut
  list — `_json_sanitise` numpy keys, three crossing conventions, the Wald SE against Wilson, no
  test at the Outcome-8 defaults (now added), and the shared null draw described as
  "independent".

### Round 4 — seams lens (at `83bab00`)

Eight findings, **0 E1**. None moves a recorded number. The agent stopped once on an API rate
limit and was resumed. Its scratch copy matched `git archive 83bab00`, and the real `.pth` was
unchanged, both checked before and after. I re-ran S3, S6, S7 and S8 directly. S4 I checked by
reading the driver, and its new test reproduces it. S1, S2 and S5 are the agent's demonstrations
([M] with the real writer and the real `aggregate_verdicts`, and [V] by grep). Their aggregator
halves are carried, to be re-run when chunk 2 fixes them.

**Two shapes recur from round 3.** S2 is I4's lesson: a harness that cannot reject passing as a
result. The guard existed only in the §9.1 selection, and the §6.8(v) control lacked it. S7 is I3's
shape: a bad input found only after hours of cells, this time across a module boundary. Both
patterns are "a rule wired at one producer and missing at its sibling". It is worth checking
directly in the chunks ahead.

| # | finding | class | disposition |
|---|---|---|---|
| S1 | **The aggregator's only Outcome-8 input is the per-window control.** The set-scale control, whose absent clean window §7.4 records as binding, has no route into lock-in: `event_set_calibration` has no verdict writer, and the aggregator names none of its fields. A passing per-window verdict gives no Outcome-8 entry and `lock_in_permitted=True` | `E2 · record · latent` | **carried**: the K2 work in chunk 2 (aggregator) and chunk 4 (writer) must cover §6.8(v), not only §9.1/§9.2/§6.8.3. Prediction to check there: a passing per-window verdict plus a set-level `clean_window_exists=False` yields an Outcome-8 warning. If the choice of lock-in control proves to be a protocol question, it goes to the owner with the agent's options (supersede / read both / static caveat) |
| S2 | **The aggregator labels every §6.8(v) failure "reported finding (not a calibration failure)"**, including a harness that never rejected: B = 19 with every rate 0.0, n = m = 3 below `run_phase5`'s documented floor, and both bounds at the grid floor | `E3 · record · latent` | **producer half fixed**: `Outcome8ControlResult.harness_informative` is `max(Phase-5 power) > alpha_rejection`, the observed-rate mirror of amended I4. When it is `False` the reason says "uninformative harness". It is keyed on the rate, not on B, so the stubbed B = 10 tests are unaffected. **Consumer half carried to chunk 2** with I1: label from the structured fields |
| S3 | **The aggregator's §6.8(v) config audit omits `spectral_identity_rel_tol`**, which decides `passed`. Also omitted: `alpha_rejection` and `monotonic_tolerance`, which it audits for the sweep | `E4 · record · latent` | **carried to chunk 2** (the fix is in `aggregator.py`). Confirmed: `grep -c spectral_identity_rel_tol aggregator.py` → 0 |
| S4 | **The calibration driver misread a failed §9.1 selection as a missing stage.** `--stage selection` printed `selected_c=None` and exited 0. `--stage all` said "run the selection stage first", exited 1, and never reached the c-independent phase5-floor stage | `E3 · record · latent` | fixed here, although the file is in the `scripts/` surface: round 3's I4 amendment created this failure path. A failed selection now prints `[finding] §9.1 selection FAILED` with its reason. Stages that need c tell "no checkpoint" apart from "failed". `--stage all` skips final-curve and threshold, still writes `phase5_floor.json`, then exits non-zero naming the reason |
| S5 | **Two downstream texts still called `power_sweep` the §9.1/§9.2/§6.8.3 implementation**: the `permutation_floor_wiring` EXEMPT reason and the `runners/__init__` docstring (which also said "committed alongside") | `E5 · record · actual` | both relabelled. The EXEMPT reason now names §6.8(v) and still stands on its second ground (§6.8.3's pass/fail is a power curve, not a reported p) |
| S6 | **`run_power_sweep` said Test A validates `B`**; its entry point checks only B ≥ 1. That entry point's docstring named Test D as its only caller and said all validation is shared, but the B floor is not | `E4 · none · actual` | both docstrings corrected. The unchecked entry's docstring names its three callers. The B-floor exemption itself is not reopened. The false sentence came from C5's own repair, so **a repair's text is reviewed like new text** |
| S7 | **The sweep accepted one-egg windows**, but the Phase-5 arm it always runs needs two. It failed only after every Phase-3 cell, about 3.5 h at the defaults | `E3 · none · latent` | `n_eggs_per_window >= 2` at entry, as the Outcome-8 control has. The test that pinned 1 as legal is rewritten to pin the floor |
| S8 | **The sweep echoed `c_grid` in the caller's order, and the aggregator's audit compares in order.** A reversed default grid was refused. It fails closed. Since I2, the selection rule does not depend on grid order | `E3 · verdict · latent` | the echo is sorted, like `magnitude_grid` beside it. The only reader is the aggregator, and its test already builds the sorted default |

**Also fixed**, from the agent's cut list: `test_verdict`'s docstring still gave `path.parent` as the
fallback root, which I7 retired.

**Verification:**
- **Cases:** 4 new (the driver's failed selection, run as a subprocess on pre-written checkpoints;
  the uninformative harness through `run_outcome8_control` with stubbed cells; the sorted echo;
  and the two-egg floor, rewritten).
- **Power:** four reverts, each caught; control 257 passed. S2 "always informative", S4 "driver
  ignores the failure", S7 "one egg allowed", S8 "unsorted echo" each fail exactly the new case.
  The rest is text, and each text fix has the agent's grep prediction.

**Carried:**
- **chunk 2 (aggregator):**
  - S1: read the event-set verdicts, §6.8(v) included, alongside K2 and C1;
  - S2's consumer half: label from the structured fields (`harness_informative`, the I8
    grid-floor flags, `window_nonempty`), with I1's wording;
  - S3: audit `spectral_identity_rel_tol`, `alpha_rejection` and `monotonic_tolerance`;
  - §6.8(v)(c) says the aggregator routes (v) → 8. It routes nothing: `discrimination_routes`
    has no reader.
- **chunk 4:** S1's verdict writer for the set-level controls.
- **Remaining lenses** (the agent's cut list):
  - **invariants/linear:** "Test A not invisible at the confirming rho" is reported when there is
    no confirming ρ. The Phase-5, effects and variance-ratio seeds leave out the injection, so (ii)
    and (v) at the same ρ share draws, which is undocumented;
  - **reuse:** three crossing conventions; the per-window and set-level deflation bounds now
    differ in strictness (I6's chunk-4 carry); α under two names;
  - **conformance:** Wald `power_se_by_c` with no floor at p ∈ {0, 1}, against Wilson elsewhere;
    `_se_of_difference`'s 1/n floor;
  - **vacuity:** the Outcome-8 stub tests run at B = 10, where the real harness could not reject.
    The end-to-end tests run at `alpha_type_i` 0.20 and 0.9.

### Round 5 — reuse lens (at `e5bb473`)

Five findings survived out of 31 candidates: **2 E1s went to the owner** (R1, R4), and the rest
are E3/E4. No recorded number moves. The agent's scratch copy matched `git archive e5bb473`, and
the real `.pth` was unchanged. I re-ran:
- R1 on the recorded curves;
- R3's two surviving mutants, M2 and M4 (153 passed under each);
- R2 and R5 by reading: the set-level result lacked both fields, and the cell seeds are keyed
  without the injection.

R5's correlation figures (+0.48, +0.82) are the agent's [M]; I did not re-run them.

**The theme: the copy that decides is not the copy that is pinned.** R1's gate read a literal
nobody audited. R3's tie predicates decided while their SE twins carried the tests. R2's guard
landed on one of two twin controls. Round 4 named the pattern "a rule wired at one producer and
missing at its sibling"; this round found it three more times.

| # | finding | class | disposition |
|---|---|---|---|
| R1 | **§6.8.3's "power monotone" had three copies of a 0.05 tolerance the protocol never stated.** The one that decided the recorded PASS was a literal in `run_bracket_curve`, neither audited nor recorded. Changing it to 0.02 turned the recorded "monotone" false with every test green. Both recorded curves need it: the c = 0.5 curve steps down 0.06 → 0.05 and 0.14 → 0.11 at n = 100 (0.31 and 0.64 SE of the difference), and the pass-1 curve steps down 0.09 → 0.06 → 0.04 | `E1 + E4 · verdict · actual` | **owner: register 0.05** (amendment 2026-09-25, disclosed as following the result; the value dates from 2026-05-07, before any curve). One constant and one rule, `calibration_utils.MONOTONE_TOLERANCE` / `monotone_within`, decided exactly on the counts, now read by all four monotone checks. Each curve's JSON records its tolerance. Appendix A gains a row |
| R2 | **Round 4's `harness_informative` reached only the per-window §6.8(v) control.** The set-level twin, whose absent window §7.4 records as binding, still read a harness that cannot reject (B = 19) as "absent", and it had no Phase-5 monotone check for §6.8(v)(a) | `E3 · record · latent` | one predicate, `_harness_informative`, read by both. `Outcome8VerdictResult` gains `harness_informative` and `phase5_monotonic`. The recorded run (job 990257) is informative and monotone. Fixed here although the file is chunk 4's, because round 4 created the divergence |
| R3 | **Each §9.1 tie band existed twice, and the pinned copy did not decide.** The integer predicates decide; the SE functions carried the docstrings and the tests. Dropping the floor from the independent predicate (M2) or the −e² term from the paired one (M4) passed all 153 tests | `E4 · verdict · latent` | one variance expression per band, `_indep_var_num` / `_paired_var_num`, read by both predicate and SE. A probe through `_select_c_with_tie_break` gives opposite answers on the two bands at their own boundaries. Two stale test docstrings corrected |
| R4 | **The uninformative-selection rule and its Outcome-8 mirror are bounded by different αs**, both 0.05 today. §9.1 anticipates raising its Type-I bound, and the text did not say which the rule follows | `E1 · verdict · latent` | **owner: follow the Type-I bound**, as the rule's reason says. §9.1 and `proposal_v2.tex` reworded (PDF rebuilt). The code comment names the coupling, and the mirror's docstring says why it uses the per-test α |
| R5 | **The per-window §6.8(v) control's (v) cells share random streams with the legacy sweep's (ii) cells**, because seeds omit the injection, c = 1.0 is on the c grid, and the ρ grids are equal. Within one run, (ii) and (v) share their effects and variance-ratio streams | `E3 · record · latent` | disclosed at `_OUTCOME8_C` and `_seed_for_cell_sim`, and pinned by a test, so a change to the seeding has to update the disclosure (the agent's option (a); no draws move). Re-seeding would move the 2026-06-25 per-window record for a control the aggregator is leaving (K2) |

**Also fixed**, from the agent's cut list:
- Both c > 0 guards admitted +inf, although their messages say "finite".
- `_verdict.py`'s `git_commit` docstring still gave "the file's directory", which I7 retired.
- The lattice check behind the exact rules accepted a count 1e-6 away; it is now 1e-9, shared
  between `monotone_within` and the independent band. My first version read `0.45 − 1e-9` at
  n = 400 as the count 180, and an existing test caught it.
- `_harness_informative` is pinned at exactly α.

**Correction to round 3.** Round 3 said the recorded set-level Outcome-8 curve "has no Test-A
rate of exactly 0.10". Job 990257's rate at 3ρ_w is exactly 0.10 (checked). Round 3's conclusion
still holds: the deflation bound, 1.6288×10⁻³, is 3ρ_w itself, and a strict crossing
interpolates to the same point with fraction 0. So chunk 4's carried I6 fix to
`interpolate_crossing` will not move it either.

**Verification:**
- **Cases:** 18 new, including the two-band probe, the set-level twin at B = 19, the spies on
  both set-level monotone call sites, the per-window exact boundary, and the shared-stream pin.
- **Power:** 19 reverts, each caught; control 307 passed. Among them are T1 and T2 (the
  constant, and the gate's default, set to 0.02), M2 and M4, applied both to the predicate
  alone and to the shared expression, and R5's seeding given an injection term.
- **Protocol gates:** amendment cascade, measurement cascade, Appendix A (104), registry (0
  violations). `proposal_v2.pdf` rebuilt; reading copy md5 matched.

**Carried:**
- **chunk 2:** S1's route must carry R2's two new fields.
- **chunk 3:** xor's `_generate_substrate_paths` "mirrors" `_generate_paths` and has diverged
  (xor keeps the flat draw). Both substrates have independent eggs, so no number moves.
- **chunk 4:**
  - B and α are unguarded in `run_outcome8_verdict_discrimination`, as in `run_c_selection`;
  - `run_c_selection(n_replicates=0)` raises `ZeroDivisionError`, not a guard;
  - `require_prereg_c` has no caller, although its docstring places it on the §9.1 selection;
  - when S1's verdict writer is built, `_json_sanitise` and the driver's `_jsonable` render
    numpy keys differently (already diverged; no producer emits them today).
- **Remaining lenses:** conformance (Wald `power_se_by_c` against Wilson), vacuity (Outcome-8
  stub tests at B = 10; end-to-end tests at `alpha_type_i` 0.20 and 0.9), linear (round 4's
  "confirming rho" reason).

### Round 6 — conformance lens (at `966e931`)

Three findings. **1 E1 went to the owner** (F1); the other two are E3. No recorded number moves.
One recorded PASS changes what it is evidence for. The agent built two worklists before any run:
9 uncited method uses across 11 code sites, plus 1 cited source not yet audited (Agresti 2013,
not on disk; checked against a first-principles derivation). It separated each claim from a
named alternative before counting it. The scratch copy matched `git archive 966e931`, and the
real `.pth` was unchanged.

I re-ran:
- **F1:** Test A at the recorded geometry at n = 100, B = 199, and at n = 20, B = 99, plus the
  proxy.
- **F2:** the (v) variance ratio at N = 4, 5, 15 and 16.
- **F3:** the band against three McNemar criteria over every cell with d ≤ 400 at n = 2,000, plus
  the floor's effect over every (a, b) at n = 200 and 2,000.

The agent's F3 framing was broader than the measurement supports; see below.

| # | finding | class | disposition |
|---|---|---|---|
| F1 | **The per-window §6.8(v) triad routed its visibility axis on an unregistered variance-ratio proxy, not on Test A as the 2026-06-25 amendment specifies**; its cuts are 1.5, 1.05, 0.3 and 0.35. At the recorded geometry its whole-window Test A reads (ii) 0.09, (iii) 0.04, (v) 0.08 (n = 100), so it cannot route; the proxy reads 2.54 / 1.99 / 0.91. The swap was disclosed only in diagnostics prose, and the aggregator audits the proxy's cuts as "locked decision thresholds" | `E1 · verdict · actual` | **owner: the set-level twin supplies §6.8(v)(c)'s evidence** (amendment 2026-09-25, second entry). The per-window triad is relabelled a construction check, in the pre-registration, the docstring, the criterion and the comments. The measurement is recorded in `phase6_diagnostics.md` 2026-09-25. The recorded set-level routing (v) 0/2/2/96 against (ii) 95/0/5/0 is the evidence: the clean window is absent. **Carried:** the aggregator reads the set-level verdict and drops the "locked" label (chunk 2, with S1); (iii) → 6 at set scale (the K4 build) |
| F2 | **Generator (v)'s identities fail at odd N.** One egg is left unloaded, so λ_max = 1 + (N−2)ρ, the off-diagonal mean is −ρ/N, and the ratio is 1 − (N−1)ρ/N (re-measured: 0.725 at N = 5 against the claimed 0.65). At N = 3 the spectral-identity check failed by construction and read as an Outcome-8 finding | `E3 · verdict · latent` | both Outcome-8 controls refuse an odd egg count at entry. §6.8(v) defines "half +√ρ, half −√ρ", which only even N satisfies. Every existing caller uses even N |
| F3 | **"§9.1's paired Wald band breaks ties the McNemar test calls noise."** Measured, it is narrower than framed. The band ties iff `e² <= 4dn/(n + 4)`, and McNemar's asymptotic test iff `e² <= 4d`. At n = 2,000 with d ≤ 400 they disagree on **22 cells**, all on that boundary: twenty with `e² = 4d` exactly, and two at `e² = 4d − 3`. Mid-p McNemar agrees with the asymptotic test on every cell. The exact test's 382 cells are its known conservatism | `E3 · none · latent` | **disclosed, not changed**: the code computes exactly what §9.1 names, and the recorded selection is at least 201 discordant pairs from any tie under every rule. `_paired_tied`'s docstring gives the relation, citing Fagerland, Lydersen & Laake 2013. My first draft said "all 22 with e² = 4d"; the enumeration found the two exceptions |

**Also fixed**, from the agent's cut list:
- `test_rejection_is_strict_at_alpha` said "no fixed alpha lands on the Phipson–Smyth lattice by
  accident" and "`<=` is the anti-conservative direction". Both are false: 0.05 lands on the
  lattice at B = 19, 199 and 9,999, and at such an alpha `<=` has level exactly α while `<` is
  conservative. The assertion pins `<`, §7.1's convention, and stays.
- `_indep_var_num` justified its 1/n² floor as stopping saturated estimates looking "infinitely
  distinguishable". Enumerated, the floor changes a tie in exactly two cells at n = 200 and at
  n = 2,000, (0, 4) and (n − 4, n). The docstring now says so, and says the floor is this code's
  convention, uncited.
- `_aggregate_variance_ratio` called itself "deterministic ground truth". It is a seeded Monte
  Carlo, divided by a separate null draw whose variance is exactly 1/N by construction.

**Verification:**
- **Cases:** 3 new, odd N at both entries.
- **Power:** both guards, reverted, are caught; control 128 passed. The rest is text and
  protocol.
- **Protocol gates:** amendment cascade, measurement cascade and Appendix A (104); registry 0
  violations. No `.tex` changed: the proposal never stated requirement (c).

**Carried:**
- **chunk 2:** F1's aggregator half. It must read the set-level §6.8(v) verdict (with S1's
  route) and stop calling the proxy's cuts "locked decision thresholds".
- **K4 build (chunk 4):** (iii) → 6 at set scale.
- **Remaining lenses:**
  - **vacuity:** the Outcome-8 stub tests at B = 10 have level 0 under `<` (confirmed); the
    end-to-end tests run at `alpha_type_i` 0.20 and 0.9;
  - **linear:** round 4's "confirming rho" reason, and `_run_phase5_effects` ignoring the
    echoed `depth`.

### Mutation campaign — submitted (at `a7076a3`)

**Atlas job `1011899`**, parallel queue, 16 cores, 64 GB, 72 h walltime, submitted 2026-09-25.
- **Mutants:** 496, generated by `scripts/mutation/generate.py` over `src/gcpsig` and filtered to
  this chunk's two source files: 475 in `power_sweep.py`, 21 in `_verdict.py`.
- **Harness:** coverage map over the whole suite (16 shards), then a merge and a selection
  baseline, then 16 mutant shards, each mutant run against its full covering set (cap lifted,
  `GCPSIG_MAX_COVERING_TESTS=0`).
- **Scripts:** the stage scripts are committed under `scripts/hpc/mutation/campaigns/cr1/`,
  byte-identical to the deployed copies (md5 checked).
- **Clone:** `~/gcpsig-mut-cr1`, built from the `acq2` clone plus a bundle of the commits since
  `e3e6591`, pinned at `a7076a3` and clean. The harness self-check passed on the login node.
- **Memory:** 64 GB rather than the `acq` campaigns' 48 GB, because the full-suite campaign ran
  at 4 GB per core, and `_verdict.py`'s covering tests include the Phase-4 scan tests.

It is scored with the current `report.py` when it lands, and its survivors are adjudicated
before the vacuity and linear lenses close the chunk.

*(2026-09-25, while it ran the coverage stage:)* its clone was given the interpreter shim
described in `scripts/hpc/mutation/campaigns/README.md`, after `acq1`'s selection baseline failed
on a test that assumes `$REPO/.venv`. The clone is still at `a7076a3` with a clean tree.

### Round 7 — test-vacuity lens (at `51a9c75`)

Eight findings and one past the cap, all `E4` on the test side; **0 E1**. The agent flagged 17
suspect tests, ran 36 perturbations, retracted five and moved two to the cut list. It wrote each
repair as a prototype. I read every prototype, ported it into the real files (merging, renaming,
and adding the draw-level check V5 described but its prototype omitted), and ran **each
perturbation twice**:
- against the tests at `51a9c75`, where it must **survive**, confirming the vacuity;
- against the repaired tests, where it must **fail**.

**The theme is the project's recurring one: fixtures that never make one conjunct false
alone.** The per-window Outcome-8 verdict's only failing fixture had two conjuncts false (V1).
The legacy sweep's three gates were never seen False from a real run (V2). The R2 spy's curve
rose at every tolerance, so its result assertion was always True (V3).

**Incident (the agent's, handled).** P13 moved a guard after the cell loop. The
`TestRunPowerSweepValidation` tests then ran a full production-default sweep (T = 900,
B = 10,000, 200 simulations) instead of raising, and the process had to be killed by PID. Those
tests now run at small, fast arguments, so a moved guard fails in seconds.

| # | finding | perturbation: at `51a9c75` → repaired | repair |
|---|---|---|---|
| V1 | **No test made exactly one conjunct of the per-window Outcome-8 verdict false and read `passed`** | dropping each of the five operands of `conjunction_passed`, and `discrimination_passed` from `passed`: 37 passed → 1 failed each | 7-case table test: all true, then each conjunct false alone. It asserts the six flags first, so the fixture checks itself |
| V2 | **The legacy sweep's gates were never seen False from a real run.** The Phase-5 gate was read only by `isinstance(…, bool)`, and realistic-ρ power only by range checks | Phase-5 gate forced True; threshold forced True; §6.8.3 gate forced True; realistic cells run at the wrong ρ: 143 passed → 1–2 failed each | a stubbed 5-case gate table through a real `run_power_sweep`, plus a seeding-identity oracle: a realistic ρ equal to a grid point must reproduce that cell exactly. The three vacuous e2e lines are removed |
| V3 | **The R2 spy test's curve rose, so `phase5_monotonic` read True under any rule** | deciding at the registered tolerance beside the correctly spied call: 91 passed → 2 failed | stubbed curves where Phase 5 and Test A disagree: a fall, its mirror, the caller's non-default tolerance, and an exact step on the counts |
| V4 | **Neither entry point's α for `harness_informative` was located** (fixtures at 0.0 and 0.06, or ≥ 0.3) | α set to 0.0 at either call site, or the default hard-coded: 37 / 91 passed → 1 failed each | a rate exactly at a non-default α = 0.1 at both entries: at α is the null rate, just above is informative |
| V5 | **The R5 shared-stream pin watched one of the four arms**, and equal seeds do not prove shared draws | a (v)-only offset on the Phase-5 slot or the variance-ratio slot; (v) drawing its idiosyncratic noise first: 180 / 37 passed → 1 failed each | spy on `_generate_windows` for the Phase-5 and effects cells; equal variance ratios at ρ = 0; and the +√ρ eggs byte-identical at equal seed, with the −√ρ eggs differing |
| V6 | **"Refused at entry" was never asserted.** With the bad c first, a later guard raised the same `ValueError` | c guard deleted: `[−1.0]` and `[nan]` survived; grid guard moved after the cells: survived → 4 failed and 1 failed | bad c second; a spy on `_run_cell` asserts no cell ran |
| V7 | **The `is` identity pin was vacuous for the same-module default.** CPython merges equal float constants within a module | `tolerance: float = 0.05` re-typed beside the constant: 91 passed → 1 failed | the default's source text is read with `ast` and must name the constant; `monotone_within`'s own default is added |
| V8 | **Two empty-grid guard tests were protected only by `match=`**; type-only, the next stage raises the same `ValueError` | both guards deleted → 2 failed (not run against `51a9c75`: those tests ran at production defaults and would hang) | no `match=`; a spy shows the stage after the guard was never reached |
| — | past the cap: the off-lattice fallback was only ever seen returning False | fallback always refuses: 39 passed → 1 failed | an off-lattice step within the tolerance must be monotone |

**Two of my perturbations were not faithful, and are not counted.**
- **P23b**, the Phase-5 gate read from the Phase-3 curve: my version referenced a variable that
  exists only when selection succeeds, so on the old suite it failed through a `NameError`, not
  a catch.
- **P5/P5b**, the set-level decision replaced: my version removed the spied call too, so the
  round-5 spy caught it.

V3's faithful form is P16, a wrong decision beside a correct spied call. It survived and is now
caught.

**Verification:**
- **Cases:** 24 net new (V1 7, V2 7, V3 4, V4 4, V5 2). V5 also extends one test; V6 and V7
  rewrite theirs; V8's two cases replace two tests; the past-cap case extends one.
- **Power:** 26 perturbations; each fails the repaired suite (control 334 passed). 25 were also
  run against `51a9c75` (all but P18): 21 survived there in full, P12 in part, and three were
  unfaithful (above). Only test files changed; `src/` is untouched this round.

**Cut list for the linear lens:**
- The per-window Phase-5 monotone check reading `MONOTONE_TOLERANCE` instead of the caller's
  `monotonic_tolerance` survives; no per-window test passes a non-default tolerance.
- `test_power_sweep.py`'s `type_i_by_c[c] <= 0.25` restates `simulation_grid[(c, 0.0)] <= 0.20`:
  the same cell.
- The deflation bound's `_at_grid_floor(strict=True)` has no fixture exactly at 0.10 on the first
  rung.
- The S4 driver test's `returncode != 0` cannot tell `sys.exit(msg)` from a crash.
- `test_verdict.py:295`'s comment says the writer must reject the class form. That guard is an
  equivalent mutant: `asdict` raises the same `TypeError`. **For campaign 1011899's
  adjudication:** that survivor is equivalent.
- **For campaign 1011899:** the clone at `a7076a3` still has the production-default validation
  tests. Mutants that delete a validation guard will run a full sweep and be scored as timeouts
  (2,400 s), not survivors; read those timeouts with that in mind.
- Carried: round 4's "confirming rho" reason; `_run_phase5_effects` ignoring `depth`.

### Round 8 — linear lens (at `affd70c`), last

Eight findings, **0 E1**. **Six are defects in this chunk's own repairs** (L2 from I8, L3 from
I6's claim, L5 from S2, L6 from S4, L7 from R1, L8 from C2/C3/I4 and round 6's partial fix). One
is partly self-inflicted (L4, through R2's new field), and one predates the review (L1, since
`8e9ce61b`). The agent stopped once on a rate limit before touching anything, and was resumed. I
re-ran all seven of its demos against a fresh `git archive affd70c`; each reproduced. The demos
read the recorded results only through `/tmp` copies, whose md5s were unchanged.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | **The §6.7 Phase-5 floor was measured at a different ρ depending on how its stage was invoked.** `--stage all` read the final curve's ρ\*_P5 (2.714e-4, the recorded floor's source), and `--stage phase5-floor` alone read the pass-1 curve's (3.04e-4), a different draw because the seed includes the curve's c. The record could not be re-derived by its own command | `E3 · record · actual` | the stage resolves its curve as `all` does, falling back to pass-1 only where `all` would. The floor file records `source_curve` and `source_phase5_rho_star`. The recorded value is unchanged. **The lead it carried:** `pre_registration.md` §6.7 still quoted the 2026-07-13 floor (2.82e-3 at 2.90e-4), because the 2026-08-24 amendment's cascade omitted §6.7. Transcribed by amendment 2026-09-25 (third entry) |
| L2 | **I8's "unresolved below the grid" fired when either bound was at the floor.** With only the deflation bound there, detection is measured above a point where Test A already exceeds the bar, so the window is absent, and the text told the operator to extend the grid | `E3 · record · latent` | unresolved only when the *detection* bound is at the floor; the docstring (which said "both") matches the code |
| L3 | **I6's claim was broader than its fix.** When the rate is exactly at the bar at one grid point and then rises, strict and non-strict interpolate to the same point, and a detection threshold landing there gives a zero-width window, empty under `<` | `E3 · verdict · latent` | **convention kept and pinned, claim narrowed**: a window lies *between* its bounds, as in the set-level twin (`deflation_rho > detection_rho`). §6.8(v) says "a clean window exists between them"; a zero-width window is not one. Not taken to the owner: the strict reading is the text's plain one, and the recorded window is absent by a wide margin (3.77e-3 against 1.63e-3) |
| L4 | **The set-level Outcome-8 twin's verdict depended on the caller's grid order**; the per-window twin sorts its grid. Reversed, Phase 5 read "not monotone" with detection at the floor | `E3 · verdict · latent` | a grid that is not strictly ascending is refused at the entry of `run_bracket_curve` and the Outcome-8 wrapper, before any replicate. Refused rather than sorted, because `points` keeps the grid's order into the JSON |
| L5 | **The per-window reason contradicted itself and its structured fields.** It said "Test A not invisible at the confirming rho" when there was none, and a harness that never rejected got both the "harness defect, not the finding" and the "reported finding" clauses. The aggregator writes this text verbatim into lock-in | `E5 · record · latent` | no confirming ρ reads "invisibility not assessed"; a dead harness gets no window clause. The test asserts the false claims absent, because this prose is the lock-in record until chunk 2 labels from structured fields |
| L6 | **S4 fixed `--stage all` but not `--stage selection`**: a failed selection still printed "done." and exited 0, and the authoritative §9.1 value came from a selection-only job | `E3 · record · latent` | `selection_failed` is computed for both stages. The S4 test now also runs `--stage selection`, and asserts no traceback, since a crash also exits non-zero |
| L7 | **A bad monotone tolerance failed only after every cell, at all four entry points**, and `monotone_within` gave `inf` two answers (refused by `Fraction` on the exact path, accepted on the float one) | `E3 · none · latent` | one validator, `require_monotone_tolerance` (finite and ≥ 0), called at all four entries before any cell, and inside `monotone_within` |
| L8 | **Texts the repairs left false:** `selection_failed`'s docstring named one failure path of two; the verdict's §9.1 rule string omitted I2 and I4; the module said its Phase-5 cells are shared with the engine (they are not); three "deterministic" proxy descriptions survived round 6; `_verdict`'s "lock-in CLI"; a test's "B=500 and 20 simulations" | `E5 · record/none · latent` | corrected; also the effects cell's copy-pasted "rejection-rate cell" |

**Also closed, from the cut list:**
- the per-window Phase-5 monotone check at a non-default tolerance;
- the strict deflation floor with a fixture exactly at 0.10;
- the e2e Type-I line now asserts it *is* the ρ = 0 cell;
- `test_verdict`'s class-form comment now says the guard is equivalent (**score that survivor
  equivalent in campaign 1011899**);
- the S4 driver test's crash ambiguity.

`_run_phase5_effects` ignoring `depth` is cut: `run_phase5` documents `depth` as ignored.

**Verification:**
- **Cases:** 23 new (10 per-window, 6 set-level and driver, 3 sweep, 4 net in `TestMonotoneWithin`); the S4 driver test is extended.
- **Power:** 15 perturbations, each caught; control 357 passed. The zero-width revert (`<=`) is
  caught by four tests, two of them pre-existing.
- **Protocol gates:** amendment cascade, measurement cascade and Appendix A (104). No `.tex`
  changed: the proposal quotes no floor.

**Carried:**
- **chunk 4:**
  - `write_verdict` writes non-atomically where the driver writes atomically;
  - `run_bracket_curve(injection="sign_balanced")` called directly bypasses the odd-N guard
    (no caller does);
  - the S1 verdict writer.
- **chunk 2:** the aggregator labels from structured fields, which retires L5's prose contract.

## Chunk 1 — status at the end of its eight lenses (2026-09-25)

**All eight lenses have run**, one at a time, each verified, fixed, power-checked and committed:
1. commitments `a8c85b7`;
2. claims `ab69003`;
3. invariants `83bab00`;
4. seams `e5bb473`;
5. reuse `966e931`;
6. conformance `a7076a3`;
7. vacuity `affd70c`;
8. linear, this commit.

**Findings.** 8 + 8 + 8 + 8 + 5 + 3 + 8 (+1 past the cap) + 8 = 57 annotated.

**E1s decided by the owner: nine, in five dated amendments** (2026-09-24 ×2, 2026-09-25 ×3, the
third a transcription):
- K1 (§9.1 at or below 0.05), K5 (paired SE of the difference) and K8 (§6.8(v)(b)'s 0.10 bar);
- K4 (the (iii)/(iv) reading; a design-notes decision, build owed);
- I2 (tie against any maximiser) and I4 (an uninformative selection fails);
- R1 (§6.8's monotone tolerance registered at 0.05) and R4 (the uninformative bound follows the
  Type-I bound);
- F1 (§6.8(v)(c)'s evidence is the set-level control).

**No recorded number moved.** One recorded PASS changed what it is evidence for (F1). One
provisional value in the pre-registration was stale and is corrected (§6.7's floor).

**Self-inflicted findings: 12 of 57 (21%), plus one in part.** All come from the last two
rounds, 12 of their 17:
- six of round 7's nine: V3–V7, and the past-cap item, in tests written in rounds 3–5;
- six of round 8's eight.

That is below the "about two-fifths" measured on earlier surfaces, but concentrated where it was
predicted: the lenses that read the repairs last.

**Open for the chunk:**
- **Mutation campaign 1011899**, queued on Atlas at `a7076a3`. When it lands, score it with the
  current `report.py` and adjudicate the survivors against this record's notes: the validation
  tests at `a7076a3` run at production defaults, so validation-guard mutants will time out; and
  `_verdict`'s class-form guard is equivalent.
- **Carries:**
  - chunk 2: K2 + C1, S1–S3, C4/I7, C5, C6, I1, F1's aggregator half;
  - chunk 3: whole-window Test A in `uniformity`;
  - chunk 4: the S1 writer, `interpolate_crossing`, the `power_se_by_c` floor, the B ≥ 10k and
    `n_replicates=0` guards, `require_prereg_c`, the K4 (iii)/(iv) build, and the round-8
    carries.

### Chunk 1 closed (2026-09-27): `cr1` adjudicated at HEAD

`cr1` scored 71.3 % at `a7076a3`, and its 144 undecided mutants were replayed. The Atlas replay (`1012464`, at `933c39d`) decided 60, and 7 of its 12 shards refused. That exposed two harness hazards: a subprocess timeout too tight under load, and a git test rooted at the checkout. Both are fixed (`107befc`). The other 84 were remapped to HEAD and decided locally in three passes:
1. the module's own test files;
2. the covering sets from `cr2`'s coverage map;
3. for import-time lines, every importing test file, because coverage attributes an import to the first test only.

| outcome | count |
|---|---|
| killed at HEAD by existing tests | 48 |
| closed by new tests (`107befc`, `90c7eb9`, and the frozen-contract tests with this note) | 29 |
| equivalent or declined, each with its reason in `scripts/hpc/mutation/campaigns/README.md` | 67 |

- **Among the closures:** the §9.1 uninformative-selection bound at its exact edge (a gate path); a variance-ratio `var` → `std` mutant measured at 1–4 %, which is not equivalent; the verdict writer's type guard ordering; and the mean MMD² that §9.2's threshold reads.
- **Also corrected:** a `power_sweep` docstring that called the null network variance 1/N. It is 1.

## Chunk 2 — `aggregator` + `__init__` + `test_aggregator` + `test_outcome8_control` (3,552 lines)

Opened at `ac8bb0e`; preconditions in `docs/review_process.md`. **Stake: verdict · latent.** The
aggregator decides which outcomes a real analysis may report; no lock-in has run.

### Round 1 — commitments lens (at `ac8bb0e`)

Eight findings. **Five E1s went to the owner**: K1, K2 and K3 whole, and the residues of K4 and K7.
A sixth question followed when I overstepped: while writing K1's text I replaced §10's "modified"
outcomes with "leave the confirmatory set", which settles a question the owner had not decided.
I caught it before committing and asked. All six were decided on 2026-09-25, amendment 2026-09-25
(fourth entry), each on the recommended option.

The agent walked the protocol rather than the code, and drove the real `aggregate_verdicts` on
verdict directories built with the test file's own builders. I re-ran its probes against a fresh
copy of `ac8bb0e`, and each reproduced:
- P1–P5a, the demotion map;
- P6, P8 and P9–P11;
- the mtime inversion, and Outcome 13 enumerated neither reachable nor unreachable.

**The framing fact:** `aggregate_verdicts` has no production caller, so every finding is latent
until the lock-in command exists.

| # | finding | class | disposition |
|---|---|---|---|
| K1 | **A Phase-3 calibration failure demoted in the pre-registration, halted in the proposal, and in the aggregator demoted only the rejection outcomes {1, 3, 4, 6, 7, 12}**, leaving 2, 8 and 11 confirmatory on the same failed Test A | `E1 · verdict · latent` | **owner: block lock-in.** §6.8's preamble and §10 now carve Phase 3 out as disqualifying, as the proposal said. Sub-question: demoted outcomes are **unreachable**, not "modified" (§10's example was "Outcome 1 without the Phase 5 component"; no modified form was ever defined). Code: §6.8.1/§6.8.2's Test-A arm and the event-set gates are BLOCKING |
| K2 | **A §9.3 failure refused the whole lock-in** where the protocol blocks "the tests that consume it" and §10 makes Phase-4 enrichment descriptive. Outcome 13 was on neither list | `E1 · verdict · latent` | **owner: demote the consumers, 1, 3, 4, 5 and 13**; Outcome 5 is reported descriptively; Phases 3 and 5 proceed. The same for the descriptive-only zone. Fixed at both producers, `aggregator` and `phase4_anomaly_scan.VERDICT_ZONE_SEVERITY` |
| K3 | **§6.8.4 demoted {4, 12}**, though 1 and 6 route on the same §7.6 locus; no generator other than (ii) had a slot | `E1 + E2 · verdict · latent` | **owner: {1, 4, 6, 12}**; a failed generator (iii) demotes 6, and (i) and (iv) demote nothing. (iii) has no verdict yet (the K4 build), so 6 is demoted until it does |
| K4 | **§6.8(v): the aggregator read the per-window proxy verdict, not the set-level control the owner named on 2026-09-25, labelled every failure a reported finding, and routed nothing** | `E2 + E1 · verdict · latent` | **owner: a harness that never rejects is refused**; an (a) failure or an absent window is a reported finding. Code: the set-level verdict is read under its own id, its failures are labelled from structured fields with §7.4's binding scope, and the per-window verdict is ignored with a WARNING. S2/S3/L5/F1 carries closed here |
| K5 | **A §6.8.5(a) Type-I failure only warned, as a "reported finding"** | `E2 · verdict · latent` | (a) demotes 1, 3, 4, 5, 13 and fails closed on a missing arm; (b)'s shortfall is the reported finding. The test fixture now carries the producer's `type_i`/`positive` arms |
| K6 | **§9.1, §9.2 and §6.8.3 gated on the legacy sweep; the amended gate was built and read by nothing; unknown ids were skipped** | `E2 · verdict · latent` | the gates read the event-set verdict (`EventSetCalibrationResult`) under its id; the legacy sweep is ignored with a WARNING; unknown ids are refused. **The writer is chunk 4's**, so lock-in is refused until it exists, which is the honest state |
| K7 | **The config audit pinned none of the registered values that decide whether a control could fail** (B, depth, window, seed, c), accepted main-set dates for §6.8.2, and accepted a synthetic §6.8.1 | `E2 + E1 · verdict · latent` | **owner: at least 200 replicates** (measured: `phase6_diagnostics.md` 2026-09-25 §3); **a synthetic §6.8.1 is refused**. B, depth, window, seed and geometry are audited, as are §6.8.2's tuning-set dates and the selected c on every Test-A control |
| K8 | **The lock-in gate was neither registered nor wired; Outcome 13 was not enumerated; Outcome 7's reason was stale; the mtime rule inverts §9's order** | `E5 + E2 · record/verdict` | four registry entries added; stale notes fixed; 13 enumerated; the Outcome-7 reason corrected. **The mtime rule is carried to lock-in time**: a content cross-check needs the `registered.yaml` schema |

**Off-surface, and mine.** Round 8's §6.7 floor transcription left §7.2 quoting the stale
2.82×10⁻³. That entry was itself about a cascade stopping one section short. Corrected, with the
third amendment entry's affected sections amended the same day.

**Verification:**
- **Tests:**
  - `test_aggregator.py` was rebuilt. Its event-set and set-level Outcome-8 fixtures start from
    `asdict` of a real tiny run, overriding only the fields the gate reads, so the reader is
    pinned to the producer's shape.
  - It now has 101 cases: every row of §10's map (demoting exactly its set), every blocking
    gate, every new refusal, and every outcome accounted for. *(Not quite, round 2's C7:
    §6.8.2's half of the Phase-5 row and of the 200-replicate refusal was exercised by no test;
    both are pinned now.)*
  - One test in `test_event_set_calibration.py` checks the resolved-seed echo.
- **Power:** 20 perturbations, each caught; control 110 passed.
- **Protocol gates** (104), registry (0 violations), `proposal_v2.pdf` rebuilt.

**Carried:**
- **chunk 3:** `uniformity` never sets `synthetic_stand_in`, so a real-archive §6.8.2 verdict would
  be refused; the whole-window Test A carry stands.
- **chunk 4:**
  - the verdict writer for `EventSetCalibrationResult` and the set-level Outcome-8 result, under
    their two ids, called by the driver;
  - echo `alpha_type_i`;
  - the (iii)/(iv) set-level build, which retires the unbuilt-(iii) demotion;
  - the carries already listed.
- **lock-in time:** the mtime rule becomes a content cross-check; `git_dirty` (C4/I7).
- **For the remaining lenses:**
  - **claims:** the agent's list is mostly closed by this round's text fixes; still open are the
    `runners/__init__` scaffold listing and the stale comments in `test_aggregator.py` where they
    survived;
  - **invariants:** `bool(...)` reads of string values;
  - **reuse:** three hard-coded ids kept in sync by tests, and §6.9.4's α/B literals;
  - **vacuity:** prose-only Outcome-8 assertions.

### Round 2 — claims lens (at `2e58115`)

Eight findings, plus ten more past the agent's cap. **One E1 went to the owner** (C1), decided on
2026-09-25 as amendment 2026-09-25 (sixth entry), on the recommended options. `main` moved to
`fdbc260` and then `6e14a2d` during the round; neither touched the surface, and the second (the
fifth amendment entry, another session's) was committed before my protocol edits, which sit on
top of it.

I re-ran the agent's probe (`probe.py` P2–P5, P9) against a fresh `git archive 2e58115`, and
every finding reproduced. Then I ran it against the fixed code, and every prediction held:
- P3a and P3b agree: lock-in is permitted and Outcome 8 is demoted, with "never rejected" and
  "verdict missing" as the respective reasons.
- P4 demotes 1, 3, 4, 5 and 13.
- P5, the recorded job-990257 result, reads "not recorded" instead of "never rejected".
- `<absent>` replaces `<object object at …>`, and the `": :"` is gone.

**At least 7 of the 8 came from repairs**, round 1's or chunk 1's F1. The pattern is the one
chunk 1 ended on: round 1 rewrote the consumer, and the texts around it kept describing the old
consumer.

| # | finding | class | disposition |
|---|---|---|---|
| C1 | **At two controls a missing verdict scored better than a failed one.** A dead §6.8(v) harness was refused while a missing verdict only warned, so deleting it permitted lock-in. A failed §6.8.5(a) demoted five outcomes while a missing verdict warned, so deleting it restored them. The protocol text was itself ambiguous: "imposes no new lock-in gate" and "refused at lock-in" sit in one paragraph | `E1 · verdict · latent` | **owner: a missing verdict or a dead harness demotes 8, and lock-in proceeds; a missing §6.8.5 verdict demotes 1, 3, 4, 5, 13.** §6.8 items 3 and 5 and §10's table are amended. Code: both are `_OUTCOMES_DEPENDING_ON` rows, and the refusal is removed. `test_a_missing_verdict_never_scores_better_than_a_failed_one` pins the invariant for all seven gate-bearing controls. No proposal cascade (argued in the entry) |
| C2 | **Fail-closed branches reported measurements nobody made.** Each fired on `is not True` and its text asserted False: "never rejected", "not uniform", "never reaches the target" (for a curve run without its Phase-5 arm). A missing key rendered as a per-process memory address, and `"config audit: "` doubled the separator | `E5 · record · latent` | each branch now separates a missing field ("not recorded", with the value) from False. `_MISSING` renders `<absent>`; the tag is passed bare; a curve with `with_phase5` not True says so. The same split goes into `phase5_passed` (it was `bool(...)` truthiness, round 1's carry), §6.8.5(a) and (b), and the Outcome-8 set-level field. The decisions are unchanged |
| C3 | Three docstrings described the pre-round-1 gate: unknown ids "contribute nothing"; a failed §6.8.5 is "a reported finding" for {1, 3, 4, 5}; BLOCKING means "the §9 calibration steps did not pass" | `E5 · record · latent` | rewritten, with the REFUSAL and WARNING comments and `_audit_phase4_anomaly_scan`, whose always-empty blocking half is gone (it returns warnings) |
| C4 | **The five "cycle-breaking" hard-coded ids break no cycle.** No module on any cited path imports the aggregator. The package re-exports became lazy at `e404ddb`, and the Phase-4 runner claimed the reverse direction | `E5 · none · actual` | I re-checked it: importing all five producers leaves the aggregator unloaded. The comments are corrected in six places plus two test docstrings. **Whether to import the ids is carried to reuse** |
| C5 | Round 1 left five producer texts and a test class describing the old consumer: the aggregator "still reads" the legacy sweep, "consumes" the per-window Outcome-8 verdict, and "writes it verbatim into the lock-in record" | `E5 · record · actual` | corrected in `power_sweep` (four places), `event_set_calibration`, `phase4_enrichment_control` (two "owed marker" texts) and `TestTheOutcome8ReasonsAndBounds` |
| C6 | The aggregator and the package described themselves as they were before 2026-06-15: Phase-5 debt "surfaced as a WARNING", "four pass-through gates", "will hold" four runners | `E5 · none · actual` | rewritten; the package docstring lists all 13 submodules. **The `sub_window_tau=None` producer default, which the audit refuses, stays carried to chunk 4** |
| C7 | `test_aggregator.py`'s texts claimed what their assertions did not: a test named "2, 8 and 11" asserted {2, 11}. **§6.8.2's half of the Phase-5 row and of the replicate refusal was exercised by no test** (mutants M1 and M2 passed all 101) | `E4 · verdict · latent` + E5 | renamed to `…2_and_11`. The test now fails every row and asserts the failing gate keys equal `_OUTCOMES_DEPENDING_ON`, so "every" is true. §6.8.2 rows were added to both tests, and the Outcome-5 docstring and the severity comment were corrected. **M1 and M2 are killed** (P13, P14) |
| C8 | `test_outcome8_control.py` presented the per-window control as the {1, 6, 8} evidence and quoted a routing comment F1 had replaced; a cited line number had drifted into a docstring | `E5 · none · actual` | module docstring, `TestAggregateVarianceRatio` and the seeding citation corrected (now `_seed_for_cell_sim`) |

**Past the cap, all fixed:**
- The `LockInVerdict` "empty iff" claim; the list is never empty today.
- Two cited test names that exist nowhere.
- The git-sentinel message; since I7 it means the source tree is not a repository, git is missing, or the call timed out.
- The stand-in message, which now names each control's real substrate.
- The SEVERITY comments.
- `_audit_config_for`'s "two paths" (there are four).
- `test_aggregator.py`'s §6.8.2-only header.
- `_OUTCOMES_DEPENDING_ON`'s "Phase-5 null" for Outcome 6.
- `power_sweep`'s "the aggregator's audit compares the list in order". It no longer audits that verdict; the event-set echo it does audit carries the same hazard, which is chunk 4's `c_grid` carry.

**Verification:**
- **Tests:** `test_aggregator.py` has 125 cases. The all-pass directory carries a passing §6.8.5 verdict, and gives 5 warnings.
- **Power:** 16 perturbations, each caught (exit 1); control 125 passed. P1–P4 revert C1's four pieces, P5–P12 revert C2's splits, P13/P14 are the agent's M1/M2, and P15/P16 are the helpers' `envelope is None` guards.
- **Scope of the other edits:** outside the aggregator and its test, every file changed is AST-identical to `HEAD` with its docstrings stripped, so those edits are comments and docstrings only.
- **Gates:** ruff; `mypy src tests` (376 files); `tests/audit` 502 passed (amendment and measurement cascades, and the registry); the Phase-4 aggregator tests 9 passed.

**Carried:**
- **The fifth amendment entry's own implementation**, another session's amendment of the same day: "the lock-in aggregator's §9.3 row" is listed there as owed, with retiring `block_length` and re-specifying `phase4_enrichment_control`. Until it lands, the aggregator still demotes 1, 3, 4, 5 and 13 on a missing or failed §9.3 verdict and on the descriptive-only zone, neither of which the adopted §6.6 test has. I left it alone rather than build half of another amendment's Phase-4 rebuild. **§6.8's preamble still says a §9.3 failure demotes**, a sentence that entry's cascade did not reach; flagged, not edited.
- **reuse:** import the five ids now that no cycle requires the literals; `_SEVERITY_WARNING` in `phase4_anomaly_scan`; the §6.9.4 α/B, `N_CAL` and 900 literals.
- **invariants (next):**
  - `_values_equal` reads `True` as 1 for integer keys;
  - a `calibration_pending` Phase-4 zone produces no finding;
  - the event-set `m_events` / `n_baseline_per_event` are unaudited (also chunk 4).
- **vacuity:**
  - "rejection rate 1.0" at ρ = 0.4 in `TestOutcome8WindowAndVerdict` is a single replicate (measured 1.0 at 0.4, 0.0 at 0.5);
  - the Outcome-5 test asserts only Outcome 5.
- **chunk 4:** the 990257 record lacks `harness_informative` and the `monotonic_tolerance` echo, so
  the gate refuses it (config audit) and demotes Outcome 8 as "not recorded"; the writer must
  re-derive both or the control be re-run (disclosed in the sixth entry).

### Round 3 — invariants lens (at `b0e83ed`)

Eight findings, and seven past the cap. **Four owner decisions**, recorded as amendment 2026-09-25,
eighth entry:
- I1, replicate counts: a rule, derived and then confirmed;
- I4's M;
- I5, the Phase-5 arm;
- past-cap item 6, §6.8.4's c.

§6.8.5's floor under the new rule, 9,900, was not in the floors I first listed, so it went back to
the owner separately.

The agent drove the real `aggregate_verdicts` on 199 directories built with the test file's own
builders, and I2 also through the real §6.8.5 producer and writer. I re-ran its probes against a
fresh `git archive b0e83ed` (`/tmp/claude-1000/main/c2r3_verify`), and each reproduced. It had no
incident; it was cut off by the rate limit only while re-running one optional grep, after its report
was complete.

**The finding that matters most, I1.** The record's §9.1 selection ran 2,000 replicates only
because a flag said so. Every producer and the driver defaulted to 200, the count at which amendment
2026-08-24 records a Type-I arm selecting the wrong c, and the gate read no count at all.
`docs/phase6_diagnostics.md` 2026-09-25, second entry, has the exact exclusion probabilities and the
floors.

| # | finding | class | disposition |
|---|---|---|---|
| I1 | **The gate accepts any replicate count** on every control but §6.8.1/§6.8.2, and every producer default for the §9.1 selection is 200 | `E1 · verdict · latent` | **owner: floors from resolution, the one-tenth rule, all gates.** A rate compared with a cut p₀ needs SE at the cut ≤ min(p₀, 1 − p₀)/10; the 0.05 monotone allowance covers 2 SE of a step; a median needs relative SE ≤ 5%. Floors: selection 1,900; curves 800; set-level §6.8(v) 900; Phase-5 floor 400; §6.8.4 400; **§6.8.5 9,900** (asked separately); the §9.2 median from its own spread. The rule is one helper in `calibration_utils` (`replicates_for_cut`, `replicates_for_step_allowance`, `median_relative_se`). The producer and driver defaults are the floors, and the gate refuses below them. The recorded curve (100), set-level §6.8(v) (100) and Phase-5 floor (200) are below theirs: they stay provisional, and the pre-lock re-run at the exact M must meet the floors |
| I2 | §6.8.5 had no config-audit row, so re-running it at another seed or α until (a) passed cleared five demotions | `E3 · verdict · latent` | row `{seed: RNG_SEED, alpha: 0.01}`; the fixture echoes the producer's `seed`, `alpha` and `n_reps` |
| I3 | **The audit read only the top-level echo, while the decisions come from sub-results** that carry their own B, geometry, seed and c. The all-pass fixture itself was a B = 100, L = 4, T = 60 s, whole-window calibration with its threshold at c = 1.0 | `E3 · verdict · latent` | `pass1_curve.*`, `final_curve.*`, `selection.{B, c_grid}`, `threshold.B`, and the Outcome-8 `curve.*`/`dual_c1.*` are audited. The final curve and the threshold must be at the selected c. The builders now regularise every sub-result |
| I4 | `m_events` and `n_baseline_per_event` unaudited: a calibration at M = 1 was accepted | `E3 + E1 · verdict · latent` | N_baseline = 10 audited (registered). **Owner: M against 450** until Phase 1 fixes it, then the registered value |
| I5 | **The Phase-5 arm passed if Phase-5 power reached target anywhere on the curve**, which runs to 3ρ_w. The Test-A gate reads ρ_w, and round 1 changed the criterion without saying so | `E1 · verdict · latent` | **owner: Phase-5 power ≥ 0.80 at ρ_w**, read at the producer's exact grid point, plus monotone. The record passes (ρ\*_P5 = 2.71×10⁻⁴ < ρ_w). `phase5_rho_star` is no longer read |
| I6 | `selected_c` was read by two predicates that disagreed, so `True`, `"0.5"` or 0.7 passed as a selection and switched the c cross-checks off. `True` stood in for c = 1.0 through `_values_equal` | `E3 · verdict · latent` | one reader: a finite member of the registered grid, or none. The blocking gate uses it. A bool matches only a bool |
| I7 | `threshold` and `phase5_rho_star` were presence checks. `{}`, `False` or a negative median (every effect clears it) passed | `E3 · verdict · latent` | §9.2 blocks unless `median_mmd` is a finite number > 0, and the threshold must be at the selected c. The Phase-5 arm reads the powers (I5) |
| I8 | The set-level Outcome-8 verdict's grid-floor flags were never read, so a window unresolved below the grid went into lock-in as a measured absence under §7.4's scope | `E3 · record · latent` | labelled "unresolved below the grid", as the per-window twin is (chunk 1, L2). This consequence of S2's consumer half was left when round 1 closed S2 |

**Past the cap:**
- **Fixed:**
  - a non-string `control_id` raised `TypeError` (item 1); it now raises `ValueError`, like every other structural defect;
  - §6.8.2's event dates running backwards were accepted (item 5);
  - §6.8.4's c (item 6): the owner decided on a measured invariance. The per-level unadjusted p-values are identical across c on the same draws (`phase6_diagnostics.md` 2026-09-25, second entry). §6.8 item 4 says so, and a test pins it.
- **Left, with reasons:**
  - the `*.json` glob is case-sensitive (item 2), but a `.JSON` verdict goes unread and so fails closed as missing;
  - the monotone decision's dependence on `n` being an int (item 4) is conservative.
- **Carried:** deleting a `descriptive_only` scan verdict restores five outcomes (item 3), and the Phase-4 scan's config is unaudited (item 7). Both belong to the fifth entry's §9.3/Phase-4 rebuild; the rebuild must pin missing-never-beats-failed at any scan-derived row that survives.

**Verification:**
- **Tests:**
  - `test_aggregator.py` 171 (was 126), organised as `TestReplicateFloors`, `TestSubResultGeometry`, `TestSelectedCAndThreshold` and `TestSmallerInvariants`;
  - `test_calibration_utils.py` `TestResolutionRule`, whose oracle is the rule's inequality evaluated at n and n − 1, not the closed form;
  - `test_event_set_calibration.py` `TestReplicateDefaultsAreTheResolutionFloors` (producers, and the driver through a new `_parser()`);
  - `test_xor_ablation.py`: the default pinned at 400, and `test_the_verdict_does_not_depend_on_c`.
- **Power:** 28 perturbations, each caught, control 171 passed. P28 makes the §6.8.4 criterion read the adjusted p-values, and the invariance test catches it. `perturb.py` now sets `PYTHONDONTWRITEBYTECODE`. Earlier checks were safe regardless, because each pytest run took over a second and a stale `.pyc` needs two same-size writes within one second.
- **Gates:** ruff; mypy (379 files); `tests/audit` 504; `test_event_set_calibration.py` 104 in 21 s, with no test leaning on the old defaults.

**Carried:**
- **seams:** the chunk-4 writer must carry each stage checkpoint's own echo, since the driver's `_write` config lacks `depth` and every count, and I3's audit is only as good as that; the Phase-5 floor stage now has its own flag;
- **reuse:** `_selected_c` exists in both the aggregator and the driver with different validity rules; the five hard-coded ids;
- **vacuity:** carried items as listed in round 2;
- **linear:** dead branches (`_audit_phase4_anomaly_scan`'s `isinstance(result, dict)`; two `envelope.get("result", {})` defaults; `if not reasons: continue`); §6.8.4/§9.3 messages that print "passed=False" for an absent field; the `phase4_anomaly_scan` docstring claims about `PREREGISTERED_DEFAULTS`.

### Round 4 — seams lens (at `22417a3`)

Eight findings, and six past the cap. **Two owner decisions**, recorded as amendment 2026-09-25,
ninth entry:
- S4, the grid ρ\* is read on. The owner registered the recorded 11-point grid. A follow-up
  question registered the set-level §6.8(v) control's own grids: my first question had wrongly
  grouped them with the 11-point grid.
- S5, the §9 effect-size floors: routed into the gate.

**One error was mine, and it was in the protocol record.** The eighth entry, which I wrote in round
3, says "The lock-in gate refuses a verdict below its floor" and that it "will refuse … the Phase-5
floor (200)". Neither the Phase-5 floor nor the Test-C floor had any route into the gate, so both
sentences were false of the floors when written. The ninth entry says so, in those words, and makes
them true.

The agent worked in a `git archive 22417a3` with a one-file wrapper. It ran the real
`aggregate_verdicts` and the real driver, the driver only on pre-written checkpoints, and read the
2026-08-24 records only through copies (md5 unchanged). It ran nothing at production defaults. I
re-ran its nine probes on a fresh archive, and each reproduced. No incident.

**The finding that matters most, S1.** The eighth entry requires the curves to be re-run at 800
replicates. Doing that leaves the recorded §9.1 selection and §9.2 threshold standing beside the new
curves. The driver resumes every stage on file existence, and the gate never compared either with
the ρ\* it is defined at, so the stale pair went into lock-in (`p2_driver.py`: four "checkpoint
exists, skipping", exit 0; `p1_linkage.py`: `lock_in_permitted = True`).

| # | finding | class | disposition |
|---|---|---|---|
| S1 | The §9.1 selection and the §9.2 threshold are not tied to the curves they come from. Pass 1's α and target are unaudited; the all-pass fixture's pass-1 curve was at α 0.2, target 0.5 | `E2 · verdict · latent` | refused unless `selection.rho_selection == pass1_curve.rho_star` and `threshold.rho == final_curve.rho_star == rho_star_final` (`_event_set_linkage_failures`); `pass1_curve.{alpha, target_power}` audited. The record meets all three equalities exactly. The driver's resume-on-existence is chunk 4's |
| S2 | The selection and threshold record no seed, M, N, window, depth or τ_s, so the gate audited them on B alone. The fixture's came from a seed-3, T = 60 s, L = 4, M = 4 run | `E2 · verdict · latent` | `config_echo` on `SelectionResult`, `ThresholdBatchResult` and `TestCFloorResult`, filled by the producers (`_stage_echo`); the gate applies the geometry audit to each (`_geometry_failures`). The recorded three predate their echoes, so they stay provisional (ninth entry) |
| S3 | §6.8.3's blocking gate read a stored `gate_power_at_rho_w_passed` that no production path computes. A True over a final curve at 0.10 everywhere was accepted, while the Phase-5 sibling is recomputed point by point (I5) | `E3 · verdict · latent` | recomputed: Test-A power ≥ 0.80 at the exact ρ_w point plus monotone (`_event_set_test_a_failure`, sharing `_power_at_rho_w` with the Phase-5 arm). The record passes (1.0 at ρ_w) |
| S4 | ρ\* depends on the grid's density, which the protocol did not fix and the gate did not read. A legal 4-point grid moves pass-1 ρ\* 4.59→3.33×10⁻⁴ and the final 4.11→3.18×10⁻⁴ | `E1 + E3 · number · latent` | **owner: register the 11-point grid** (`bracket_grid(30, 900)`, nine log points plus ξ₀ and ρ_w). **Asked separately: the set-level §6.8(v) grids registered as recorded**, {0.2, 0.5, 1, 3, 9, 27, 81}·ρ_w and the dual c = 1 pole {ρ_w, 27ρ_w}, now constants the producer runs (`OUTCOME8_GRID_MULTIPLES`, `OUTCOME8_DUAL_C1_MULTIPLES`). All three reproduce the recorded grids bit for bit. §6.8.7, §6.8 item 3, Appendix A and `proposal_v2.tex` (PDF rebuilt) |
| S5 | The Phase-5 floor and the Test-C floor had no route into the gate: no field on the event-set result, and a separate verdict is an unknown id | `E2 + E1 · number · latent` | **owner: route both into the gate.** `EventSetCalibrationResult.{phase5_floor, testc_floor}`. The gate refuses a floor that is missing, off the registered geometry, or below 400 (Phase-5). It also refuses a Phase-5 floor not at the final ρ\*_P5, and a Test-C floor not at ρ\* and the selected c. The median rule applies to both. The producer now records the Phase-5 point's joint-MMD quartiles (`phase5_joint_mmd_iqr`); the Test-C spread comes from its per-replicate AUCs |
| S6 | The gate's demotions had no reader. `level_locus.py` and the registry placed the §7.4 assembly in the aggregator; it is `supervised/outcome.py`, which calls `classify_level_locus` | `E2 · verdict · latent` + `E5 · record · actual` | `LockInVerdict.demoted_by: dict[int, tuple[str, ...]]` names the failed control for each unreachable outcome, as §10's "naming the failed control" needs. The join itself is registered as `s1-lock-in-exploratory-join`, **absent**: the assembly does not yet consume it. Both texts are corrected |
| S7 | §6.8.4's audit row checked no construction: `sub_window_tau=None` (whole-window, where item 4 records 0.68 detection) and `1` were permitted | `E3 · verdict · latent` | `sub_window_tau: 3` in the row and the fixture's echo |
| S8 | The commitment registry's verdict surface described the pre-round-1 gate. Three Phase-3 slots were listed as demoting (they block), §9.3 as blocking (retired, demotes), and two keys were missing. Five notes described the legacy reads | `E4 + E5 · record · actual` | slots reclassified. `control-generator-iii` and `control-outcome8-set` added with an **argued ceiling raise** (30 → 32, argued beside `remaining` in the registry and at `VERDICT_PIN_CEILING`: the protocol grew, the count was not wrong). Notes rewritten. `grep "legacy per-small-set power_sweep verdict\|reads a DIFFERENT"` → 0 |

**Past the cap:**
- **Fixed:**
  - the `controls/__init__` docstring called the per-window Outcome-8 control the positive-detection control (item 1). It now names the set-level one;
  - `git_commit=""` was accepted (item 5); it is refused like the unavailable sentinel;
  - the set-level Outcome-8 `curve.c_phi` was unaudited (item 4); it is cross-checked against the selected c.
- **Carried:**
  - the Phase-4 rebuild's `AggregateEnrichment` has no `verdict_zone`, so a rewired scan reads an absent zone as clean; its warning cites the retired 10× bar (item 2). Both go with the fifth entry's §9.3/Phase-4 rebuild;
  - §6.8.5's producer defaults `n_reps=30` against the gate's 9,900 (item 3). It fails closed; it goes to chunk 3, with the producer;
  - `runners/__init__` exports writers for the verdicts the gate ignores (item 1) → reuse;
  - `schema_version` is never read (item 5), and three of six refusal audits are prose only (item 6) → lock-in time, with `git_dirty`.
- **Left:** `dual_c1=None`, which the producer allows, is refused as nine config deviations (item 4). That is the right outcome, since the registered pole is required; only the message is noisy.

**Verification:**
- **Tests:**
  - `test_aggregator.py` 205 (was 171), including `TestTheEventSetVerdictHoldsTogether` and `TestSeamsSmaller`. The all-pass fixture is regularised to the record's values: ρ\*sel 4.5905×10⁻⁴, ρ\* 4.1136×10⁻⁴, ρ\*_P5 2.7135×10⁻⁴, the registered grids, and both floors;
  - `test_event_set_calibration.py` 109: `TestTheStagesEchoWhatTheyRan`, and the driver test uses the new floor flag.
- **Power:** 27 perturbations plus the control (205 passed). Two needed attention:
  - P02, which dropped the final-curve comparison, **survived at first**. The only threshold test changed `threshold.rho`, which trips both pairs, so dropping one was invisible. A case now changes `final_curve.rho_star` alone, and the `rho_star_final` case's needle is made specific.
  - P03's anchor was stale.

  All 27 now fail.
- **Gates:** ruff; mypy (379 files); aggregator 205; event-set 109; Phase-4 aggregator consumer 8; XOR 34; `level_locus` 23; `tests/audit` 504. The PDF has no `??` or `[?]`.

**Carried:**
- **chunk 4 (the writer and driver):**
  - the writer must assemble the floors, every stage's echo, and the source ρ of each stage;
  - the driver must stop resuming on existence and compare each checkpoint's config with the current arguments (S1, `p8`);
- **reuse:** `_selected_c` in the aggregator and the driver; the five hard-coded ids; `PHASE4_ENRICHMENT_TYPE_I` as a literal beside the producer's `_ALPHA_TYPE_I`; the §6.8.4 floor read as the producer's own default;
- **vacuity:** `n_replicates: True` passes `isinstance(n, int)`;
- **linear:** `aggregate_verdicts`'s Raises omits the malformed-file `ValueError`; the `MEDIAN_RELATIVE_SE` docstring;
- **chunk 3:** §6.8.1/§6.8.2's `n_eggs_per_window` is the legacy 5, and the pre-registration names none (with the whole-window carry).

### Round 5 — reuse lens (at `a166322`)

Eight findings, ten past the cap, **no E1**. Every fix brings a rule to one source that the protocol already names, so none needed the owner.

The agent examined 31 candidates. It worked in `git archive` copies with a one-file wrapper, restored every mutation (md5-checked), and ran nothing at production defaults. The rate limit stopped it just after its report was complete; the report arrived whole. I re-ran all ten probes on a fresh `a166322` (`/tmp/claude-1000/main/c2r5_verify`), and each reproduced. So did:
- the five surviving mutations it claimed: both §6.8.3 monotone conjuncts deleted, §6.6's threshold moved alone, the Phase-4 consumer set amended alone, and the null floor at 20;
- R5's refusal of an amended §6.9.4 α.

**The theme is chunk 1's, one level up.** Rounds 3–4 added a second reader or a second copy beside an existing one, and wired the new rule to one of the two.

**The finding that matters most, R1.** §6.8.3's gate was decided twice and the results were ANDed:
- the S3 recomputation from the final curve;
- the orchestrator's stored `gate_power_at_rho_w_passed`.

The stored copy exists only on `run_event_set_calibration`, which no production path calls. The driver's checkpoints carry no such field. So the chunk-4 writer, built to the ninth entry's list, would have produced a verdict the gate **blocked as a Phase-3 calibration failure nobody measured** (`p_gate.py`: "assembled from driver checkpoints … permitted=False"). Neither copy's monotone conjunct was pinned.

| # | finding | class | disposition |
|---|---|---|---|
| R1 | §6.8.3's gate decided twice and ANDed; the stored copy exists only on a path production never takes, and neither monotone conjunct was pinned | `E3 + E4 · verdict · latent` | the recomputation decides alone; the stored field is a report. The two blocking cases that drove the boolean now drive the curve: power 0.6 at ρ_w, **0.9 then 0.7 (not monotone, which was unpinned)**, an unrecorded point, no ρ_w point. A stored False or None over a passing curve is permitted. Orchestrator conjunct (M-D1) → chunk 4 |
| R2 | §6.8.5's Type-I level had five copies. The gate's was a literal pinned to nothing; the producer's is pinned to the **retired** top-k threshold. Moving §6.6's `AGGREGATE_P_THRESHOLD` alone moved neither the gate's α nor its 9,900 floor, and every real §6.8.5 verdict would have been refused | `E4 · verdict · latent` | `PHASE4_ENRICHMENT_TYPE_I = AGGREGATE_P_THRESHOLD`, since §6.6 says "the decision threshold and its calibration nominal coincide". The floor follows it (19,900 at 0.005). The producer half goes to the Phase-4 rebuild's owner (another session, told) |
| R3 | The §9.1 selection's α and Type-I bound were recorded but never read (S1 wired the α audit at pass 1 only). The stored `selected_c` was read beside the powers it is decided from; the fixture itself selected 0.5 over powers for {1.0, 2.0} | `E3 · verdict · latent` | `selection.alpha`, `selection.alpha_type_i` and `threshold.alpha` are audited. **The gate re-derives the selection** from the record's own per-c powers, Type-I rates and per-replicate decisions, with the producer's `_select_c_with_tie_break` at the registered grid and bound. A record for other c's, a Type-I of 0.08, a missing c, a flipped decision or a wrong tie set blocks |
| R4 | The floors' geometry had its own audit path. A floor at seed 3 was refused while `config_audit_passed` read True | `E3 · record · latent` | the floors join the config audit (`phase5_floor.*`, `testc_floor.*`), and `_geometry_failures` is deleted (dependents: its three own lines) |
| R5 | §6.9.4's row re-typed `B_PREREG` and `DEFAULT_ALPHA` "as literals" for a cycle C4 had retracted. An amended α refused a verdict that gates nothing | `E4 · verdict · latent` | read from the producer, which pins its own 0.05; the table's docstring corrected |
| R6 | {1, 3, 4, 5, 13} typed four times and {1, 4, 6, 8} twice, each "the same set". Amending the named constant alone passed, and its (a) and (b) arms then disagreed | `E4 · verdict · latent` | `_OUTCOMES_MISSING_PHASE4_CONTROL` and a new `_OUTCOMES_READ_THROUGH_PHASE5` are referenced by name. The row tests pin literals, so the same amendment now fails 8 |
| R7 | §6.8.1/§6.8.2's 200 in three copies, and its test imported the gate's own constant: it passed at 20 and at 1 | `E4 · verdict · latent` | `uniformity.NULL_CONTROL_REPLICATE_FLOOR`, used by both defaults and read by the gate; the test pins the literal 200 |
| R8 | The Phase-5 arm's inline reader admitted NaN and inf, and reported a NaN as a measured power "below the target" (C2's class) | `E5 · record · latent` | the Test-A arm's `_number` / `_count` |

**The six carried items:**
1. **The five ids:** no divergence; every producer-id mutation fails its pin. They stay literals. The comment citing a cycle is rewritten: there is none, and the pins are why they are safe.
2. **`_selected_c`, driver against gate:** 7 of 10 inputs disagree, but the two readers do different jobs, and no verdict moves. The driver accepting a non-registered `--c-grid` → chunk 4.
3. **`PHASE4_ENRICHMENT_TYPE_I`:** → R2.
4. **The §6.8.4 floor:** sound. It is the rule by construction, and raising the default fails 23 tests.
5. **The five readers of the selection:** they agree on every input. The unread fields → R3.
6. **Writers exported for ignored verdicts:** no cost. Revisit when chunk 4's writer is exported.

**Sound:** ρ_w and every grid are bitwise identical at every site. So are the power-at-ρ_w rules (1e-12 relative, strictly ascending grids). The two quartile conventions are both type 7 (4.4e-16 over 7,400 samples; equal on real Test-C AUCs). The event-set floors are imported by name in the gate and the driver.

**Past the cap:**
- **Fixed:**
  - the set-level §6.8(v) sub-curves' own α, target and dual c were unaudited (item 1); they are audited;
  - the gate audited `final_curve.config_echo.grid` but decided on `points[].rho`, and the all-pass fixture's 3 points, one off the grid, passed (item 3). Both event-set curves' points must now be the registered 11-point grid. After R1 those points are the §6.8.3 gate's only input.
- **Left:**
  - selection and threshold counts are read from the top level only (item 2), which the producer cannot make disagree;
  - `_selected_c` for `selection_failed` None or `"false"` (item 4) is blocked anyway;
  - three re-typed producer defaults (items 5–7) are refused loudly or fixed by §9.1 and CLAUDE.md;
  - the bitwise-equal second ρ_w (item 9).
- **Carried:**
  - §9.4's pre-specified Bonferroni fallback against §6.9.4's α row (item 8) → lock-in time, with the `registered.yaml` schema;
  - `phase4_anomaly_scan`'s severity map and `_BOOTSTRAP_P_THRESHOLD` (item 10) → the Phase-4 rebuild.

**Verification:**
- **Tests:** `test_aggregator.py` 231 (was 205), with the new `TestOneRuleOneSource`.
  - **The all-pass fixture is now a record the producer could write:** 11-point curves, and a selection on the registered c grid whose hand-built records select 0.5. It had been one the producer could not write, which the lens put on the vacuity cut list.
  - Three single-source constants are tested by amending the source in a fresh interpreter before importing the gate. The oracle is the dependency, not the value.
- **Power:** 18 perturbations, each caught; control 231 passed.
- **Gates:**
  - ruff;
  - mypy, 378 files, run on a scratch copy of `a166322` plus this round's files, because the working tree held another session's uncommitted Phase-4 rewrite, whose own test file mypy flags;
  - aggregator 231, uniformity 28, xor 34, timing archive 85 (+1 xfail), Phase-4 consumer 8, blinding 3;
  - `tests/audit` 504 in the repository.

**Coordination:** another session is carrying out the §6.6 follow-ons: the Phase-4 aggregate verdict, the §6.8.5 re-spec, and retiring §9.3. It takes its `aggregator.py` hunks on top of this commit. Those include the fifth entry's §9.3 and descriptive-only rows, which carry the named set R6 introduced.

**Carried:**
- **chunk 4:** the orchestrator's monotone conjunct (M-D1; the field is a report now); the driver's non-registered `--c-grid`;
- **vacuity:** the Phase-4 scan id pin sits in a 9-minute file;
- **linear:** `aggregate_verdicts`'s Raises omits the malformed-file `ValueError`; the `MEDIAN_RELATIVE_SE` docstring; `phase4_enrichment_control.py`'s false-cycle comment (the Phase-4 rebuild's file).

### Round 6 — test-vacuity lens (at `c71ffff`)

Eight findings, four past the cap, **no E1**. Six suspects were retracted by the lens itself.

**The surface changed under the review between rounds 5 and 6.** Another session retired §9.3 and added a Phase-4 scan audit row (`b39e8ff`, `c71ffff`; amendment 2026-09-25, fifth entry). This round read those tests too; no earlier lens had.

**How the lens worked.** A session limit cut its first run off before it produced any finding. It resumed from its transcript and checked its scratch copy against a fresh `git archive c71ffff`. It ran:
- 31 perturbations;
- 18 re-runs against its prototype repairs;
- a runtime sweep deleting each of the audit's 146 keys in turn.

It never touched the repository. I re-ran its 16 surviving perturbations on a fresh `c71ffff` (`/tmp/claude-1000/main/c2r6_verify`); every one survived. Its three consequence probes (a claim inside a tie, the tiny Phase-4 constants, the missing Outcome-8 fields) reproduced on the clean source.

**The finding that matters most, F1.** The config audit is a conjunction over keys, and the all-pass fixture echoes every registered value. So deleting a key removes a conjunct no test was ever false on: **82 of the 146 single-key deletions left the file green.**
- Among them are the event-set row's `target_power` and `alpha`, which §6.8.3's blocking gate decides against.
- With either deleted, a final curve at target 0.5 with power 0.6 at ρ_w **passed a Phase-3 blocking gate at a target the protocol never registered**.
- The same holds for reading the target from pass 1 instead of the final curve, for Outcome 8's deflation bar, and for 9 of the new Phase-4 row's 14 keys.

| # | finding | class | disposition |
|---|---|---|---|
| F1 | No fixture makes an audit key false on its own; 82 of 146 key deletions pass | `E4 · verdict · latent` | per-key refusal cases: the event-set final curve's α, target and tolerance; Outcome 8's deflation, α, target and both dual grids; the Phase-4 row's nine unpinned keys (values off Appendix A / §6.6). **Plus `test_every_registered_value_is_audited`**: each row's key set, typed in the test. It kills deletions that no per-key case can reach because they come through a shared spread (§6.8.2's `B`: survives `c71ffff`, fails here) |
| F2 | §9.1's re-derivation: every case changed the claim and the tie set together, so the comparison of the claimed c alone was never false. A record claiming 1.0 inside a {0.5, 1.0} tie would lock in at 1.0 | `E4 · verdict · latent` | `test_a_claim_inside_a_tie_is_checked_against_the_rule`: claim 0.5 passes, claim 1.0 blocks. Oracle §9.1: "the smallest such c is chosen" |
| F3 | **The audit of the Phase-4 row's two tiny constants could not fail.** `abs_tol=1e-12` accepted every value in [0, 1e-12] for `zero_tolerance` (1e-15) and `svd_rcond_factor` (eps): 0.0 and 450× both passed. The comparator's own docstring claimed the opposite | `E3 + E4 · verdict · latent` | `_values_equal` has **no absolute tolerance**. JSON round-trips floats exactly, and no registered float is 0.0 (enumerated over every row). The docstring is corrected, and `test_the_registered_tiny_constants_are_audited` covers four cases |
| F4 | The set-level Outcome-8 curve's own replicate floor was never exercised | `E4 · verdict · latent` | `o8-curve` case in `TestReplicateFloors` |
| F5 | `test_a_registered_constant_follows_its_source` (round 5) read the gate's constants, not its decisions. A literal re-typed at the use site (`n < 200`, `9_900`) passed it, which is R2's defect re-entered | `E4 · verdict · latent` | `test_a_decision_follows_its_source`: it amends the source in a fresh interpreter, then calls the deciding function at the new floor and one below |
| F6 | A missing `phase5_monotonic` read "is not monotone", and a missing `clean_window_exists` carried §7.4's binding "narrow, impure band" scope, so the record stated measurements nobody made (C2's class). The test named "says not recorded" asserted it for one field of three | `E5 + E4 · record · latent` | source: absent is split from `False` in both branches ("whether … is not recorded"). The test asserts it for all three |
| F7 | The odd-N guard was "refused at entry" by name only: moved after the cells, it passed | `E4 · none · latent` | a spy on `_run_phase5_cell`; nothing may run first |
| F8 | `test_magnitudes_that_share_a_discrimination_run_draw_independently` read no draw: its key set came from local constants, and the ratios differ whenever the magnitudes do | `E4 · none · latent` | a spy records `BinomialNullGenerator.generate`'s seed per magnitude: four distinct seeds |

**The five carried items:**
1. **Prose-only Outcome-8 assertions:** not vacuous. The needles are branch-specific, and prose is the only output there is. → lock-in time: a typed `reported_findings` field, like S6's `demoted_by`.
2. **"Rejection rate 1.0" at ρ = 0.4 from one replicate:** retracted as vacuity. Across seeds 3–8 the test fails rather than passing at the other seed. → the docstring goes to the linear cut list.
3. **The Outcome-5 test:** retracted. The demotion rows are pinned by `TestAllCalibrationFail`'s key-set equality. This test is also the fast file's only pin of the scan id literal, so it is kept.
4. **`n_replicates: True`:** an equivalent mutant. Every floor is ≥ 200, and True == 1 is refused on magnitude. **Score campaign mutants on `_count`'s bool clause as equivalent** while every floor exceeds 1.
5. **The Phase-4 id pin in a 9-minute file:** sound. It runs in 3 s under `-k`, and the fast file pins the literal too (item 3).

**Past the cap:**
- **Fixed:**
  - the legacy-verdict test now compares reachability with the baseline, not only `lock_in_permitted` (item 1);
  - a `median_mmd` of exactly 0.0 is a threshold case, closing `<=`→`<` (item 3).
- **For the campaign:**
  - `test_one_egg_…`'s stated mutant (`>= 2`→`>= 1`) is **equivalent**, since the merged guard `n < 2 or n % 2` equals `n < 1 or n % 2` over the integers (item 2);
  - the round-trip test's first assertion is reflexive (item 4). Its `nextafter` halves carry the content.

**Verification:**
- **Tests:**
  - `test_aggregator.py` 261 (was 233);
  - `test_outcome8_control.py` 58;
  - the Phase-4 file's aggregator tests, 16.

  F7's and F8's spies use the `monkeypatch` fixture. F8's subclasses the generator from its defining module, since mypy's strict mode does not follow the re-export.
- **Power:** 22 perturbations, each caught:
  - the lens's 16 survivors;
  - F3's and F6's source restores;
  - two past-cap perturbations;
  - a §6.8.2 `B` deletion, which only the key-set test catches.
- **Gates:**
  - ruff;
  - mypy, 376 files, on a scratch copy of `c71ffff` plus this round's files;
  - `tests/audit` 504, in the repository.

**Carried:**
- **linear** (cut list):
  - `_event_set_result(gate=…)` and `power_at_rho_w` are decorative since R1;
  - stale docstrings: `TestOutcome8WindowAndVerdict`'s "already visible to Test A" (one replicate), and `test_one_egg_…`'s stated mutant;
  - `_check_blocking_gates`'s `selection_failed is not False` is redundant with R3's re-derivation;
- **lock-in time:** a typed `reported_findings` on `LockInVerdict`.

### Round 7, pass A — linear lens (at `c94f2b8`): `aggregator.py`, `__init__.py`, `test_outcome8_control.py`

The chunk grew from 3,552 to 6,011 lines during review, so the linear round runs in two passes. Pass A read 3,263 lines top to bottom; pass B (`test_aggregator.py`) follows as a separate agent.

**Six findings, five past the cap, no E1.** Every finding is self-inflicted, introduced by this chunk's own rounds; L4 is partly pre-existing. The lens drove the real `aggregate_verdicts` with the test file's own builders. I re-ran its eight probes on a fresh `c94f2b8` (`/tmp/claude-1000/main/c2r7a_verify`), and each reproduced, including the `ZeroDivisionError`.

**The finding that matters most, L1.** The set-level §6.8(v) verdict decided Outcome 8's reachability and findings from **stored booleans** sitting next to the curve they are computed from:
- a dead curve stored as `harness_informative=True` left Outcome 8 reachable;
- a non-monotone curve stored as monotone reported nothing.

S3, R1 and R3 had moved §6.8.3's gate and §9.1's selection onto their recorded curves; this verdict was never moved. The all-pass fixture itself stored `clean_window_exists=True` beside a two-point curve, against a seven-point echo, whose own window was absent.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | §6.8(v)'s flags read as stored, beside the curve they derive from | `E3 · verdict · latent`, self-inflicted (`2e58115`, `64a2d72`) | **the producer's rule is extracted** to `event_set_calibration.derive_outcome8_window` and is **byte-identical** (three tiny runs, asdict md5 equal before and after). The gate re-derives every flag from the recorded curve at the registered α, target, deflation bar and tolerance; the stored flags are reports. The curve's and dual pole's points must be their registered grids. The fixture is rebuilt on the 7-point grid from six named profiles, each with hand-derived flags, which a new test checks against the producer's rule |
| L2 | The §9.1 re-derivation raised `ZeroDivisionError` from `aggregate_verdicts` at 0 replicates, losing the refusal already computed | `E3 · none · latent`, self-inflicted (R3, `e321896`) | n < 1 reads "cannot be re-derived" |
| L3 | `selection_failed is not False` changed no decision in 168 enumerated records, and printed "selected_c=0.5 is not a c of the registered grid" of c = 0.5 | `E5 · record · latent`, self-inflicted (`22417a3`, `e321896`) | the operand is deleted; the re-derivation's message states `selection_failed` as recorded and as re-derived |
| L4 | A missing floor flag read as a measured absence with §7.4's binding "narrow, impure band" scope; and Phase 5 never reaching 0.80 read as a narrow band, when there is no band at all | `E5 · record · latent`, part self-inflicted | folded into L1, since the flags are derived and never missing. A detection bound of None reads "(a): never reaches the target … no detection band" |
| L5 | An empty, blank, non-string or null `git_commit` was reported as the sentinel `'unknown'` and blamed on the runner, which never writes one | `E5 · record · latent`, self-inflicted (`bbc4da5`) | each is reported as itself; the verdict docstring is corrected |
| L6 | The module's and `_audit_run_integrity`'s refusal lists missed the ρ linkage, grid points and §9 floors; the audit table's "no re-typed literals" was false of N_cal and T* | `E5 · none · latent`, self-inflicted | lists completed; N_cal and T* are read from the producer, and a subprocess test amends each source and sees the gate follow |

**Carried items, each disposed of:**
1. **`Raises` omitted the malformed-file `ValueError`:** fixed. A directory named `*.json`, which escaped as `IsADirectoryError` (past the cap), now raises `ValueError`.
2. **The `MEDIAN_RELATIVE_SE` comment:** now names the Phase-5 floor.
3. **`selection_failed`:** → L3.
4. **"Rejection rate 1.0":** the docstring now says it is one draw at seed 3.
5. **`test_one_egg_…`'s mutant:** equivalent since F2; the docstring says so.
6. **§6.8.4's "failed (passed=False)" for an absent field:** C2's split applied ("not recorded"). §9.3 is retired, so its half is moot.
7. **Dead branches:** confirmed dead and left, since they are defensive and cosmetic.

**Past the cap:**
- **Fixed:**
  - alias keys ("0.50" beside "0.5") collapsed onto one c; a map longer than the grid now cannot be re-derived;
  - `IsADirectoryError` (above);
  - the "K6" citation is now K4;
  - `demoted_by`'s docstring now says 7, 9 and 10 have no gate entry;
  - the comment naming `_OUTCOMES_MISSING_PHASE5_POWER_CONTROL` as Outcome 8's tracker.

**Protocol lead, off-surface, the other session's:** the fifth entry's cascade stopped short. The §6.8 preamble (`pre_registration.md:290`) still says a §9.3 failure demotes the Phase-4 outcomes. §9.4 (line 905) runs "alongside §9.1–§9.3", and Appendix A's footnote (line 1124) still lists the block length. The fifth entry's "Sections affected" omits the preamble. I sent the evidence and options to the session carrying out the fifth entry's follow-ons, for the owner: (a) transcribe and amend the entry's sections, (b) disclose. This is the third cascade to stop one sentence short.

**Verification:**
- **Tests:** `test_aggregator.py` 291 (was 261), including `TestTheLinearRound`; the Outcome-8 tests are rebuilt on the profiles. `test_outcome8_control.py` 58; `test_event_set_calibration.py` 109; `test_calibration_utils.py` 42.
- **Power:** 14 perturbations, each caught; control 291 passed. They are:
  - the three stored-flag reads restored;
  - the Outcome-8 grid check dropped;
  - L2 through L6;
  - the alias key and directory fixes;
  - the producer rule's `>` loosened to `>=`, which the profile test catches.
- **Gates:** ruff; mypy (376 files, on a scratch copy of `c94f2b8` plus this pass's files); `tests/audit` 504 in the repository.

**For pass B (`test_aggregator.py`):**
- `TestValuesEqualToleranceBand`'s docstring still cites `abs_tol=1e-12`;
- `_event_set_result(gate=…)` and `power_at_rho_w` are decorative since R1;
- this pass's new tests have had one reader.

### Round 7, pass B — linear lens (at `d79e034`): `test_aggregator.py`

**Seven findings, five past the cap, no E1.** Six are self-inflicted and LB6 is mostly pre-existing. The lens read all 3,021 lines against about 2,120 of the aggregator's and the producers' slices it imitates. I re-ran its three probes on a fresh `d79e034` (`/tmp/claude-1000/main/c2r7b_verify`), and eight of its surviving perturbations: A1, A3, M1–M3, M5–M7. Each reproduced.

**The finding that matters most, LB1.** L1's defect, one field further out. §9.1's selection point, §9.2's threshold and both §9 floors are tied to the curves' ρ\* and ρ\*_P5, and **those were read as stored, never from the points they come from**. A final curve whose points cross 0.80 at 4.6×10⁻⁵ carried a stored ρ\* of 4.1×10⁻⁴, and the threshold and Test-C floor measured there were accepted. The all-pass fixture's own stored ρ\* were 15–97% off its curves, so every "permitted" test ran on a record the producer could not write. All six recorded curves re-derive bit for bit (the lens checked every ρ\* and ρ\*_P5 in the 2026-08-24 and τ₃ checkpoints), so the repair moves no recorded number.

| # | finding | class | disposition |
|---|---|---|---|
| LB1 | Each curve's ρ\* and ρ\*_P5 read as stored, never from its points | `E3 · verdict · latent`, self-inflicted (`bbc4da5`, `e321896`) | the gate re-derives pass 1's and the final curve's ρ\*, and the final ρ\*_P5, with the producer's `interpolate_crossing` at the registered target, and refuses a mismatch. **The fixture's linked values now come from its own points** through a crossing rule written in the test, so the fixture cannot agree with the gate by sharing its function. The 2026-08-24 constants are gone. Tests: a stored ρ\* off its points, per curve and field, and one point moved |
| LB2 | Nine audited values, among them §6.8.1/§6.8.2's registered K–S α for a **blocking** gate, were pinned by nothing: the fixtures read them from the table under test. `uniformity.DEFAULT_KS_ALPHA` at 0.001 passed both files | `E4 · verdict · latent` | typed as literals, as the Phase-4 fixtures already were: α 0.05 (§6.8 items 1–2), AR ρ 0.5 (item 4), the 0.80 threshold; the unregistered 0.05 offset and five eggs per window as change detectors |
| LB3 | The registered bars the gate re-derives with were unpinned at every reader, because every test curve sat far from every bar. α 0.5, target 0.90, deflation bar 0.30, O8 tolerance 0.35, §6.8.3 tolerance 0.15 and the Phase-5 arm's 0.09 each passed | `E4 · verdict · latent`, self-inflicted | **eight boundary profiles, one count apart on the 900-replicate lattice:** 45/46 against α (strict), 720/719 against the target (**my first "reaches" profile climbed on to 1.0 and also reached 0.90, so the target survived its power check; it now plateaus at 720/900**), falls of 45/46 against the tolerance, and 89/91 against the deflation bar. Also 40/41 falls on the 800-replicate event-set curve at both monotone readers. Every new profile's hand-derived flags are checked against the producer's rule |
| LB4 | `detection_at_grid_floor`, the fourth stored flag, had no "stored wrong" case: reading it as stored brought back I8's defect in both directions | `E4 · record · latent`, self-inflicted | two rows added |
| LB5 | The fixtures stored derived fields their curves do not derive: the O8 bounds were still the tiny run's, and `power_at_rho_w` was 1.0 or 0.4 by `gate` | `E5 · none · latent`, self-inflicted | stored from the curve: the bounds from the test's crossing rule, the routing from the ρ_w point, `power_at_rho_w` from the ρ_w power. The profile test checks the producer's bounds against the same rule |
| LB6 | L6's T\* test covers the event-set rows only. `uniformity` and `xor_ablation` type their own 900, depth 5 and B 10,000, so an amendment made at L6's source would refuse every real §6.8.1, §6.8.2 and §6.8.4 verdict (R2's shape; it fails closed) | `E4 · verdict · latent`, mostly pre-existing | **carried to chunk 3**, whose producers these are: one registered headline T\*, depth and B read by every producer default and by the audit. The test says which rows it covers |
| LB7 | Stale texts: the tolerance band's `abs_tol=1e-12`; "paired 2-SE band (about 0.023)" (0.023 is the independent one; paired is 0.020); "0.85 only at 3ρ_w"; a decorative `gate=False` | `E5 · none · actual`, self-inflicted | corrected; the argument dropped |

**Past the cap:**
- **Fixed:**
  - `_tie_0_5_and_1_0` now updates `power_se_by_c` (item 2);
  - `_outcome8_window`'s ρ ≤ 0 branch reported "does not record … power" of a curve that records it (item 3); it now names the positive ρ. A test pins the guard, whose removal survived and is not equivalent;
  - the stored-gate test now covers an absent key (item 4).
- **Left:**
  - dead fixture parameters (item 1): `_power_sweep_result`'s five, `_phase4_scan_result`'s non-enriched branch, `_timing_archive_result(rejected=False)`. Cosmetic;
  - `TestStructuralErrors` pins prose with `match=` over four `ValueError` guards (item 5). This is pre-existing and needs typed exceptions to fix → lock-in time, with `reported_findings`.

**For the campaign:**
- `_outcome8_window`'s `except ValueError` is unreachable, so that mutant is equivalent;
- **single-test kills:** `_by_registered_c`'s length conjunct, L2's `n < 1`, `abs_tol=0.0`, and the threshold median's n = 170 edge.

**The fifth entry's §9.3 residue (pass A's lead):** the owner chose option (a). The other session transcribes the preamble, §9.4 and Appendix A's footnote in its 2026-09-26 amendment entry, and corrects the fifth entry's "Sections affected".

**A defect of mine, outside this surface.** The acquisition commit `c168c7d`'s new cleanup test patched `mfl.os` and failed `mypy src tests`: I had run ruff and pytest on it, not mypy. Fixed in `2084095`; the cleanup mutant is still killed.

**Verification:**
- **Tests:** `test_aggregator.py` 319 (was 291); the Phase-4 file's aggregator tests 16.
- **Power:** 12 perturbations, each caught: LB1's check removed, LB2's three survivors, M1–M7, and the ρ ≤ 0 guard. The target perturbation needed the profile fix above to be caught.
- **Gates:** ruff; mypy (376 files); `tests/audit` 504.

**Chunk 2's seven lenses are done.** Next is the chunk-2 mutation campaign.

### Mutation campaign (`cr2`) — scored and adjudicated; chunk 2 closes

Atlas `1012389`, 464 mutants of `aggregator.py` at `933c39d`. The full record is in `docs/phase6_diagnostics.md` 2026-09-26.
- **Rates:** **83.2 %** at the campaign commit (377 of 453 decided), and **94.9 %** at HEAD.
- **The 76 survivors and 3 unreached:** 53 were test gaps, each closed in `TestTheChunk2Campaign` and replayed; 10 are equivalent, 1 unreachable, and 15 prose.

**What the campaign found that the seven lenses did not:**
- **The outcome-number-to-name map was never read by a test** (24 mutants). It is now compared with §7.4's table.
- **`_rho_star_failures`, written in pass B the day before, had seven gaps** of its own: zero and missing ρ, a curve that never crosses, and the Phase-5 skip. That is the round-by-round pattern again: the newest code has had the fewest readers.
- **The median rule's "at most 5%" was untested at its edge.** Exact-edge inputs were found by an ulp search, and one ulp over is refused.

**`__init__.py`** changed after its review: another session removed three §6.8.5 runner names on 2026-09-26, in its §6.8.5(a) split. That is outside this chunk's measurement.

**Chunk 2 is closed:** seven lenses over eight rounds (the linear lens ran two passes), 61 findings (8 in each of rounds 1–6, then 6 and 7), 13 owner E1s in four amendment entries, and the campaign.

## Chunk 3 — `uniformity` + `xor_ablation` + their tests (2,621 lines)

Opened 2026-09-26. The surface, preconditions and carries are in `docs/review_process.md`. `block_length` left the plan with §9.3's retirement (`c71ffff`, another session).

### Round 1 — commitments lens (at `dea0f57`)

**Seven findings; three E1s went to the owner** (K3, K4, K5), plus K7's disposition and a follow-up on K3's geometry. All were decided on 2026-09-26, each on the recommended option: amendment 2026-09-26 (fifth entry) for K3, K4 and K7, and the design notes for K5. `main` moved to `6744972` during the round through another session's commits. None of them touched the surface or anything it reads, so every finding holds at HEAD. I re-ran the agent's five probes (`p1_construction` … `p5_d2`) on a fresh `git archive dea0f57`, and each reproduced.

**The framing fact:** `run_pseudorandom_control`, `run_shuffled_event_control` and `run_xor_ablation` have **no production caller**. Only the lazy re-exports and the tests reach them, and the §6.8.4 re-verification script calls the runner's private helpers. So every stake is `latent`. Of §6.8 items 1, 2 and 4, none had a registry entry of any status.

| # | finding | class | disposition |
|---|---|---|---|
| K1 | **§6.8.1/§6.8.2's Test-A arms ran §5.1's whole-window m = 1 echo, not §6.1's Test A.** Measured: the fed features equalled `subpath_expected_signature(net, tau=T)` exactly. On an era-imbalanced null at T\* the headline construction's Type-I was 0.265 (K–S fails) while the echo's K–S passed | `E2 · verdict · latent` | the draw now goes through `_null_subpath_features` (§5.1's builder at `sub_window_tau`, default τ_s\* = 3) and the confirmatory `run_test_a_on_features`, which honours Test A's B guard (below B = 10,000 only with an exploratory reason). `sub_window_tau` is echoed, and the gate audits it for both controls. No protocol change: item 1's "Run Phase 3 Test A" already meant §6.1's |
| K2 | **§6.8.2's procedure is unimplemented and was unregistered; `event_dates` is inert** (two ranges at one seed give identical streams), though the docstring called it seeding entropy and said the real path needed no amendment | `E2 · verdict · latent` + `E5 · record · actual` | registered `s1-shuffled-event-control` (absent) and `s1-null-control-ks-criterion`; both false docstring claims corrected. The gate's refusal of every verdict this module can write is the honest state until the real path exists |
| K3 | **§6.8.4's magnitudes, geometry and 0.80 threshold were unregistered, yet audited as pre-registered.** At N = 5 the defaults sat ~100× (i) and ~10× (ii) above the detection edge; at ρ = 0.05 the check fails (0.60) | `E1 · verdict · latent` | **owner: magnitudes at a measured edge**, the smallest factor-2 grid point reaching 0.90 at n = 400. **Geometry** (follow-up): N = N_cal = 30, 20 + 20, T\* = 900 s, L\* = 5, τ_s\* = 3 s, B = 10,000. **Pass rule:** ≥ 0.80 over ≥ 400. Code: the default N is N_cal; the window counts are named constants, and the gate audits them. The magnitudes stay as provisional grid tops until the edge run (`s1-xor-ablation-magnitudes`, absent; **Atlas run owed**) |
| K4 | **The §6.8.1/§6.8.2 Phase-5 arm was undefined, and the code failed it on either stream**, so an exploratory D⁽²⁾ failure demoted Outcomes 1, 4, 6 and 8, against §12.1 | `E1 · verdict · latent` | **owner: §6.7's primary only.** `phase5_passed` is now the M_b joint stream's verdict, `phase5_d2_passed` reports D⁽²⁾, and §6.8 item 1 and Appendix A define the arm |
| K5 | **The real-substrate procedure behind "≥ 200 replicates" is unspecified**: what a replicate is on one finite span, the permutation scheme, collisions, re-matching. The proposal's "keeping time-of-day fixed" is not carried into §6.8 item 2 | `E1 · verdict · latent` [A] | **owner: register it as open and study it first.** `s1-null-control-real-substrate-replicates` (absent); design notes 2026-09-26 list the options and the three measurements owed before a decision. Archive-gated |
| K6 | **The gate audited `n_eggs_per_window: 5` for §6.8.1/§6.8.2**, a synthetic-geometry key nothing registers, which an honest real-substrate verdict cannot carry | `E3 · verdict · latent` | deleted from both rows. An echo with any egg count, or none, now passes. §6.8.4's row follows K3 |
| K7 | **§6.8 item 4 recorded its re-verification as "done"** at n = 40, B = 1,000, below the 400 floor, and the eighth entry's cascade omitted it | `E5 · record · actual` [V] | **owner: disclosed as provisional**; `phase6_diagnostics.md` 2026-07-10 is `superseded` in the fifth entry's Measurements-affected field |

**Found while implementing, and mine to record.**
- *(Corrected in round 2, finding C2: this item is wrong. The catalogued B11 gives ks_p = 0.0005 on the new feature, and the end-to-end test still kills it; my 0.659 came from an emulation frozen at seed 12345, one of the 2 in 8 frozen draws the K–S misses. The structural test stays.)* **K1 cost the end-to-end §6.8.1 test its discrimination.** `TestPseudorandomEndToEnd` was the closure of the 2026-08 audit's B11 (every simulation reusing one event draw). Its floor sat between clean `ks_p = 0.0875` and broken `0.0001`, but both were whole-window numbers. Re-measured on τ_s = 3 at the same seed: clean 0.561, **B11 0.659 — not separated.** Independence is now pinned structurally: the new test requires distinct event arrays, baseline arrays and Test-A seeds across simulations. The K–S keeps its verdict assertion and a collapse floor. Recorded in `phase6_diagnostics.md` 2026-09-26 (second entry) §4, with a dated note on `test_provenance_audit.md` §13.4's "clean passes, B11 fails".
- **B11's anchor in `scripts/mutation/adversarial_bugs.py` pointed at the removed `_generate_paths` call.** The harness records a stale anchor as not run, so the bug would have quietly stopped running. Re-anchored. Every other bug's anchor applies at the working tree **except A04** (`paths/window.py`). That one is stale at HEAD too: it predates this round (the `lift_to_path` refactor) and is **carried** to whoever next reviews `scripts/mutation/`.
- The aggregator's Phase-5 failure message still said "M_b/D⁽²⁾". Corrected. It is prose, and no test pins it.

**Verification:**
- **Tests:**
  - `test_uniformity.py`: 28 → 36. There is a spy on §5.1's builder and on Test A, pinning τ_s, the features Test A receives and their order for both runners. Further tests cover the explicit-τ path; the B-guard exemption only below 10,000; the independence test; and K4's mirror case.
  - `test_aggregator.py`: 349 → 358. Five refusal cases (whole-window §6.8.1/§6.8.2, XOR at N = 5 and at other window counts) and four no-egg-count passes.
  - `test_xor_ablation.py`: N_cal and τ_s pinned in the signature defaults.
- **Power:** 8 reverted fixes, each killed with exit 1 by the named test. The unmutated control passed (375). B11 was applied through the harness's own edit.
- **Gates:** ruff and format clean; `mypy src tests` clean (384 files). The affected files pass: uniformity 36, xor_ablation 34, aggregator 358, commitment registry 84, amendment cascade 47, measurement cascade 51, permutation-floor wiring 16, mutation scoring 47, verdict 16.
- **Registry:** seven entries.
  - `implemented_unwired`: `s1-null-control-test-a-construction`, `s1-null-control-ks-criterion`, `s1-null-control-phase5-arm`, `s1-xor-ablation-control`.
  - `absent`: `s1-shuffled-event-control`, `s1-null-control-real-substrate-replicates`, `s1-xor-ablation-magnitudes`.

**Owed:**
- **The §6.8.4 detection-edge run on Atlas, before lock:** N = 30, 20 + 20, T = 900, L = 5, τ_s = 3, B = 10,000, n = 400 per point, on grids {0.05·2⁻ᵏ} and {0.5·2⁻ᵏ}. It registers the magnitudes and replaces the provisional defaults and the gate's values.
- **K5's three measurements**, once the substrate question can be studied.

**For the remaining lenses:**
- **claims:** `uniformity`'s module docstring still describes the K–S anti-conservatism note, which was not re-read here.
- **invariants:** `sub_window_tau` values that do not divide T (§5.1 drops the tail), and τ_s > T. Also the aggregator reads `phase5_passed` as recorded, so a verdict written before today carries the old conjunction.
- **seams:** `xor_ablation` now imports `event_set_calibration` for N_cal.
- **reuse:** `_null_subpath_features` against `xor_ablation._generate_substrate_features`, two builders of the same network z-series.

### Round 2 — claims lens (at `73d4acc`)

**Eight findings, none of them a code defect in the verdict path.** The document was the deviant party in seven; the code in one (C7). **Two went to the owner** because they sit in binding text, and both were decided on 2026-09-26 on the recommended option (amendment 2026-09-26, sixth entry). **One is mine:** round 1's B11 claim (C2). I re-ran the probes behind C1–C4, C7 and C8 on a fresh `git archive 73d4acc`. C5 and C6 were checked by grep and reading. Each reproduced.

| # | finding | class | disposition |
|---|---|---|---|
| C1 | **§6.8 item 4: "the sub-path partially restores the level-1-null property"** is false. Level 1 of the §5.1 feature is the whole-window level-1 block over m, so level-1 p-values are identical on identical draws. The recorded 0.10 vs 0.18 compared differently salted draws | `E5 · record · actual` [M] | **owner: amend, replacing the sentence with the fact.** Pinned by `TestLevelOneIsTheWindowIncrementOverM` (oracle: level 1 is the total increment) |
| C2 | **Round 1's "the end-to-end K–S no longer separates B11 at all" (0.659)** is false. The catalogued B11 gives 0.0005 and the test kills it; 6 of 8 frozen draws fall below 0.01. My emulation froze seed 12345, one of the two it misses | `E5 · record · actual` [M] — **mine** | corrected in the test docstrings, the diagnostics (§4 correction + third entry §3), the audit note, B11's rationale, the round-1 record, the registry note and memory. The structural test stays: it catches every frozen draw |
| C3 | **The mechanism the 2026-07-07 amendment used to drop "level-1 null on (ii)"** — cumsum-AR(1) variance inflation makes level-1 MMD reject — is false under Test B's linear kernel, which sees only means at level 1. Measured level-1 rate on (ii): 0.03–0.09, flat from 20 + 20 to 320 + 320 | `E5 · record · actual` + E1 candidate [M] | **owner: correct and report the rate.** `temporal_correlation_level_1_rejection_rate` is recorded and gates nothing. The directional rule stays, since level-2+ null on (i) does fail. The fifth entry's "wrong level passes too" holds for (i) only |
| C4 | **"a criterion that came to read the adjusted p-values or the shares would fail it"**: the shares half is false; a share-reading criterion survived `test_the_verdict_does_not_depend_on_c` | `E4 · verdict · latent` [M] | `test_the_verdict_reads_only_the_unadjusted_p_values`: every Test-B result exposes only the unadjusted p-values, on both constructions |
| C5 | **"the pre-registration's literal §6.8.4 wording adds the null clauses"**, and 60 % / 40 % "from §7.6", written into every verdict's `scope_note` | `E5 · record · latent` [M] | docstring and `scope_note` now say the clauses were removed by amendment 2026-07-07; the 60/40 paragraph is gone |
| C6 | **"(ii), an XOR-cancelling structure"**: the roles were inverted. XOR cancels (i); (ii) survives | `E4 · record · latent` [M] | reworded in `_substrate_rejected` and the test class |
| C7 | **Both Test-B calls passed a constant exploratory reason**, silencing the B floor at every B. §6.8 item 4 is a registered rule at B = 10,000 | `E2 · none · latent` [M] | `_exploratory_reason(B)`: exempt only below B_PREREG, as `uniformity` has been since round 1. No verdict moved (the gate audits B). *(Seams S4, round 4: the label cannot make the guard raise at any B, so it corrects a mislabel, not an unenforced floor.)* |
| C8 | **"The sub-path construction validates T_seconds … which the whole-window path does not"**: inverted | `E4 · none · latent` [M] | swapped, and a `pytest.raises` makes the corrected sentence true by assertion |

**Cut list, fixed:**
- the median is 0.045, not 0.03;
- the end-to-end XOR test takes about 4 s, not ~30 s;
- the minimal geometry costs hundredths of a second;
- `power_sweep._generate_paths` is not "specialised on δ-keyed mean-shift generators";
- the two null runners also differ in their `rule` text.

**On C2, the lesson worth keeping.** I measured a bug's effect with an emulation of my own, not with the catalogued edit that was one import away. Then I wrote the result into five records the same day. The claims lens caught it by running the catalogued edit. When a bug is catalogued, measure the catalogued edit. When a result depends on a frozen draw, measure more than one draw.

**Verification:**
- **Tests:**
  - `test_xor_ablation.py`: 34 → 43. C4's proxy pin (×2), C7's exemption (×6), the reported rate, and C8's raise.
  - `test_features.py`: 49 → 53, C1's identity (×4).
  - `test_uniformity.py`: 36, docstrings and one comment corrected.
- **Power:** 7 reverted fixes or broken guards, each killed with exit 1 by the named test. The unmutated control passed (15). The catalogued B11 is killed by the end-to-end test itself.
- **Gates:** ruff and format clean; `mypy src tests` clean (384). The affected files pass: xor_ablation 43, uniformity 36, features 53, aggregator 358, registry 84, amendment cascade 47, measurement cascade 51, mutation scoring 47, permutation-floor wiring 16.
- The reading copies of `pre_registration.md` and `amendments.md` were refreshed and md5-verified. This was also owed for round 1's commit, and was done at the start of this round.

**For the remaining lenses:**
- **invariants:** `sub_window_tau` not dividing T, and τ_s > T; the aggregator reads `phase5_passed` as recorded, so a pre-round-1 verdict carries the old conjunction.
- **seams:** `xor_ablation` imports `event_set_calibration` for N_cal. The B-floor exemption now has two producers, with two message strings.
- **reuse:** `_null_subpath_features` against `xor._generate_substrate_features`, byte-identical on the null generator (the lens's P2g).
- **vacuity:** `test_distinct_controls_get_distinct_salts` uses ids that are not the control ids; `TestStreamsAreIndependent` asserts only inequality.
- **Outside the surface:** `testing_instructions.md` §2.1 and CLAUDE.md quote "562×" with no whole-window note. With C2 corrected, the K–S still kills the catalogued B11 on the new feature (≈1,100×), so the worked example stands as history. It is left to the owner whether to annotate it.

### Round 3 — invariants lens (at `2f381cf`)

**Six findings; two owner decisions** (amendment 2026-09-26, seventh entry). The lens drove about 190 degenerate or boundary cells, most through the public runners. It also decided a carried item: the aggregator reading `phase5_passed` as recorded is **not a live hazard**. A pre-`73d4acc` verdict lacks `sub_window_tau` and is refused at the config audit, and an old conjunctive verdict is only ever stricter than a new one. I re-ran I1–I6 on a fresh `git archive 2f381cf`, and each reproduced. For I2 I re-ran the α-flip probe at seed 20260928 (exact), and for I3 the scipy table at a second seed.

| # | finding | class | disposition |
|---|---|---|---|
| I1 | **A non-finite `c_phi` passed §6.8.4 at 1.00 / 1.00 on null substrates.** A NaN level statistic gives p = 1/(B + 1) at every level, and the gate audits no c ("§6.8.4 names no c"). Test A refused it; Test B did not | `E3 · verdict · latent` [M] | refused at `run_xor_ablation` entry, and at the canonical site: `test_b._require_finite_c` at both entries, plus `_refuse_non_finite` on the observed and permutation statistics, mirroring `permutation_test`. The second site also covers Phase-3 Test B |
| I2 | **§6.8.4's per-simulation α was registered nowhere**, yet the gate audited the default. On identical draws α moves (i) across both the 0.80 and 0.90 lines | `E1 · verdict · latent` [M] | **owner: 0.05 per level, unadjusted.** Now in item 4 and Appendix A. (ii)'s minimum over L − 1 looks is disclosed |
| I3 | **The 200-replicate K–S resolves a tail-concentrated 2× Type-I only 22 % of the time**; a binomial rate test gives 86 % | `E1 · verdict · latent` [M] | **owner: add a binomial rate conjunct.** `type_i_rate_check` (16 or more of 200 fails), conjoined into `passed`. The gate re-derives it from the recorded p-values through the same function |
| I4 | **The Phase-5 stream rule and substrate (i)'s level were pinned only at their helpers.** Five call-site mutants left the suite green | `E4 · verdict · latent` [M] | entry-point tests: `run_phase5` stubbed with a uniform headline beside clustered robustness/D⁽²⁾ streams, for both runners; Test B stubbed blind at level 1 for (i) |
| I5 | **`uniformity` did not validate α.** At α ≤ 0 a B = 1 stream passed both arms; XOR refused the same values | `E3 · none · latent` [M] | `_validate_entry` refuses α outside (0, 1) before any simulation |
| I6 | **N < 2 and non-`date` event dates surfaced only after both arms had run** | `E3 · none · latent` [M] | refused at entry, with zero Test-A calls (spy-counted) |

**Not taken from the lens:**
- The Phase-5 arm under the same rate conjunct: the owner's I3 decision covered the Test-A arm, so I put this question separately the same day. **Owner: yes, the same conjunct** (amendment 2026-09-26, eighth entry). It is implemented in the round's second commit: the producer, the gate's re-derivation from `phase5_joint_p_values`, and two demotion cases plus one producer case in the tests.
- `_run_phase5_null_simulations`'s two guards are unreachable from either entry, because the Test-A helper's identical guards fire first. They are left for the linear lens.

**Verification:**
- **Tests:**
  - `test_uniformity.py`: 36 → 57. The rate conjunct (edge at 15/16, the arm failing on the rate where K–S passes, unreadable streams); entry validation (α ×4 × 2 runners, N = 1 × 2, date types × 2); the Phase-5 read × 2.
  - `test_xor_ablation.py`: 43 → 47. Non-finite c × 3; (i) at level 1.
  - `test_aggregator.py`: 358 → 366. The binomial edge × 2 controls; an unreadable stream × 4.
  - `test_test_b.py`: 49 → 55.
- **Power:** 12 reverted fixes or guards, each killed with exit 1 by the named test. The unmutated control passed (39).
- **Gates:** ruff and format clean; `mypy src tests` clean (384). The affected files pass: uniformity 57, xor 47, aggregator 366, test_b 55, features entries 13, lag structure 18, level locus 23, outcome 35, registry 84, amendment cascade 47, measurement cascade 51, permutation-floor wiring 16, mutation scoring 47.

**For the remaining lenses:**
- **seams:** the Phase-5 arm passes a constant `exploratory_reason` at every B (`uniformity._run_phase5_null_simulations`). There is no behavioural effect, but it is C7's pattern on the second producer. The B-floor exemption now has three sites.
- **reuse:** `_null_subpath_features` against `xor._generate_substrate_features`. There are now two entry validators (`uniformity._validate_entry` and XOR's inline block).
- **vacuity:** mutant M4 (the mb/tc rates swapped at the `_xor_verdict` call) survives. It is record-only, since `passed` is a symmetric AND. `test_distinct_controls_get_distinct_salts` uses non-control ids. *(Round 6: M4 was already killed at `e074704`, by an assertion that commit added after this lens ran; the salts test is replaced.)*
- **linear:** the unreachable guards above; §5.1's "dropped and reported" for τ not dividing T (the runners echo τ and T but not m).

### Round 4 — seams lens (at `63b4b09`)

**Five findings, none E1.** The lens pushed the real producers through their real writers, JSON and the real gate readers at tiny geometry, and traced every import in both directions. It hit the account's session rate limit as it finished; its report arrived complete. I re-ran S1–S3 and S5 on a fresh `git archive 63b4b09`, confirmed S4 against `require_prereg_permutations`, and replayed M2 against the existing suites (368 and 58 passed, so it survives). Each reproduced.

| # | finding | class | disposition |
|---|---|---|---|
| S1 | **The §6.8.1/§6.8.2 replicate floor read the echoed request, not the recorded stream.** A 150-value stream echoing 200 passed. The rate conjunct's length check is tautological, since the producer derives the count from the stream | `E3 · verdict · latent` [M] | the floor reads `len(p_values)`. This goes live when a real-substrate producer records fewer replicates than it requested (K5's option a) |
| S2 | **The gate's fixtures for these three controls were typed by hand.** A renamed echo key (XOR `n_simulations`, uniformity `alpha`) and a float count passed every suite, while the real gate refused the verdict | `E4 · verdict · latent` [M] | `TestTheGateReadsTheRealProducers`: a real tiny run of each producer, through its real writer, must carry every field the fixture supplies with the same JSON type. At registered values, with no key added except `synthetic_stand_in`, it must pass the real gate |
| S3 | **§6.8.2 admitted `datetime` dates**, whose `isoformat()` echo the gate's `date.fromisoformat` cannot read. It refused them as "no readable event dates" | `E3 · verdict · latent` [M] | exactly `date` at entry (`type(d) is date`); naive and aware `datetime` cases added |
| S4 | **None of the three B-floor exemption sites can fire at any B.** The floor for these controls is only the gate's B audit, while the records said it "applies at the locked B". The Phase-5 arm's constant called itself "not a reported Phase-5 verdict" | `E4 · record · actual` [M] | option (a): records corrected (registry ×2, both test docstrings, round 2's C7 row). Both uniformity arms now share `_sub_floor_label`, with the truth in its docstring. Option (b), threading `None` through every small-B test call, was not taken, because the gate already enforces the floor. *(Round 6: this holds while B passes through unchanged. The `None` label at the locked B is what makes a call-site B drift fail closed, and the pass-through is now pinned, vacuity V1.)* |
| S5 | **`test_a._run_test_a_unchecked_window_size` and `power_sweep._generate_paths` still named `uniformity` as a consumer** | `E4 · record · actual` [M] | both corrected |

**Clean seams the lens traced** (recorded so they need not be re-walked):
- The Test-A features are byte-identical to the Phase-3 bridge `stack_window_features` on 4 seeds.
- `run_phase5`'s `joint_headline` is the §6.7 RBF primary.
- The new Test-B guards raise on no legitimate cell: the largest is |MMD²| = 2.2e53 at T = 3,600, L = 6, c = 3.
- All 22 registry symbols in the 7 chunk-3 entries resolve.
- B03, B04 and B11 anchor once each.
- No `NaN` token appears on any runner path.

**Verification:**
- **Tests:**
  - `test_aggregator.py`: 368 → 376. S1 ×2, S2 ×6, and the floor tests moved onto recorded streams.
  - `test_uniformity.py`: 58 → 60, from S3's two `datetime` cases.
- **Power:** 5 reverted fixes or mutants, each killed with exit 1: S1, the three S2 mutants M1–M3, and S3. The unmutated control passed (12). S4 and S5 are records only.
- **Gates:** ruff and format clean; `mypy src tests` clean (384). The affected files pass: uniformity 60, xor 47, aggregator 376, test_a 15, power_sweep 153, the cascades 47/51, and floor wiring 16.

**For the remaining lenses** (from the lens's cut list):
- **reuse:**
  - The binomial α is wired to the K–S α at both producer and gate, though Appendix A lists the rate conjunct separately.
  - The gate trusts XOR's stored `passed` but re-derives §6.8.1/§6.8.2's.
  - There are two entry validators.
- **vacuity:** the two label tests (S4) pin an argument with no behavioural consequence, and their docstrings now say so.
- **invariants:** `type_i_rate_check` does not check that values lie in [0, 1]; no producer can reach this.
- **claims:**
  - `xor_ablation`'s `c_phi` docstring says it "depends on the §9.1 selection", but §6.8.4 names no c.
  - B03's rationale says exact equality with 0.05 is reachable; at B = 10,000 it is not.
  - `test_permutation_floor_wiring.py` calls uniformity "the era_uniformity case verbatim".
- **Owed work:** the §6.8.4 edge run has no Atlas driver, and `run_xor_ablation` runs both substrates per call, so an edge sweep pays for the unread substrate at every point.

### Round 5 — reuse lens (at `fba4d4d`)

**Three findings, none E1, from 22 candidates examined.** Nothing on the surface had already diverged in a way that costs a number, and no seed scheme collides (21,200 `SeedSequence`s, 0 shared pools). All three are could-drift, each shown by a measured change that failed no test. I re-ran R1's byte-identity probe and replayed its MZ mutant on a fresh `git archive fba4d4d` (xor 47 and uniformity 60 passed under it, so it survives). I confirmed R2 and R3 by reading the defaults, the pins and both `type_i_rate_check` call sites.

| # | finding | class | disposition |
|---|---|---|---|
| R1 | **§5.1's confirmatory feature was built by two unpinned copies** (`uniformity._null_subpath_features`, `xor._generate_substrate_features`) of `Window.network_z_series` → sub-path feature. Uniformity's copy was anchored to XOR's copy. A Stouffer rescale or a per-egg centring at the canonical site reached neither, and no suite failed; the only pin guarded the m = 1 echo | `E4 · verdict · latent` [M] | both now go through `stack_window_features`, the bridge the primary reads, via one synthetic-Window constructor, `power_sweep._windows_from_trial_sums` (extracted from `_generate_windows`). **Byte-identical**: one SHA-256 over 25 seed × geometry cells up to T = 900, N = 30, for the null builder and all three XOR substrates, matches `fba4d4d`. An oracle test per builder doubles `Window.network_z_series` and requires level 1's value channels to double |
| R2 | **T\*, depth and B were nine re-typed literals at the producer defaults**, while the gate reads `DEFAULT_T_SECONDS`, `HEADLINE_DEPTH` and `B_PREREG`. Uniformity's depth/T drift failed nothing; an amendment at the source would refuse every honest verdict | `E4 · verdict · latent` [M] | the defaults now name the constants. A new test runs each producer at its signature defaults (loops stubbed) through its real writer and the gate's real config audit. The floor-wiring ratchet accepts the name `B_PREREG` and still catches a literal drift. XOR's literal pins stay as independent registered-value checks |
| R3 | **The rate conjunct's α had its own Appendix A row but no constant.** The producer borrowed the runner's K–S α and the gate `DEFAULT_KS_ALPHA`, so the conjunct's α alone moved would pass at the producer and block at the gate (16–18 of 200) | `E4 · verdict · latent` [M] | `TYPE_I_RATE_ALPHA`, `type_i_rate_check`'s default, used by both producer arms and the gate, and recorded as `alpha` in both `type_i_rate` blocks. A test moves the K–S α to 0.01 and requires the conjunct to hold its own |

**Declined** (19 candidates, each with a measurement or a reason in the lens's record):
- **The two entry validators:** they agree cell by cell. The one differing cell, N = 1, is a Phase-5-only rule.
- **The two B-floor labels:** only the message text differs.
- **XOR's stored `passed` against a gate re-derivation:** 60 real verdicts, 6 exactly at 0.80, 0 disagreements. `_xor_verdict` is held once, and no path has produced a divergence.
- **The constants that differ by meaning:** `TYPE_I_RATE_LEVEL`, XOR's α and the K–S α are separately registered.
- **The rest:** prose, and deliberate literal cross-checks.

**Verification:**
- **Tests:**
  - `test_uniformity.py`: 60 → 62. R1's oracle; R3's own-α case. The three spy tests are retargeted to `gcpsig.paths.features`.
  - `test_xor_ablation.py`: 47 → 50, R1's oracle × 3 substrates.
  - `test_aggregator.py`: 376 → 377, R2's defaults-pass-the-audit test.
  - `test_permutation_floor_wiring.py`: the ratchet now resolves `B_PREREG`.
- **Power:** 6 reversions, each killed with exit 1: both builders back to copies, uniformity depth → 4, XOR T → 300, a B literal → 9,999, and the producer borrowing the K–S α. The unmutated control passed (9).
- **Gates:** ruff and format clean; `mypy src tests` clean (384). The affected files pass: uniformity 62, xor 50, aggregator 377, power_sweep 153, floor wiring 16, registry 84, features 53, outcome8 58.

**For the remaining lenses** (from the lens's cut list):
- **vacuity:** MZ, a rescale of `network_z_series`, survives `tests/paths/test_window.py` and `test_features_entries.py`; that belongs to the `paths/` reviewers. `test_distinct_controls_get_distinct_salts` should use the real salts.
- **claims:**
  - `_run_null_simulations`'s docstring gives the seed as `[master, salt, sim]`, where the code builds `[master, round(salt·1e6), 0, sim]`.
  - "Mirrors `_generate_paths`" holds only on the independent-egg branch.
  - `UniformityResult.alpha` is described as the K–S threshold only.
- **chunk 4 (`event_set_calibration`):** the same unpinned composition sits at `:575–577`, behind §9.1 and §9.2, the highest-stake copy of R1's shape. `B: int = 10_000` is typed at five sites. Also `level_locus_verification.py` and `era_uniformity.py`.
- **The owed §6.8.4 edge-run driver:** derive the grids from `DEFAULT_MARGINAL_BIAS_P_OFFSET` / `DEFAULT_AR_RHO` or a named constant, not re-typed.

### Round 6 — test-vacuity lens (at `22f3223`; citations re-checked at `107befc`)

**Nine test-side findings (E4), none E1.** The lens examined 266 assertions and applied 37 mutants. It retracted 10 suspects whose tests failed correctly, and calibrated itself on 5 mutants it expected to be killed. It hit the account's session rate limit once, was resumed, and finished. I replayed four of its survivors at HEAD against the existing files before fixing (P10d, P16, P7 against uniformity, 62 passed each; P4b against XOR, 50 passed). All four survived, as reported.

| # | finding | disposition |
|---|---|---|
| V1 | **Nothing checked that the c, B and depth each arm receives are the ones the verdict echoes** — the echo the gate audits. Test A's c → 1.0 (every fixture ran at c = 1), Test A's or the Phase-5 arm's B → 50, the Phase-5 depth → 5, and XOR's Test-B B → 50 all passed. A Test-A B drift fails closed only because the `None` label at the locked B keeps Test A's own guard armed; c and Phase-5 drift had no containment | spies at c = 0.5 and at B = 97, depth = 4 on both arms of both controls, and on both XOR constructions |
| V2 | `TestNonFiniteStatisticIsRefused` asserted only `ValueError`, so it could not tell the entry guard from the downstream statistic guard: deleting `_require_finite_c` left NaN green | ordering as the discriminator: at both entries, no level is built before the raise |
| V3 | **Substrate isolation was read on rates saturated at 1.0**, and the stream test on the helper only. ρ leaking into (i)'s magnitude or seed, or (ii) drawing on (i)'s stream, passed | Test B stubbed, and each call's features compared exactly across ρ |
| V4 | **Stream independence was asserted by p-value inequality**, or on ids no runner uses. Windows seeded without the salt (p-value correlation 0.994) and a Phase-5 salt equal to Test A's both passed | the real salts, spied: 4 distinct. No window matrix is shared between the two controls |
| V5 | **Three assertions in `TestPseudorandomEndToEnd` could not fail**, because `passed` implies each; 6,000 distorted streams gave 0 counterexamples. Two records said the 0.01 floor "fires" | removed, and replaced by `phase5_d2_passed`, which `passed` does not imply. Records corrected. The docstring now discloses that 2 of 31 master seeds fail this test on a valid null, so a red run after a valid seeding change needs a multi-seed check |
| V6 | The default-seed test compared rates saturated at 0.0 (B = 10) | the echo carries `RNG_SEED` |
| V7 | The Phase-5 stub gave D⁽²⁾ and the robustness joint the same constant | D⁽²⁾ gets its own stream, and each recorded stream is checked exactly |
| V8 | The defaults test read no replicate default: 200 → 100 passed | it now also clears `_audit_run_integrity` and `_replicate_floor_failures` |
| past cap | The numpy-types test converted to `float` before the call | it now hands `np.float64` to `_xor_verdict` |

**Carried items, decided by the lens:**
- **Keep the spy tests:** three call-site mutants die only there (an RBF kernel, a literal τ, events and baselines swapped).
- **Keep the label tests:** they carry behaviour in combination (V1's containment). Their docstrings and round 4's S4 row now say so.
- **M4 is closed:** round 3's own commit had already killed it.

**Verification:**
- **Tests:**
  - `test_uniformity.py`: 62 → 65. V1 ×3, V4 ×2 (one replacing the slow inequality test), V5 and V7 strengthened in place.
  - `test_xor_ablation.py`: 50 → 52. V1 ×2; V3, V6 and the numpy case in place.
  - `test_test_b.py`: 55 → 56, V2's six ordering cases replacing four.
  - `test_aggregator.py`: 377, V8 in place.
- **Power:** all 16 lens mutants replayed through exact anchors, each killed with exit 1 by the named test. The unmutated controls passed.
  - One instrument slip of mine: I first anchored P8′ after the Test-A seed line, where it re-seeds nothing, and it "survived". At the lens's line, after `spawn(3)`, it is killed.
- **Gates:** ruff and format clean; `mypy src tests` clean (384). uniformity 65, xor 52, aggregator 377, test_b 56.

**For the remaining lenses:**
- **linear:** consider echoing what each arm actually received, not the runner's arguments (V1's root). `TestShuffledEventEndToEnd` spends 31 s asserting an echo and a shape. `test_b.py`'s permutation-stage `_refuse_non_finite` is reached by no test.
- **campaign:** do not count a seeding mutant killed only by `TestPseudorandomEndToEnd` without a second seed.

### Round 7 — conformance lens (at `a4ba4e9`; citations re-checked at `90c7eb9`)

**Six findings, none a code defect on the verdict path.** Where a document and the code disagreed, the document was wrong every time. **Four went to the owner**, because they touch binding text or a registered rule. All were decided on 2026-09-27 on the recommended option (amendment 2026-09-27). The lens hit the account's session rate limit once, was resumed, and finished. I re-ran F1, F2, F3's estimator identity, F4 and F6 on a fresh `git archive 035ab20`, and replayed F5's mutant against both suites. Each reproduced.

| # | finding | class | disposition |
|---|---|---|---|
| F1 | **The XOR mask erases substrate (ii) just as it erases (i).** A tilt constant within a trial loses its across-seconds ACF: 0.11–0.13 before the mask, ≈ 0 after it, under Orion, PEAR and a balanced 560-bit mask. Proposal §5.1 called (ii) what XOR "preserves", and the runner said the same | `E5 · record · actual` [M] | **owner: drop the XOR attribution.** The item now reads "the two loci the level decomposition must separate". The runner and test docstrings are corrected. What §6.8.4 validates is unchanged |
| F2 | **§6.9's pairwise route needs a bit-rate modulation, not a "slow" one.** A slow shared tilt goes from pre-mask r = 0.74 to ±0.003; only a bit-synchronous bit-rate tilt survives, at ±0.015. The project's own 2026-09-17 measurement said so | `E5 · record · actual` [M], an E1 candidate in a reconciled section | **owner: correct the wording at all three sites and open the premise.** Does any bit-synchronous route exist when egg clocks are not synchronised? That question goes to §6.9's review (design notes 2026-09-27); §6.9.9's rule is unchanged |
| F3 | **"Level-1 MMD² reads only the mean difference"** (the sixth entry of 2026-09-26) holds in expectation and at equal group sizes only. At 4:40 windows level 1 rejected at 0.13–0.16 on a spread difference; §4.5's Phase 3 runs at 1:10 | `E5 · record · latent` [M] | **owner: qualify.** The pre-registration sentence and three docstrings now carry "in expectation, and at the registered equal group sizes". The 1:10 behaviour is carried to Phase-3 Test B's review |
| F4 | **The per-arm cost "up to about 0.09" is right (0.085–0.094), but the family rate was undisclosed:** two independent blocking Test-A arms block a calibrated Test A about 17 % of the time, against about 10 % before | `E5 · record · latent` [M] | **owner: disclose.** §6.8 item 1 now states the family rate |
| F5 | **Nothing pinned the rate conjunct's exactness.** Every approximation shares the 16-of-200 edge, and a normal-approximation conjunct passed both suites | `E4 · none · latent` [M] | `test_the_conjunct_is_the_exact_binomial_off_200` checks the edges at 201 and 204. The normal mutant is killed at 204 of 16 |
| F6 | **Phipson & Smyth was cited for a K–S property it does not state,** and the claimed "mild anti-conservatism" does not appear at any B ≥ 99. The K–S size is 0.046–0.053 there, and 0.28 at B = 19 | `E5 · record · latent` [M] | the module docstring and every verdict's `discreteness_note` now give the measured sizes and cite the paper for the lattice formula only |

**§12.1:** seven rows were added to `test_provenance_audit.md` for the K–S test, the rate conjunct, both substrates, the sub-path feature as the runners use it, the XOR mask algebra and the permutation-p formula.

**Verification:**
- **Tests:** `test_uniformity.py` 65 → 68 (F5 ×3).
- **Power:** F5's normal-approximation mutant, killed; the unmutated copy passes 3 of 3. F1, F2, F3, F4 and F6 are records only.
- **Gates:** ruff and format clean; `mypy src tests` clean (384). uniformity 68, xor 52; amendment cascade 47, measurement cascade 51, registry 84, Appendix A 6.
- **Documents:** `proposal_v2.pdf` rebuilt, with no `??` or `[?]`. Reading copies are refreshed for the PDF, `pre_registration.md` and `amendments.md`.

**For the remaining lenses:**
- **linear:** `type_i_rate_check` counts `p < 0.05`, so at B = 999, where 0.05 is attainable, its size is 0.038. That is off-lock only. "16 or more fails" is specific to n = 200.
- **§6.9 reviewers:** F2's open premise.
- **Phase-3 Test B / §7.6:** F3's 1:10 behaviour, and the max-statistic FWER over raw level statistics, which is Westfall–Young and uncited.
- **campaign:** add the normal and Poisson mutants of `type_i_rate_check`.

### Round 8, pass A — linear lens (at `8682944`): `uniformity.py`, `xor_ablation.py`

The chunk is 3,692 lines, over the round budget, so the linear round runs in two passes. Pass A read the two source files (1,664 lines) top to bottom; pass B (the two test files) follows as a separate agent.

**Eight findings, no E1; one went to the owner because it sits in binding text.** I re-ran the lens's probes on a fresh `git archive 965a374` (the two runners are unchanged since `8682944`), and each reproduced. Checking L1, I found the same flaw in a second binding sentence, and measured that too.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | **§6.8 item 4's "invariant" to c holds in ℝ, not in float64.** Test B counts `perm >= obs` exactly. At level 1 the statistic sits on the integer trial-sum lattice, so some permutations tie the observed value in ℝ. A rescaling that is not a power of two changes the rounding that breaks each tie. c = 1.5 and 3 each moved 1 of 320 p-values by one count; 0.25, 0.5 and 2 moved none. **The same holds for "level 1 is identical across constructions"** (factor 1/m), which I found on verification: 15 of 80 level-1 p-values differed at 6 + 6, and none at 20 + 20. The registered geometry holds 1.3 exact ties per level-1 Test B, counted directly | `E5 · record · latent` [M], binding text | **owner: qualify both sentences** (amendment 2026-09-27, second entry; `phase6_diagnostics.md` 2026-09-27, second entry). The float64 invariance is bit-exact for c a power of two, the selected 0.5 included; otherwise a tie can move a p-value by the tied count. No verdict moved. `test_the_verdict_does_not_depend_on_c` compared 0.5 with 1.5 at one seed that happened to hold no tie; it now compares 0.5 with 2.0 |
| L2 | Every §6.8.1/§6.8.2 verdict's rule text said the binomial runs "at alpha". Since R3 it has run at its own α. At `alpha=0.01` the file's rule, applied to its own numbers, gave the opposite rate verdict. The module docstring never mentioned the conjunct | `E5 · record · latent`, self-inflicted (R3, `22f3223`) | the rule names the conjunct's own α (`type_i_rate.alpha`) and says the Phase-5 stream is decided by the same two tests; the module docstring states the conjunct |
| L3 | XOR's `c_phi` docstring said the runner "depends on the §9.1 selection", which the owner's 2026-09-25 decision rejected | `E4 · record · latent`, carried from round 4 to a lens that had already run | reworded: required as an argument, but §6.8.4 names no c |
| L4 | `_run_null_simulations` documented a three-slot `SeedSequence` the code never built. Its comment said `magnitude=0.0` "routes to the null substrate" (it is entropy only) and called the salts "≥ 32-bit-ish" (they are 27–31 bits) | `E4 · record · latent`, carried from round 5 | the documented vector now reproduces the pool (checked); the comment is corrected |
| L5 | XOR built substrate (ii)'s generator only after substrate (i)'s whole Test-B loop. An out-of-range `ar_rho` cost `n_simulations` Test-B runs (400 at B = 10,000 at the registered count) before the refusal. This is round 3's I6 shape, which was fixed then for `uniformity` only | `E3 · none · latent` [M] | both generators are built before either loop, and Raises names both magnitudes. `test_an_out_of_range_magnitude_is_refused_before_any_test_b` spies on Test B: 0 calls |
| L6 | `_generate_substrate_paths` "accepts an arbitrary" generator through a flat draw that is valid only for egg-independent ones. `InterEggCorrelationGenerator(0.5)` gave cross-window correlations of 0.73–0.76, against \|r\| ≤ 0.06 per window | `E4 · none · latent` [M], carried from round 5 | the precondition is stated in both helpers' docstrings, citing `power_sweep._generate_window_trial_sums`. Both §6.8.4 substrates are egg-independent |
| L7 | The Phase-5 helper's two count guards were unreachable from either entry, because the Test-A arm always refused first | `E4 · none · latent` [M], named in round 3 | **Dependents checked:** four tests replace the helper wholesale; two records and one registry entry name the symbol, not the guards. The count checks move into `_validate_entry`, so one site serves both arms whatever order they run in. `test_the_counts_are_refused_before_either_arm` spies on both helpers |
| L8 | `sub_window_tau` was undocumented in `run_xor_ablation`; "the same entry registers the geometry" pointed at an entry carrying none of it; Raises said "non-positive sample sizes" where the guard is < 2 | `E4 · record · latent` | documented, including that the gate refuses any τ other than 3; the fifth entry of 2026-09-26 is named; Raises is corrected |

**Carried items, each disposed of by the lens:**
- **Echo what each arm received** (V1's root): no finding. Every echoed key reaches each arm unchanged.
- **Round 3's unreachable guards:** this is L7.
- **§5.1's "dropped and reported" remainder:** off-lock, since 900 mod 3 = 0.
- **`p < 0.05` at B = 999:** matches the binding "count of p-values below 0.05".
- **"16 or more":** qualified to n = 200 at every site.
- **"About 3×":** clean.
- **`UniformityResult.alpha` "K–S only":** true since R3.

**Process fact:** three findings (L3, L4, L6) had been carried in rounds 4 and 5 "for the remaining lenses: **claims**", after the claims lens had already run in round 2. They had no reader until the linear lens. A carry list names only lenses still to run.

**Cut by the lens (not reported):**
- **"Lead-lag couples time and value coordinates"** as the reason level-2+ reads a mean shift. By the shuffle identity, S^{x…x} = (Δx)ⁿ/n!, so a mean shift reaches every level with or without lead-lag. The lens did not run it on the real lift.
- Two stale phrases.

**Verification:**
- **Tests:** `test_uniformity.py` 68 → 74 (L7 ×6); `test_xor_ablation.py` 52 → 56 (L5 ×4). The c test moved to powers of two.
- **Power:** each perturbation was caught.
  - L5 reverted: 3 of the 4 new rows fail; the `p_offset` sibling row already passed.
  - Each count guard dropped from `_validate_entry` in turn: the new test fails, beside the existing boundary tests.
  - The c test fails when the criterion reads the adjusted p-values, and when Test B's seed depends on c (the latter kills only this test).
  - L2, L3, L4, L6 and L8 are prose. Their probes now read as documented: the rule no longer says "at alpha", no parameter is undocumented, and the documented `SeedSequence` reproduces the pool.
- **Gates:** ruff and format clean; `mypy src tests` clean (384). uniformity 74, xor 56, aggregator 377, and all 15 `tests/audit` files pass.
- **Documents:** reading copies of `pre_registration.md` and `amendments.md` are refreshed. No `.tex` is touched: the proposal names neither invariance.

**For pass B (`test_uniformity.py`, `test_xor_ablation.py`):**
- this pass's six new tests have had one reader;
- `TestShuffledEventEndToEnd` costs 31 s, and no source line depends on it beyond §6.8.1's;
- the lens's cut lead-lag claim belongs to the owner of the claims record, not to a test.

**Carried to Phase-3 Test B's review:** the same level-1 lattice ties exist wherever Test B reads integer trial sums, Phase 3 on the archive included. There a tie counted "<" makes the reported p one count low.

### Round 8, pass B — linear lens (at `96094d6`): `test_uniformity.py`, `test_xor_ablation.py`

Pass B read the two test files top to bottom (2,080 lines).

**Five findings, none in binding text, no E1.** One of them, M1, was a regression that pass A's own fix introduced. I re-ran the M1 and M3 mutants on a fresh `git archive 96094d6`. Both reproduced: under M1's `<=`, all 74 uniformity tests passed; M3's `< 1.0` mutant was killed only by the sibling test.

| # | finding | class | disposition |
|---|---|---|---|
| M1 | **Pass A's L7 disarmed the only test of a one-day event window.** The test passed `n_event_paths=1` and expected the *next* guard to refuse it. Once the count check moved to entry, ahead of the dates, it never reached the date check, so `end <= start` passed every suite (uniformity 74, aggregator 377). At `8682944` the same test killed that mutant | `E4 · none · latent` [M], self-inflicted (pass A, `96094d6`) | the test now runs at legal counts and asserts the one-day window is accepted and echoed. `<=` fails it (exit 1) |
| M2 | **`TestShuffledEventEndToEnd` is the only pin on the §6.8.2 verdict's id and date echo, and none of its assertions needed its geometry:** 50 simulations, B = 500, 20 + 20 windows, 26 s. §6.8.1's id was pinned only inside its own 54 s end-to-end run | `E4 · none · latent` [M] | **Dependents checked:** only two lines of this record name the class, and no deletion is proposed. The class now runs at the smallest legal geometry (`_TINY_RUN`, hundredths of a second), keeps its assertions, drops `slow`, and adds an id pin for both runners. Uniformity's wall time fell from 89 s to 64 s |
| M3 | XOR's "a threshold of exactly 1.0 is accepted" case passed `n_event_paths=1`, whose check runs first. It could never reach the threshold check, and had not since it was written (`b5deb4e`) | `E4 · none · latent` [M] | **Dependents checked:** grep finds the call, comment and test name in `test_xor_ablation.py` only. The block is deleted; the comment points to the sibling test that holds the accepted side and still kills `< 1.0` |
| M4 | `TestTheTestAArmRunsSection61sFeature`'s docstring said both spies sit in the runner's module. Since reuse R1 the builder spy is on `gcpsig.paths.features` | `E4 · record · latent` [M], self-inflicted (R1, `22f3223`) | names both modules |
| M5 | Two tests were still named "the xor substrate", after C6 and F1 fixed the prose but not the names. Two section banners headed the wrong tests. One of them cited an `eq=False` decision this dataclass never made; `XorAblationResult` is `eq=True` | `E4 · record · latent` [M] | renamed to `substrate_ii`; the banners are moved or reworded, and a grep for `xor_substrate` is empty |

**Carried items, each disposed of:**
1. **Pass A's two new tests:**
   - **What pass B found.** Each killed its mutant only by crashing in its own stub, a `TypeError` or `AttributeError`, never on the spy.
   - **The fix.** The stubs now return well-formed values. A missing count guard now reads "DID NOT RAISE". A faithfully reverted L5 now fails on the spy: `[1, 1, 1] == []`.
   - **My own unfaithful revert.** My first revert kept the early `tc_generator` line, so it survived. It was unfaithful, not a test gap; the faithful revert is recorded here.
2. **`test_the_verdict_does_not_depend_on_c`** still means what its name says:
   - 0.5 against 2.0 moved 0 of 160 p-values on a geometry prone to ties, against 35 of 160 for 1.5.
   - Three replayed kills: the criterion reading the adjusted p-values, Test B's seed depending on c, and c hard-coded to 1.0.
   - **A correction to my pass-A docstring.** At the test's own geometry, the old 0.5-against-1.5 comparison moved 0 of 960 p-values over 30 seeds. So the change follows the qualified contract; it was not rescuing a fragile test. I re-ran both probes, and the docstring and `phase6_diagnostics.md` 2026-09-27 (second entry, addendum) now say so.
3. **`TestShuffledEventEndToEnd`:** kept and shrunk (M2).
4. **The lead-lag claim:** not the linear lens's; left.

**Cut by the lens:**
- a stale `slow` mark on XOR's `TestSubstrateIndependence`;
- the Phase-5 floor label reverted to a constant, which is killed once B drifts too;
- several `match=` pins that predate this round and separate guards of the same type.

**Verification:**
- **Tests:** `test_uniformity.py` 74 → 76 (M2's id pin, ×2); `test_xor_ablation.py` 56.
- **Power:** every mutant was caught, each on a copy with the source restored and checked with `cmp`:
  - M1's `<=`;
  - s1, the §6.8.1 id on the §6.8.2 verdict, and its mirror;
  - s2 and s3, the date echo swapped;
  - the n_simulations guard dropped, which now reads "DID NOT RAISE";
  - L5 reverted faithfully, which now fails on the spy.
- **Gates:** ruff and format clean; `mypy src tests` clean (384). uniformity 76, xor 56, aggregator 377, and all 15 `tests/audit` files.

**Chunk 3's eight lenses are done.** The chunk-3 mutation campaign follows. It should add the normal and Poisson mutants of `type_i_rate_check`, and not count a seeding mutant killed only by `TestPseudorandomEndToEnd` without a second seed.

### Chunk 3 closed (2026-09-30): `cr3` adjudicated at HEAD

`cr3` scored 87.3 % at `a48a90e` (172 of 197; `uniformity.py` 84.4 %, `xor_ablation.py` 90.9 %), after its first job (`1012846`) stopped at the coverage map and the re-run (`1012960`) completed. Both hand-written rate-conjunct mutants (the normal and Poisson approximations to the exact binomial) were killed. The 25 survivors were remapped to `a4932c4` and replayed against the modules' four exercising test files; all 25 survived there.

| outcome | count |
|---|---|
| closed by new tests (the two frozen contracts; the binomial tail exactly at α, n = 1) | 3 |
| equivalent or declined, each with its reason in `scripts/hpc/mutation/campaigns/README.md` | 22 |

The 22: ten of the `generate_state(1)[0]` family; eight unregistered window-count defaults of the null controls; the date guard's `or` → `and` (the next line refuses the same pairs); the empty-stream guard (scipy raises the same `ValueError`); the XOR substrate seed label; and `<` → `<=` at α, unreachable at the registered B.

## Chunk 4 — `event_set_calibration` + drivers + the K4 route (about 5,400 lines)

The surface and lens preconditions are listed in `docs/review_process.md` ("Chunk 4 — OPENED 2026-09-27 at `0c917df`").

### Round 1 — commitments lens (at `05f2c6f`)

**Eight findings, four taken to the owner.** The lens scanned §6.8 item 3 (with its (v) and replicate paragraphs), §6.8.7, §6.7, §9.1, §9.2, §10, Appendix A and the Lock-in clause. I re-ran its probes on a fresh `git archive 05f2c6f` (`p1`–`p5`, and the ξ₀ mutant), and each reproduced. On 2026-09-28 the owner decided all four on the recommended option, K3 after asking for the options to be laid out in full (amendment 2026-09-28).

**The K4 build matched its amendment on everything checked:** the grids, the inclusive 0.10 bar, the 900/800 floors, the demotion sets, the c-checks and the re-derivation from the curve. The defects were in what it inherited (K3), what it measured and then said nothing about (K1), and wording (K8).

| # | finding | class | disposition |
|---|---|---|---|
| K1 | **§6.7's "(iv) is null in M_b by construction" is false at the verdict level.** At N = 30, T = 900 on a small set, the M_b joint rejected (iv) at 1.00 at ω = 0.4 while Test A read 0.15: Outcome 8's linear pattern. λ_max and the participation ratio carry it. D² was measured on (iv) nowhere, and the gate stayed silent | `E1 · verdict · latent` [M] | **owner: measure, report, then amend.** D² now runs on the (iv) battery's draws, and its p-value equals `run_phase5`'s on the rebuilt windows. The gate reports "Phase 5 detects (iv)" with D²'s power beside it. §6.7 is amended after the registered run. Registry `s1-generator-iv-d2-calibration` |
| K2 | **Two writers were missing, not one.** Neither the event-set nor the set-level §6.8(v) verdict had a writer. The orchestrator never measured the §9 floors, so its verdict was refused at every argument. The driver's stages carried no provenance, so an assembling writer would have stamped its own commit | `E2 · verdict · latent` [M] | **built.** The orchestrator measures both floors in-process. The driver's `write-verdicts` stage assembles both verdicts from the checkpoints (`assemble_event_set_result`, one rule for both paths; `rebuild_result`). Each stage records its commit and `src/` dirtiness, and `stages_commit` refuses mixed or dirty stages. Tested end to end: the staged driver's verdict equals the orchestrator's on the same arguments |
| K3 | **"Never rejects above α" could not decide.** A harness at its exact null rate reads live with probability 0.9989 at 900 × 11. A per-egg-standardisation regression blinded Test A to (iii) with (ii) intact, and in one seed the gate then passed Outcome 6 | `E1 · verdict · latent` [M] | **owner: (iii)'s Test A must reach 0.80; (v) and (iv) need some point significant** (exact binomial, Bonferroni over the grid; `HARNESS_SIGNIFICANCE`). The edges are pinned: 63/900 live and 62 dead on 7 points; 720/900 live and 719 dead for (iii) |
| K4 | The exact-M re-run is unregistered, and the gate pins the nominal M as a code constant | `E2 · verdict · latent` [V] | registered `s1-calibration-exact-m-rerun` as `absent` (Phase-1-gated) |
| K5 | §6.8.7's anchor bracket had no entry, and ξ₀ = 4.3e-5 passed every test | `E2 · record · latent` [M] | registered `s1-gcp-scale-anchor-bracket`. `test_xi0_is_the_registered_value` pins it exactly |
| K6 | §6.8.3's Phase-5 arm on (ii) had a §10 row and no entry | `E2 · record · latent` [V] | registered `s1-synthetic-injection-phase5-arm` (`implemented_unwired`: the gate has no caller) |
| K7 | §9.2(e)'s generator-(i) half had no producer, and the registry said (e) was satisfied | `E1 + E5 · record · latent` [V] | **owner: retire the (i) half.** Since 2026-09-18 an identity fixes the directional region. The (ii) half now keeps per-replicate rows (`level_mmds_per_replicate`) as well as medians |
| K8 | Descriptions disagreeing: (iv)'s ω unit; the Test-C floor gated on a c it never reads; a stale 2.82e-3; two stale registry notes; a verdict-surface alphabet of 2 where the gate now has three results; six producers defaulting to the retired whole-window echo beside a docstring calling it "the locked construction" | `E5` (first two `E1 · record`) | **owner: both wordings** (ω is the SD of log σ²; the Test-C c check is dropped). The registry items are corrected. The six producers default to τ_s\* = 3; four tests whose fixtures were tuned on the echo now pass `sub_window_tau=None` explicitly |

**Carried items, disposed:**
- `:575–577`'s unpinned §5.1 composition → **reuse**.
- The literal `B` defaults → **reuse**.
- `interpolate_crossing`'s `>=` and the `power_se` floor → **invariants**.
- B ≥ 10,000 in `run_c_selection` is covered by the gate's B audit.
- `sub_window_tau=None` defaults → K8.
- The writer → K2.

**Verification:**
- **Tests:** `test_event_set_calibration.py` 110 → 124 (writers ×9, rows, negative count, D² oracle via the generator file); `test_generator_battery.py` 28 → 31; `test_aggregator.py` 407 → 411; `test_outcome8_control.py` 67; `test_anchor.py` 11 → 12.
- **Power: 22 of 22 perturbations caught.**
  - The owner decisions (12): no Bonferroni; "exceeds α" restored; the (iii) target made strict or read as significance; D² off or on the joint's seed; the (iv) report silenced; the rows dropped; the per-window and set-level callers without n; the gate's target moved.
  - The builds (10): the dirty check, the commit-mismatch check, each floor dropped, stage provenance dropped, the verdict stamped at the writer's HEAD, mapping keys left as strings, ξ₀ = 4.3e-5, a producer default reverted, and the negative-count guard, which survived until its test was added.
- **Gates:** see the commit.
- **Documents:** reading copies of `pre_registration.md` and `amendments.md` refreshed (`772de13`).

### Round 2 — claims lens (at `ff0ea7b`; findings hold at `1cdcafb`)

**Eight findings, two taken to the owner; four of the eight were in round 1's own code or text.** I re-ran the probes on a fresh archive of `1cdcafb`, and each reproduced. On 2026-09-28 the owner decided both on the recommended option, C2 after asking for the options to be laid out (amendment 2026-09-28, second entry).

| # | finding | class | disposition |
|---|---|---|---|
| C1 | "`n_degenerate_shares` is identical for both share tuples" is false: c²ⁿ reweights levels whose MMD² takes both signs, so a total can flip sign between columns (4 of 20 replicates in one seed). The c = 1 column went out with the c-scaled count | `E5 · number · latent` [M] | `n_degenerate_shares_unscaled` added; the comment is corrected; a test at a seed where the two counts differ (10 against 12) |
| C2 | "A harness at its null rate reads live at most 5% of the time" is true per curve (0.042) but false for (iv)'s Test-A-or-Phase-5 reading: 7.9–8.6% | `E5 · record · latent` [M], self-inflicted (round 1) | **owner: Bonferroni over both curves** (0.05/16); the edge at 800 moves from 57 to 59. Tested at 2 + 2 points (61 live, 60 dead; per curve, 59 was live) |
| C3 | §6.8(v)'s parenthetical quoted (iii)'s 0.1%; at (v)'s own 900 × 7 it is 1.3% | `E5 · record · actual` [M], self-inflicted | **owner: quote (v)'s own figure**, in §6.8(v) and the registry |
| C4 | Six texts and one registry statement still described the retired "exceeds α" reading; the Outcome-8 demotion would print "never exceeded alpha" for a 0.06 curve | `E5 · record · latent` [M], self-inflicted | reworded at every site (prose only; message text is not asserted) |
| C5 | "Every stage records the commit it ran at" was false: the commit was read at write time, so a commit landing mid-stage stamped the stage, clean, with code it never ran | `E3 · record · latent` [M], self-inflicted (K2) | the process's start state is recorded, and a stage whose HEAD or `src/` moved refuses to write. Tested with a moving source state |
| C6 | The module's budget ("≈ 30–40 core-hours", "4 c's", 100-replicate curves) is 12–50× low at today's floors | `E5 · none · actual` [V] | restated from the current floors and measured per-replicate costs |
| C7 | "p-values match the reference run exactly" and "the D² p-value equals `run_phase5`'s" fail on exact-tie draws, by one count at tiny sizes | `E5 · none · latent` [M] | "up to exact ties" in the module and the registry; the first 2026-09-28 entry is corrected by the second |
| C8 | The skipped-Phase-5-floor sentinel carried no commit, so the writer refused it for "no commit" rather than assembling a missing floor | `E5 · record · latent` [M], self-inflicted | the sentinel carries the start state; the verdict is written with no floor, and the gate refuses it for that. Tested through the driver |

**For the owner's §6.7 settlement:** D² is present where the M_b joint is null at small ω (0.70–1.00 against 0.00–0.15 at ω = 0.05–0.1). So §6.7's nonlinear reading is reached below ω ≈ 0.4 (`phase6_diagnostics.md` 2026-09-28, third entry).

**Cut by the lens:**
- "four tests pass `sub_window_tau=None`" is three;
- `_audit_git_commits` checks only non-empty (overlaps C5, outside the surface);
- the generator driver records no dirty state;
- the gate does not audit `with_d2`;
- the §6.8(v) "dead" fixture sits at 0.04, never in the new 0.05–significant band (for vacuity).

**Verification:**
- **Tests:** `test_event_set_calibration.py` 124 → 127 (C1, C5, C8); `test_generator_battery.py` 31 (C2's test rewritten).
- **Power:** 4 of 4 perturbations caught: C2's per-curve OR, C1's count, C5's comparison, C8's sentinel provenance.
- **Gates:** lint and types clean. Event-set 127, aggregator 411, generator battery 31, power sweep 165, Outcome-8 67; 15 audit files.
- **Documents:** reading copies refreshed.

### Round 3 — invariants lens (at `8754912`; findings hold at `77c832b`)

**Eight findings, three taken to the owner and all three E1; three of the eight were in rounds 1–2's own code.** The lens's probe directory was lost to a session restart, so I rebuilt each probe from its report and re-ran it on a fresh archive of `77c832b`: every finding reproduced. On 2026-09-28 the owner decided all three on the recommended option (amendment 2026-09-28, fourth entry).

| # | finding | class | disposition |
|---|---|---|---|
| I1 | The median rule is the only guard on the §9.2 threshold's and the Test-C floor's counts, and at tiny n its quartiles collapse: a 2-replicate threshold passes 16% of the time (under 1% at 10–50); Test C needed two AUCs | `E1 · number · latent` [M] | **owner: count floors** of 200 and 15 beside the rule; the gate also checks the Test-C floor holds as many AUCs as it records. At 200 the recorded spread passes the rule ~74%: disclosed |
| I2 | Phase 5 never reaching 0.80 on the final curve left ρ*_P5 undefined, and the gate refused lock-in; one grid point stronger, it only demoted {1, 4, 6}. Not monotone in Phase-5 power | `E1 · verdict · latent` [M] | **owner: undefined is not missing.** The gate re-derives ρ*_P5 from the curve's points; an undefined floor is neither required nor audited, a missing one still refused |
| I3 | The set-level §6.8(v) deflation bound read a Test-A rate of exactly 0.10 as visible; §6.8(v)(b) calls it null, and the per-window twin agrees | `E3 · verdict · latent` [M] | `interpolate_crossing(strict=)`, strict for deflation only; the fixture's own crossing follows; two §6.8(v) profiles at the bar (the 89/91 boundary pair had skipped 90) |
| I4 | (iii)'s separation passes a Phase 5 that never rejects (power 0 everywhere), reading it healthier than a working one | `E1 · verdict · latent` [M] (the lens's E3; the remedy amended §6.8 item 3) | **owner: a (ii) positive point at ρ_w** in the (iii) run (seed arm 12, same count and geometry); the gate credits it only at the registered ρ_w, with (ii)'s injection and at least (iii)'s floor, and audits its geometry. A record without it is refused |
| I5 | `rebuild_result` filled defaulted fields a checkpoint lacked and dropped unknown ones; `write-verdicts` stamped the stages' commit on a result its own code assembled at another commit | `E3 · record · latent` [M], self-inflicted (K2) | a record's keys must be exactly the class's fields; the writer must run at the stages' commit, clean |
| I6 | The staged driver read its own repository with `git diff`: with `gcpsig` imported from another checkout, a checkpoint named the wrong commit, clean; an untracked module shadowing a tracked one read clean | `E3 · record · latent` [M], self-inflicted (C5) | `_verdict.source_state` resolves at the imported code, untracked files counted; `driver_repository_mismatch` refuses a driver in another repository. Tested on real repositories |
| I7 | The generator driver stamped the commit at write time, after a multi-hour run, with no dirty check | `E3 · record · latent` [M] | start state taken once, a dirty or unknown tree refused before any run, a move refuses the write, the start commit passed explicitly |
| I8 | Degenerate counts: no ρ* printed "done." and exited 0; a zero count raised `ZeroDivisionError`, numpy's `AxisError` (after every earlier stage had run), or returned a NaN Test-C floor | `E3 · none · latent` [M] | `ValueError` at every producer and before any orchestrator stage; a missing ρ* exits non-zero |

**Carried items disposed:**
- `interpolate_crossing`'s `>=` is wrong only for the deflation bound (I3). It is right for ρ*, ρ*_P5, detection and (iii)'s target, which read "reaches".
- The `power_se` floor is report-only: a saturated power reports SE 0 against the floored 0.1667 the tie rule decides on. **Carried to conformance.**

**Cut by the lens:**
- `scripts/hpc/calibration/study1_calibration.pbs` pins `--n-replicates-curve 100 --n-replicates-selection 200`, under the floors, beside "every value below is already the driver's default" (**for seams**). The same wrapper never runs `write-verdicts` or the (iii)/(iv) battery (**for commitments**, at the Atlas-runs step).
- `network/phase5._second_moment_offdiag` returns D² = −0.0187 for an egg whose z² is constant to rounding (a network-lens item).
- Eight config-audit `<absent>` refusals duplicated "no floor recorded" (gone with I2's fix); "run the selection stage first" printed when the selection is undefined (message text only).

**Verification:**
- **Tests:** event-set 127 → 134; aggregator 411 → 431 (the count floors, the undefined floor, (iii)'s positive control cell by cell, two §6.8(v) profiles on the bar); generator battery 31 → 40 (the liveness rule, the positive-control wiring, the driver's provenance); verdict 21 → 27 (source state on real repositories).
- **Power:** 21 of 21 faithful reverts killed by named tests, each against an unmutated control that passed: both count floors and the AUC-count check; the undefined-floor exemption and its audit skip; the strict deflation; the liveness rule, the gate's liveness read, its ρ check, and the producer's positive run; the strict rebuild (the old loop restored) and the writer's state check; untracked-file dirtiness, the repository mismatch and the staged driver's call to it; the generator driver's move check, dirty refusal and explicit stamp; the three count refusals and the no-ρ* exit.
- **Gates:** lint and types clean (`mypy src tests`, and the drivers with `src`). Event-set 134, aggregator 431, generator battery 40, verdict 27, Outcome-8 67; 15 audit files.
- **Documents:** amendment 2026-09-28 (fourth entry); `phase6_diagnostics.md` 2026-09-28 (fifth entry); pre-registration §6.8, item 3, §10 and Appendix A; registry; reading copies refreshed.

### Round 4 — seams lens (at `6f0a4e8`)

**Seven findings, one owner decision (S4's report, amendment 2026-09-28, sixth entry).** I re-ran the lens's probes against a fresh archive of `6f0a4e8`, and every finding reproduced. The theme: the gate audited the set-level verdicts unevenly. The (iii)/(iv) rows checked the generator drawn; the event-set and §6.8(v) rows did not.

| # | finding | class | disposition |
|---|---|---|---|
| S1 | The gate never checked which generator the event-set curves, Phase-5 floor and §6.8(v) control drew from: a §6.8(v) verdict on generator (ii) passed with Outcome 8 reachable | `E3 · verdict · latent` [V] | `EVENT_SET_INJECTION` and `OUTCOME8_INJECTION` named once in the producer; the event-set row audits pass 1, the final curve and the Phase-5 floor, the §6.8(v) row its echo and both curves. The selection, threshold and Test-C stages take no generator argument, so there is nothing further to audit |
| S2 | `run_calibration.sh`, the README's §9 submit path, submitted the 2026-08-22 record: counts 100/200 under the 800/1,900 floors, no `write-verdicts`, no (iii)/(iv) battery, the retired generator-(i) arm. Everything it produced was refused | `E3+E5 · record · latent` [V] | the wrapper needs a named job and refuses the record by name; the record's header says what it is; the README follows. **The §9 lock-in job is owed at the Atlas-runs step**, sized by measurement (about 17 times the 2026-08-22 run's replicates, ~1,300 core-hours at its per-replicate cost) |
| S3 | (iii)'s positive control at α 0.5 and a Test-C floor at 2 × 2 CV passed: both echoed, neither read | `E3 · verdict / number · latent` [V] | `phase5_positive_control.alpha` and `testc_floor.n_outer_folds` / `n_inner_folds` audited (Appendix A's nested 5 × 5) |
| S4 | A (iv) verdict without D⁽²⁾ passed, its powers printed as `[None, …]`; and D⁽²⁾ was reported only beside an M_b detection | `E3 · record · latent` [V]; the report the owner's | `with_d2` audited and D⁽²⁾ required at every (iv) point. **Owner: always report D⁽²⁾** — its power by magnitude and whether it detects (iv), read as the harness is (`d2_detects` in `derive_generator_battery`) |
| S5 | A failed §9.1 (no ρ\*, or a failed selection) raised in the orchestrator and wrote nothing in the driver; the lock-in record said "verdict missing" and demoted {1, 4, 6} under the wrong key | `E3 · record · latent` [V] | a failed calibration returns and writes its failure record (pass 1, and the selection if made; `selection` and `final_curve` Optional). `assemble_event_set_result` refuses stages that are not one run. The gate blocks on the recorded reason and skips the audits of what never ran; a selected c without its final curve is still refused |
| S6 | Stage provenance read `src/` only, while the drivers assemble and stamp what they record: an edit to either driver read clean | `E3 · record · latent` [M] | `source_state(also=…)`; both drivers pass themselves. The staged driver still records a dirty start and refuses at `write-verdicts` (its stages are checkpoints; the generator driver writes verdicts, so it refuses at start) |
| S7 | Chunk 4's carry list dropped seven items earlier chunks carried to it; one now live — `write_verdict` was not atomic, so a killed `write-verdicts` left a truncated file the gate refuses and `allow_overwrite=False` then blocked replacing | `E5 · record · actual` [M] | `write_verdict` writes a temporary file and renames it. The other six are listed in `review_process.md`'s carry list with their status |

**Carried items disposed:**
- `with_d2` → S4.
- `_audit_git_commits` checks only non-empty: no pairwise seam still needs the tie. The only cross-verdict reading is the selected c, a value check, and each set-level verdict now carries its own liveness evidence. The lock-in-wide tie (each verdict's commit exists and equals the lock commit, with `git_dirty`) goes to the owner at lock-in.
- The wrapper → S2. The two drivers' provenance → S6. The positive control's ρ_w is bitwise `aggregator.RHO_W`, and its geometry audit covers each key; α → S3.

**Cut by the lens:** `run_calibration.sh` runs its guard under system `python3` (for the HPC drivers' next pass); `study1_level_share_directional.py`'s docstring describes the retired 60/40 rule (claims, later scripts round); `_simulate_group`'s own §5.1 composition (reuse, round 5 — already carried); the generator driver has no `--m-events` and no check of `--c-phi` against the selection (commitments, at the Atlas-runs step); the §9 floors have no consumer yet (`registered.yaml` → `combination.zone_of`, at lock-in).

**Verification:**
- **Tests:** event-set 134 → 142 (the failure record from the orchestrator and the driver, assembly's one-run checks, the driver's self-dirt); aggregator 431 → 441 (the generator audits, α and folds, `with_d2` and D⁽²⁾ at every point, D⁽²⁾ reported on every (iv) verdict, the failure record at the gate); generator battery 40 → 42; verdict 27 → 31 (the `also` paths, the atomic write); calibration guards 132, of which the wrapper's two cases (no job, and the record) are new.
- **Power:** 17 of 17 faithful reverts killed by named tests against passing controls: each generator audit, α, the folds, `with_d2`, D⁽²⁾ at every point, the always-report and the D⁽²⁾ rule; both drivers' `also` and `source_state`'s own; the atomic write; the wrapper's refusal; and the failure record at the orchestrator, the driver, the gate and assembly.
- **Gates:** ruff and `mypy src tests` clean, the drivers with `src` too. Event-set 142, aggregator 441, generator battery 42, verdict 31, Outcome-8 67, XOR 59; the 15 audit files.
- **Documents:** amendment 2026-09-28 (sixth entry); pre-registration §6.8 item 3; registry; reading copies refreshed.

### Round 5 — reuse lens (at `d0239f4`)

**Three findings, 0 E1, no owner decision.** The lens examined 20 candidate duplications and 3 cleared the cost bar. None had diverged in a way that moves a recorded number; each could drift silently, shown by a change at the source that no chunk-4 test caught. The lens was stopped twice mid-run (the tool safety check, then the weekly limit) and resumed from its transcript. I re-ran its probes on a fresh archive of `d0239f4`: P1 byte-identical on 45 cells and a full replicate, P8 the oracle (False before, True rerouted), and P3 unmutated, under `B_PREREG` = 20,000 (every honest verdict refused on B) and under Test C at 10 × 10 (the floor stayed 5 × 5, accepted).

| # | finding | class | disposition |
|---|---|---|---|
| R1 | The §5.1 feature behind §9.1, §9.2, §6.8.3, §6.8(v) and (iii)/(iv) was `_simulate_group`'s own composition, not the shared `stack_window_features` bridge — chunk 3's R1 shape at the highest stake. A change at the canonical site moved the primary's set-level MMD² ×125 and the calibration's not at all, every chunk-4 test green | `E4 · verdict · latent` [M] | rerouted through `_windows_from_trial_sums` + `stack_window_features`; D⁽²⁾ reads the same `Window`s; the whole-window echo keeps its pinned path. **Byte-identical, measured** (optimisation ledger row 17). `TestTheFeatureIsTheSharedOne` pins the bridge by the chunk-3 oracle. `scripts/study1_subpath_origin_defect.py` now patches `gcpsig.paths.features`, or its two arms would have become identical again |
| R2 | B (`10_000`) and the depth (`5`) re-typed at six producers and the driver while the gate reads `B_PREREG` and `HEADLINE_DEPTH`; (iii)/(iv)'s injections re-typed in the gate. An amended B or L* would have refused every honest verdict after the Atlas job | `E4 · verdict · latent` [M] | the producers and the driver read the constants; `GENERATOR_INJECTION` is public and the gate reads it. Chunk 3's defaults-through-the-audit test extended to the four chunk-4 verdicts, and a static pin that no such default is a literal |
| R3 | Test C's nested 5 × 5 had no constant: an amendment at Test C's own defaults left the §7.2 floor at 5 × 5, accepted by the gate | `E4 · number · latent` [M] | `test_c.N_OUTER_FOLDS` / `N_INNER_FOLDS`, read by Test C, the floor and the gate row |

**Carried items disposed:**
- §5.1 composition → R1.
- Literal B defaults → R2.
- The two crossing rules are two documented rules for two producers; the per-window twin gates nothing, and their plateau branches are unreachable (P5: 93,300 lattice cases, 0 hits). The dead branches go to the cut list.
- Test C's folds → R3.
- The significance reading has one copy, `power_sweep._harness_informative`, reached by the gate only through the `derive_*` rules.

**Declined (17), with reasons, in the lens's report:** among them the M_b triple (pinned end to end), the private cross-package imports (imported, not copied), the drivers' two dirty policies (deliberate, S6), the Test-C quartiles (1.1×10⁻¹⁶ apart), and the seed schemes (91,215 pools, all distinct).

**Cut by the lens:**
- **Claims / linear:** `interpolate_crossing`'s `frac = 0.5` plateau branch and `_interp_threshold_crossing`'s `x_prev` branch are dead, and their docstrings describe behaviour that cannot execute.
- **Invariants:** per-window seeds are 32-bit (a 0.28% chance per 4,950-window replicate of a duplicated window seed, by arithmetic). *Corrected in round 8, pass A: the arithmetic assumed independent seeds. Sibling seeds within a group did not collide in 1,048,576 spawned (128 expected under independence), so only event-against-baseline coincidences occur — 6 in the 8,800 replicates of the registered pass-1 curve, against about 4 expected — and those windows are uncorrelated for ρ > 0. No code note is needed.*
- **Seams / lock-in:** the library `write_*_verdict(git_commit=None)` stamps HEAD at write time with no dirty flag; the drivers pass their start state.
- **Next `controls/` or `paths/` pass:** `era_uniformity.py` and `level_locus_verification.py` compose the §5.1 feature themselves (chunk 3's R1 residue, outside this surface).

**Verification:**
- **Tests:** event-set 142 → 143 (the shared-bridge oracle); aggregator 441 → 443 (the chunk-4 defaults through the audit, and the static pin that no B, depth or fold default is a literal and the gate names no generator literally).
- **Power:** 9 of 9 faithful reverts killed by named tests against passing controls: the engine's own composition restored; all six B defaults, the depth and the driver's `--b` back to literals; a (iii) injection literal in the gate; Test C's folds, the floor's and the gate row's back to 5s; and a producer default drifting under its floor.
- **Gates:** ruff and `mypy src tests` clean. Event-set 143, aggregator 443, generator battery 42, verdict 31, Test C 35, uniformity 76, era uniformity 17, XOR 59, Outcome-8 67, features 53; the 15 audit files.
- **Documents:** optimisation ledger row 17. No protocol text changes.

### Round 6 — conformance lens (at `a4932c4`)

**Three findings, one owner decision; no code non-conformance.** Every method checked matches its published or registered form. The yield is where the binding text left a reading open (F1), and where conforming methods were uncited or tested only by restatement (F2, F3). I re-ran F1's probe on the recorded curves; the lens's probe files were then lost to a session restart, and I rebuilt F3's measurement independently (est/true 0.930 at n = 15, 0.993–0.996 at n = 200, on two seeds).

| # | finding | class | disposition |
|---|---|---|---|
| F1 | ρ\*'s interpolation scale, and "first crossing", were unregistered. The code reads linearly in log₁₀ ρ; every recorded ρ\* reproduces bit for bit. Linear in ρ would move the final ρ\* +3.6%, the §9.2 threshold +7–8% (1.6–1.8 of its standard errors), §6.8(v)'s detection bound +9.2% (window still absent) | `E1 · number · latent` [M] | **owner: register the code's rule** in §6.8.7 and Appendix A, for ρ\*, ρ\*_P5 and §6.8(v)'s bounds (amendment 2026-09-30). Text only |
| F2 | Seven conforming methods lacked citations or §12.1 rows; the median rule's only test restated its formula | `E5 · none · latent` [M] | `References` on `wilson_ci`, `interpolate_crossing`, `median_relative_se` and `_harness_informative`; seven §12.1 rows (`test_provenance_audit.md`); an independent Monte Carlo test of the median rule, which kills both a dropped √(π/2) and a dropped 1.349. **Owner, on my recommendation: register Wilson for §9.2(d)'s CIs** |
| F3 | The median rule reads the median's SE about 7% low at the Test-C floor's n = 15 (unbiased at n = 200), and its quartile method was unnamed — "exclusive" reads 15% higher | `E5 · none · latent` [M] | **owner, on my recommendation: register type-7 quartiles** and disclose the small-n behaviour (§6.8, Appendix A). The recorded Test-C floor reads 1.3% against the 5% bar |

**Carried items disposed:**
- **Wilson CI:** conforms to Wilson (1927) exactly; report only; now cited and registered.
- **`power_se` floor:** closed. The selection's tie rule is the paired one (`_paired_tied`, 6 calls, 0 to the independent form), and the reported `√(p̂(1−p̂)/n)` is the Wald plug-in consistent with it: with one c saturated, the paired SE of the difference equals the other c's unfloored Wald SE to 2.8×10⁻¹⁷. The floored 0.1667 is the legacy sweep's, which gates nothing.

**Also:** a test comment called the Wilson centre's z²/2n shift a "continuity term"; it is the score interval's own term, corrected.

**Cut by the lens:**
- **Vacuity:** the gate's quartile method is pinned only incidentally (by `[median-not-mean]`'s three zero AUCs); the median rule's edge fixture reads exactly 5.000% under both methods.
- **Test C's review:** the headline AUC is the mean of per-fold AUCs, a documented choice.
- **Network review:** §6.7's triple is standardised on the pooled sample (the permutation-invariant choice).
- **Numerics:** the fast path's ‖Σx‖² − Σ‖x‖² has been measured at Phase-5 shapes, not at Test A's 1,364 dimensions.

**Verification:**
- **Tests:** calibration utils 42 → 43 (the independent median-rule oracle).
- **Power:** 2 of 2 — √(π/2) dropped and 1.349 dropped — killed against a passing control.
- **Gates:** ruff and `mypy src tests` clean; calibration utils 43, power sweep 165, the event-set Wilson and crossing tests; the four audit files.
- **Documents:** amendment 2026-09-30; `phase6_diagnostics.md` 2026-09-30; pre-registration §6.8.7, §6.8, §9.2(d), Appendix A (three rows); `test_provenance_audit.md` §12.1 (seven rows); reading copies refreshed.

### Round 7 — test-vacuity lens (at `a4d4b77`)

**Eight findings, 0 E1, no owner decision.** The lens ran 16 perturbations. 8 survived and map to tests that cannot fail against them; the other 8 were killed, and those flags are retracted (the lens's calibration). Each finding's repair has a named oracle. I replayed every mutant twice: against the committed tests, where it must survive (the finding holds), and against the repairs, where it must die.

| # | test that could not fail | the mutant it missed | repair (oracle) |
|---|---|---|---|
| V1 | the §9.2 threshold's IQR test inferred its second value from the median it checked (n ≤ 2, median ≡ mean); the other checked a range | the threshold as a **mean**; the threshold at **c = 1** (261× on the tiny fixture) | `test_the_threshold_is_the_median_of_the_c_scaled_totals` (the definition, level additivity, type-7 order statistics at n = 5) |
| V2 | every seed echo was exercised at `seed=None`, where a constant `RNG_SEED` is right | the stage echo and the curve echoes as a constant `RNG_SEED` | `test_an_explicit_seed_is_echoed_as_itself` (selection, threshold, curve, Test-C floor) |
| V3 | the §6.7 floor's median and quartiles were checked as `q1 ≤ m ≤ q3` | mean; 10/90; type-6 quartiles | `test_a_phase5_point_records_the_median_and_type7_quartiles` (order statistics 3, 2, 4 at n = 5) |
| V4 | "reports median AUC" at n = 2, a range check | the Test-C floor as a mean | `test_the_test_c_floor_reports_the_median_of_its_aucs` (three stubbed AUCs, median ≠ mean) |
| V5 | the fold audit moved both folds and asserted one | the inner fold's extraction reading the outer field | `test_each_fold_is_audited_on_its_own` |
| V6 | the static pin accepted any name for the folds | a module-local re-typed `_TESTC_FOLDS = 5` | two rows in `test_a_registered_constant_follows_its_source` (amend `test_c`'s constants at the source; the gate row and the floor's default must follow) |
| V7 | the τ_s plumbing tests passed with τ hard-coded to 3 | `stack_window_features(..., tau=SUBPATH_TAU_HEADLINE)` | `test_tau_reaches_the_feature` (level 1's value channels scale with τ/T: exactly 5× from τ = 3 to 15 at T = 60) |
| V8 | the generator battery's stored flags were read on a spy whose Phase-5 power is 0.02, so `phase5_live` was False either way, and (iv)'s `d2_detects` was never compared | the positive control, or D⁽²⁾'s powers, not passed to the rule | `test_the_stored_flags_read_a_live_positive_control_and_d2` |

All eight are `E4 · verdict/number/record · latent` [M]. V1 and V2 carry the most: the §9.2 threshold is the absolute MMD² that zones the headline, and the seed echo is what lets the gate tell a registered run from a re-run.

**Carried items disposed:**
- **§6.8(v)'s "dead" fixture at 0.04:** not a gap. The above-α, not-significant band is exercised at the gate (`peak_not_significant`, 62/900) and at the producer; a "max > α" mutant was killed three times.
- **The gate's quartile method:** pinned, though incidentally. A case named for the registered type-7 quartiles is added: 15 evenly spaced AUCs read 4.90% under type 7 and 5.60% under the exclusive method.
- **My rounds 3–5 tests:** the shared-bridge oracle, the failed-calibration fixtures, the chunk-4 defaults test and the (iii) positive-control cells each killed a positive-control mutant. Their limits are V6 and V7, above.

**Also:** the `[median-not-mean]` comment said the median was 0.6655; it is 0.638.

**Cut by the lens:**
- **Seams (later chunk or lock-in):** the gate never checks a Test-C floor's stored `median_auc` against its `aucs`, or the threshold's `median_mmd` against `level_mmds_per_replicate`, though both are re-derivable from the record.
- **Harness (source side):** `_phase5_positive_power`'s `len(points) != 1` and `n is None` branches are unexercised.
- **Vacuity, unmeasured:** the static pin's depth half would accept another name as a signature default.

**Verification:**
- **Findings verified, repairs powered:** 13 of 13. Each of the lens's 12 finding-mutants survives the committed tests of `a4d4b77` (full event-set, aggregator and generator-battery files) and is killed by its repair; the exclusive-quartile mutant is killed by the new type-7 case. Controls passed on both trees.
- **Tests:** event-set 143 → 148, aggregator 443 → 448, generator battery 42 → 43.
- **Gates:** ruff and `mypy src tests` clean; the three files above in full.
- **Documents:** none of the binding documents change.

### Round 8, pass A — linear lens (at `1adcb06`): `event_set_calibration.py`, `_verdict.py`

The chunk grew past two passes' budget with rounds 1–7's repairs, so the linear round runs in three: pass A reads the module (2,723 lines) and `_verdict.py` (339), pass B the drivers, the K4 route and `test_generator_battery.py`, and pass C `test_event_set_calibration.py`.

**Seven findings, one owner decision. Five of the seven sit in this chunk's own repairs** (rounds 1–4 and the K4 build). I recovered the lens's report from its task output and re-ran LA1's probe at two seeds on the working tree (`phase6_diagnostics.md` 2026-09-30, second entry). I checked LA3 against the amendment headings, which found a fourth wrong site.

| # | finding | class | disposition |
|---|---|---|---|
| LA1 | **Neither §9 floor's c was checked.** K8 (round 1) dropped the Test-C floor's c check because "its computation reads no c". The AUC reads no c, but each replicate's seed carries `round(c · 1e6)`: at seed 7 the floor at c = 0.5 and c = 1 draws (0.55, 0.575, 0.55) and (0.225, 0.525, 0.7), each reproducing exactly. The Phase-5 floor, drawn at c = 1, was never checked. On the gate's own passing fixture, a Test-C floor at c = 3.0 and a Phase-5 floor at c = 0.123457 were both accepted | `E1 · number · latent` [M], self-inflicted (round 1, K8) | **owner: the text follows the code** (amendment 2026-09-30, second entry). §6.3 says the floor is c-independent in distribution but drawn at the selected c; §6.8 and Appendix A name each floor's c. The Phase-5 floor's c is `PHASE5_FLOOR_C_PHI = 1.0`, read by the orchestrator, the driver and the config audit. The Test-C floor rejoins the gate's selected-c loop. Both recorded floors already sit there (c = 1.0 and 0.5), so no recorded value moves. Chosen over re-seeding the Test-C floor at c = 1 |
| LA2 | **`source_state` vouched for a built copy.** A non-editable install puts the package in the repository's own ignored `.venv/`. Git resolves the enclosing repository from there, so the record read HEAD with a clean `src/` for a copy from any commit, and `driver_repository_mismatch` saw one repository. `write_verdict`'s default commit had the same hole, and the Phase-4 control driver writes through that default | `E3 · record · latent` [M], self-inflicted (round 3, I6) | `_outside_tracked_src` in both paths: `source_state` reads dirty `None` (both drivers refuse), and the writer's default records the `"unknown"` sentinel (the gate refuses). Unchanged for an editable install |
| LA3 | S4's amendment was cited as "2026-09-28, fifth entry"; it is the sixth. Another session's §6.8.5 entry landed fourteen minutes before round 4's commit, which wrote "sixth" in the pre-registration and "fifth" in the code | `E5 · record · latent` [M], self-inflicted (round 4) | corrected at four sites: the lens's three and `test_aggregator.py:2658`, which verification found |
| LA4 | The §6.8(v) docstrings quoted the 2026-07-13 ρ\*_P5 (2.90 ×10⁻⁴, which lies above both sub-ρ_w rungs it was said to bracket) and (ii)'s 95/0/5/0 routing, and said "No gate", false since the sixth 2026-09-25 entry made a dead harness demote Outcome 8 | `E5 · none · latent` [M] | the 2026-08-24 value is quoted, the routing is named without a superseded figure (the driver's print too), and the gate's reading is stated |
| LA5 | The module's compute budget priced only the §9 stages. The §6.8(v) control and the (iii)/(iv) batteries — the Atlas runs owed after this chunk — add 600–670 core-hours at laptop costs, about 2,200 at Atlas's | `E5 · none · actual` [M], self-inflicted (round 2, C6) | priced; (iv)'s D⁽²⁾ and the Test-C floor are marked untimed |
| LA6 | `_verdict.py` said no runner CLI existed at four sites (both drivers write verdicts and refuse the sentinel); `stages_commit` said only `src/` was checked (the driver too, since S6) | `E5 · none · latent` [M] | reworded; the generator driver's "src/ dirty=" message too |
| LA7 | `phase5_null_bar` was "ignored for (iv)" but is validated, recorded and audited for it; three generator lists named only (ii) and (v); a comment said D⁽²⁾ reads the shared feature bridge | `E5 · none · latent` [M], self-inflicted (K4 build, K1, R1) | reworded |

**Carried items, each disposed of by the lens:**
- **`interpolate_crossing`'s `frac = 0.5` branch:** dead (0 hits in 775,300 cases; `crosses(p_hi)` and not `crosses(p_lo)` imply `p_hi ≠ p_lo`). Removed, with the reason in a comment. **Dependents checked:** `run_bracket_curve`, `derive_outcome8_window` and the gate's two calls; no test exercised equal adjacent powers. The per-window twin in `power_sweep` is outside this surface.
- **32-bit per-window seeds:** round 5's cut-list arithmetic was wrong, corrected above; no code note.
- **The library writers' `git_commit=None`:** disclosed, and no chunk-4 production caller uses it. LA2 now makes it refuse a built copy. Making `git_commit` required on the three chunk-4 writers was offered and not done.

**Cut by the lens (not reported):**
- `run_bracket_curve` and the §6.8(v) runner accept a grid point ρ ≤ 0; a leading 0 fails only after the curve has run. No caller: the driver has no `--grid`, and the registered grids are positive.
- `_run_replicate_level` ignores `spec.injection` and `with_d2`; the literal defaults in `_curve_specs` and `_ReplicateSpec` are never read on a live path.
- `_rebuild` accepts `None` for fields that are not Optional; `derive_generator_battery` does not check the length of `phase5_d2_powers`.
- `stages_commit({})` raises the right type with a misleading message; the orchestrator validates `c_grid` only after pass 1 (the open `--c-grid` item's shape).

**Verification:**
- **Tests:** event-set 148 → 150 (the Test-C floor's draws follow c, and the orchestrator draws each floor at its c); aggregator 448 → 449 (K8's "not gated" test is replaced by a Test-C row in the selected-c test and a `phase5_floor.c_phi` row in the floor-routing test); verdict 31 → 32 (a built copy in the ignored `.venv/`, through `source_state` and the writer's default). The driver's Phase-5-floor stage test also reads the floor's c.
- **Power:** 10 of 10 faithful reverts killed against passing controls, on a scratch copy of the working tree:
  - the Test-C floor dropped from the selected-c loop;
  - `phase5_floor.c_phi` dropped from the audit's expected map, and from its extraction;
  - the orchestrator drawing the Phase-5 floor at the selected c, and the Test-C floor at 1;
  - the driver drawing the Phase-5 floor at 0.5;
  - the Test-C seed ignoring c, and its record ignoring c;
  - `source_state` without the `src/` check, and the writer's default without it.

  The extraction revert survived my first `-k` selection, which held no test of the clean fixture; on the whole file it fails 61 tests.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). Event-set 150, aggregator 449, generator battery 43, verdict 32, and all 15 audit files.
- **Documents:** amendment 2026-09-30, second entry; `phase6_diagnostics.md` 2026-09-30, second entry; pre-registration §6.3, §6.8 and two Appendix A rows; two registry notes. No `.tex` is touched: the proposal names neither floor's c.

**For pass B** (the drivers, the K4 route, `test_generator_battery.py`): pass A's cut-list items there are fixed in this pass — LA3's sites, LA1's premise at the gate, the driver's 95/0/5/0 print, the generator driver's message. Still open: `--stage all` runs neither `testc-floor` nor `o8-verdict`; whether `write-verdicts` after `all` is documented to need them is unverified.

**For pass C** (`test_event_set_calibration.py`): this pass's two new tests there have had one reader. The outside-`src/` test landed in `test_verdict.py`, outside pass C's surface.

### Round 8, pass B — linear lens (at `398f9b8`): the drivers, the K4 route, `test_generator_battery.py`

Pass B read about 2,060 lines: both drivers whole, `test_generator_battery.py` whole, and the K4 route in `aggregator.py` (the grids, the ids and demotion sets, the selected-c loop, `_generator_grid_failures` through `_warning_entries_for_generator_iv`, and the generator branch of the config audit).

**Eight findings, two owner decisions. Six of the eight sit in this chunk's own code**, and LB1 is pass A's LA1 fix one step further out. I reproduced LB1 through `aggregate_verdicts` on a copy of `398f9b8`, and verified LB3–LB8 by reading the code against the lens's runs.

| # | finding | class | disposition |
|---|---|---|---|
| LB1 | (iii)'s Phase-5 positive control, the generator-(ii) point at ρ_w whose power decides whether {1, 4, 6} are demoted, is seeded by its c like the floors in LA1, and was the one c-seeded sub-result the gate never read: at c = 3.0 in place of 0.5 the gate's own fixture still permitted lock-in. §6.8 item 3 said "the same count and geometry" and named no c | `E3 · verdict · latent` [M], self-inflicted (round 3, I4; LA1 covered two of the three single-point sub-results) | **owner: the selected c, gated** (amendment 2026-09-30, third entry). §6.8 item 3 and the Appendix A row name it; the selected-c loop reads `phase5_positive_control.c_phi` beside each set-level curve's. Chosen over c = 1 and over disclosure |
| LB2 | Appendix A's dead-harness row, the only binding statement of (iv)'s level, still read "0.05 / (number of grid points)" — 0.05/8, live at 57 of 800 — after C2 made it 0.05/16 over both curves (live at 59). C2's cascade stopped at §6.8's (v) paragraph | `E1 · record · latent` [M], self-inflicted (round 2, C2) | **owner: complete C2's cascade** (same entry). The row names the points tested: (v)'s grid points on its Phase-5 curve, (iv)'s on both curves. No rule changes; the code has followed C2 since `1d9fb47` |
| LB3 | `write-verdicts` wrote the event-set verdict first and refused it on a re-run, so running `o8-verdict` after it and writing again raised before the §6.8(v) verdict — and a missing one demotes Outcome 8. The Usage block showed `--stage all` alone | `E3 · verdict · latent` [M], self-inflicted (round 1, K2) | both targets are checked before either is written; a verdict already written from the same result and commit is kept, byte for byte, and a different one is refused. The Usage block lists the four commands in order |
| LB4 | `phase5-floor` run before the selection read pass 1, and `all` kept that file once a c ≠ 1 was selected; the writer never read the `source_curve` the stage recorded. Fails closed at the gate | `E3 · record · latent` [M], L1's fix one step out; the writer self-inflicted (round 1) | with a ρ* and no selection the stage refuses, as `threshold` does; a floor off another curve is refused on resume and by the writer |
| LB5 | `--stage selection` on a pass 1 with no ρ* printed "done." and exited 0; the other c-stages told the operator to run it | `E3 · record · latent` [M], self-inflicted (round 3, I8) | every stage that needs a selected c exits non-zero with the no-ρ* reason |
| LB6 | The generator driver refused an existing verdict only after its battery ran: a resubmission after a walltime kill during (iv) re-ran (iii) in full, raised, and never reached (iv) | `E3 · none · latent` [M], self-inflicted (K4 build) | refused before any run; `--only` runs the generators still owed |
| LB7 | The event-set verdict echoed pass 1's `--c-grid` flag, which pass 1 never reads, so a selection on the registered grid was refused for a flag pass 1 ignored. Fails closed | `E3 · record · latent` [M], self-inflicted (round 1) | the echo is the grid the selection ran on, where there is one |
| LB8 | `_audit_run_integrity`'s docstring said `_floor_failures` checks each floor's c, and left (iii), (iv) and the Test-C floor out of its c bullet | `E5 · none · latent` [M] | reworded |

**Carried items, each disposed of by the lens:**
- **`--stage all` runs neither `testc-floor` nor `o8-verdict`:** documented in the module docstring ("Stages 6–8 are always explicit"); `write-verdicts` after `all` alone refuses, loudly and correctly. The recovery path's crash is LB3.
- **`--c-grid` unvalidated:** fixed. `validate_c_grid` (non-empty, positive, finite, no repeat) is the one check, read by `run_c_selection`, by the orchestrator before pass 1, and by the driver before any stage. A repeated c had run both selection arms in full and then failed inside the tie-break.
- **Resume on file existence:** still open; fails closed in every case the lens built, and LB4 was the one where the driver held the evidence and discarded it.
- **`_phase5_positive_power`'s branches:** both mattered. With `or n is None` dropped, a control with no recorded count raised a `TypeError` in the gate; with `len(points) < 1`, a second point was credited. Three gate cells now pin them (no count, no points, two points: each demotes {1, 4, 6}).

**Also fixed from the lens's cut list:** a stage run without the pass-1 curve raised a bare `FileNotFoundError`; the "six resume guards" comment (five trust existence).

**Cut by the lens (not reported), open:**
- Under `all`, the no-ρ* branch still measures a Phase-5 floor (400 replicates) that the writer discards.
- The skip sentinel records `config.curve` as a full path, where real floors record `source_curve` as a name.
- `_generator_battery_flags` maps any `ValueError` to "does not record power at every point".
- **Invariants, for a later chunk:** `run_bracket_curve` and `run_generator_battery` accept `c_phi = 0` and run with Test A dead (the gate refuses it); NaN and negative c fail at the first replicate's seed.

**Verification:**
- **Tests:** event-set 150 → 167 (LB3, LB4, LB5 ×3, LB7, the driver's grid check ×4, the missing pass 1, `validate_c_grid` ×6); aggregator 449 → 453 (LB1's row, the three positive-control cells); generator battery 43 → 44 (LB6). LB3's test covers both directions: a different verdict at either target refuses both, which is what tells "check both, then write" from the old order.
- **Power:** 14 of 14 faithful reverts killed against passing controls, on a scratch copy of the working tree: the positive control's c dropped from the loop; `or n is None` dropped; `len(points) < 1`; the old write block restored; the stage's old selection condition; the resume and writer source checks disabled; the no-ρ* exit removed; pass 1's `c_grid` echoed; the driver's, the duplicate and the orchestrator's grid checks removed; the pass-1 existence check removed; the generator driver's existing-verdict check removed. Two notes: removing the no-ρ* exit is caught by the `selection` cell alone, since `threshold` and `o8-verdict` already exited non-zero through `_selected_c` (the fix changes their reason); and the driver's `"0.5,"` cell survives its own revert, being a parse error the `try` already caught.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). Event-set 167, aggregator 453, generator battery 44, verdict 32, and all 15 audit files.
- **Documents:** amendment 2026-09-30, third entry; pre-registration §6.8 item 3 and two Appendix A rows; the (iii)/(iv) registry entry. No `.tex` is touched.

**For pass C** (`test_event_set_calibration.py`): this pass's seventeen new tests there, and pass A's two, have had one reader. The subprocess tests near the driver's ρ*-failure cases write checkpoints with `"config": {}` and no provenance, so they cannot reach `write-verdicts`.

### Round 8, pass C — linear lens (at `074a69e`): `test_event_set_calibration.py`

Pass C read the test file whole (3,157 lines) and the driver whole, since a third of the file's tests drive it. **Eight findings, none E1, nothing for the owner; seven of the eight sit in chunk-4 code or tests, two in pass B's own round-8 tests.** None changes a reported number. Five are `record` stake: provenance or failure-record paths a revert would silently disarm, each shown by a mutant surviving all 167 tests. I replayed every finding's mutant against the committed file and the repaired one on a scratch copy (below).

| # | test that could not fail, or text that is wrong | the mutant it missed | repair (oracle) |
|---|---|---|---|
| LC1 | the driver's failure record for a pass 1 with no ρ* had no test; S5's driver test covered the failed selection only | the no-ρ* branch of `write-verdicts` deleted: the writer falls to `_selected_c`, refuses, and the gate reads "missing" — S5's defect back | `test_the_staged_driver_writes_the_orchestrators_no_rho_star_record` (the orchestrator's record on the same arguments) |
| LC2 | pass B's no-ρ* and missing-pass-1 refusals were pinned at `selection` only; with no selection on disk the other stages exit through `_selected_c` anyway | either tuple cut to `("selection",)`: with a stale `selection.json`, four stages run and exit 0 | both tests parametrised over every stage in their tuples, with a stale selection on disk, asserting a non-zero exit **and** that no file was written (I8/LB5's rule) |
| LC3 | the two-commit refusal was driven with the writer at the last stage's commit, where the writer-state check refuses on its own | `stages_commit` over pass 1 alone: the writer at A stamps a Test-C floor computed at B | the writer's state parametrised over A and B (`stages_commit`'s definition) |
| LC4 | `write-verdicts` checks the §6.8(v) stage's provenance, and no test drove it; its envelope has no dirty flag, so the gate cannot see a dirty stage | the §6.8(v) commit read raw | `test_a_dirty_outcome8_stage_is_refused_before_either_verdict` (K2/I5 for every stage) |
| LC5 | LB3's test tampered the result, never the commit; deterministic stages re-run at a new commit differ only there | `_needs_writing` without its commit half | `test_a_verdict_stamped_at_another_commit_is_refused_not_kept` (`_needs_writing`'s own rule) |
| LC6 | C8's test asserted the gate refuses a missing floor — true only because the tamper left the curve's points crossing; since I2 an undefined floor is accepted | — (the test held a pre-I2 rule) | the tamper is faithful (every point's Phase-5 power 0); the test asserts `_phase5_floor_undefined` and no floor failure, and keeps C8's kill |
| LC7 | two assembly cells could not fail for the check they name: the selection without ρ* was a successful one, and the one floor cell supplied a threshold | the no-ρ* selection check deleted; the floor tuple cut to the threshold | each cell breaks one condition alone; the floor cell is split into threshold, Phase-5 floor and Test-C floor |
| LC8 | (a) `interpolate_crossing`'s test docstrings described the fallback pass A removed; (b) a comment gave the retired "reached the target" reading of the harness; (c) a test was named for a Phase-5 floor the writer discards | — | reworded; (c) renamed `test_a_failed_selection_skips_the_c_stages_and_exits_non_zero`, its floor assertion dropped |

Classes: LC1–LC5 `E4 · record · latent` [M]; LC6 and LC7 `E4 · none · latent` [M]; LC8 `E5 · none · latent` [M]. Self-inflicted: LC1, LC7 (round 4); LC2, LC5 (round 8 pass B); LC3, LC4 (round 1); LC6 (round 3's I2 left round 2's test stale); LC8 (a) pass A, (b) chunk 2's C4, (c) round 4.

**Carried items, each disposed of by the lens:**
- **The nineteen tests with one reader:** sound, but for LC2 and LC5 above. Of the grid tests' stubs, a dropped check died by an `AttributeError` on the stub's `None`, not by the spy; the stubs now fail by name (`_must_not_run`), here and in two earlier tests of the same shape.
- **The `"config": {}` subprocess tests:** not a gap in their own subjects; the untested no-ρ* writer branch beside them is LC1, and one's name was LC8c.
- **Round 7's repairs** in this file (V1–V4, V7): sound.

**Also, from the lens's campaign cut list:** the Phase-5 floor's skip sentinel is re-checked, not permanent (`/code-review max` 2026-08-25), and made permanent it survived the file. `test_a_skipped_phase5_floor_is_recomputed_once_its_curve_crosses` pins it, so it will not reach the campaign as a survivor. Two pre-chunk-4 docstrings are corrected: `monotonic` feeds a producer report the gate re-derives, and the monotone rule decides on counts.

**Cut by the lens, open:**
- Eleven `match=` message pins in the file, all before chunk 4, against the type-not-text rule.
- The gate's failures are prose strings, so three tests filter by substring; typed failure codes are a candidate for the lock-in step.
- The fixture's Test-C AUCs saturate at (1.0, 1.0), so the Test-C median-rule conjunct passes trivially here; the aggregator tests own that rule.

**Verification:**
- **Tests:** event-set 167 → 180.
- **Findings verified, repairs powered:** each of the lens's nine finding-mutants survives the committed file whole (167 passed, every one) and dies against its repair; the unmutated control passes 167. They are:
  - the no-ρ* writer branch deleted (LC1);
  - the no-ρ* tuple cut to `selection` (LC2: four of the five cells fail, and `selection` itself passes, being the one the mutant keeps);
  - the missing-pass-1 tuple cut the same way (LC2, four of five);
  - `stages_commit` over pass 1 alone (LC3, the writer-at-A cell);
  - the §6.8(v) commit read raw (LC4);
  - `_needs_writing`'s commit half dropped (LC5);
  - the no-ρ*-selection check deleted and the floor tuple cut to the threshold (LC7: one and two cells);
  - the sentinel's re-check made permanent (the added test).

  C8's own revert, the sentinel without provenance, is killed by both the committed and the repaired LC6 test, so the repair kept C8's kill. The replays ran on a scratch copy with the maths libraries at one thread: a first attempt ran three whole-file replays with them uncapped, overran its timeout and returned nothing.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). Event-set 180; the other suites are untouched by this pass.
- **Documents:** none of the binding documents change.

### Chunk 4 closed (2026-10-02)

`cr4b` (`1014108`) scored 84.5 % (907 of 1,073 decided). Its 172 undecided were replayed at HEAD in two passes (own test file, then the changed covering files), leaving 167; 54 are closed by new tests, each replayed and killed, and 113 are equivalent or declined with a reason each. The groups, reasons and table are in `scripts/hpc/mutation/campaigns/README.md`. The closing tests are in `test_event_set_calibration.py` (frozen records, `_aggregate_point` by hand, entry boundaries through a replicate spy, `_rebuild`'s pairs, the orchestrator's no-crossing and one-replicate cells, the §6.8.3 gate's boundary, the selection's SEs), `test_generator_battery.py` (the writers' overwrite default), `test_aggregator.py` (malformed curves), `test_power_sweep.py` and `test_calibration_utils.py`. **Chunk 4 is closed.**

## Chunk 5 — the §7.6 / §7.8 verifications + `era_uniformity` (2,717 lines)

Opened 2026-10-01 at `bb99764`, while chunk 4's re-run campaign (`cr4b`, `1014108`) runs. The surface, its stake and the lens preconditions are in `docs/review_process.md`, "Chunk 5 — OPENED".

### Round 1 — commitments lens (at `5414dfa`)

**Eight findings: 2 E1, 3 E2, 3 E5; five owner decisions** (amendment 2026-10-01, second entry). I checked each against the binding text, the code and the recorded verdicts before it went to the owner. The lens confirmed what the chunk rests on: all three verifications ran the code that was pre-committed (each PBS job refuses a `src/` other than its pinned SHA), every cell, size, seed and criterion matches its design-note table, and each recorded PASS follows from the criteria as implemented.

| # | finding | class | disposition |
|---|---|---|---|
| K1 | §7.8-D2's mitigation (i), the era-uniformity check, had no pass criterion, consequence or timing; run before registration it reads main-set values (§3.3), and its "optional tightening" after registration would be a rule chosen after seeing main-set data | `E1 · verdict · latent` [V] | **owner: pre-commit (i), with (ii) mechanical.** After registration and before the headline run, epochs frozen from metadata; per epoch, the §6.8.2 shuffled-event construction on non-event windows, K–S at 0.05 plus the rate conjunct, ≥ 200 replicates; any failure adds the epoch to the §4.5 match. §7.8-D2, §10 and proposal §4. Two specifics filled in by transcription and disclosed in the amendment: Test A's statistic, and the epoch-augmented match as (ii)'s mechanical form |
| K2 | none of D2's three mitigations had a registry entry, and (i)'s "check runner" cannot take real windows | `E2 · record · latent` [M] | registered: `s1-era-uniformity-check`, `s1-era-augmented-matching` (deferred), `s1-era-block-restricted-null` (implemented, unwired; it accepts any B, recorded for an electing amendment) |
| K3 | §7.6's cuts were derived and both its thresholds verified at c = 0.5, while the text read them "at the calibrated c"; an exact-M re-run could move the selection to a c where §7.6 has no cuts | `E1 · verdict · latent` [V] | **owner: §7.6 is read at c = 0.5 whatever c §9.1 locks**, with the c = 0.5 shares reported beside the locked-c and c = 1 columns. §7.6, Appendix A, proposal §7.4. Open, not decided: whether the three verifications re-run at the exact M |
| K4 | the persistence verification, on the adopted rule, recorded generator (ii) at ρ\* as directional on 4 of 198 (2.0%) and the sign-mixed push on 2 of 157; §7.6 said "at most 1 in 200 of any direction-free injection" | `E5 · record · actual` [M] | **owner: disclose, and measure the rate conditional on a Test-A rejection at ρ\* as a reported number.** Disclosed in §7.6; `s1-level-locus-conditional-specificity` (absent); the Atlas run is owed |
| K5 | §7.6 did not refuse a τ_s = 15 decomposition (a probe read one "directional"), and Test B recorded no τ_s | `E2 · verdict · latent` [M] | **owner: τ_s = 3 only**; §7.8-A6's rung is read per level. `TestBResult.sub_window_tau` records the τ_s the caller names; `level_locus` refuses anything else; the two verifications that did not name it now do |
| K6 | `s1-test-b-dual-c-level-shares` was `absent`, with a note saying `TestBResult` carries one share dict, false since the commit that filed it | `E5 · record · actual` [M] | corrected to implemented-unwired |
| K7 | §7.6's reporting obligations (π beside a "neither", the profile beside a directional read) were unregistered and carried by nothing | `E2 · record · latent` [V] | registered `s1-level-locus-reporting` (absent; owed with the Phase-3 report) |
| K8 | §7.8-C2's lag reading had no status: not an outcome, not exploratory, no verdict slot | `E5 · record · latent` [A] | **owner: a confirmatory reported label**, with a `lag-reading` verdict slot (`VERDICT_PIN_CEILING` 31 → 32, argued) |

**§7.6 stays unreconciled** until all eight lenses have read it, the rule §6.7 set ("marking a section reconciled off ONE reading is the failure s1-phase5-joint-rbf-es-floor documents").

**Cut by the lens:**
- **Claims:** `era_uniformity.py:16–18` says the runner consumes real windows (false); `controls/runners/__init__.py:23–24` calls `era_uniformity` a §6.8.x runner (it is §7.8-D2); `level_locus_verification`'s "everything fixed in this commit" against its `locus` field, which now reads the adopted rule.
- **Invariants:** at HEAD, `level_locus_verification`'s criterion-3 region is the 2026-08-24 one while `locus` reads the adopted rule (12 of 12 disagree at a 0.1σ mixed push); `lag_structure_verification.summarise_cell` hard-codes `>= 0.5` rather than `PERSISTENCE_SHARE_MAX`; the misread criterion sits exactly on `0.01·200`.
- **Seams:** the lag readout is silently empty unless the caller passes `tau`.
- **Reuse:** the §5.1 composition in `level_locus_verification.window_features` and `era_uniformity._era_window_features` (carried in); `retired_region_2026_08_24` and a local `correlation_region` re-implement the predicate; `rho_star = 4.11e-4` typed in `level_locus_persistence_verification.py:164`.
- **Conformance:** the block-restricted null's group and its Phipson–Smyth p have no References; the pooled K–S against D2's per-epoch reading; the harness's pooled arm is the fast path, not `run_test_a_on_features`.
- **Vacuity:** whether `TestPlanPins` compare against independent tables or the module's own constants; no test pins the era harness's pooled p against Test A's; a K–S at n = 1 blessed by `test_a_single_era_and_a_single_replicate_are_legal`.
- **Linear:** `era_uniformity`'s default `B = 2_000`; `_draw_eras`' weight normalisation.

**Verification:**
- **Tests:** §7.6 23 → 25 (τ_s 15 and unnamed refused, through both predicates); Test B 56 → 58 (the named τ_s recorded and changing nothing else; the whole-window path records none); the outcome test and §7.6's real-Test-B tests now pass Test B its τ_s.
- **Power:** 3 of 3 faithful reverts killed against passing controls: the τ_s refusal dropped; τ_s not recorded; a verification omitting `tau`.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). The four chunk-5 suites, the supervised suites, XOR 68, features 53, and the audit files (registry 84 with 0 violations, both cascade gates, Appendix A).
- **Documents:** amendment 2026-10-01, second entry; pre-registration §7.6, §7.8 (A6, C2, D2), §10 and two Appendix A rows; `proposal_v2.tex` §4 and §7.4 with the PDF rebuilt (36 pages, no `??` or `[?]`); the registry (seven entries and the slot); reading copies refreshed.

### Round 2 — claims lens (at `1666ba8`)

**Eight findings: 0 E1, 4 E4, 4 E5; three owner decisions** (amendment 2026-10-01, third entry). I re-ran every probe the lens reported and read the recorded verdicts behind each number. Two of the eight are partly round 1's own: its amendment pre-committed the era check but left D2's harness-status sentence and the module's "disclosure-now" line standing (C4), and its τ_s edit to `level_locus_verification` left that module's "fixed in this commit" unscoped (C5).

| # | finding | class | disposition |
|---|---|---|---|
| C1 | amendment 2026-09-19 (second): "among the replicates the conjunct actually removes … DECAYING once in 1,094". The run counted persistence share ≥ 0.5 over every replicate and recorded no base region; 400 of the 1,094 are consistent pushes outside the base region in all 200 of 1008732[]'s replicates each, so the removed population is ≤ 694 with 0 or 1 DECAYING | `E5 · number · actual` [M] | **owner: restate, and measure** the rate among the removed replicates (seven push-like cells re-run with the base flag) as a reported number. Corrections in the amendment, the diagnostics (2026-09-19) and the design note; `s1-lag-reading-removed-population` (absent). The gated PASS reads every replicate and stands |
| C2 | §7.6: "a shift whose sign varies evenly across events puts expected MMD² of exactly zero on the sign-flipping coordinates". True for independent fair-coin signs; for the plan's exactly balanced split the unbiased estimator gives −‖a‖²/(n − 1) (recorded odd share −0.305 to −0.072, median −0.164; predicted −0.159) | `E5 · record · actual` [M] | **owner: reword, and measure the random-sign rate** as a reported number. §7.6 (two places), §7.8-C2, proposal §7.4 (PDF rebuilt), the module, the design note, two diagnostics notes; `s1-level-locus-random-sign-push` (absent) |
| C3 | the persistence verification "checks the conjunct, as implemented in `in_correlation_region`": its criteria read π̂ ≥ 0.5 on the 2026-08-24 base directly; inverting the adopted predicate moves no field the verdict reads | `E4 · verdict · latent` [M] | scoped in the module, `level_locus.py` and the registry note; the criteria as pre-committed are defined on π̂ directly, so the code matches them |
| C4 | §7.8-D2: "mitigation (i)'s check runner … built and synthetically validated", and the module's "the same runner consumes real windows": the harness draws its own windows, takes none, runs one pooled K–S with no rate conjunct, and defaults to 100 replicates | `E5 · record · latent` [M] | **owner: rewrite, and build the runner now.** `run_era_check` built (below); D2's sentence and both docstrings rewritten; `s1-era-uniformity-check` → implemented-unwired |
| C5 | `level_locus_verification`: "everything below … is fixed in this commit". True of the pinned run (`5c82b21`); at HEAD `locus` reads the adopted rule while criterion 3 reads the 2026-08-24 region | `E4 · verdict · latent` [M] | a *Status* paragraph naming the pinned run, and that an exact-M re-run needs its own plan. A code fix would delete what `test_the_record_carries_the_verdict_of_the_rule_under_test` defends |
| C6 | `runners/__init__`: the four chunk-5 modules are "the §6.8.x verification runners" under "the lock-in gate over all of their verdicts"; a test said "Phase 6 gates the real-data analysis on [the era rate]" | `E4 · record · latent` [M] | both rewritten: §7.6, §7.8-C2 and §7.8-D2, and the gate reads none of them |
| C7 | the sign-mixed push's "π exact 0.668": the parity script modelled generator (i)'s variance as 1 − δ²/8, 25× the generator's 1 − δ²/200; π is 2/3 (0.66670 under the generator) | `E5 · number · actual` [M] | the script, the module, the design note and two diagnostics notes; recorded outputs not regenerated (disclosed `unmeasured`) |
| C8 | `test_era_uniformity`: "exact-equality check" of the block-restricted null against brute force; the test used `np.allclose` (rtol 1e-5) and the paths agree to 1.3e-15, not bit for bit | `E4 · record · latent` [M] | `assert_allclose(rtol=0, atol=1e-12)`; both docstrings say what is asserted |

**The runner built for C4.** `run_era_check(replicates_by_epoch, *, c_phi, …)`. It takes, per roster epoch, pseudo-event replicates as matched (event, baseline) feature stacks (`EpochReplicate`) and scores each through `run_test_a_on_features`: linear kernel, the given c, B = 10,000. Per epoch it applies `ks_uniformity_test` at 0.05 and `type_i_rate_check`. It refuses, before anything is scored, an epoch below 200 replicates or B below the floor without a reason (`ProtocolViolationError`), and a non-string reason (`TypeError`). It returns `adopt_era_augmented_match` when any epoch fails. Epochs are processed in sorted order, and each replicate gets its own permutation seed. Real input needs the §6.8.2 construction, the §4.5 match and the metadata-only epoch freezing, all absent, so it is unwired. `synthetic_epoch_replicates` builds synthetic epochs for tests. Fixtures were chosen from a probe at 8 events, 2 baselines each, T = 30, 4 eggs, depth 4, B = 99, 40 replicates, scales (1.6, 1.0):
- matched seeds 2–5 all pass;
- seed 3 has K–S 0.91 and 0.78, with no rejection;
- imbalanced seeds 1–2 fail epoch 0 (K–S p 0, 25 and 27 rejections of 40), and epoch 1 passes.

**A defect of this round's own, caught before commit:** `EpochReplicate` first carried a generated `__eq__` over array fields. `tests/audit/test_numpy_dataclass_equality.py` refused it, and it is now `eq=False`.

**Cut by the lens:**
- **Claims:** `lag_structure_verification.py:65–67` says the 2026-09-18 third entry predicts "every reading in every cell", but `push_0.1` is estimated, not in its §4. `era_uniformity`'s "≈ Σw_e² under independent assignment" is false when event and baseline weights differ (recorded 0.248 against Σw_e² = 1). The lag reading's "UNRESOLVED when either quantity is inside its 95% interval": the γ̂₁ test is one-sided. `test_event_set_calibration.py:3` makes C8's "exact-equality" claim, unchecked.
- **Invariants:** `lag.summarise_cell`'s literal `>= 0.5`; C5's criterion-3 region against `locus`.
- **Seams:** the lag record cannot rebuild base (C1's code half; the follow-up run needs the field).
- **Reuse:** `retired_region_2026_08_24`'s directional literals 0.45/0.10; the local region predicates (C3); geometry constants typed rather than read from `event_set_calibration`.
- **Conformance:** the diagnostics' expected-share formula assumes identically distributed windows (C2's root); the scenario harness's pooled arm is the fast path at one c.
- **Vacuity:** `test_era_uniformity`'s "every perturbation of `n_workers <= 1` changes only how long the control takes" (the `>=` mutant raises at `n_workers = 0`); the persistence test pins `correlation_region` on one record (C3).
- **Linear:** the scenario harness's `B = 2_000` and `n_replicates = 100` defaults; `_draw_eras`' normalisation.

**Verification:**
- **Tests:** `test_era_uniformity` 17 → 34. The two regimes, each conjunct failing an epoch alone, α reaching the K–S, the registered and a non-default configuration reaching Test A through a spy, both floors refused before scoring and accepted at exactly 200, a flag refused as a reason, order independence, the seed, and the generator's two regimes.
- **Power:** 16 of 16 faithful reverts killed (no rate conjunct; no K–S; floor at ≤; floor removed; RBF; B fixed at the default; α dropped; one seed for all replicates; seed ignored; adoption inverted; B floor removed; unsorted epochs; event and baseline swapped; reason dropped; imbalance ignored; and C8's 5×10⁻⁶ relative error in the block null). C8's mutant **survives** HEAD's test (17 passed) and dies under the new tolerance.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). The four chunk-5 suites; `test_level_locus`, `test_lag_structure`; the audit files (registry 84, both cascade gates, Appendix A, dataclass equality, permutation-floor wiring, calibration guards, frozen artifacts, rosters, operator scripts).
- **Documents:**
  - Amendment 2026-10-01, third entry, with correction pointers in the 2026-09-18 and 2026-09-19 (second) entries.
  - `pre_registration.md` §7.6, §7.8-C2 and §7.8-D2.
  - `proposal_v2.tex` §7.4, PDF rebuilt (36 pages, no `??` or `[?]`).
  - `phase6_diagnostics.md` 2026-09-17 (two notes), 2026-09-17 (second), 2026-09-18 and 2026-09-19.
  - The design notes.
  - The registry: `s1-era-uniformity-check` and two new absent entries.
  - Reading copies refreshed.

### Round 3 — invariants lens (at `638d315`)

**Eight findings: 2 E1, 6 E3; three owner decisions** (amendment 2026-10-01, fourth entry). The lens ran 87 degenerate or boundary inputs through the public entry points, at tiny geometry. I re-ran every probe, plus the two real-path measurements. Four of the eight are defects in round 2's `run_era_check` (I3–I6). I1 follows from round 1's K1 decision, with the code matching the decision. I2, I7 and I8 predate the chunk's rounds.

| # | finding | class | disposition |
|---|---|---|---|
| I1 | the era check tests each epoch at 0.05 on both conjuncts and adopts (ii) if any fails. A calibrated epoch fails with probability 0.092, so a clean archive adopts with probability 0.38 at 5 epochs, 0.61 at 10 and 0.85 at 20. No epoch count or multiplicity rule was fixed | `E1 · number · latent` [M] | **owner: keep per-epoch, disclose.** Measured first: Bonferroni across 10 epochs cuts detection of one epoch at 2× nominal Type-I from 0.87 to 0.45, and a false adoption costs matched-pool size, not validity. §7.8-D2, Appendix A, proposal §4; `docs/phase6_diagnostics.md` 2026-10-01 (third entry) |
| I2 | §7.6's tie-break read the correlation region *after* the persistence conjunct, so a level-share profile with π ≥ 0.5 and odd ≥ 0.5 read directional, where both verified rules read neither. A random-sign push at 0.1σ read directional 8 times in 100 against 3; the adoption amendment's discharge counted cells where the interaction cannot fire | `E3 · verdict · latent` [M] | **owner: the tie-break reads the level-share cuts.** `in_level_share_region`. Each label is now exactly a verified rule. Recounted on the persistence verification's 2,800 production replicates (pulled read-only from Atlas): 0 move, so K4's disclosed counts stand. §7.6, Appendix A, proposal §7.4, and a correction pointer in 2026-09-18 (second) |
| I3 | `run_era_check` seeded each epoch by its *sorted position*. Another epoch's presence or label re-drew it (`{b}` passes, `{a, b}` fails b), and `{9: …}` vs `{"9": …}` flipped adoption | `E3 · verdict · latent` [M] | seeds keyed on `blake2b(label)` as the siblings do; non-string labels refused |
| I4 | α was unvalidated: α ≤ 0 turned the K–S conjunct off and passed a stream it rejects at 9×10⁻⁴⁷; the scenario harness read α ≤ 0 as Type-I 0.0 | `E3 · verdict · latent` [M] | α ∉ (0, 1) refused in both, before scoring, as `run_pseudorandom_control` does |
| I5 | a one-replicate exploratory run returned the same decision fields as a registered pass, and no gate reads the difference (§10: lock-in is not involved) | `E3 · verdict · latent` [M] | `EraCheckResult.meets_floors` |
| I6 | malformed replicates (1 window a side, wrong or mixed dimension, NaN) surfaced only from Test A, after every earlier epoch had been scored. The protocol also gave no rule for an epoch too small to test | `E3` + `E1 · none · latent` [M] | every replicate validated before scoring. **Owner (E1 part): merge small epochs** — set size is the epoch's event count; fewer than 2 events merges into the preceding epoch (the first into the following). `merge_small_epochs`, `MIN_EPOCH_EVENTS` |
| I7 | the block-restricted null returned p = 1/(B + 1), the smallest attainable, on a NaN coordinate; Test A's `permutation_test` refuses it | `E3 · none · latent` [M] | non-finite input refused |
| I8 | each verification's `evaluate` returned PASS on an empty or report-only plan | `E3 · verdict · latent` [M] | a plan gating no cell is refused; no caller passes `plan=` (checked) |

**Negatives the lens ran down:**
- Round 1's "the misread criterion sits exactly on `0.01·200`" is not a defect: 2/200 passes and 3 fails, as "no misreading above 1%" requires.
- The lag `>= 0.5` literal behaves exactly like `PERSISTENCE_SHARE_MAX` today (a reuse item, not an invariant).
- Round 1's criterion-3 item reproduced. I2's fix closes it: the adopted tie-break now reads the same level-share region criterion 3 does.

**Cut by the lens:**
- **Seams:** `c_phi` is not checked against the §9.1 lock (c = −0.5 is bit-identical to +0.5). `phi_weight` raises `OverflowError` at c = 1e200 but `ValueError` at inf. `exploratory_reason=""` is accepted codebase-wide. `fast_linear_level_permutation_test` (chunk 4) also returns 1/(B + 1) on NaN.
- **Reuse:** `alpha` is the K–S level in `run_era_check` but the rate threshold in the scenario harness; `_ERA_CHECK_SALT` is shared by the data generator and the check's seeds (no stream overlap found); the lag literal.
- **Claims:** §7.6's "they read neither dominant" for persistent profiles, closed by I2.
- **Linear:** `T_seconds = −5` accepted into the echo; the harness accepts an infinite era scale; the refusal type for a below-floor epoch beside an empty one depends on label order.

**Verification:**
- **Tests:**
  - `test_era_uniformity` 34 → 69: epoch independence, labels, α, malformed replicates in a later epoch with 0 Test-A calls, `meets_floors`, every cell of the merge rule, and the block null on NaN/inf.
  - `test_level_locus` 25 → 27: the measured persistent profile reads neither, and the level-share region is the correlation region without the conjunct.
  - Each verification's suite +3: an empty plan and a report-only plan are refused; one gated cell is read.
- **Power:** 22 faithful reverts.
  - 21 were killed on the first pass.
  - The survivor, `<` → `<=` in the merge rule, exposed a real gap: no test put an epoch of exactly 2 events after the first. The case was added, and the mutant now dies.
  - The label check's mutant dies only because the test now also uses all-integer labels: with mixed labels, `sorted()` raised `TypeError` first, so the check could not be seen. I added that case before running.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). The four chunk-5 suites; `test_level_locus`, `test_outcome`, `test_lag_structure`, `test_test_b`; the audit files.
- **Documents:**
  - Amendment 2026-10-01, fourth entry, with a correction pointer in 2026-09-18 (second).
  - `pre_registration.md` §7.6, §7.8-D2 and Appendix A (one row amended, one added).
  - `proposal_v2.tex` §4 and §7.4, with the PDF rebuilt (36 pages, no `??` or `[?]`).
  - `phase6_diagnostics.md` 2026-10-01 (third entry).
  - The registry (`s1-level-locus-rule`, `s1-era-uniformity-check`).
  - Reading copies refreshed.

### Round 4 — seams lens (at `31c2817`)

**Five findings: 0 E1, 2 E2, 1 E3, 2 E5; no owner decisions.** None contradicts binding text. S1 and S2 make the runner enforce what §7.8-D2, §4.5 and §5.1 already say, and S5 is a registry omission. I re-ran every probe; all reproduced.

Four of the five are self-inflicted:
- S1, S2 and S4 are seams in round 2's `run_era_check`, which round 3's merge rule and `meets_floors` did not close.
- S5 is a slot round 1 should have added.

S3 is carried in from the pinned lag run.

| # | finding | class | disposition |
|---|---|---|---|
| S1 | `run_era_check` could not tell τ_s = 3 features from whole-window or τ_s = 15 ones: same dimension, nothing carried τ_s. On the same windows τ_s = 3 failed (K–S p 1.6e-36) and whole-window passed (0.42), and the echo was identical | `E2 · verdict · latent` [M] | `EpochReplicate.sub_window_tau` (required); the check refuses anything but the headline 3, as §7.6 does since K5; echoed |
| S2 | the merge plan never reached the check. Set size, baselines per event and label identity were unenforced: a 2-event set passed where the registered 10 failed, raw roster labels were accepted in place of merged ones, and `"a+b"` could collide with a merged label | `E2 · verdict · latent` [M] | `run_era_check(…, plan=…)`: the epochs must be exactly the plan's; each set must have its epoch's registered event count and at most 10 baselines per event (§4.5's shortfall allowed); results follow the plan's chronological order; `merge_small_epochs` refuses `+` in roster labels |
| S3 | the lag record could not rebuild the base region the owed run (`s1-lag-reading-removed-population`) needs, and its `correlation_region` key names a different predicate from the directional record's | `E5 · number · latent` [M] | the lag record gains `level_share_region`. The directional record's key stays, since `evaluate` reads it on the recorded run, and is documented. P5's negative: HEAD redraws each pinned run's replicates byte for byte, so one added field re-runs 1009207[] exactly |
| S4 | c = 0 made every p 1 and adopted the match from no information; an off-grid c ran unremarked; `require_prereg_c` asks this consumer to call it | `E3 · verdict · latent` [M] | c must be positive and finite always, and on the §9.1 grid unless a reason is given |
| S5 | the verdict surface counted §7.8-C2's lag label but not §7.8-D2's era check, pre-committed in the same entry, whose verdict selects the match every headline test runs under | `E5 · record · latent` [V] | slot `era-check` (alphabet 2); `VERDICT_PIN_CEILING` and `remaining` 32 → 33, argued in the registry and in code as an omission, not growth |

**Left open, recorded in `s1-era-uniformity-check`:** §4.5 excludes an event with zero matches, while §7.8-D2 fixes each pseudo-event set at its epoch's registered count. A pseudo-event with no match therefore needs a rule (redraw its date, or shrink the set) before the §6.8.2 producer is built. Until then the check refuses a short set. This is an E1 for that build. It needs no decision now, because nothing produces such a set.

**Cut by the lens:**
- **`supervised/` round:**
  - `outcome.py:280`'s Outcome-12 basis string omits the tie-break and the conjunct (claims).
  - `classify_lag_structure` reads τ_s = 4 (invariants).
  - `classify_level_locus` does not check `T_seconds`.
- **`paths/`:** `phi_weight`'s `OverflowError` against `ValueError`.
- **Linear / scripts:** the verification JSONL records carry no code SHA, so a driver `run` at HEAD into an old directory would mix `locus` semantics (1 of 28 records).
- **Commitments, at build time:** whether the augmented §4.5 match stratifies by roster or merged epochs; `era_imbalance_audit` has no per-epoch runner.
- **`audit/` round:** four other §10 gates are absent from the verdict surface (Test B's FWER switch, §7.7's joint false-positive rate, §6.9.3 κ, §11 auxiliary data).

**Verification:**
- **Tests:**
  - `test_era_uniformity` 69 → 86:
    - τ_s 2, 15 and 300 refused, and τ_s echoed;
    - set size above and below the registered count refused;
    - baselines accepted up to 10 per event and refused above;
    - the epochs must be exactly the plan's;
    - a repeated plan label refused;
    - a degenerate c refused even with a reason, and an off-grid c only with one;
    - every grid c accepted;
    - `+` refused;
    - plan order kept;
    - synthetic replicates record their τ_s.
  - Every earlier test now runs through a plan.
  - `test_lag_structure_verification` 27 → 28: the new field is the shared predicate.
- **Power:** 16 faithful reverts.
  - 14 were killed.
  - Two survived: the empty-plan guard and the plan-minimum guard. Neither could fire on its own: the first is caught by the plan-match check, the second by the two-row minimum. **Both guards were removed**, with a comment saying where the refusal now comes from, rather than kept as decoration.
  - The τ_s refusal and the plan-order rule each needed a test added before running (synthetic τ_s; a plan out of label order). Without them, those reverts would have survived.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). The four chunk-5 suites; `test_level_locus`; the audit files (registry 84, with the ceiling at 33; dataclass equality; rosters; permutation-floor wiring; calibration guards; both cascade gates; Appendix A).
- **Documents:** the registry (the slot and ceiling, `s1-era-uniformity-check`, `s1-lag-reading-removed-population`); `audit/commitments.py`'s ceiling note. No binding text changed.

### Round 5 — reuse lens (at `ad26e89`)

**Three findings, all `E4 · verdict · latent` [M]; no owner decisions.** The lens examined 28 candidate duplications and cleared 3 on cost. None has diverged in a way that moves a recorded number. For each of the three, a measured change at the source failed no chunk-5 test. I re-ran its probes; all reproduced.

| # | finding | disposition |
|---|---|---|
| R1 | two copies of §5.1's feature (`level_locus_verification.window_features`, `era_uniformity._era_window_features`) beside the shared bridge every other synthetic control was moved onto (chunk 3's R1, chunk 4's R1). Byte-identical today. A change to `Window.network_z_series` (per-egg standardisation, M1) failed `test_xor_ablation` but left all four chunk-5 suites green. Partly self-inflicted: round 2 wired the era check's fixture onto the copy | both bodies rerouted through `_windows_from_trial_sums` → `stack_window_features`; chunk 3's oracle test (doubling `network_z_series` doubles level 1's value channels) added for each |
| R2 | the family's geometry had two owners. Persistence drew its events at its own N, T but its baselines and the mixed push's δ at the directional module's: edited to (20, 300), events were (300, ·, 20) against baselines (900, ·, 30) and δ stayed at the old netvar match, with no error. `lag.N_EGGS` was read nowhere yet pinned by a test. Nothing tied the family to production geometry: at `DEFAULT_M_EVENTS = 437` (the exact-M landing) all three suites stayed green | persistence aliases the directional `N_EGGS`/`T_SECONDS`, and its four shared generator branches delegate to the new `level_locus_verification.trial_sums_for`; `lag.N_EGGS` deleted and `T_SECONDS` aliased; a test ties all three plans to `event_set_calibration`'s geometry. If it fails, K3's open exact-M question has landed, and the docstring says so |
| R3 | §6.8.1/§6.8.2's two-part rule was composed at three sites (both `_ks_verdict` arms and `run_era_check`). A third conjunct at one (M2) left the era check passing a stream the arm failed, with both suites green. Self-inflicted: round 2 | `uniformity.null_stream_rule` is the one source, and all three sites read it, with wiring tests at both modules. Registered under `s1-null-control-ks-criterion`. **Note:** an amendment to the rule now reaches §7.8-D2 mechanically (D2 applies "the §6.8.1/§6.8.2 rule" by reference), so its "Sections affected" must name §7.8-D2 |

**Declined (25), the carried items among them:**
- `retired_region_2026_08_24`'s literals: a retired rule, frozen by definition.
- The persistence verification's local `removed`: it is the pre-committed criterion's own definition.
- The lag `>= 0.5` literal: it feeds only the reported `n_persistent`.
- `rho_star = 4.11e-4`: a plan constant, with no locked ρ\* in src before lock.
- `alpha`'s two meanings: naming, not a copy.
- `_ERA_CHECK_SALT`: 116,000 streams built, and the check and the synthetic epochs share none. Harness replicate 7821 equals synthetic epoch 0, replicate 0, through numpy's zero-extension, but neither feeds a reported number.
- The `blake2b` idiom: each copy belongs to a pinned plan's seeds.
- The dimension sums: drift fails loudly.
- `DEFAULT_N_BASELINE_PER_EVENT`: already one source.

**Cut by the lens:**
- **Claims:** `retired_region_2026_08_24` is named for a date but reads the live cuts; `truncated_signature_dim`'s "one home"; `alpha`'s two meanings.
- **`supervised/` invariants:** `run_test_b_on_features` takes `T_seconds` unchecked.
- **Commitments, at build:** the removed population should read `in_level_share_region ∧ π ≥ PERSISTENCE_SHARE_MAX`.
- **`controls/` outside the surface:** `genuineness_control._features` composes §5.1 itself.
- **Vacuity:** the lag pin on `N_EGGS`, resolved by R2.

**Verification:**
- **Pinned runs:** 47 whole-record digests were taken before and after the refactor and are all equal. They cover every cell of the three plans at production T and N with 4 + 8 windows, the synthetic epochs, and two harness outcomes. As a power check on that comparison, a 1e-7 rescale in `window_features` moved 44 of the 47; the other 3 are the era records, which do not call it.
- **Tests:**
  - `test_level_locus_verification` 32 → 35 (two geometry tests, the bridge oracle).
  - `test_era_uniformity` 86 → 88 (the bridge oracle, the shared-rule wiring).
  - `test_uniformity` 81 → 82 (both arms read the shared rule).
  - The lag pin drops `N_EGGS`.
- **Power:** 9 mutants.
  - Killed: the directional copy restored; the era copy restored; persistence owning its own N; the exact-M landing; each of the three sites composing its own rule. M1 is killed in the era suite.
  - **M1 survives the directional suite, by design.** The fix makes a `network_z_series` change *reach* the verifications, which the doubling test proves. Pinning the feature's value is `paths/`'s job.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). The four chunk-5 suites; `test_uniformity`, `test_xor_ablation`, `test_aggregator`, `test_level_locus`; the audit files.
- **Documents:** the registry (`s1-null-control-ks-criterion`). No binding text changed.

### Round 6 — conformance lens (at `71fe394`)

**Four defects: 1 E1, 1 E3, 1 E4, 1 E5. Four conformance confirmations, each separated from a named alternative. One owner decision** (amendment 2026-10-01, fifth entry). No code departed from a registered method. I re-ran the lens's oracle, its registered-B run, its tie probe and its block-null probe, and measured F1's real path at six group sizes myself.

| # | finding | class | disposition |
|---|---|---|---|
| F1 | the era check's K–S assumes continuous p-values. At a small permutation group a calibrated Test A fails it almost always: 60/60 epochs on the real path at 6 labelings, 9/60 at 15; nominal from 28. Three of three at the registered B = 10,000 with `meets_floors` true. Partly self-inflicted: the merge threshold (round 3) and the 2-baseline floor (round 4) admitted such sets | `E1 · verdict · latent` [M] | **owner: merge on group size.** A set needs ≥ 45 labelings, C(n_events + n_baselines, n_events); `run_era_check` refuses fewer, and `merge_small_epochs` takes the producer's `smallest_baselines` and merges to a fixpoint. §7.8-D2, Appendix A, proposal §4; diagnostics 2026-10-01 (fourth entry) |
| F2 | Phipson & Smyth's tie count breaks in float64 at tiny groups: a re-drawn observed partition lost its tie in 89 of 200 replicates at 2 + 2 windows | `E3 · none · latent` [M] | no code change. Immaterial at registered geometries, and F1's floor was measured with it in place. Recorded in `permutation_test`'s Notes, which also corrects "nowhere near saturation", false for the era check; left to an `mmd/` round |
| F3 | the D2-(iii) block-restricted null is correct but uncited, and its only test restates the scheme | `E5 · none · latent` [M] | `References` (Good 2005; Winkler et al. 2015; Phipson & Smyth); a property test separating it from the pooled null under between-block mean offsets; a §12.1 row |
| F4 | the lag covariance is the unpooled (Welch/James) form, but at the only tested geometry (30 v 30) it equals the pooled one, so a pooled mutant passed every suite | `E4 · none · latent` [M] | a 20 v 80 test with unequal spreads (SE ratio 0.59–0.71) in `test_test_b`; a citation on the field; a §12.1 row |
| F5–F8 | conform: the era check's 0.092 does not depend on the B = 10,000 lattice; the γ̂₁ gate is one-sided and pinned; the plan constants and population shares match their closed forms; §7.6's quoted interval is Clopper–Pearson's | — | F8 added as a §12.1 row |

**Negatives run down:**
- Replicates sharing a finite window pool do not inflate the K–S size.
- The sufficient-sums precision at 1,364 dimensions on the block null is within 9e-11 relative.
- `MeanShiftGenerator`, `VarianceInflationGenerator` and `factor_ar_trial_sums` are as documented.
- The persistence share's factor of 2 and the sign-flip mask are pinned.

**Cut by the lens:**
- **Claims:**
  - π "exactly 0 in expectation" and "1 for within-egg temporal correlation" are population values; the plug-in π̂ is never 0.
  - §7.8-C2's "the 1.96 is α = 0.05, two-sided", against a one-sided γ̂₁ gate.
  - The lag docstring's "either quantity inside its 95% interval" (carried from round 2).
- **Vacuity:** the lag verification's `FRESH_MAX_LABELLED = 0.05` against a predicted 0.0028.
- **`mmd/`:** F2's tie rounding; exact enumeration when C(n + m, n) ≤ B.
- **Commitments, at producer build:** whether the era check's baselines are matched within the epoch or across the archive decides how often F1's floor binds.

**Verification:**
- **Tests:**
  - `test_era_uniformity` 88 → 98: the floor, its edge at 36/45, every merge cell including the fixpoint, a bad baseline count, and the block null against the pooled one. The spy placeholders moved to 2 + 8, exactly the floor.
  - `test_test_b` 58 → 59: the unpooled covariance.
- **Power:** 10 faithful reverts.
  - 9 were killed on the first pass.
  - The survivor, the negative-baseline guard, exposed a test that could not see it: with one epoch both paths raise. With two, an unguarded negative count merges silently. The test now uses two epochs, and the mutant dies.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). The four chunk-5 suites; `test_test_b`, `test_lag_structure`, `test_permutation`; the audit files (registry 84, both cascade gates, Appendix A).
- **Documents:**
  - Amendment 2026-10-01, fifth entry.
  - `pre_registration.md` §7.8-D2 and Appendix A.
  - `proposal_v2.tex` §4, with the PDF rebuilt (36 pages, no `??` or `[?]`).
  - `phase6_diagnostics.md` 2026-10-01 (fourth entry).
  - `test_provenance_audit.md` §12.1, three rows.
  - The registry; reading copies refreshed.

### Round 7 — test-vacuity lens (at `61e20e9`)

**Seven findings, all `E4 · none · latent` [M]; no owner decisions.** The lens examined about 345 assertion sites in 179 test functions and ran 53 perturbations at HEAD, plus replays at earlier commits to date each mask. 9 of its 23 candidates survived perturbation (39%). Two of the seven are this chunk's own:
- V5: round 6's 45-labeling floor refused round 3's and round 4's malformed fixtures first, so each named guard could be deleted with the suite green. The replay at `71fe394` kills all four mutants; at `61e20e9` all four survive.
- V6: round 2's empty-epoch test was born masked.

| # | test | what could not fail it | repair |
|---|---|---|---|
| V1 | directional `test_a_record_is_deterministic_and_internally_consistent` | its one record sits in neither region, so `correlation_region = False`, a locus-derived `directional_region`, the adopted predicate in place of the level-share one, or a constant `retired_region` all passed; criterion 3 reads those two fields | a forged Test-B result in both regions (shares 0.3/0.1, odd 0.6, π 0.9): both fields true, retired correlation, locus neither |
| V2 | directional non-interference and specificity boundaries | the fixture sets both region fields together, and every boundary runs with 0 degenerate replicates, so "both" counted as either, or, and, and `n` for `n_live`, all passed | 50 correlation-only + 50 directional-only passes; specificity and non-interference each fail at 2 in 180 live |
| V3 | persistence `removed` (the field criteria 1 and 2 read) | its one record has π̂ = 0.065, so `removed` reading the odd share, `False`, threshold 0.9, or `>` all passed | π forced to 0.5 and 0.5 − 2⁻²⁰ through the real entry, base on |
| V4 | persistence retention and coverage boundaries | probed only where base = live = n | retention fails at 2 removed in base 100; coverage passes at base 90 of 180 live |
| V5 | era malformed-replicate cases and the repeated-plan case | round 6's group floor (2 + 4 = 15 labelings) refused every fixture first | fixtures at 2 + 8 (exactly the floor); a 44-event, 1-baseline case (C(45, 44) = 45), the one geometry where only the two-row minimum refuses; repeat at 2 + 8. "one-event" stays masked by the floor: one event admits at most 11 labelings, so the event side of the two-row minimum is dominated |
| V6 | era empty-epoch case | the K–S's own empty-stream refusal caught it, after scoring the other epoch | a spy, `calls == []` |
| V7 | the era comment "every perturbation of `n_workers <= 1` … equivalent" | false: `>= 1` and `== 1` send 0 workers to the process pool, which raises | `n_workers=0` equals `n_workers=1`; comment narrowed to the truly equivalent mutants |

**Cut items taken in the same commit:**
- `c` now provably reaches the harness's pooled p (G1).
- The lag dispatch test now covers persistence-only generators (factor AR, blend). Since round 5 its two labels went through the shared `trial_sums_for`.
- The flag-is-not-a-reason test now asserts no scoring happened.

**Retracted by perturbation (the tests fail correctly):** the three `TestPlanPins`; the K–S-at-n = 1 legality test; the one-seed verdict fixture; the C3 wiring; the spy tests; the production-geometry test; the tie-break test; the unpooled covariance; the shared-rule wiring.

**Cut for later lenses:**
- The harness reports a K–S at n = 1 with no floor flag (claims/linear).
- `FRESH_MAX_LABELLED` = 0.05 against a predicted 0.0028 is a pre-committed criterion: disclose, never re-cut.
- In the cr5 campaign the event side of the two-row minimum should be scored as equivalent.
- Three harmless range assertions.

**Verification:**
- **Tests:** directional 35 → 39; persistence 29 → 33; lag 28 → 30; era 98 → 100 (one malformed case moved to its own test).
- **Power:** the lens's 22 survivors, plus the two dispatch mutants and G1, replayed against the repaired suites: **24 of 25 killed**. The survivor, "always dispatch to persistence", is equivalent: since round 5 both modules draw the lag plan's push cells through the same `trial_sums_for`.
- **Gates:** ruff and format clean; `mypy src tests` clean (385); the four chunk-5 suites; the registry and dataclass-equality audits.
- **Documents:** none binding.

### Round 8, pass A — linear lens (at `b2d0191`): the three verifications and their tests

**Six findings: 0 E1, 3 E4, 3 E5; two owner decisions** (amendment 2026-10-01, sixth entry). The lens read all 2,348 lines in order. It dumped every cell of each pinned plan at the pin and at HEAD:
- every field any criterion reads is unchanged;
- only the ungated `locus` moves (1 record of 28 directional, 2 persistence), plus the lag record's added key.

None of the six changes a recorded number or verdict. Three are this chunk's own: L2 (round 3), L4 (round 2's cascade) and L6 (round 7).

| # | finding | class | disposition |
|---|---|---|---|
| L1 | `retired_region_2026_08_24` read the **live** §7.6 correlation cuts, which §9 may re-set, so the persistence plan's pre-committed "2026-08-24" base region would move under a re-cut with its own suite green (only the directional suite noticed). Round 5 declined to freeze it as "frozen by definition", true of the directional half only | `E4 · number · latent` [M] | the cuts are frozen as `_RETIRED_CORRELATION_*` (0.25/0.15). A test sets the live constants to 0.30/0.05 and asserts the retired rule does not follow; the revert fails it. `in_level_share_region` still follows the live cuts |
| L2 | the *Status* paragraph said a HEAD re-run "would still not measure this plan, since its correlation label differs". No criterion reads the correlation label; a HEAD re-run reproduces the verdict (768-point grid and 28 records: 0 criterion-read fields differ) | `E5 · record · latent` [M] | reworded. An exact-M re-run is a new plan regardless, because `N_EVENT` is a plan constant |
| L3 | the lag module and §7.8-C2 call the 1.96 "two-sided", but the γ̂₁ gate is one-sided (2.5%); Appendix A's row read literally builds \|γ̂₁\| | `E4 · none · latent` [M] | **owner, after asking what anti-persistence should read as** (measured: π reads \|p\|, so anti-persistent AR is removed like a push, and a two-sided gate would read it FLAT): **UNRESOLVED, reported with its z.** §7.8-C2, the Appendix A row, proposal §7.4 and the module reworded; criterion 3's 5% recast as an SE-miscalibration guard, disclosed and not re-cut |
| L4 | four docstrings still said a direction-free effect, the balanced split included, has odd share or odd MMD² exactly zero (`level_locus_verification`'s cell header, `paths/features.py`, `test_b.py`, `level_locus.py`) | `E5 · record · actual` [M] | each now says identically distributed windows, with the balanced split excepted |
| L5 | §7.6: π "computed from the … mean difference … is exactly 0 in expectation". The plug-in is non-negative and almost surely positive (medians 0.12 at ρ_w, 0.17 at ρ\*) | `E5 · record · actual` [M] | **owner: population v plug-in.** §7.6 and two docstrings; `lag_decay_ratio`'s "exactly 1 in expectation" (a ratio, with no finite expectation) is fixed too |
| L6 | round 7's V1 docstring said its reference record "sits in neither region"; it is directional | `E4 · none · actual` [M] | corrected |

**Cut by the lens:**
- The verification JSONL records carry no code SHA. A mixed directory changes no verdict at HEAD; this belongs to the scripts drivers.
- Three harmless range assertions.
- `lag.summarise_cell`'s `n_persistent` is not the removed population. The owed run must compute it.
- Trivial: `source_cell`'s docstring omits its duplicate-label `KeyError`.

**Verification:**
- **Tests:** directional 39 → 40 (L1).
- **Power:** the L1 revert (the live cuts read again) fails the new test (exit 1; control exit 0).
- **Gates:** ruff and format clean; `mypy src tests` clean (385). The three verification suites, `test_level_locus`, `test_test_b`, `test_lag_structure`, `test_features`; the registry; both cascade gates; Appendix A.
- **Documents:**
  - Amendment 2026-10-01, sixth entry.
  - `pre_registration.md` §7.6, §7.8-C2 and Appendix A.
  - `proposal_v2.tex` §7.4, with the PDF rebuilt (36 pages, no `??` or `[?]`).
  - `phase6_diagnostics.md` 2026-10-01 (fifth entry).
  - Reading copies refreshed.

### Round 8, pass B — linear lens (at `fd626ae`): `era_uniformity` and its test

**Seven findings: 1 E1, 1 E2, 1 E3, 2 E4, 2 E5; two owner decisions** (amendment 2026-10-01, seventh entry). The lens read all 2,061 lines in order: 555 source lines were written in rounds 2–6, 382 date from `b088939`. Every finding is the chunk's own except L6 (carried from `b088939`). None changes a number recorded from a run. L1 and L2 could flip the era check's verdict, and so the match every headline test runs under; they are latent, as no real run exists.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | α, L and the seed needed no reason off their registered values. α alone flipped the verdict (0.05 → adopt; 0.01 → pass) with `meets_floors` True and `exploratory_reason` None. Round 4 guarded c and left its sibling α | `E3 · verdict · latent` [M] | without a reason, α ≠ 0.05, L ≠ 5, T ≠ 900 s or a seed ≠ `RNG_SEED` are refused (`ProtocolViolationError`). A new `registered` flag reads False for any reason-carrying run off a registered value |
| L2 | `T_seconds` changed nothing and the windows' length was never checked. On the same imbalance, 30-s windows passed (K–S p 0.57) where 900-s failed (1.4e-24), and the echo read T = 900 for both | `E2 · verdict · latent` [M] | `EpochReplicate.window_seconds`; the check refuses windows of another length; T joins L1's registered values |
| L3 | "0.61 at 10" against 1 − 0.908¹⁰ = 0.619 and the cited table's 0.621 | `E5 · number · actual` [M] | **owner: leave it**, a rounding-level slip that nothing reads. Recorded in the seventh entry as not changed |
| L4 | `run_era_check`'s contract and References predated round 6's group floor | `E4 · record · actual` [M] | contract, Raises and References updated |
| L5 | `merge_small_epochs` could return an epoch the check refuses: 44 events against one baseline has 45 labelings, so it was not merged, yet Test A needs two windows a side | `E1 · none · latent` [M] | **owner: add the 2-baseline cell.** `MIN_SET_BASELINES = 2`; §7.8-D2, Appendix A and proposal §4 amended |
| L6 | the harness's "≈ Σw_e² under independent assignment" is Σ v_e·w_e (event × baseline weights), equal only when v = w | `E4 · none · actual` [M] | corrected |
| L7 | the test module said scenario behaviour was "not asserted at unit-test sizes"; two classes assert it | `E5 · record · actual` [M] | corrected |

**Cut by the lens:**
- At n = m, Test A's statistic is symmetric, so a set has half as many distinct values. The oracle at G = 35 (4 v 4) still reads nominal, 0.092. The fourth diagnostics entry is inconsistent on halving ("3 distinct" against "G = 6").
- The harness's K–S at n = 1, `alpha`'s two meanings, `_ERA_CHECK_SALT`: no stake.
- Late refusals for infinite scales; `event_era_weights=()` becoming uniform; the plan not checked to be a partition: each is visible in the echo or fails loudly.

**Verification:**
- **Tests:** `test_era_uniformity` 100 → 116: four unregistered settings refused, `registered` both ways, a reason alone leaving a registered run registered, windows of another length, synthetic window length, and the 2-baseline merge cells.
- **Power:** 8 faithful reverts, 8 killed. The removed guard; `registered` ignoring α, the seed or c; the window check removed; synthetic windows fixed at 900; the merge cell removed or set to 1.
- **Gates:** ruff and format clean; `mypy src tests` clean (385). `test_era_uniformity`, `test_uniformity`; the registry; dataclass equality; rosters; permutation-floor wiring; both cascade gates; Appendix A.
- **Documents:**
  - Amendment 2026-10-01, seventh entry.
  - `pre_registration.md` §7.8-D2 and Appendix A.
  - `proposal_v2.tex` §4, with the PDF rebuilt (36 pages, no `??` or `[?]`).
  - The registry; reading copies refreshed.

**All eight lenses have now read chunk 5.** The surface ends at 4,604 lines. What remains: the chunk-5 mutation campaign (cr5) on Atlas, its adjudication at HEAD, and §7.6's reconciliation, which the chunk held open until all eight lenses had read it.

### Chunk 5 closed (2026-10-06)

`cr5` (`1014587`) scored 80.5 % (627 of 779 decided). Its 168 undecided were replayed at the working tree against each module's own test file, under a memory cap:
- 6 former environment failures are killed at HEAD, and 2 hang the suite (detected);
- 4 sat on the `run_era_uniformity_check` defaults that now read `HEADLINE_DEPTH` and `SUBPATH_TAU_HEADLINE`, the registered constants their literals had re-typed;
- 74 are closed by new tests, each replayed and killed;
- 82 are equivalent or declined, with a reason each.

The closing tests:
- the three verification harnesses' reported numbers, which no test had read (lag SEs and correlation, levels 1–5, `summarise_cell` by hand, a summary per planned cell);
- the factor-AR draw against its documented construction;
- the result records' `frozen=True`;
- the era module's guards, each made to fire alone. A zero scale had been refused only by the generator downstream, and α = 1.0 only by the registered-configuration audit.

The groups, reasons and table are in `scripts/hpc/mutation/campaigns/README.md`. **Chunk 5 is closed.** §7.6's reconciliation follows.

## Chunk 6 — the Phase-4 controls (3,042 lines)

Opened 2026-10-01 at `c49043d`, while chunk 4's `cr4b` (`1014108`) and chunk 5's `cr5` (`1014587`) run. The surface, its stake and the lens preconditions are in `docs/review_process.md`, "Chunk 6 — OPENED".

### Round 1 — commitments lens (at `60d1e06`)

**Eight findings: 2 E1, 1 E2, 5 E5; three owner decisions and one E1 recorded open** (amendment 2026-10-02). I re-ran the lens's probes before anything went to the owner: the binomial arithmetic, K–S on the shift-null lattice, the lock-in gate on a real and a stand-in Phase-4 verdict, and the registry's census. The lens confirmed that the §6.8.5 control is wired end to end and that its frozen constants match the amendments and Appendix A (9,900; 22 in 1,000; 38.94 and 18.42; three replicates; 10 ρ_w = 5.43 × 10⁻³; the placements' 2-position buffer). No finding changes what a block function returns, so no record on Atlas moves.

| # | finding | class | disposition |
|---|---|---|---|
| K1 | §6.8.5 (a) required each arm "uniform on [0, 1] with Type-I ≤ nominal at 0.01". Read literally, a calibrated control fails one of the eight arms with probability 0.987. The code passed an arm at rate ≤ 0.01 + 3 binomial SE (0.0130), recorded nowhere, and did not gate K–S on the ground that it over-rejects on the lattice — false at the main set's D = 5,479 (0.052–0.057 at 0.05) | `E1 · verdict · latent` [M] | **owner: one-sided exact binomial at 0.005 / 8 per arm** (family-wise 0.005, as (a-iii); fails at ≥ 133 of 9,900; the eight arms fail a calibrated control with probability 0.0028, and (a) as a whole about 0.017 — corrected in round 2, C3), K–S reported. `binomial_fail_at`, `TypeIArm.fail_at` / `binomial_p` / `size`; the measurement is `docs/phase4_diagnostics.md` 2026-10-02 |
| K2 | the lock-in gate refused a Phase-4 verdict unless it was real and admitted a real one without a finding. A real one is a main-set analysis, which the Lock-in clause allows only after lock-in | `E2 · verdict · latent` [M] | **owner: refuse a real one at lock-in** (`_audit_main_set_before_lock`); a declared stand-in is still audited as a dry run; the real verdict's audit is owed by the post-lock assembly (`s1-phase4-run-driver`) |
| K3 | `run_phase4_anomaly_scan` has no caller in `src/`, `scripts/` or any PBS job, yet three entries claimed `implemented` through it — one only because the runner defines the symbol it lists | `E5 · record · actual` [M] | three entries re-statused `implemented_unwired`; `s1-phase4-run-driver` filed (absent). The gate's definition-counts-as-composition hole (7 claims registry-wide) goes to the next `audit/` round |
| K4 | §2.2, §6.6's null and the control read the main set, but §6.6 said "cover the full archive", "over the whole archive", and §6.8 item 5 "the archive span" and "full-archive replicates"; the runner takes any span and no audit reads one (a 60-day §6.8.5 grid passed) | `E1 · verdict · latent` [M] gate, [A] reading | **owner: the main set; amend and audit.** Eight phrases amended across §6.6, §6.8 item 5, the replicate-count paragraph, Outcome 13 and Appendix A; `proposal_v2.tex` §5.1 and §7.2. The gate refuses a §6.8.5 grid off the main set (`MAIN_SET`, `s1-phase4-control-span`); the run's own span is owed post-lock (`s1-phase4-run-span`) |
| K5 | `s1-phase4-enrichment-control` read `implemented_unwired`, `wired_into: []`, "no production caller", and listed as owed three things that are built | `E5 · record · actual` [M] | rewritten: `implemented`, three `wired_into` files, 13 symbols, the 2026-09-28 recall plant and K1's rule in the statement |
| K6 | no entry names `gcpsig.anomaly.scan`; §6.8.5's pseudorandom arms ("when wired") had none either, and `FIDELITY_SINGLE_BAND` has no reader | `E5 · record · latent` [M] | filed `s1-phase4-scan-construction` (implemented) and `s1-phase4-pseudorandom-arms` (deferred) |
| K7 | two statements predate their amendments (`s1-phase4-aggregate-enrichment` listed two arms and no Include clause; `s1-outcome-13-label-free-enrichment` still described the retired top-k test); and Outcome 13's week-shift diagnostic does not say how a circular week shift treats 5,479 days (782 weeks + 5) or what "survive" means | `E5 · record · actual`; the sub-point `E1 · verdict · latent` [A] | statements rewritten; **owner: the sub-point is recorded open**, to be decided with a measurement when the diagnostic is built and before lock-in |
| K8 | (b)'s magnitude grids and 0.80 target are fixed nowhere binding; (c) reads one replicate of three | `E5 · record · latent` [V] | disclosed in the §6.8.5 entry's note; (b) and (c) gate nothing. (b)'s null placements are read at α + 3 SE, also disclosed there, and carried to the later lenses: the owner's K1 decision covered (a) only |

**Not reconciled yet:** §6.6 and §6.8 stay unreconciled until all eight lenses have read them. The lens's list for §6.6: K1, K2 and K4 decided (done); the registry changes landed (done); §6.6's three disclosures ("What the scan can see", the power figures, the directional blindness) mapped to entries or reporting obligations; §9.3, which now carries no rule, moved to `reconciled` through the §6.8.5 entry's source.

**Cut by the lens:**
- **Claims:** `type_i_arm`'s old K–S reason (fixed here); `phase4_anomaly_scan`'s "Phase 6 sibling runner" and the `TYPE_CHECKING` comment's "eagerly imports this runner" (the package is lazy now); the xfail test's "Production scale is the §6.8 item 5 control's run"; `recall_placements`' "the placements (b)'s score-level blocks use" (they use the unbuffered `occupied`); arm (i) "all events" is all *accepted* events in code.
- **Invariants:** `TypeIResult.n_reps` is the minimum over *present* arms; (b)'s grids top out at saturation, so its 0.80 conjunct cannot fail on a working pipeline; the §6.8.5 audit row checks seed and α only.
- **Seams:** the gate trusts the producer's `type_i.passed` and `discrimination_passed`, where §6.8.3 and §9.1 are re-derived; `phase4_scan_run.fit_replicate` takes the scan defaults while the runner passes `seed`; the new `type_i_family_size` / `type_i_arms` echo keys are unaudited.
- **Reuse:** the five re-typed `gcpsig.anomaly` constants and their cycle argument; `event_positions` against `_event_grid_indices`; `phase4_control_run.MAIN_SET_START` / `MAIN_SET_DAYS` against the gate's new `MAIN_SET`; (b)'s `_null_rate_tolerance` against (a)'s binomial.
- **Conformance:** `_clustered_mean`'s cluster-robust ratio SE and `box_pierce` have no §12.1 row; `binomial_fail_at` cites the exact binomial, which §12.1 has a row for through §6.8.1.
- **Vacuity:** the 400-day `_run_long` fixtures run off the main set, which the runner accepts; the tests for K2 and K4 below.
- **Linear:** (c)'s replicate-0 choice; `run_phase4_enrichment_control` as a non-production duplicate of `phase4_control_run`'s composition.

**Verification:**
- **Tests:** enrichment control 88 → 97 (the eight-arm family; the 133 boundary against a binomial tail summed without scipy; pass ⇔ binomial p > size; the ≤ boundary at an exact tail; an arm too small to fail; four off-main-set grids refused through the real gate); aggregator 453 → 465 (a real or undeclared Phase-4 verdict refused, a stand-in admitted; nine §6.8.5 grid cells); Phase-4 runner 38 (the real/dry-run test inverted, the registered-values test on a dry run). `test_phase4_control_run` 34 and `test_phase4_scan_run` 27 unchanged and green.
- **Power:** 14 of 14 faithful reverts killed against a passing control: the 3-SE rule; the size at 0.005 per arm; seven arms; `<=` at `fail_at`; `fail_at` off by one; `tail < size` (it survived the first pass and is killed by the exact-tail test added for it); the main-set audit not called; an undeclared flag admitted; Phase 4 back in the stand-in loop; the span audit not called; its start, day count, `int` type and day arithmetic each unchecked.
- **Gates:** ruff and format clean; `mypy src tests` clean (385); registry 84 with 0 violations (census implemented 48, unwired 43, deferred 14, absent 47); both cascade gates; Appendix A 6; blinding boundary 3.
- **Documents:** amendment 2026-10-02; `docs/phase4_diagnostics.md` 2026-10-02; pre-registration §6.6, §6.8 item 5, the replicate-count paragraph, Outcome 13 and two Appendix A rows; `proposal_v2.tex` §5.1 and §7.2 with the PDF rebuilt (36 pages, no `??` or `[?]`); the registry (one entry rewritten, three re-statused, two statements, five filed, the gate's note); reading copies refreshed.

### Round 2 — claims lens (at `8247bc1`)

**Eight findings: 1 E1, 1 E3, 6 E5; two owner decisions** (amendment 2026-10-02, second entry). Three of the eight were round 1's own (C3, C4, and part of C2). I re-ran the lens's calendar, binomial and composition probes before anything went to the owner. No finding changes what a block function returns, so no Atlas record moves.

| # | finding | class | disposition |
|---|---|---|---|
| C1 | §6.6, Appendix A and proposal §5.1 call sensitivity arm (i) "all events"; the runner computes it on the 444 accepted main-set events, never the three the Include column rejects (#66, #81, #116). The Include amendment was silent on (i) | `E1 · number · latent` [M] | **owner: keep the code, amend the text** — (i) is "all events the Include column does not reject", so each arm lifts one of the headline's filters |
| C2 | the composed §6.8.5 verdict echoed the registered α, "0.005 / 8" and the fidelity band whatever its parts were read at: twice-nominal arms read at α = 0.001 or at a size of 1e-30 composed, passed the gate's α audit and kept Outcomes 1, 4, 5 and 13 | `E3 · verdict · latent` [M] (part self-inflicted, round 1) | composition refuses an arm read at another α or size, a kNN check at another α (`KnnCrossCheck.alpha`, new) and a fidelity check at another band |
| C3 | round 1's amendment said "a calibrated control fails (a) with probability 0.0028", and the code "at most 0.005": that is the eight arms; with (a-iii) and (a-iv), (a) as a whole fails a calibrated control with probability about 0.017 | `E5 · record · actual` [M] (self-inflicted, round 1) | **owner: annotate** the amendment in place; the code comment, the diagnostics sentence and round 1's K1 row corrected |
| C4 | round 1's K2 left three texts describing the old stand-in rule: the test module's "a synthetic stand-in is refused", the runner's "discipline established by `run_shuffled_event_control`", and "the lock-in audit downstream is responsible" for the archive–flag tie, which nothing checks | `E5 · record · actual` [M] (self-inflicted, round 1) | rewritten; the gate reads a self-declared flag, recorded and cut to invariants |
| C5 | the runner's import-cycle comment, and five re-typed `gcpsig.anomaly` constants resting on it: the package has imported lazily since `e404ddb`, and a probe imported the library at module level in 14 orders | `E5 · record · actual` [M] | the library is imported at module level and the copies and their sync test deleted; `fit_holdout_scorer` / `run_scan` are called through the module, so the test's scan substitution still reaches them |
| C6 | the magnitude grids' derivation assumed "409 events of ~24 windows" (58δ, 2.4g); the pinned calendar's 410 headline events have a median of 74 windows (124δ, 1.7g), so 0.04 and 0.08 sit at saturation | `E5 · record · actual` [M] | the comment restated on the calendar; the grids stand ((b) gates nothing, K8) |
| C7 | the module docstring and §6.8 item 5's 2026-09-26 parenthetical priced a replicate at 24–58 core-hours, which their source corrected to about 560 the same day | `E5 · record · actual` [M] | docstring corrected; **owner: annotate** the pre-registration's parenthetical |
| C8 | "a part that has not run … marks the whole verdict a synthetic stand-in": only a missing real-scan part does | `E5 · record · actual` [M] | docstring corrected |

**Also fixed from the cut list (verified false, below the cap):** the xfail test's "Production scale is the §6.8 item 5 control's run"; `recall_placements`' "the placements (b)'s score-level blocks use" (they keep no buffer); the runner's "production calls pass only …" and "the only kwarg without a default" (`rejected_events` is required); `_STREAMS`' seed formula (the positive blocks add the magnitude); `scan_recall`'s citation (2026-09-28, second entry); the enrichment module's References; its "three full-archive" replicates, a round-1 cascade miss; a fixture key in `test_aggregator.py` that is no `TypeIResult` field.

**Cut by the lens:**
- **Invariants:** the gate reads a self-declared `synthetic_stand_in`, so a real run declared a stand-in passes (C4); an arm holding events but no scored window raises and blocks the verdict, against the comment that an arm deciding nothing must not; the runner validates its span only after the fit and the scan; `TypeIResult` completeness is set-wise, so duplicate labels pass; `cross_day_structure` returns `None` for a constant series as for a short one; `positive_control` does not raise on a curve missing its top magnitude, nor on ToD read below it, though its docstring says so; the recall tests' "aligned size equals moved size" holds only without overlapping events (72,205 against 72,684 on the calendar).
- **Seams:** the gate does not audit `positive.power_*` magnitudes against `RUN_MAGNITUDES`; `type_i_family_size` and `type_i_arms` are echoed and unaudited (now true of what ran, by C2).
- **Reuse:** `FIDELITY_MAX_LAG_DAYS` is defined and `scan_fidelity` uses `box_pierce`'s equal default.
- **Vacuity:** `test_inflation_fails_and_calibration_passes`' passing arm is 5 of 100, five times nominal; no calibrated arm is asserted.
- **Linear:** the aggregator's module docstring omits round 1's §6.8.5 span refusal; `discrimination_passed` is also `None` when ToD has not run; `tod_amplitude` reads de-seasonalised scores, not "mean normal score"; the runner's chunk-6 diagnostics reference is partly historical.

**Verification:**
- **Tests:** enrichment control 97 → 101 (four mismatched parts refused at composition, the kNN one through `knn_crosscheck`); the Phase-4 runner 39 → 38 (the copy-sync test deleted with the copies); aggregator 465, `phase4_control_run` 34 and `phase4_scan_run` 27 green.
- **Power:** 5 of 5 faithful reverts of C2's guard killed: the arms' α, their size, the kNN α unchecked, the kNN α not recorded (it survived a first test that built the record directly and is killed through `knn_crosscheck`), the band unchecked.
- **Gates:** ruff and format clean; `mypy src tests` clean (385); registry 84; both cascade gates; Appendix A 6; lazy-export rosters 37; blinding boundary 3.
- **Documents:** amendment 2026-10-02, second entry, and an annotation of the first; pre-registration §6.6, §6.8 item 5 and one Appendix A row; `proposal_v2.tex` §5.1 with the PDF rebuilt (36 pages, no `??` or `[?]`); the registry statement; `docs/phase4_diagnostics.md` 2026-10-02 annotated; reading copies refreshed.

### Round 3 — invariants lens (at `ee7137c`)

**Eight findings, all E3, the I1 sub-question E1; two owner decisions** (amendment 2026-10-02, third entry). Two were partly rounds 1–2's own (I2, I6's `binomial_fail_at` half). I re-ran the lens's probes before anything went to the owner, and extended its recall null from 4,000 to 8,000 replicates so the t-reference option was measured, not predicted. No fix changes what a block function returns, and all 64 stage-1 records on Atlas carry the calendar now registered.

| # | finding | class | disposition |
|---|---|---|---|
| I1 | the gate checked a §6.8.5 verdict's grid but not its calendar: a complete, passing control composed on 1 or 35 events was admitted like the real 410 | `E3 · verdict · latent` [M]; sub-question `E1` | **owner: register the 2026-09-26 calendar** (444 accepted events, `events_digest` `e34d7c83…`) for the control and the run; the verdict echoes `calendar_sha256` and the gate refuses any other or none (`PHASE4_CALENDAR_SHA256`); `events_digest` moved to the control module |
| I2 | the runner's required `synthetic_stand_in` was untyped: `"False"` echoed `True` and the gate admitted the verdict as a dry run. Nothing in a verdict or its archive can tie the flag to the archive that ran | `E3 · verdict · latent` [M] (part self-inflicted, round 1) | the runner refuses a non-bool (`TypeError`); the gate admits a dry run only when both copies of the flag say `True`; the self-declared limit disclosed in the gate's comment |
| I3 | scan recall's "three clustered SEs" reads equal placements unequal 0.53% of the time on the registered calendar (8,000 null replicates), twice a 3σ rule's 0.27%: one run holds 17% of each placement, about 28 effective clusters | `E3 · report · production` [M] | **owner: keep the rule, disclose the rate** in §6.8 item 5; a t reference at 27 df measured 0.19% (`docs/phase4_diagnostics.md` 2026-10-02, second entry) |
| I4 | a Peace-Day arm holding events but no scored one raised and took the headline's verdict | `E3 · verdict · latent` [M] | reported absent, through `enrichment.has_scored_event` (the aggregate's own condition) |
| I5 | the span, and an empty headline, were refused only after the fit and the scan (~560 core-hours at production) | `E3 · cost · latent` [M] | refused before the fit, through `enrichment.aggregate_span_days` (the aggregate's span rule, factored out) |
| I6 | `knn_crosscheck` read NaN, JSON nulls and p = 2 as clean; `binomial_fail_at` returned its strictest count for a NaN or negative size and 678 for size 0 | `E3 · verdict · latent` [M] (half self-inflicted, round 1) | `calibration_utils.validate_p_values`, shared with the K–S, guards both readers; `binomial_fail_at` refuses n < 1 and α or size outside (0, 1) |
| I7 | `positive_control` said it refused a curve missing its top magnitude; it reads whatever top is present. Production's composer builds every curve from the plan | `E3 · report · latent` [M] | docstring corrected; the gate's audit of the echoed grids is cut to seams |
| I8 | Outcome 5 read "unread" when the headline was enriched and Q unreadable, though the enriched headline decides it False | `E3 · report · latent` [M] | `False` whenever the headline is enriched; `box_pierce`'s exact-zero degeneracy test goes to the `anomaly/` review |

**The cut items the lens found negative:** `TypeIResult`'s set-wise completeness (a duplicate arm can only make (a) harder to pass, and a split arm is refused by the floor); the recall placements' 479-window difference (the overlap double count; no run is dropped, and recall is a per-window mean); the 15 span-audit cells; the production composer's kNN and fidelity counts.

**Cut by the lens:**
- **Seams:** the runner trusts the caller's accepted/rejected split (all events as `events` silently makes the headline arm (iii)); the gate does not audit `run_magnitudes` / `central_magnitudes` (I7's complement); `ScanFidelity` records no span.
- **Reuse:** `event_positions` against `_event_grid_indices` (they differ on sub-second ends); `ControlGrid`'s UTC-offset rule against `_utc_midnight`'s.
- **Conformance:** the cluster-robust SE at about 28 effective clusters needs a §12.1 row and a small-G reference (I3); `planted_runs` clusters by contiguity where §6.8 says "by run" (11 events split, one into 11 pieces).
- **Claims:** `_placement_positions`' "the two placements plant the same windows in number" (false by 479); `cross_day_structure`'s "None … a span far shorter" (exact zeros too).
- **Vacuity:** the recall tests' overlap-free fixture; the gate's passing test admitting 35 events (now on the registered calendar).
- **Linear:** `seasonal_amplitude` reads 0.0 with no data, and a value from 8 days.

**Verification:**
- **Tests:** enrichment control 101 → 117 (domain refusals for `binomial_fail_at`, value refusals for the kNN reader, the calendar refused off the register or missing, the echo naming the calendar); aggregator 465 → 471 (both stand-in copies required; three calendar cells); Phase-4 runner 38 → 50 (non-bool flags refused; five inputs refused before the fit; the unscored Peace-Day arm absent; Outcome 5 decided under enrichment); `test_enrichment_aggregate` 35 → 43 (the span helper against the aggregate's own refusals; the scored-event predicate against the aggregate's `ValueError`); `test_phase4_control_run` 34, with the composer's digest pinned.
- **Power:** 13 of 13 faithful reverts killed against passing controls: the runner's type check; the gate's top-level flag; the arm predicate; the span and headline pre-checks; the kNN validation; each of `binomial_fail_at`'s three bounds; Outcome 5's short-circuit; the calendar audit not called, a missing digest admitted, and the echo not taken from the argument.
- **Gates:** ruff and format clean; `mypy src tests` clean (385); registry 84 (census implemented 48, unwired 44, deferred 14, absent 47); both cascade gates; Appendix A 6; lazy rosters 37; blinding boundary 3; `test_enrichment` 103, `test_uniformity` 82, `test_phase4_scan_run` 27.
- **Documents:** amendment 2026-10-02, third entry; pre-registration §6.6, §6.8 item 5 and a "Phase-4 calendar" row; `docs/phase4_diagnostics.md` 2026-10-02, second entry; the registry (`s1-phase4-calendar` filed, the §6.8.5 note); no proposal cascade; reading copies refreshed.

### Round 4 — seams lens (at `568eb22`)

**Six findings: 2 E2, 4 E3; two owner decisions** (amendment 2026-10-02, fourth entry). The lens was cut off once by a usage limit and resumed with its context intact. I re-ran its probes before anything went to the owner, and checked on Atlas, read-only, that every stage-1 record is attested by its job's log (66 writes, all at `64b64ad`). No fix changes a block function, `RunPlan` or `plan_record`, so the stage-1 records stand. Two parts were partly rounds 1–3's own: S1 completes round 3's calendar for the run, and S2's unread echo keys were round 1's.

| # | finding | class | disposition |
|---|---|---|---|
| S1 | the Phase-4 run's verdict recorded no event identity: passing every event as accepted gave a byte-identical echo and flipped the zone; round 3 registered the calendar "for the control and the run" and built only the control's half | `E2 · verdict · latent` [M] | the run echoes `calendar_sha256` and `rejected_sha256`; the post-lock assembly's check against the register is owed (`s1-phase4-run-driver`, whose statement now names it) |
| S2 | the gate read (a) as the producer's `type_i.passed` and audited 2 of the echo's 15 keys: verdicts composed under a kNN fail-at of 1,001, a family size of 10⁻¹² or a band of 10⁹ kept Outcomes 1, 4, 5 and 13 | `E3 · verdict · latent` [M] (part self-inflicted, rounds 1–2) | the gate re-derives (a) from the recorded counts, demotes on the worse of that and the flag, and refuses a disagreement; its row gains the four rule constants |
| S3 | the assembled verdict named only its writer's commit; the parts run at three other pins, and the stage-1 records carry no commit at all | `E2 · verdict · latent` [M] | **owner: record each part's computing commit, grandfathering the null records from their logs** — `part_commits`; `attest_commits_from_logs`; compose refuses a record with neither, a part mixing commits, a composed part unnamed; the gate refuses a verdict whose parts do not each name one |
| S4 | the gate's floor audit skipped (b): a 3-replicate, 2-point (b) was admitted and its reported finding silenced | `E3 · report · latent` [M] | **owner: refuse below 800** — (b) joins the registered floors; production already runs 800 |
| S5 | the outcome assembly read Outcome 5's unread `None` as `False` and gave Outcome 2 | `E3 · verdict · unreachable` [M] | `OutcomeInputs` refuses a boolean input that is not a `bool` |
| S6 | a fidelity or recall field from a scan one day shorter was accepted: the chunk indices are the same | `E3 · number · unreachable` [M] | refused when the grid's last day holds no scored window |

**Seams traced clean:** `fit_replicate`'s defaults and the runner's explicit seed share one holdout (cache key `a6bdfec03c629141`); `events_digest` is one function at six call sites; compose runs only on `production_plan()` in production; `has_scored_event` agrees with the aggregate's refusal on 3,000 draws; `validate_p_values` is the K–S's former checks; the recall job's placement and emission code at `dc5278c` equals HEAD's.

**Cut by the lens:**
- **Reuse:** three definitions of the main set (`aggregator.MAIN_SET`, `phase4_control_run.MAIN_SET_START` / `MAIN_SET_DAYS`, and the sizing script's `MAIN_START` / `MAIN_DAYS`, the calendar builder's filter); two `load_calendar`s with different refusals; two `WINDOWS_PER_DAY`s reshaping one field; where `events_digest` lives now that the runner needs it.
- **Invariants:** the runner's pre-check does not confirm the headline overlaps the span; `compose` checks stage-2 responses only when `response.json` exists; `TypeIArm.fail_at` and `KnnCrossCheck.fail_at` are not checked at composition.
- **Vacuity:** `TestTheGateReadsIt`'s 100-replicate "complete" control (now at 800) and the 7-key fixture (now carrying counts and commits) were what hid S2 and S4.
- **Claims / linear:** `_audit_git_commits`' "the commit of the code that ran it" (now true of §6.8.5 through `part_commits`); `study1_phase4_scan_run.pbs`' "plant magnitude is not yet settled", stale since 2026-09-28.

**Verification:**
- **Tests:** aggregator 471 → 490 (counts on each bound under a passing flag, incomplete records, a passing record under a failing flag, four commit cells, the four rule constants, (b) at 3 / 799 / 800); enrichment control 117 → 126 (each part's commit; seven refusal cells; (b) under its floor through the real gate); `phase4_control_run` 34 → 41 (record and log commits, mixing, a scan part unnamed, the log parser and its two refusals); `test_outcome` 35 → 47; the Phase-4 runner 50 → 51 (the echoed digests); `phase4_scan_run` 27 → 28.
- **Power:** 19 of 19 faithful reverts killed. Four survived a first pass and were closed: a hex commit of the wrong length (two cases added); a null `git_head` (the test's other record had tripped the mixing check first); a log naming no HEAD (the revert still raised `ValueError` by unpacking, now explicit); and the driver's own refusal of an unnamed scan part, which could not fire alone — the composer refuses it — and was removed.
- **Gates:** ruff and format clean; `mypy src tests` clean (385); registry 84 (unchanged census); both cascade gates; Appendix A 6; lazy rosters 37; blinding boundary 3; `test_verdict` 32.
- **Documents:** amendment 2026-10-02, fourth entry; pre-registration §6.8 item 5, the replicate-count paragraph and Appendix A's floors row; the registry (four notes and one statement); no proposal cascade; reading copies refreshed.

### Round 5 — reuse lens (at `edf0e69`)

**Five findings: 4 E3, 1 E5; no owner decisions.** The lens was cut off by a usage limit and resumed; HEAD moved to `7dbcae4` (the cr4b adjudication, tests and docs only) during the round, and the findings hold there. 31 candidates were examined and 26 declined with a reason each. I re-ran the measurable ones before fixing: the fail-at rule, the 2.0 stream, the unread lag constant, and a rebuilt calendar against both pins.

| # | finding | class | disposition |
|---|---|---|---|
| R1 | Phase 4's registered inputs had three owners and no test tying them: the main set typed in the gate, the control's plan and its calendar builder; the calendar pinned as file bytes in the driver and as an events digest in the gate; the membership rule only a private function of the builder. A one-sided edit ran the whole control (~6,900 core-hours) before the gate refused it at lock-in | `E3 · verdict · latent` [M] (gate copies self-inflicted, rounds 1 and 3) | §4.3's `MAIN_SET` and `TUNING_SET` move to `gcpsig.config`; `PHASE4_CALENDAR_SHA256` and `main_set_events` join `events_digest` in the control module; the plan, the gate and the builder read them (the gate re-exports); `load_main_set_calendar` also refuses a file whose events are not the registered calendar. A rebuilt calendar still matches both pins (`0a387eb8…`, `e34d7c83…`) |
| R2 | `type_i_rate_check` kept a copy of the p-value checks without the [0, 1] range; a stream of 2.0s passed, and the gate re-derives §6.8.1/§6.8.2's rate conjunct through it | `E3 · verdict · unreachable` [M] (round 3 left the copy) | it calls `validate_p_values` |
| R3 | (a-iii)'s fail-at 22 was a literal beside an arm rule that derives; under a §6.6 threshold of 0.02 the arms moved and 22 stayed where the rule gives 36, failing a calibrated kNN check with probability 0.95 over seven | `E3 · verdict · latent` [M] | `KNN_CROSSCHECK_FAIL_AT = binomial_fail_at(1,000, α, 0.005 / 7)`, 22 at the registered values; the criterion's "9,900" reads `TYPE_I_REPLICATES` |
| R4 | `FIDELITY_MAX_LAG_DAYS` named (a-iv)'s lags and nothing read it | `E3 · verdict · latent` [M] | `scan_fidelity` passes it to `box_pierce` |
| R5 | the criterion typed (b)'s "alpha + 3 SE" and recall's "3 SE" beside two literal 3.0s | `E5 · report · latent` [V] | `NULL_RATE_SE_MULTIPLE` and `RECALL_SE_MULTIPLE`, read by the code and the criterion |

**From the cut list, also fixed:** the runner's documented event recipe read the unfiltered registry (497 events, 53 outside or straddling the main set); it now names the registered calendar and `main_set_events`.

**Declined, with the lens's reasons recorded in its report:** the two `load_calendar`s (the builder's serves only its one-shot command); two `WINDOWS_PER_DAY`s (both 86,400 / stride); `event_positions` against `_event_grid_indices` (they differ only on sub-second ends, which the registered calendar has none of); `ControlGrid`'s offset rule (every grid passes the aggregate's span rule before a number is read); the four separately registered binomial-type rules; the gate's re-derivation (intended, reading the producer's constants); `run_phase4_enrichment_control` against `compose` (identical but for the commit source; cut to vacuity and linear); seed streams (99,023 keys, no collision); and twelve smaller items.

**Cut by the lens:** to claims and linear, `phase4_scan_run.N_EGGS`' "§6.8.7 calibration network" comment; to vacuity and linear, `run_phase4_enrichment_control`'s duplication of `compose`.

**Verification:**
- **Tests:** `phase4_control_run` 41 → 45 (the plan is the gate's main set; the gate reads the control's pin; a pinned file with other events is refused; `main_set_events`' boundaries and order); enrichment control 126 → 131 (the fail-at is the rule, and follows an amended threshold in a fresh interpreter; both multiples; the named lags); `test_uniformity` 82 → 84 (2.0 and negative streams refused). Aggregator 497, era 116, the audit gates green.
- **Power:** 10 of 10 faithful reverts killed: the gate's own main set, the gate's own calendar pin, the loader skipping the digest, an exclusive span end, one window deciding membership, the rate check without its range, the literal 22, the default lags, and each multiple as a literal.
- **Gates:** ruff and format clean; `mypy src tests` clean (385); registry 84 (unchanged census).
- **Documents:** the registry's calendar note names the owners; no protocol text changes (22 is unchanged at the registered values).

### Round 6 — conformance lens (at `984ff45`)

**Eight rows, no code disagreeing with its method or with binding text; seven classed findings (6 E5, 1 E3), three records corrected by the owner's decision** (amendment 2026-10-02, fifth entry). The lens quoted the literature from memory (no paper is on disk), marked [A], and measured every separation. I re-ran the recall simulation (10,000 replicates), the Box–Pierce null (1,000 main-set fields) and (b)'s exact size before anything went to the owner.

| # | finding | class | disposition |
|---|---|---|---|
| F1 | `_clustered_mean` is the CR1 cluster-robust SE of a weighted mean, pinned against CR0 and CR2 by the tests, but uncited | `E5 · record · actual` [M] | References (Liang & Zeger 1986; Cameron & Miller 2015; Cochran 1977); §12.1 row |
| F2 | round 3's "Chosen over" compared the recall rule with t₂₇, which over-corrects (0.12–0.15%); the literature's CR2 + Satterthwaite df ≈ 56 sits at the nominal (0.24%; 0.20% on the re-run) | `E5 · record · actual` [M] (self-inflicted, round 3) | **owner: annotate the record**; the rule and its 0.53% stand; `docs/phase4_diagnostics.md` 2026-10-02, third entry |
| F3 | recall's clusters are contiguous runs, not events, and strict independence needs a three-position gap | `E3 · none · unreachable` [M] | the docstring states the condition; on the registered placements no two runs lie within two positions, and event clusters change nothing |
| F4 | the fidelity / Outcome-5 bands were measured on a 1998-08-04 grid, and round 1's K4 amendment did not list that measurement | `E5 · record · actual` [M] (self-inflicted, round 1) | **owner: cascade and restate the basis** — K4's Measurements affected gains it as re-measured; §6.8 item 5 says the bands equal χ²₂₁'s and χ²₇'s 99th percentiles (corrected in round 8, L5: they agree within Monte Carlo error, and §6.8 item 5 states the pooled band's only); re-measured on 4,000 main-set fields, they stand |
| F5 | (b)'s "α + 3 SE" is a Wald rule of exact size 0.0035 at 800 replicates, 2.6× what "3 SE" names | `E5 · record · latent` [M] | **owner: keep it and disclose** — the exact size in the registry's K8 note and the docstring |
| F6 | `binomial_fail_at` is the exact one-sided binomial (0 differences in 307 cells) | — | §12.1 row |
| F7 | the normal scores are Hazen's plotting position, pinned against Blom, Tukey and van der Waerden, uncited | `E5 · record · actual` [M] | References (Hazen 1914; Beasley et al. 2009); §12.1 row |
| F8 | the harmonic is OLS on day means, as §6.6 says, pinned against the window-weighted form | `E5 · record · actual` [M] | §12.1 row |

**Cut by the lens:**
- **Vacuity:** `planted_runs`' break rule (`diff > 2` survives all 28 tests); the null-rate test restates α + 3 SE without a size oracle; the bands are asserted as literals with no tie to χ²; no test checks recall's z calibration on a dominated-cluster layout; only the hand test separates CR1 from CR2.
- **Linear:** `_lag_correlation` and `box_pierce` use two autocorrelation conventions (both reported, immaterial at production n); the sizing script's grid; `ScanRecall.se`'s "clustered by run" against the amendment's "runs of contiguous planted windows".
- **Not examined:** the aggregate's per-event SD premise (its check is (a-iv)'s reported lag correlations); the papers behind the aggregate route; Box–Pierce's robustness to outage-heavy days on the real archive.

**Verification:**
- **Re-runs:** recall CR1 at 3.0, 0.46% [0.35, 0.61]; CR2 at 3.139, 0.20% [0.13, 0.31]; t₂₇, 0.12% (10,000). Box–Pierce mean 6.98, KS against χ²₇ p 0.50 and against χ²₂ p ≈ 0 (1,000). (b): fails at 17, size 0.0035; the exact rule at 0.00135 fails at 19.
- **Tests:** no behaviour changed; enrichment control 131 and `test_enrichment_aggregate` 43 green.
- **Gates:** both cascade gates, the registry and Appendix A (188 together); ruff clean.
- **Documents:** amendment 2026-10-02, fifth entry, and annotations of the first and third; §6.8 item 5 annotated; `docs/phase4_diagnostics.md` 2026-10-02, third entry; five §12.1 rows; the registry's K8 note; reading copies refreshed.

### Round 7 — test-vacuity lens (at `5c9f913`)

**Eight findings and four more below the cap, all E4 and latent; no owner decisions; every repair test-side, so no Atlas record moves.** The lens examined about 465 assertion sites in about 240 test functions and ran 34 perturbations, with replays at round 3's `568eb22` to date the masks. 12 of its 22 candidates survived perturbation (55%). Stakes: 3 verdict, 1 record, 3 report, 5 none. Four are this chunk's own (round 4 ×3, round 5 ×1), and V5 is partly round 5's:
- V1, V2 and V4 come from round 4. Its re-derivation was pinned only on the lax side. Its 800 floor refused every `_compose`-built gate test before the audit each one named. Its null-head closure was masked by the empty-set mixing check.
- V7 is round 5's: an `is` on an interned 64-hex literal.

| # | test | what could not fail it | repair |
|---|---|---|---|
| V1 | the gate's re-derivation of (a) (`TestPhase4ControlRecords`) | each count was tested on its bound (133, 22, 38.94) and admitted only far below it (99, 10, 21.0), so a gate stricter than the rule passed. That includes one refusing a calibrated control (fail at 100 of 9,900) | 132 of 9,900, 21 of 1,000 and a pooled Q of 38.9375 are each admitted with Outcome 5 reachable |
| V2 | `TestTheGateReadsIt`'s grid and calendar cells | `_compose`'s default (b) had 100 replicates, under round 4's 800 floor, so the floor refused first. A composer echoing the main set whatever grid it ran passed every test | `_compose`'s default (b) is now the 800-replicate curves (cut item 1, taken), so the span or calendar audit is the only refusal |
| V3 | Outcome 5's band in the runner (`TestOutcomeFiveCriterion`) | the fixtures sit at Q = 4.7 and 776, so any band between passed | Q substituted at 18.4375 and 18.375 through the real runner, one on each side of 18.42 |
| V4 | `_part_commit`'s "names no commit" refusal | round 4's closure nulled both records' heads, so the empty commit set tripped the mixing check instead | one null head beside a named one |
| V5 | (b)'s null reading, α + 3 SE | the null rates used were 0 and 5 of 100, so any tolerance in [0, 0.05) passed, including α alone and an SE frozen at n = 100 | 16 of 800 passes and 17 fails, on each null placement |
| V6 | "moved whole" / "keep their shape" | sizes only; event 7 (28 windows over 410 positions) collapsing to one block passed | the moved run minus its first position equals the event's own, on both placements |
| V7 | the gate reads the control's calendar pin | `is` holds for two separately typed copies (CPython interns name-character strings; testing_instructions §2.2a) | `==` plus the literal absent from the aggregator's source |
| V8 | `planted_runs`' break rule | any threshold up to 7 survived the whole file | positions `[10, 12]` are two runs; `[10, 11]` is one |

**Below the cap:**
- **B1.** numpy's `ValueError` stood in for both blocks' range guards. The fix adds cells where numpy raises nothing: `count = 0` with `first = −1`, and a magnitude rounding to seed key 0.
- **B2.** Fidelity's pooling was unexercised: `max(q) < band` passed. The fix substitutes Q of 15 × 3 (fails) and 13 / 12 / 13.9375 (passes).
- **B3.** `TestEndToEnd` asserted `GRID.end − GRID.start`, a test constant, and its headline count sat on a fixture whose every event is in the headline. The fix asserts the echo, and adds a run with a New-Year event that is in the digest and out of the headline count.
- **B4.** `headline_p` had only a range assertion. It is now each field's own `aggregate_enrichment` p.

**Retracted by perturbation (the tests fail correctly):**
- `aggregator.MAIN_SET is config.MAIN_SET`: a tuple of `date` calls is not interned.
- The null-rate multiple test.
- The bands as literals.
- The 5-of-100 boundary arm.
- CR1 against CR0 and CR2.
- The accepted-and-rejected event refusal.
- Magnitude in the seed key.
- The three cr4b tests (selection SE, one-replicate battery, step allowance).

**Cut for the linear lens:**
- Amendment 2026-10-02 (fifth entry) and §6.8 item 5 say the bands "equal" χ²₂₁'s and χ²₇'s 99th percentiles. The percentiles are 38.932 and 18.475, against 38.94 and 18.42 (round 6's wording, mine).
- `test_independent_runs_are_the_aligned_runs_moved_whole` asserts only equal sizes, which is false on the registered calendar (72,205 against 72,684); V6 now carries the shape.
- `test_four_days_cannot_reach_significance` holds by construction.
- The step allowance's nan/inf cases are refused by `Fraction` before the tolerance check.
- The dry-run gate tests run on a 400-day grid off the main set (for when `s1-phase4-run-span` is built).
- `lag1`, `lag2` and `headline_p` are reported values read only by tolerances.
- `TestEndToEnd`'s `passed in (None, False)` is forced by `knn=()`.

**For the cr6 campaign:**
- `phase4_type_i_block`'s `count < 0` conjunct is equivalent: `np.empty(−1)` raises the same type.
- `planted_runs`' `> 2` was equivalent on production placements and is now killed (V8).

**Verification:**
- **Tests:**
  - aggregator 497 → 500;
  - enrichment control 131 → 143;
  - `phase4_control_run` 45 → 46;
  - `phase4_anomaly_scan` 51 → 53 (one xfail);
  - `phase4_scan_run` 28 (two assertions added).
- **Power:** the lens's 21 surviving mutants were replayed against the repaired tests on a scratch copy: **21 of 21 killed**. They are M1–M4b, M7–M12, M15/M15b, M16–M21 and M25; each was run against its repair's tests after an unmutated control.
- **Gates:** ruff and format clean; `mypy src tests` clean (385); registry 84; both cascade gates.
- **Documents:** none binding.

### Round 8, pass A — linear lens (at `30a34b8`): the two source modules and the chunk's own hunks outside them

The chunk is 3,887 lines, over the round budget, so the linear round runs in two passes:
- **Pass A** read both source modules, about 520 lines this chunk's rounds added in other files (the gate's Phase-4 audits, the driver's commit attestation, the script, `enrichment.py`'s helpers), and the five 2026-10-02 amendment entries.
- **Pass B** (the two test files) follows as a separate agent.

**Seven findings: 1 E2, 2 E3, 4 E5; two owner decisions** (amendment 2026-10-02, sixth entry). Five are this chunk's own: round 4 ×3 (L2, L3, L4), round 5 (L1) and round 6 (L5); L6 is rounds 1, 3 and 4 together. I re-ran the lens's probes on its copy, which is byte-identical to HEAD's `src/`, and each reproduced. The lens also confirmed that HEAD's block functions reproduce `64b64ad`'s output byte for byte on a 40-day grid (sha256 `a2ae4425…` from both trees). None of the fixes touches a block function, so no Atlas record moves.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | The runner's documented event recipe left out the registry's window overrides. Without them event #351 (11 headline windows) is a parse error and drops out: 443 events, digest `aa3f5592…` against the registered `e34d7c83…`. A real run on that calendar reached the ~560-core-hour fit, since nothing compared it | `E3 · number · latent` [M] (self-inflicted, round 5) | the docstring names `load_main_set_calendar` and the builder; a real run (`synthetic_stand_in=False`) is refused before the fit unless it reads the main set and the registered calendar. The two non-stand-in tests move both pins onto their fixture; the real-archive one-month test is a dry run. `s1-phase4-run-span` absent → implemented_unwired |
| L2 | The driver's documented `compose` usage omitted round 4's `--record-logs`, `--fidelity-commit` and `--recall-commit`; followed, it fails on the Atlas records | `E5 · record · actual` [M] (round 4) | usage names all three and when each is required |
| L3 | `_part_commit` read the current writer's `"unknown"` sentinel as a commit, so log attestation could never rescue that record | `E3 · none · latent` [M] (round 4) | the sentinel names no commit and is read from its log, as a null one is |
| L4 | **For the owner.** The fitted structure response (all seven structured arms and the ToD placement) had a computing commit no verdict named. Compose never read the statistics record's commit, and `fit-response` writes no log and recorded a null `git_head` | `E2 · record · latent` [M] (round 4's fix, one step short) | **owner: re-fit at compose** — composition re-fits the response from stage 1's statistics, refuses a stage-2 record or a supplied response that differs, and names the statistics' commit as a `response` part, which the gate requires wherever a structured arm or the ToD placement is composed |
| L5 | **For the owner.** Round 6's "equal χ²₂₁'s and χ²₇'s 99th percentiles" is false to the stated precision (38.94 against 38.932; 18.42 against 18.475; sizes 0.0100 and 0.0102 under χ²). §6.8 item 5 states only the pooled band's. "The sizing script" was ambiguous | `E5 · record · actual` [M] (self-inflicted, round 6) | **owner: correct in place** — "agree within Monte Carlo error", with sizes, in the amendment's first-entry annotation and fifth entry, §6.8 item 5, the diagnostics entry, §12.1's row, the progress line and round 6's row; the fidelity sizing script named |
| L6 | The gate's refusal list omitted four §6.8.5 refusals rounds 1, 3 and 4 added, and its re-derivation sentence omitted §6.8.5 (a) | `E5 · record · actual` [M] (rounds 1, 3, 4) | both lists, and `_audit_run_integrity`'s docstring, name them |
| L7 | `discrimination_passed` is also `None` when the ToD placement has not run; the writer cited a §9.3 writer that does not exist; the References named the retired 2026-05-16 runner entry as current | `E5 · record · actual` [M] (carried from round 2) | each corrected |

**Checked and clean** (the lens's list, each verified rather than assumed):
- every binomial, Wald, kNN and whole-(a) figure;
- the calendar rebuilt read-only, against both pins;
- the autocorrelation conventions: Pearson-on-pairs against Box–Pierce, each fitting its use;
- recall's "clustered by run";
- `N_EGGS`' citation;
- `run_phase4_enrichment_control` against `compose` (no deletion proposed);
- Outcome 13 still open.

**Cut to pass B:**
- the non-stand-in tests (taken);
- no test of the runner's recipe against the pin (L1's tests now pin both pins' owners);
- the `"unknown"` cell (taken);
- the ToD-absent `None` branch;
- the autocorrelation convention's pin;
- round 7's carried items.

**Below the bar, recorded:**
- `_phase4_control_record_failures` raises `AttributeError` on a non-mapping `type_i`; it fails closed.
- Two Raises sections are incomplete.
- `central_position`'s half-to-even rounding.
- A NaN magnitude at `count = 0`.
- `tod_amplitude`'s "normal score" wording (1e-4).
- "The same windows in number" holds only between `independent_run` and `tod_matched`.
- The 5-day seasonal artefact.
- `rejected_events`' docstring.
- (b)'s non-diurnal placements raise rather than being absent.

**Verification:**
- **Tests:**
  - `phase4_anomaly_scan` 53 → 61 (one xfail);
  - enrichment control 143 → 148;
  - `phase4_control_run` 46 → 52;
  - aggregator 500 → 503;
  - `test_outcome` 47.
- **Power:** 13 of 13 faithful reverts killed:
  - each guard of L1 alone;
  - an exclusive main-set end;
  - the guard on every run;
  - L3's sentinel;
  - L4's re-fit run only on a supplied response;
  - the supplied response unchecked;
  - the stage-2 check dropped;
  - the `response` part dropped from the composer;
  - `present_parts` ignoring the ToD placement or the response;
  - the gate reading no ToD rate.
- **Gates:** ruff and format clean; `mypy src tests` clean (385); registry 84; both cascade gates.
- **Documents:** amendment 2026-10-02, sixth entry; the fifth entry and the first's annotation corrected in place (L5); §6.8 item 5; `docs/phase4_diagnostics.md` 2026-10-02 (third entry) corrected; the registry (two notes; `s1-phase4-run-span` and `s1-phase4-calendar` gain the runner); reading copies refreshed.

### Round 8, pass B — linear lens (at `d055b59`): the two test files and the chunk's test hunks elsewhere

**Eight findings: 2 E3, 6 E4; two owner decisions** (amendment 2026-10-02, seventh entry). Five were this chunk's own:
- pass A ×4: LB1, LB2, LB5, LB6;
- round 7: B4 in LB3;
- round 3: I2 in LB4.

LB2 is a defect in pass A's own repair. I re-ran the lens's probes: the 200-fit kernel comparison, the end-to-end compose and the rejected-events probe all reproduced. The lens's six scratch tests became the repairs below.

| # | finding | class | disposition |
|---|---|---|---|
| LB1 | A real run checked its accepted events against the register, but not its Include-rejected ones. `rejected_events=()` reached the fit, and arm (iii) reported 410 events, a copy of the headline, instead of 412. The echoed `rejected_sha256` had no reader | `E3 · report · latent` [M] (pass A, carrying round 4's S1 scope) | **owner: pin and register.** `PHASE4_REJECTED_SHA256` (#66, #81, #116; `ffef930b…`) sits beside the calendar pin, and a real run is refused unless both match. Appendix A's calendar row names the three |
| LB2 | **For the owner.** Composition compared its re-fit with stage 2's response bit for bit, but the fit's last bit follows the BLAS kernel: one ULP in 169 of 200 fits between two kernels. Records made under one kernel were refused under another | `E3 · verdict · latent` [M] (pass A, L4) | **owner: tolerance 1e-12** of the re-fit's largest coefficient (`RESPONSE_REFIT_RTOL`), measured in `docs/phase4_diagnostics.md` 2026-10-02 (fourth entry). The cross-kernel compose now composes |
| LB3 | None of the three §6.8.5 block readers had its headline filter pinned: every fixture's events were all headline events, so reading every event passed. That would move the (a) arms' p, (b)'s curves and the reported `headline_p` | `E4 · number · latent` [M] (round 7's B4 for `headline_p`) | `TestTheBlocksReadTheHeadline` on a grid holding New-Year events. Each reader equals itself on the headline alone, and removing the filter changes it |
| LB4 | "Both copies of the stand-in flag" varied only the top level, so a gate reading that copy alone passed | `E4 · verdict · unreachable` [M] (round 3) | the mirror cells: top level True, echo `"False"`, `False` or missing |
| LB5 | The `response` part test had every record at `64b64ad`, so a part read from every record passed | `E4 · record · latent` [M] (pass A) | the statistics are attested at a commit no other record carries |
| LB6 | The runner's main-set pin was tested only by value | `E4 · none · latent` [M] (pass A) | `is`; the rejected pin joins the source check |
| LB7 | "Moved whole" and "keep their shape" asserted the aligned placement's size, which counts an overlap once. That is false on the registered calendar (72,205 against 72,684). They are the only witnesses that moved runs do not overlap (M6) | `E4 · none · latent` [M] (carried) | restated as the headline runs' sizes summed and renamed, not deleted (`Dependents checked:` in the lens's report) |
| LB8 | Three assertions held by construction: `TestEndToEnd`'s `passed in (None, False)`; the four-day test's p ≥ 1/4; and the step allowance's nan/inf cells, which `Fraction` refuses before the check | `E4 · none · latent` [M] | `is None` with every arm passing; the four-day test is kept (it pins the shift count, and its docstring states the construction); the allowance comment is corrected |

**Checked and clean:**
- the ToD-absent `None` branch;
- the Pearson-on-pairs lag reading;
- `TestARealRunReadsTheRegisteredInputs`' ordering witness;
- the `"unknown"` cell;
- the rest of `TestTheResponseIsReFitted`;
- `_long_scores`' stated p-values;
- every binomial oracle;
- the gate tests' mirrors.

**For the cr6 campaign, score as equivalent:**
- `tod_amplitude` on normal scores (1e-16 on fully scored fixtures; about 1e-4 in production);
- fidelity's `<` → `<=`, and Outcome 5's `>` → `>=` (Q is continuous);
- the type-I block's `count < 0` conjunct.

`planted_runs`' `> 2` is no longer equivalent: V8 kills it.

**Verification:**
- **Tests:**
  - `phase4_anomaly_scan` 61 → 63 (one xfail);
  - enrichment control 148 → 151;
  - `phase4_control_run` 52 → 59;
  - aggregator 503 → 506;
  - `calibration_utils` 43.
- **Power: 14 of 14 killed.**
  - The lens's surviving mutants: M6, M7, M9, M10, M11, M12b, M13, M14.
  - Six faithful reverts of this round's fixes: the rejected check dropped; exact equality; the tolerance at 1e-6; the type check dropped; the scale read off the smallest coefficient; the key check dropped.
  - A `bool` exclusion I first wrote could not fire alone (a `True` coefficient fails the tolerance anyway), so it was removed, and its cell became a string coefficient that only the type check refuses.
- **Gates:** ruff and format clean; `mypy src tests` clean; registry 84; Appendix A; both cascade gates.
- **Documents:**
  - amendment 2026-10-02, seventh entry, with a pointer from the sixth;
  - §6.8 item 5;
  - Appendix A's calendar row;
  - `docs/phase4_diagnostics.md` 2026-10-02 (fourth entry);
  - the registry (calendar statement and symbols, two notes);
  - reading copies refreshed.

**All eight lenses have read chunk 6.** Next: the cr6 mutation campaign on Atlas, with the selection union checked without `.git` first. Chunk 6 closes when cr6 is scored and adjudicated at HEAD.

### Chunk 6 closed (2026-10-06)

`cr6` (`1015051`) scored 74.1 % (413 of 557 decided). 19 mutants break a module-level constant or guard so a test file cannot load (detected), and 3 sat on lines no test reached. The modules are unchanged since `159eaa4` and no test file changed before the closing tests, so each of the 147 survivors and unreached mutants was replayed against the closing tests alone: 67 are closed, each killed, and 80 are equivalent or declined with a reason each.

The closing tests:
- the gate's re-derivation of (a): seventeen malformed cells, each read as failed, with a valid-edge mirror;
- the demotion an incomplete record implies;
- the result records' `frozen=True`;
- positions and the central window at the grid's edges;
- an asymmetric run's shape and time of day (event 7 is symmetric, so a mirrored run passed);
- recall's two-position buffer and the positive block's event mask, both captured;
- only the ToD placement reading the diurnal structure;
- power exactly at 0.80;
- the ToD amplitude by hand;
- a 40-hex commit;
- the writer's overwrite default;
- the re-fit tolerance and its scale.

The groups, reasons and table are in `scripts/hpc/mutation/campaigns/README.md`. **Chunk 6 is closed.** §6.6's reconciliation follows.

## `controls/runners/` closed (2026-10-06)

All six chunks are closed. Each had all eight lenses, the linear one in two or three passes where a chunk outgrew the round budget, and a mutation campaign adjudicated at HEAD (`cr1`–`cr6`, `cr4` re-run as `cr4b`). That is 52 lens passes and 363 numbered findings (56, 61, 57, 68, 56 and 65 by chunk), not counting those past a lens's cap. The owner's decisions are recorded as amendments from 2026-09-25 to 2026-10-02.

The surface was 8,588 lines in 13 modules when it was planned; it is 14,594 now. Its rounds also reached the drivers and the gate code they compose with (`phase4_control_run.py`, `phase4_scan_run.py`, `aggregator.py`'s audits), and those hunks were mutated in their chunk's campaign.

