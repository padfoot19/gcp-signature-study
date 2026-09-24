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
