# The rest of `controls/` — review, opened 2026-10-29

The round over the ten `controls/` modules no round had read as a surface. It opened at `9757d6f`
in three chunks by dependency, leaves first, with a roster the owner reduced on 2026-10-29 (18 lens
passes and one mutation campaign, against 24 and three). The plan, the stake profile and each
chunk's preconditions are in `docs/review_process.md`, "OPEN: the rest of `controls/`".

Classes are `E<class> · <stake> · <latent|actual>` (`docs/finding_taxonomy.md`,
`docs/review_process.md` §5a).

## 1. Chunk 1: the generators, the calibration criteria and the anchor (3,515 lines)

`synthetic.py`, `calibration_utils.py`, `anchor.py` and their four test files, at full roster.

### Lens 1 — commitments (at `cf5f66b`)

**Eight findings: 1 E1, 1 E4, 5 E5, 1 E3. Two owner decisions** (amendment 2026-10-30). I re-ran
each finding before adopting it: the quarantine walk and a simulated anchor import in the main-set
runner (K1), the history of §6.8.6's paragraph (K2), the generators' docstrings against §6.8 and
§9.1 (K3), the registry for every rule symbol (K4), the derivation of the 0.05 allowance and the
seeding claim (K5), and each registry sentence (K6, K8). No finding reaches a recorded verdict or
number.

| # | finding | class | disposition |
|---|---|---|---|
| K1 | §7.8-D3's quarantine used `controls/` as its boundary, and two modules inside it run on the main set (`runners/phase4_anomaly_scan.py`, `genuineness.py`). Neither was a root of the walk, so an anchor import in the runner passed the test. `scripts/`, where the real-data driver will live, was never walked; 29 scripts reach the anchor (30: lens 2, C1; 34: lens 3, I1) | `E1 · record · actual` + `verdict · latent` [M] | **owner: widen the test, D3 names the boundary.** Both modules are roots; `scripts/` is walked and a script may reach the anchor only if listed (29, an exact list; 30 since C1, 34 since I1). D3's sentence and `s1-anchor-quarantine` say so |
| K2 | amendment 2026-07-29 corrected §6.8.6's gate-validation (a single-egg mean shift must trigger, with that egg the trigger; the egg axis is inoperative for N < 10), and its commit never touched §6.8.6, which still read "build deferred" with the old generator-(ii) arm | `E5 · record · actual` [M] | **owner: carried into §6.8.6** with a dated note. New entry `s1-genuineness-gate-validation` (`implemented_unwired`); `s1-genuineness-gate`'s "NOT built" corrected; both docstrings that quoted the old paragraph corrected |
| K3 | `BinomialNullGenerator` called itself the substrate of §6.8.1 and §6.8.2, and offered a substitution recipe with no hook; `MeanShiftGenerator` called itself the substrate of §6.8.3 and §9.1, which selects "*not* the mean-shift injection"; the registry note "nothing binding does" was stale since 2026-09-25 | `E5 · record · actual` [M] | docstrings state the registered roles; the registry note is annotated |
| K4 | the replicate-resolution rule and the 0.05 monotone rule had no registry entry; §6.8's map pointed them at `s1-lock-in-gate`, which records the wired producer half as unwired | `E4 · record · actual` [M] | new entries `s1-replicate-resolution-rule` and `s1-power-monotone-rule`, both `implemented`; census 69 → 71 implemented |
| K5 | `calibration_utils` said its runners were "still to land" and that `power_curve` serves §6.8.3 and §9 (no production path calls it); it gave the 0.05 as two SEs at n = 400 (the protocol's is a step's two SEs at n ≥ 800); and it said a new delta never moves existing seeds, which holds only for an appended one | `E5 · record · actual` [M] | docstrings corrected, the test's too |
| K6 | `s1-phase5-joint-rbf-es-floor`'s statement carried the superseded 2.82e-3; its note had the 2.239e-3 | `E5 · record · actual` [M] | statement corrected |
| K7 | `PseudoArchiveEmitter` wrote `out_of_support: []` under a comment that its generator draws Binomial(200, ½), untrue of five generators, and never applied §4.2's nulling | `E3 · none · unreachable` [M] | the emitter refuses a trial sum that is NaN or outside 0–200 (`ValueError`), from the base generator or an overlay. 5 mutants killed |
| K8 | `s1-injection-generators`' note said "§6.8 names no marginal", and item 5(b) registers generator (ii)'s integer form, which no entry listed | `E5 · record · actual` [M] | note narrowed to item 3; `SharedCoinInterEggGenerator` added to `s1-phase4-enrichment-control` |

**Dismissed with a measurement, by the lens.** §6.8.4's pure-temporal-correlation arm draws
Gaussian sums. Against binomial baselines at the registered geometry the rejection rate on levels
2–5 is 0.1175 against 0.10875 binomial-against-binomial (z = 0.55), and level 1 0.060 against
0.051 (z = 0.76), at 800 simulations an arm and B = 999. The marginal does not bias the registered
(ii) magnitude.

**What I got wrong while fixing.** K7's first refusal also refused a non-whole sum, and five
`TestSecondOverlay` tests failed: they plant `InterEggCorrelationGenerator`'s continuous sums so a
planted second can be told from the integer null. §4.2 nulls only sums outside 0–200, so the check
was narrowed to that and to NaN (the sidecar's `null_trials` is 0). I also first counted K1's
mutant that deletes the new roots from the test as a survivor; it removes the guard, not a defect,
and passes because nothing leaks at HEAD.

**Mutants at the call sites.** K7: refusal removed, either bound dropped, NaN admitted, and the
planted second exempted, each killed. K1: an anchor import added to the runner, to the gate and to
an unlisted script, and a stale list entry, each killed; the runner's import passed the test before
the fix.

**Orchestrator note (X1, `E4 · record · latent`), for the round's gate.** The binding-quote gate
(`tests/audit/test_binding_quotes.py`) reads a docstring's quotations only when the docstring names
`pre_registration.md`. `genuineness_control.py` quoted §6.8.6 at length as "the spec", so when
§6.8.6 changed the gate stayed green; I found the quotation by grep. The gate's attribution rule is
by document name by design (a quotation belongs to the nearer document); whether §-attributed
quotations should be read is for the round's gate step.

**Handed on.**
- To chunk 3: `TwoSidedControlResult.discriminates` does not require the trigger to be the carrier
  egg, as §6.8.6 now says; only the test asserts it.
- To lens 2 (claims): `synthetic.py`'s module docstring lists "four data substrates", and the module
  also serves (v), §6.8.5's emitter and the integer form.
- Outside the surface: `tests/audit/test_appendix_a.py`'s docstring says 72 rows, and Appendix A
  has 105; `check_section_scope` cannot see row growth inside a reconciled section.

### Lens 2 — claims (at `0f6b480`)

**Eight findings and six past the cap: 1 E2, 1 E4, 12 E5; no E1. One owner decision** (a dated
note in amendment 2026-10-30). I re-ran each before adopting it: the runtime import of the unlisted
script (C1), the chi-square floored and rounded on the same draws (C2), the median rule at a
non-positive quartile (C3), the anchor's absence after importing `gcpsig.controls` (C4), the step
SE at n = 400 (C5), `MeanShiftGenerator` at 7.08, 14.14 and 14.15 (C6), the module's importers (C7),
`clean._build_day_table`'s full grid (C8), and generator (v)'s spectrum at N = 4, 5, 30 and 31. No
finding reaches a recorded verdict or number. Two are lens 1's own sentences (C1, C5).

| # | finding | class | disposition |
|---|---|---|---|
| C1 | lens 1's K1: "a script not on the list is quarantined" was false. `study1_phase4_combined_power.py` imports the listed `study1_phase4_combined_design.py` by module name after putting `scripts/` on `sys.path`, and loads the anchor at runtime; the walk followed `gcpsig` imports only. `_reaches_anchor`'s docstring still gave the old rule | `E2 · record · actual` + `verdict · latent` [M] | the walk follows a script's imports of other scripts; the script is listed (30); the docstring states the amended rule. **Owner:** amendment 2026-10-30's "29" gets a dated note. 3 mutants killed |
| C2 | "generator (ii)'s Gaussian draws, rounded, still fail" the exact-binomial check: rounded, they pass (p = 0.42); the test floored them, and the floor's half-unit mean shift is what failed | `E4 · record · actual` [M] | the power control is a broken shared-coin draw at the null's mean and support (variance 5 % wide, p ≈ 3e-44); the docstring says a rounded Gaussian passes at this n. Its mutant, the draw made binomial, fails the test |
| C3 | `median_relative_se` "returns `inf` for a non-positive … quartile": it reads one, rightly (an unbiased MMD² median's lower quartile can be ≤ 0) | `E5 · record · actual` [M] | docstring corrected, with a pin; the code tightened to the old text fails it |
| C4 | the quarantine test said importing a `controls` submodule loads the anchor through the package's re-exports: lazy since `e404ddb` (2026-08-04), it loads none | `E5 · record · actual` [M] | docstring corrected |
| C5 | lens 1's K5 note: two single-rate SEs at n = 400 are "one SE of a step"; they are √2 ≈ 1.41 | `E5 · record · actual` [M] | both sentences corrected |
| C6 | `MeanShiftGenerator` "allows `|delta_sigma|` up to roughly 7.07": 100/√50 ≈ 14.14, as its own refusal says | `E5 · record · actual` [M] | corrected |
| C7 | `synthetic.py` named "four data substrates" of four controls; it also serves §6.8.5's plant, emitter, overlays and offline mask, and §6.8.6's control (lens 1's hand-off) | `E5 · record · actual` [M] | module docstring corrected |
| C8 | the emitter's `offline` rows "are omitted … as a real outage omits them": the cleaned archive keeps an outage as NaN rows, counted in `null_trials` | `E5 · record · latent` [M] | corrected; the Phase-4 path reads neither `coverage` nor `roster_egg_ids` |

**Past the cap, verified and fixed:** generator (v)'s "identical" spectrum and −ρ/(N−1) hold at
even N only (at N = 5, λ_max 1.90 against 2.20, mean −0.060 against −0.075); a test's SE comment gave
the n = 50,000 value at n = 500,000 (5.0e-5, so its tolerance is 20σ); "1 to ~24 decimals" is about
12; a comment had the refusal order of `replicates_for_step_allowance` backwards; `ks_uniformity_test`
gave §6.8.1's acceptance rule without the Type-I conjunct (amendment 2026-09-26, seventh entry); and
the emitter's "one row per second per egg" omits `offline`. Four test names that claim more than they
assert are left to the vacuity lens.

**What lens 1 got wrong, found here.** C1 is K1's fix one step out: it widened the roots and left
the edge type the owed real-data driver is likeliest to use, an import of a calibration script. The
amendment written that morning carried its count. C5 is my own sentence in K5's note.

### Lens 3 — invariants (at `75f7866`)

**Seven findings and five past the cap: 7 E3, no E1 of the lens's own. One owner decision** (I1's
scope; a second dated note in amendment 2026-10-30). About 180 degenerate inputs were run. I
re-ran every finding: the inline Python of the PBS jobs through the test's own resolver (I1), an
int8 mask and fractional egg ids through `emit` (I2), a one-column plant (I3), the composed rule at
α = 0 (I4), ρ_w at ∞, NaN, 2.5 eggs and a negative Z₀ (I5), a bad draw in an offline cell (I6), the
generators at ∞ (I7), and the median rule's cells. No finding reaches a recorded verdict or number:
the recorded runs pass bool masks, integer eggs, plants of the right shape, α = 0.05 behind the
uniformity runner's guard, and ρ_w at (30, 900).

| # | finding | class | disposition |
|---|---|---|---|
| I1 | the quarantine walk read `.py` files only, resolved a script's plain-name import against its own directory only, and missed `from scripts import x`; four calibration PBS jobs reach the anchor through inline Python (`python -c`, heredocs), unlisted, with the test green | `E3 · record · actual` + `verdict · latent` [M] | **owner: a job file's inline Python counts.** `.pbs` and `.sh` files are walked by pattern; a plain name resolves to its sibling or, failing that, every file of that name under `scripts/`; `scripts.<…>` names, `from` forms included, resolve. 34 listed (the fourth job, `study1_phase4_maxt_m2.pbs`, imports `study1_phase4_combined_design` inline). A scratch-tree test drives each form through the walk; 5 mutants killed |
| I2 | `PseudoArchiveEmitter` checked its mask's shape but not its dtype (an int8 mask's `~` is −1/−2, read as row indices: every row at 23:59:59), and took fractional egg ids into an int32 column | `E3 · none · latent` [M] | a non-bool mask and a non-integer, bool or over-int32 egg id are refused at construction |
| I3 | an overlay plant's shape was never checked, the base generator's was; a `(n, 1)` plant broadcast to every egg, ρ = 1 | `E3 · none · latent` [M] | the base generator's check, for every plant |
| I4 | `ks_uniformity_test` took α ≤ 0, at which every vector passes, and the composed §6.8.1/§6.8.2 rule passed with it; the uniformity runner guarded α, the era check did not | `E3 · none · latent` [M] | α outside (0, 1] is refused, tested through `null_stream_rule`. The lens proposed (0, 1); an existing test reads α = 1, which fails every vector and so is safe |
| I5 | `rho_window_equivalent` returned 0.0 (the null) at an infinite duration or egg count, NaN at a NaN, and read 2.5 eggs and a negative Z₀; `bracket_grid` returned eleven points, nine NaN | `E3 · none · latent` [M] | an integer N ≥ 2 and a finite positive duration and Z₀ are required |
| I6 | lens 1's K7 refusal read every cell before the offline cells were dropped, so a bad draw in a cell the record never writes refused the day | `E3 · none · latent` [M] | the check reads the cells written |
| I7 | `VarianceInflationGenerator` and `SharedVolatilityGenerator` accepted ∞ and drew ±inf and NaN, against `TrialSumGenerator`'s "Always finite" | `E3 · none · latent` [M] | ∞ refused. **Declined in part:** the lens said `MeanShiftGenerator` refuses its own bound at 10√2's float, 14.142135623730951. That float's square exceeds 200 in exact arithmetic, so it lies past the bound, and the existing test pins that refusal by design |

**Past the cap:** fixed, `median_relative_se` read a median outside its own quartiles (type-7
quartiles always bracket it) and a non-finite n, n = ∞ as a perfect 0.0; both now return ∞, pinned. The lock-in gate's 5 % edge test built its §9.2 edge with the median above q3 (1.0 against 0.761), so it failed; the edge is rebuilt inside its quartiles at the same exact 5 % (q1 0.5, q3 1.2610917482059234), and `<=` → `<` at the gate's three sites still fails it. Every recorded median lies inside its IQR.
Left, each unreachable from a producer: `replicates_for_cut(1/3)` is 201 against `(2/3)`'s 200 (every
production cut is a short decimal), `monotone_within` reads an empty curve as monotone (every caller
refuses one first), `lattice_counts` takes powers outside [0, 1], and `SecondOverlay` re-reads the
caller's mapping at emit time. Handed on by the lens, outside the surface: `power_sweep`'s magnitude-0
point is the integer null while its other points are Gaussian, and its 32-bit per-path seeds.

**What earlier lenses got wrong, found here.** I1 is K1 one step further out than C1, and I6 is
K7's guard read at a different stage from the record it protects. Of this chunk's three walks of
the quarantine, each lens found the edge type the one before had not followed.

**What I got wrong while fixing.** I first moved `MeanShiftGenerator`'s check onto the summed rate,
as the lens proposed; the existing test failed, and it was right (above). I also first refused α = 1.
