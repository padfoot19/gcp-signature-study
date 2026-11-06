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

### Lens 4 — seams (at `846bec0`)

**Two findings and two past the cap: 1 E4, 1 E3, no E1, no owner decision.** D3 quarantines every
module outside the calibration code, so S1's fix brings the test up to the rule as written, and the
34-script count does not move. The lens was asked first whether lens 1's and lens 3's refusals
reject anything a producer passes or a recorded verdict holds. It enumerated the call sites (all
25 of ρ_w's and the grid's pass an integer N, a `Final[int]`, an argparse `type=int` or
`int(config_echo["n_eggs"])`). It ran the new checks against the producers' own constructions and
re-ran the consuming tests: none does. The recorded 2026-08-24 threshold, 2.5866e-4, lies inside
its quartiles [1.755e-4, 3.566e-4], and a randomized 200,000-draw probe of the two quartile methods
behind the recorded medians (`np.percentile`, `statistics.quantiles` inclusive) found no median
outside its IQR. I re-ran both findings: the lens's notebook probe against the test's own
functions (S1), and the colliding geometry and 200,000 random ones (S2).

| # | finding | class | disposition |
|---|---|---|---|
| S1 | the quarantine's roots were still named directories, `src/gcpsig/` and `scripts/`, and a script import was followed only from a file under `scripts/`; the 20 notebooks under `notebooks/`, eight of which put `scripts/` on `sys.path` and import a script by name, were never walked, and a notebook importing a listed calibration script passed. The registry statement had narrowed D3 to the two directories | `E4 · record · latent` [M] | the roots are found by walking the project: every `.py`, job file and `.ipynb` outside the top-level `tests/`, `data/`, `results/` and hidden directories, so a directory added later is walked, and a script import is followed from any root. 405 roots, the tracked count (208 + 177 + 20). No notebook reaches the anchor. A scratch-tree test pins the roots and each new edge; 11 mutants killed |
| S2 | `bracket_grid` kept the earlier of two points within 1e-9, so a log point just below an anchor displaced it. At N = 30, T_w = 1804.77 s, ρ_w is gone, and both consumers look it up at 1e-12 (`BracketCurveResult.power_at`, the gate's `_power_at_rho_w`): a curve over the producer's own grid has no point at ρ_w | `E3 · none · unreachable` [M] | an anchor displaces the log point. Every production call is at (30, 900), and 200,000 random geometries never collide; the grid's log-space symmetry builds one collision per anchor, which the test uses. 3 mutants killed. The test that called the dedup branch dead after a 600-geometry search has a dated note |

**Past the cap, left:** `synthetic` re-exports `TRIAL_THEORETICAL_MEAN` and `_VARIANCE` only
implicitly, and two scripts import them from it (`none · latent`; the scripts gate's import check
would catch a removal). The static walk sees a lazy re-export only through its `__init__`'s
`TYPE_CHECKING` mirror, which nothing pins: `gcpsig.audit`'s lacks two module edges, harmless for
D3, since both targets are roots and the `controls` mirrors are complete (`none · latent`).

**Handed on.** To chunk 3 (`__init__.py`): the lazy roster re-exports four of the eight generators
and none of `SharedCoinInterEggGenerator`, `SecondOverlay` or the resolution rules, under
"Substrate (generators + primitives) lives here today", and the `TYPE_CHECKING` mirror above.
Outside the surface, for a Study-2 or acquisition round: `LEAP_SECOND_DATES` is scoped to Study 1's
span and lacks 2016-12-31, which lies inside Study 2's (2015-02-19 → 2026-04-03), whose provider
reads `clean_archive` output; a `23:59:60` row on an unlisted date raises in `parse.py`, and a
repeated epoch fails the monotonicity check. Unreachable while the archive host is down. And to the
closed `controls/runners/`: the Phase-5 floor's median rule is handed the replicate count as n,
while the median is over the non-None joint MMD² values; equal today, since every replicate of a
with-Phase-5 run sets `p5_joint_mmd`.

**What earlier lenses got wrong, found here.** S1 is K1 a fourth step out. K1, C1 and I1 each added
the next place or edge the walk had not followed, and the roots stayed a list of places; this fix
walks the project instead, so a directory nobody named is walked. S2 overturns a test docstring
that declared the dedup branch unreachable from a search; the coincidence can be built.

**What I got wrong while fixing.** My first S1 fix put the new root list inline in the live test,
where reverting it to `src/gcpsig/` failed nothing, since no notebook reaches the anchor today. The
list moved into `_quarantined_roots`, which the scratch-tree test checks.

### Lens 5 — reuse (at `9e36655`)

**Four findings and one past the cap: 2 E4, 2 E3, no E1, no owner decision.** The lens traced 30
candidate duplications, and four cleared its cost bar. The round's two preconditions did not:
`_TRIAL_THEORETICAL_STD` is `math.sqrt` of the one `_gcp_format` variance in both modules, and the
two `power_curve`s share a name, not an estimator. The type-7 quartiles the gate reads
(`statistics.quantiles`, inclusive) and the producers' (`np.percentile`) are bit-identical at odd
n and differ by ULPs at even n, and no tied construction puts a median outside its IQR (0 of
3,996), so lens 3's refusal is safe. I re-ran all four: R1's three scratch offenders through the
Study 1 walk, R2's relative-import count per tree, R3's two readers on 0.45 − 1e-9 at n = 400,
and R4's literal beside the anchor.

| # | finding | class | disposition |
|---|---|---|---|
| R1 | §3.2's registry walk stops at `enrichment.py` so that the package's re-exports pass, and so passed every chain through it: a scan-stack module importing the unblinder, directly or by `from gcpsig.anomaly import …`, would read event labels with all four blinding tests green. Its roots were a non-recursive glob, so a subpackage was walked by nothing. Study 2's copy has barred the first route since 2026-08-12, and the quarantine had just closed the second | `E4 · record · latent` + `verdict · latent` [M] | a fourth guard bars every module but `enrichment.py` and the package's `__init__.py` from reaching `enrichment.py` by any chain; the roots are recursive; a scratch-package test drives each route through both walks, a two-hop chain and a subpackage among them. None reaches it at HEAD. 6 mutants killed, the one-hop walk the lens handed to a vacuity pass among them. Registry note widened |
| R2 | both Study 1 walks drop relative imports, on the premise "`src/gcpsig` uses absolute imports exclusively", which nothing enforced; Study 2's walk resolves them | `E4 · none · latent` [M] | the premise is enforced: ruff's TID252, `ban-relative-imports = "all"`, under `src/` and `scripts/` (`tests/` exempt, where 30 files use them). Both trees pass; a probe in each is flagged. Both docstrings now cite the rule |
| R3 | `power_sweep._harness_informative` read counts at `abs_tol=1e-6`, the tolerance `lattice_counts` had replaced three days before it landed, in a file importing `lattice_counts`; one §6.8(v) curve's powers were counts to it and off-lattice to the monotone rule | `E3 · none · unreachable` [M] | it reads its counts through `lattice_counts`. Every producer's powers are exact k/n. 2 mutants killed |
| R4 | `scripts/study1_level_locus_parity.py`, the basis of §7.6's rebuild, re-typed `Z0 = 0.334` beside its import of the anchor; its two GCP-scale pushes are the runner's port, which reads `GCP_ANCHOR_Z0`. An amendment of Z₀ would have moved the runner's pushes and ρ_w and not the script's (+11 % at Z₀ = 0.30) | `E3 · record · latent` [M] | `Z0` is the anchor's (equal to the old literal bit for bit, so the dated record does not move); a test re-imports the script under a patched Z₀. **Narrowed:** the lens proposed importing the runner's two helpers too; that would size the pushes off the runner's geometry while the rest of the script reads its own `T_WINDOW`, so the script keeps them |

**Past the cap, left:** `ks_uniformity_test`'s default α = 0.05 is a third copy of §6.8.1's,
beside `uniformity.DEFAULT_KS_ALPHA`; the era check uses the default, and nothing reads the stored
`.passed` (`none · latent`; `calibration_utils` cannot import `uniformity` without a cycle).

**Handed on.** To this chunk's linear lens: `test_anchor_quarantine.py` says it "mirrors" the §3.2
test, and D3 calls the two "of the same kind"; they now share R1's rules but not their roots, which
differ by design. `docs/phase4_diagnostics.md:955` calls chains through `enrichment` intentional
without excluding the scan stack (a dated record; R1's guard is what now excludes it). To chunk 3's
invariants lens: `genuineness_control.py:120` z-scores inline as `(x − 100)/√50` rather than through
`transforms.z_score`; the values are equal, the NaN handling is not (`z_score` imputes 0).

**What earlier lenses got wrong, found here.** R1 is the quarantine's pattern in the file the
quarantine says it mirrors: four widenings of one walk the same day, and none reached its sibling.
R3 is a fix of 2026-09-25 that reached one of two readers of the same counts.

### Lens 6 — conformance (at `71d17b8`)

**Three findings: 3 E5, no E1, all three decided by the owner** (amendment 2026-10-30, second
entry). Every check of the code against its method came out conformant; each finding is the
binding text describing its own cited source wrongly. The lens worked from the two in-hand PDFs,
whose SHA-256 hashes match `bancel_anchor_provenance.md` §1. I re-extracted them, found every
quoted passage verbatim on the page given, and re-ran its numbers: Test 3's ratio and Z, the
event-Z quadrature for three forms of ρ_w at N = 30 and 65, the cross-check at both ξ₀ values, and
its generator and replicate-rule scripts, figure for figure.

| # | finding | class | disposition |
|---|---|---|---|
| F1 | §6.8.7 read Bancel's field model as a correlation "sustained and uniform" over the registered period. Bancel says it "allows for local fluctuations" about a constant average (p. 12), and his Test 3 measures them: the lag-1 autocorrelation of the pair correlations is 2.1×10⁻⁵ (Z = 3.02; 2.22 on the post-2006 data he retains, the lag chosen post hoc), persisting about 10 minutes (pp. 13–14), about 11,600 ξ₀². Every generator draws its seconds independently, so for each the statistic is ρ², and every power figure is measured on injections uniform in time. Nothing in the repository mentioned Test 3 | `E5 · record · actual` + `verdict · latent` [V] source, [M] generators | **owner: disclose, measure before lock-in, no gate.** §6.8.7 gives Bancel's description and Test 3's figures with his caveat; the disclosure says power against bursts is unmeasured in either direction; D3(b) names the condition. Registered `s1-burst-shape-power-disclosure` (absent); added to the lock-in reminders. Provenance §4.7 quotes Test 3 and §5 item 12 verifies it. A test pins that generator (ii)'s two forms carry no persistence (each killed by a factor held two seconds) |
| F2 | §6.8.7 called Bancel's Z = ξ·√(T·N(N−1)/2) "exact" and the code's (N−1) form a convention within 2% of it. Bancel's is exact for his pair-product statistic; Z₀ is the GCP's event Z, the normal score of the network-variance χ², under which the code's ρ_w gives E[Z] = 0.3322 (−0.5%) at N = 30 and 65 and Bancel's form −2.2% and −1.3%. The ρ_w test transcribed the formula | `E5 · record · actual` [M]; the pin gap `E4 · none · latent` | **owner: reworded, dated note.** The sentence names each relation's statistic and the measured differences; `anchor.py` says the same. A quadrature test pins E[Z] at ρ_w to Z₀ within 1% at both N, and Bancel's, the N and the √T forms each fail it |
| F3 | §6.8.7, the 2026-07-10 entry and the provenance record paired "ξ₀ = 0.000043 = 4.26×10⁻⁵ alongside Z₀ = 0.334" as one set's values. Z₀ = 0.334 is the formal result on 439 events; 4.26×10⁻⁵ is the reduced 381-event set's, paired on p. 11 with Z₀ = 0.33; Table 1's 0.000042 is the 356 standard-analysis events'. The k-free cross-check's 0.330 holds for p. 8's 0.000043; 4.26×10⁻⁵ gives 0.327 | `E5 · record · actual` [V] | **owner: name the sets, keep the values.** Each value names its set and page in §6.8.7, the provenance record (§4.6, §5 items 7 and 9) and `anchor.py`; the 2026-07-10 cross-check carries a dated note. No value or verdict moves: ρ_w would change +1.8% to −1.2% and stay above ρ\* = 4.11×10⁻⁴ |

Twelve rows went into `docs/test_provenance_audit.md` §12.1: ρ_w under the event Z, the
anchor values against the sources, the field reading against Test 3 (marked not conformant as
described), `bracket_grid`, generators (i)–(v) with both forms of (ii), the replicate counts and
step allowance, and the monotone rule. Each names the alternative reading it was separated from.

**Past the cap, left:** a power curve flat at ½ over 11 points fails the monotone rule 20% of the
time, against 0.021 per step; no recorded curve is flat mid-range (`E3 · none · unreachable`).
`PowerCurveResult.power_at`'s absolute 1e-9 would merge ρ = 0 and 1e-9, with no production caller.
Not checkable from what is in hand: `TemporalCorrelationGenerator`'s "Pitt–Walker thinning"
attribution, and the equation images (text extraction only).

**Handed on.** To whoever next reads §7.6 or §7.8-A1/A5: Test 3 is fourth-order, and §7.6's
"1-second timescale their blocking analysis localises it to" rests on Bancel & Nelson's Fig. 5,
which is second-order. To `event_set_calibration`'s next round: generator (v)'s Gaussian marginal
against Test A is unmeasured, as the 2026-09-28 diagnostic says itself. To chunk 2: the A_W unit,
0.334·√(2/900) = (N−1)ρ_w, checked here for arithmetic only.

**What earlier work got wrong, found here.** All three are in text written on 2026-07-10 with the
anchor amendment and verified then against the same sources (provenance §5, "no substantive
discrepancy"). That check read the extracts it had chosen to quote; Test 3 and the 381-event
sentence were on pages it did not extract.

### Lens 7 — vacuity (at `6c8dfaf`, after the surface's campaign)

**Eight findings, all `E4`, no E1, no owner decision. All fixed.** The lens read all 188 tests of the four files and examined about 368 assertion and `pytest.raises` lines. It ran 48 perturbations in a scratch copy, plus 2 runs that checked its runner. It flagged 19 candidates and retracted 11 of them when their perturbation failed the test. I re-ran each of the eight before adopting it: an unmutated control, then the perturbation, each passing. Each fix then failed under its perturbation, 11 checks, and passes clean. Four of the eight are the four "names that claim more than they assert" that lens 2 left here unnamed: V3, V4, V5 and V6.

| # | finding | class | disposition |
|---|---|---|---|
| V1 | `test_generator_shape_mismatch_caught`: the half-day draw also meets the day table's check, which raises `ValueError` and says "shape" too. All 233 tests in the file passed with the emitter's check deleted. That deletion has a cost: beside an overlay, `np.where` broadcasts a one-column draw to every egg, a ρ = 1 injection written into a null archive without error | `E4 · none · unreachable` [M] | the test draws one column beside an overlay, so only the emitter's check can refuse it. With the check deleted: `DID NOT RAISE` |
| V2 | `test_a_day_table_of_the_wrong_shape_is_refused[shape1]`: with `present=None`, pandas refuses a wrong egg count with the same `ValueError`, so the case passed with the guard off | `E4 · none · unreachable` [M] | a `present` mask is given, so without the check the mask's indexing raises `IndexError`. Each half of the guard now fails its own case |
| V3 | `test_reproducibility_same_seed_byte_identical` compared the trial sums only. Rewriting `egg_id` in one archive passed | `E4 · none · latent` [M] | byte equality of the parquet and its sidecar, measured identical. Rewriting `egg_id` or the sidecar fails it |
| V4 | `test_the_arm_clips_about_a_fifth_of_a_second_a_replicate` retyped −1/(N − 1) and read only σ from the source. Halving the arm's bound passed | `E4 · record · latent` [M] | the distance is read off the arm's `_bounds` and σ. Halving the bound fails it (2.50σ) |
| V5 | generator (v)'s `test_invalid_shape_raises` called generator (ii) | `E4 · none · latent` [M] | it calls (v). Dropping (v)'s shape check fails it |
| V6 | `test_arm_u_is_the_uniform_curve_s_own_kind` read a dict's keys. Pointing the uniform kind at (v), or at a half-window burst, passed | `E4 · none · latent` [M] | the kind is drawn through `_generate_window_trial_sums` at each window's seed, against generator (ii) and against arm U, a burst the whole window long (line 446's "bit for bit"). Both re-pointings fail it |
| V7 | `test_spectral_identity_with_inter_egg` at 10 % of λ was about 32 SE wide, and the odd-N spectrum, ρ lower, sat inside it at both cases | `E4 · none · latent` [M] | 5 SE, `5·λ·√(2/200,000)`. Shifting λ by ρ fails both |
| V8 | `test_documented_conversion_for_delta_0_1` at 1e-3 was 28 % of the 3.5e-3 effect, so a 25 % error in the conversion passed | `E4 · none · latent` [M] | 2.5e-4, 5 SE. The 25 % error fails it |

**Past the cap, fixed (text):** a comment called uniform p-values "borderline"; a monotone test's docstring gave the floating-point comparison for a pair that n = 400 decides on counts; and the quarantine walk did not say that no `.ipynb` is in the tree, so its notebook branch is shown working only on a scratch fixture (§2.8).

**Left, record only:**
- a range check 100σ from its bound;
- two "no partial file" asserts after refusals that fire before any writer exists (the partial-file rule has its own test);
- an identity check on a stored field;
- an unresolvable `gcpsig.*` name skipped by the quarantine walk, by design;
- a literal-only bound beside the `approx` that carries it;
- a 2-SD variance margin at ρ = 0.9, which another seed could break, a margin rather than vacuity;
- "cheapest φ" transcribed, not derived.

**Retracted by the lens, 11:**
- **The empty-shape refusals.** Two of their stand-in guards had siblings that pinned the call site, and a burst-fit guard that numpy's own `ValueError` duplicates leaves no fixture to separate the two.
- **φσ² = Test 3's lag-1.** It reduces to an identity, but it pins how σ is derived.
- **Both anchor-collision preconditions** constrain their fixtures.
- **ρ_w's Z₀ at 1 %** resolves Bancel 2015's other form.
- **The shared-volatility centring tolerance** resolves a 1/16 slip.
- **The plant-shape refusal** reaches its guard.
- **The two quarantine walks** fail on real files in the tree, not only on fixtures. Among them: a notebook importing a calibration script, a module reaching the anchor through `alternatives/timing_archive.py`, an unlisted `.pbs` with a multi-line `-c` block, a `.sh` heredoc, and a listed entry removed.

**What the campaign could not have found.** V1, V2, V5 and V6 are refusal or dispatch tests whose code a mutant could break, but the harness has no operator that deletes an `if …: raise` guard, and V6's dispatch is a `power_sweep.py` line the campaign did not mutate, since it took only the lines this round added there. V3, V4, V7 and V8 are defects in the tests' own arithmetic and fixtures, which no source mutant reaches.

### Lens 8 — line by line, pass A: the source (at `3afb3e8`)

The chunk had grown to 4,788 lines with the campaign's and lens 7's tests, so the linear lens takes two passes, as chunk 2's plan does. Pass A read all 1,931 source lines top to bottom. It treated as new `1ab1093`, the burst measurement's generators, which landed after lenses 1–6 and had had no line-by-line reading, along with each earlier lens's fix.

**Three findings, all stake `none`, no E1, no binding text changed.** The new generators are correct at the registered geometry: their recursion, covariance, optimum φ, placement and pairing were re-derived, and no reported number moves. The lens also read all 82 adjudication rows for these files against their lines, executing nine of the reasons, and found none false. I re-ran each finding before adopting it.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | the fluctuation arm "leaves Z₀ unchanged in expectation", but its clip at −1/(N − 1) raises the mean by σ[φ(d) − d·Φ̄(d)]. That is 6×10⁻¹⁰ at 30 eggs (d = 4.9), and 4 % and 13 % of ρ_w at 57 and 65 eggs, each at its own ρ_w; at the grid's floor ξ₀/3 it is about ρ and 2.5ρ. The generator accepts those egg counts, and its docstring points readers up to 57. Closed form and 400-window means agree | `E4 · none · actual` [M] | the docstring gives the shift and where it binds. No refusal is added: the one consumer fixes N = 30, and a cut on clip probability would be a new rule. **For the owner, no edit asked:** amendment 2026-10-30 (third entry)'s "holds the per-window Z₀ in expectation" describes the unclipped process and holds for the measurement at 30 eggs; with this construction it does not extend to the "30 to 65 eggs" its variance sentence spans |
| L2 | `1ab1093` left three descriptions stale: K7's comment counts "five" unclipped Gaussian generators, and there are now seven; the module docstring lists neither new generator; and two `:data:` references name constants that live in `power_sweep.py` | `E4 · none · actual` [M] | the comment gives no count, the module docstring names both arms, and both references are qualified |
| L3 | `lattice_counts` documents `None` for powers that are not `k/n`, but it raised `ValueError` on NaN and `OverflowError` on ∞. Returning `None` would have been worse: `_independent_tied` would fall back to its float form, where NaN compares as not tied | `E3 · none · unreachable` [M] | it refuses a non-finite power with `ValueError`, documented. A test drives it through `lattice_counts`, the §9.1 tie band and the dead-harness rule, and checks that the monotone rule still reads it as not monotone. With the guard deleted the infinite cases fail; with it returning `None`, every case fails through the tie band |

**Cut list, left:**
- the burst generator's "bit for bit" at `burst_seconds == n_seconds` computes (ρ·n)/b, which differs from ρ in the last bit at 1 of the 11 grid points. No float32 output difference was found, and arm U runs as generator (ii) itself;
- a float `burst_seconds` passes construction and raises `TypeError` at draw time (unreachable, loud);
- `emit`'s Raises section omits three refusals that the class notes state;
- one long line;
- `median_relative_se` is 0 at a zero IQR, which is correct for a median on an atom;
- two adjudication reasons are vacuously true, since `power_curve` has no production caller;
- `T_w_seconds = True` reads as 1 s;
- the burst generator accepts one egg where the fluctuation arm cannot.

**Should have belonged to:** L1 and L3 to the invariants lens, L2 to the claims lens. `1ab1093` postdates both, so neither had the chance.

### Lens 8 — line by line, pass B: the tests (at `6283b3b`)

Pass B read the chunk's 2,872 test lines top to bottom, together with the source they check, all of `tests/anomaly/test_blinding_boundary.py`, and the parts of `power_sweep.py` and `uniformity.py` the tests call. It treated these as new: `1ab1093`'s burst tests, `6c8dfaf`'s survivor tests, lens 7's rewrites, `6283b3b`'s test, and the quarantine's rewrites through lenses 1–5. All demonstrations ran in-process against the real modules.

**Eight findings and one question for the owner. No E1 of the lens's own, and no reported number moves.** The two highest are in the quarantine walk, each one step past an earlier lens's fix. I re-ran each finding before adopting it. Each code fix fails when reverted at its call site, 5 checks; the other five are text. The real-tree quarantine tests pass both with and without L1 and L2, since no file in the tree uses either route today.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | the quarantine reads job files and notebooks by a pattern whose names group took only `(` or `[\w ,]`, so `from M import *`, and `import(` with no space, dropped the whole match, the module included. In a `.pbs`, `.sh` or `.ipynb` an ordinary static import of the anchor passed both quarantine tests. That is I1's pattern (lens 3), one form further out | `E4 · record · latent` [M] | the pattern takes `*` and an unspaced `(`. The scratch-tree test gains a job's `import *` and an unspaced `import(`; reverting the pattern, or only its `*`, fails it |
| L2 | the walk followed dotted names under `scripts.` only, so a root importing a test helper that imports the anchor passed. `scripts/study2_translation_a_serial_fixture.py` already imports a test `conftest`, and 10 test modules import the anchor. `src.gcpsig.…` resolved from the root and was not read at all. S1 (lens 4) found the walk's roots, but its targets were still named | `E4 · record · latent` [M] | a dotted name whose head is a top-level project directory is followed to its file, and `src.gcpsig.…` is read as `gcpsig.…`. The scratch test gains both routes; each revert fails it. In the real tree the serial-fixture script is now followed into its `conftest`, which reaches nothing |
| L3a | the module docstring said the guard "mirrors" the §3.2 blinding test, and its scope paragraph said "(same as the blinding boundary) … (AST)". The method is shared (the same AST walk, a byte-identical resolver, the same relative-import premise), but the structure is not (an allow-list from project-wide roots, no stop node, three file types read by pattern). The "(AST)" sentence was false of the pattern branch | `E4 · record · actual` [M] | both sentences rewritten to say what is shared and what is not, the pattern branch named with its over-reads. §7.8-D3's "of the same kind" stays accurate; no binding edit |
| L3b | **for the owner:** §7.8-D3 says "no module outside the calibration code imports them, directly or transitively", and defines that code with no carve-out for `tests/`. 10 test modules import the anchor, and the walk exempts `tests/` from its roots by design | `E5 · record · actual` [V] | **owner, 2026-11-05: the sentence names the tests** (amendment 2026-11-05), with a dated note; the registry entry follows. L2's routes are what keep a test helper off the inference path |
| L4 | `test_synthetic_injection_acceptance_shape` said "Mimic §6.8.3: δ ∈ {0.01, …, 0.5} … power(0.5) ≥ 0.80". §6.8.3 reads generator (ii)'s set-level power at ρ_w, and that δ grid is in neither binding document. K5 (lens 1) had corrected the source, not this comment | `E4 · record · actual` [M] | the comment calls it a synthetic acceptance shape and says what §6.8.3's rule is |
| L5 | the burst test's docstring said "the marginal stays the null's on and off the burst", but its assertion pooled all 900 seconds. A draw at 1.29 on the burst and 0.85 off it passed | `E4 · none · actual` [M] | the on- and off-burst variances are asserted apart, at about 5 SE each. The skewed draw, applied as a source mutation, passes the old test and fails the new one |
| L6 | the rate-bound test's docstring said "one ulp past it, `p` leaves the simplex", while the comment below said the sum rounds that ulp away. On the `+` side, `p` is exactly 1.0 there | `E4 · none · actual` [M] | the docstring says the offset leaves [−0.5, 0.5] and is refused on both sides |
| L7 | "Seven returned an empty array without it" matched no count: 8 of the 11 return an empty array at both shapes, and 3 fail at `(0, 4)` with an unrelated error | `E4 · none · actual` [M] | the count corrected, from a re-run with the check disabled |
| L8 | the bracket-grid dedup test cited `anchor.py:116`, now a docstring underline (the filter is at `:130`), and said its mutants are "none … killable" in the present tense. Two tests now build the coincidence | `E4 · none · actual` [M] | the line corrected, and the claim dated |

**Cut list, left:**
- a "p ≈ 0.4, never below 0.05" comment on the rounded-Gaussian check (2 of 20 seeds fall below; no assertion rests on it);
- the sign-vector test's "dominated by lᵢ·Σlⱼ", which measures 1 − lᵢ²;
- a `rho_path(50, 2).min() >= -1.0` that the clip makes certain;
- a "Sort by timestamp" comment with no sort;
- a test name that predates its z₀ = 0 case;
- "every oracle below is arithmetic on the counts", over three tests that take other paths;
- the L3 test's NaN cases, which predate its guard (a regression pin);
- a `len(parts) >= 1` that is always true, copied from the blinding resolver;
- "re-exported by" for a function defined in the anchor module.

**Should have belonged to:** L1 to the invariants lens (I1 wrote the pattern), L2 to the seams lens (S1's resolver boundary), L3a to claims or reuse, L4 to claims (K5's neighbour) and L5 to vacuity.

**Chunk 1 is done:** all eight lenses ran, the surface's campaign is adjudicated, and the owner decided L3b.

## 2. Chunk 2: the Phase-4 library (3,715 lines)

Opened 2026-10-30 at `d664ca4`; the opening, the list of the six definitions neither earlier round
read, and the preconditions are in `docs/review_process.md`. Roster: commitments, claims and
invariants, then, after the surface's mutation campaign, vacuity and linear; the six unread
definitions get the seams, reuse and conformance questions in lenses 1–3's briefs.

### Lens 1 — commitments (at `d9648fe`)

**Six findings: 1 E1, 1 E2, 1 E4, 3 E5. Three owner decisions** (K1, K2, K4; amendment
2026-10-30, fourth entry, for the two binding-text ones). None moves a recorded number or verdict
value. The lens walked §6.8 item 5, §6.6, §5.1, §6.8.7, §11 and Appendix A's Phase-4 rows from the
protocol side, with every amendment that names these modules. I re-ran each: the binding text's
silence on the shapes and the lens's six shape changes against the provenance test (K1), the
records' stream keys and the gate's row through `run_task` (K2), the registry's symbols (K3), A_W
against 29·ρ_w(30) and 64·ρ_w(65) (K4), the three stale texts (K5), and the function's callers (K6).

| # | finding | class | disposition |
|---|---|---|---|
| K1 | (a-ii)'s six single structures had their size registered, 1× A_W, but not their shape: weekly (weekend +1, weekday −0.4), diurnal (a cosine peaking at 00:00 UTC), seasonal (peaks at days 355 and 80 over 365.25 days), New Year (29 Dec – 4 Jan), era (one standard normal per calendar year). Each lived only in `phase4_fields`; the 2026-10-07 record said "nothing in the protocol fixes the shape"; all six probed shape changes passed the provenance test. The era arm sits nearest its line (98 of 9,900 against 133) | `E1 · record · actual` [M] | **owner: registered as built.** §6.8 item 5 and Appendix A's sizes row state each shape. The provenance test pins them against the adoption measurement's builders by AST, and `TestStructureShapes`, already through `structure_covariates`, now cites them as its oracle and checks a whole week. 8 shape mutants killed, one (a phase shift inside the diurnal window mean) by the value oracle only |
| K2 | §11 says a control's verdict echoes the fresh streams it draws and the gate audits them; only §6.8.5's Type-I arms were. The kNN archives (40–46), response archives (60–62), placements (30–33), recall plant (34) and real-scan archives (70) were fixed and disjoint but neither echoed nor audited, and only Type-I records stated a stream; the registry called the rule implemented | `E2 · record · actual` + `verdict · latent` [M] | **owner: echo and audit all.** Every record states its stream; `compose` refuses one off its table, and one stating none unless computed at the 2026-10-16 re-run's stage-1 commit `95acd4d` (this named the 2026-10-07 run until lens 2, C2), whose tables are the registered ones (read from the commit; every stream id is unchanged since introduced). `check_scan_emissions` refuses an emission whose seed is not its replicate's on stream 70. The verdict echoes every composed part's streams and the gate audits them for the parts recorded. 9 mutants killed. **The recorded 2026-10-21 verdict now fails the gate until re-composed from its 84 records**; the owner folded the re-composition into the lock-in re-run (2026-10-30) |
| K3 | no registry entry named a symbol of `phase4_fields` or `phase4_knn_archives`, or listed the surface's tests: the score-level fields, the seven models at 1× and the structure response's re-fit lived only as prose in `s1-phase4-enrichment-control`'s note | `E4 · record · actual` [M] | `s1-phase4-score-level-fields` and `s1-phase4-structure-response` registered, `implemented` (census 71 → 73), the first carrying the shapes K1 registered. The structure response, the lens found, is OLS per covariate on 1, x and x², separable, equal to `numpy.polyfit` to 3.3e-16 |
| K4 | §6.8 item 5's A_W "puts z = 0.334 in one 900-s window": exact for the linear standardisation (χ² − T)/√(2T), 0.332 (−0.5%) for the GCP's event Z, the normal score; F2's distinction in its second location (A_W = 29·ρ_w(30, 900) = 64·ρ_w(65, 900) bit for bit) | `E5 · record · actual` [M] | **owner: dated note, as F2.** The sentence names the statistic and the event-Z figure; `A_W`'s comment says the same; a test pins both |
| K5 | `phase4_fields` gave a real-scan replicate's cost as 24–58 core-hours, the extrapolation superseded by the ~560 measured; its References missed three amendments; a test's oracle cited 2026-09-26 for the 1×, which is 2026-10-21 (third entry) | `E5 · record · actual` [M] | text corrected; `realise_structure`'s docstring also names the March seasonality it omitted (past the cap) |
| K6 | `scan_chunks_parallel` had no production caller, and the module's step 3 presented it as the path | `E5 · none · unreachable` [M] | deleted; the tests build the chunks from `scan_chunk`, and step 3 names `scan_and_save_chunks`. **Dependents checked:** `git grep` found the two test uses and the docstring only; `git log -S` shows no script ever called it |

**The six definitions neither earlier round read** (the chunk's opening), answered here: the
structure-response quartet is OLS as above, consumed as registered by chunk 3's
`phase4_control_run` (re-fit to 1e-12 of its largest coefficient, key-set equality, statistics
filed under the wrong kind refused); `designed_structure` is a second producer of the same
`RealisedStructure`, not a duplicate; `scan_chunks_parallel` is K6; `_resolved` fails closed.

**Past the cap, left:** (c) reads replicate 0 of the three, disclosed in the registry; the
quadratic response is applied to burst windows at covariate 10, past its fitted ±2, with (a-iii)
on `all_1` as the guard, which passed; bursts' durations are ⌊Exp⌋ + 1 s, a mean 0.5 s over 6 h.

**Handed on.** To chunk 3: K2's fix lands in `phase4_control_run`'s `run_task` and `compose`;
`RESPONSE_ARCHIVES` = 4 and the design levels are code-only (an owner option, not a defect). To
lens 3 (invariants): `_resolved` resolves relative paths against the composer's working directory.
To the vacuity lens: the shapes had been pinned by transcribed literals only (K1). To the lock-in
reminders: the 2026-10-21 verdict's re-composition (K2).

**What I got wrong while fixing.** My first K1 provenance pin checked the port's diurnal cosine for
a phase offset only where its argument names `start`; a shift inside the window-mean sum passed it.
The value oracle in `test_phase4_fields.py` kills it, so the pin stays as written, with that noted.
The cited-figures gate refused the new amendment's first draft: K4's `√(2/900)` sat in K1's
paragraph, which cites a diagnostics entry, and read as a tally of it. A blank line between the two
findings gives each its own citation scope. K2's seed check first failed four scan-run tests
whose emission fixture wrote no seed, unlike the driver it stands in for; the fixture now writes it,
and a test reads the check directly.

### Lens 2 — claims (at `8f534b0`)

**Seven findings: 6 E5 and 1 E4 (with an E5), no E1. One owner decision** (C1; amendment
2026-10-30, fifth entry, binding text). None moves a recorded number or verdict. The lens checked
about 95 claims by running code or by enumeration. I re-ran each finding:
- C1: (a-i)'s field on the main-set grid through (a-iv)'s own lag reader, beside the 2026-10-21 verdict's real-scan lags;
- C2: `95acd4d`'s date, and the 2026-10-21 records' commits and stream keys;
- C3: the scan-run tests with the fork pool made to raise, and the probe's positive control;
- C4: the recorded response coefficients;
- C5: the week count at 2, 7 and 8 days;
- C6: the provenance file's test list;
- C7: the day-of-year arithmetic.

| # | finding | class | disposition |
|---|---|---|---|
| C1 | §6.8 item 5 gave (a-i)'s field "the scan's overlap correlation". It carries the shared-seconds fractions 2/3 and 1/3. The real scan's kNN score reads 0.593 and 0.265, a measurement (2026-10-07) newer than the sentence and never carried back into it. §6.6 called the modelled SD "its null standard deviation", 3.6–5.1% above the scan's | `E5 · record · actual` [M] | **owner: reword, dated note.** §6.8 item 5 names the shared seconds and gives the real scan's figures, which (a-iv) reports. §6.6 says "modelled" and states what the overstatement does (it weights events). The docstring says the same. No verdict moves: the week-shift null is exact under any stationary correlation |
| C2 | lens 1's K2 attributed the exempt commit `95acd4d` to "the 2026-10-07 production run", "which every later verdict re-read". It was committed 2026-10-10 and is the 2026-10-16 re-run's stage-1 commit; the 2026-10-07 run's stage 1 ran at `64b64ad` | `E5 · record · actual` [M] | corrected in the code comment, the registry note and K2's row. The sha and its stream tables were right |
| C3 | lens 1's K6 moved the one test that ran a 2-worker fork pool onto a serial chunk scan. After that, no test reached the pool that production's 12-core blocks take: every other `workers=2` call has one chunk left, so it takes the serial branch. With the pool made to raise, all 72 scan-run tests passed. A docstring still said "the fork pool above" | `E4 · none · latent` + `E5 · record · actual` [M] | the test drives `scan_and_save_chunks` over both chunks at `workers=2` and reads both back against the whole scan, byte for byte. That is the production path, which the deleted function was not. With the pool made to raise, it now fails. 2 mutants killed (the pool scanning one chunk of two; the context set on the serial branch only) |
| C4 | `StructureResponse` justified the second order by a lowered variance scoring as high as a raised one. The recorded fit answers variance linearly (0.164 against 0.002), a lowered variance scoring lower | `E5 · record · actual` [M] | the docstring gives the mean and lag shifts, the sign-blind ones, with their coefficients |
| C5 | `ControlGrid` gave n_days ≥ 2 as "as the §6.6 shift null needs". Under the whole-week null (amendment 2026-10-10), 2–7 days give no shift and p = 1 | `E5 · record · actual` [M] | text only: 2 is the grid's own floor, and one shift needs 8 days. The guard stays. **Dependents checked:** six plumbing tests build 2–6-day grids; production builds 5,479 days |
| C6 | "the last test checks it does not read the anchor": K1 appended four tests after it | `E5 · record · actual` [M] | the test is named |
| C7 | the seasonal peaks were dated "21 December" and "21 March (quadrature)". Days 355 and 80 fall a day earlier in a leap year (4 of the main set's 15 years) and are 89° apart | `E5 · record · actual` [M] | the text gives the day numbers §6.8 item 5 registers, with both dates |

**Past the cap.** Fixed:
- `test_each_chunk_records_its_commit_and_archive` read the commit after a minutes-long scan. It failed once during this lens, when `5a96524` landed mid-test, and now reads the commit before the scan, as the call does.
- `TestStreams` said every family seeds from `[seed, s, r]`; it now gives the scan archives' and (b)'s key shapes.
- `scan_commits` now states the 7-character minimum its check enforces.

Left:
- `part_streams` echoes no stream 70 for diurnality without fidelity. Unreachable: the driver always passes both. Handed to chunk 3.
- `RECALL_PLANT_MULTIPLE`'s "≈+0.02" is the 2026-09-27 ladder's share, not the replicate's.
- `knn_archive_field`'s "production gaps" are the holdout and the two end positions.

**Handed on.**
- To lens 3 (invariants): `production_keep_mask` draws a fresh holdout per replicate, while the scan's holdout is one fixed draw shared by the real run and every real-scan replicate. Whether (a)'s Type-I should be read at the production realisation is a design question, which goes to the owner if lens 3 finds it matters.
- To the vacuity lens: `TestStreams` checks a closed list of five families, complete today by the lens's enumeration.
- Outside the surface: `scripts/study1_phase4_gapped_grid.py`'s holdout is drawn over all n positions, not the n − 2 that fit. It is a dated script whose test was superseded on 2026-10-10.

**What lens 1 got wrong, found here.** Three of the seven are lens 1's own fixes, each one step out.
- C2 named the right sha and the wrong run.
- C3: K6 deleted a function with no production caller, which was right, and with it the only test that reached a fork pool.
- C6: K1 appended tests after the one a docstring called "the last".

None of the three changed a value. All three are the kind a fix's own diff does not show: K6's `Dependents checked` looked for callers of the function, not for what its tests were also covering.

### Lens 3 — invariants (at `c67f8a6`)

**Eight findings: 1 E1, 7 E3. One owner decision** (I3; amendment 2026-10-30, sixth entry, binding text). None moves a recorded number or verdict. The lens ran about 170 degenerate cells, one 2,000-replicate measurement and one exact variance computation. I re-ran each finding:
- I1: the four probes, including the race and the pool;
- I2: the three probes, and I read the recorded scans on Atlas;
- I3: I re-derived H*, regenerated 59 of the 2,000 replicates exactly, recomputed every table, and ran the holdout-equality check on an emitted archive;
- I4–I8: the probes, and I4's design against the real record.

| # | finding | class | disposition |
|---|---|---|---|
| I3 | §6.8 item 5's "drawn as the scan draws it" reads two ways: (a) draws a fresh holdout per replicate, and the real run and its replicates share one, H*. So (a) reads the size over holdouts and the real test is read at one. Measured on 2,000 paired fields: 14 and 16 of 2,000 at p < 0.01 against 20 expected, paired K–S p = 0.96, and T's variance at the calendar inside the shifts' spread | `E1 · none · latent` [M] | **owner: keep, dated note.** §6.8 item 5 says each replicate draws its own; `phase4_diagnostics` 2026-10-30 holds the measurement and its limits. Nothing computed changes |
| I1 | the resume rule handled scores with no record, not a record with no scores. A rescan's scores landed, its record was refused, and they stayed beside the old commit: the next run read the chunk as done, and `compose` named commit A for commit B's scores. Reachable by deleting a chunk's scores, or by the race `write_exclusive` was hardened for. In a pool the same error also lost the block's other chunks | `E3 · record · latent` [M] | a record with no scores is removed and the chunk rescanned; a refused record removes the scores just written. A rescan under a new commit is now refused as two commits in one part. 2 mutants killed. Recorded scans are untouched: they have block records only |
| I2 | `_resolved` placed a relative recorded archive at the composer's working directory, so a fit and chunks recorded at two directories composed as one archive, and a relative path beside an absolute one composed or not depending on where the composer stood | `E3 · record · latent` [M] | the job records the real path, in `scan_and_save_chunks` and in the driver's fit record, and `_resolved` refuses a relative one. **Dependents checked:** every test archive is absolute. On Atlas the recorded scans' `fit.json` files name no archive and they have no chunk records, so no recorded file names an archive and the refusal can reject none *(this said they carry no `fit.json` until 2026-11-05: read again for lens 8, each tree has four)*. 3 mutants killed; see below |
| I4 | `fit_structure_response` fit whatever it was given: NaN gave NaN coefficients, ∞ or a negative count gave a finite wrong fit, and a two-valued covariate gave a slope and a curvature. The composer's re-fit reads the same statistics, so it agrees with any record | `E3 · none · unreachable` [M] | lengths, finiteness, a count of at least 3 and an identifiable design (condition number below 1e12) are checked. The real record passes (condition 19.55 on all three kinds) and reproduces the recorded response to 0.0. Tested through `fit_response`. 5 mutants killed |
| I5 | `replicate_field` checked the span's last day and not its first: S6's case one end over | `E3 · none · unreachable` [M] | both ends. 2 mutants killed |
| I6 | `realise_structure` refused a negative amplitude and accepted NaN and ∞ | `E3 · none · unreachable` [M] | finite and non-negative. 2 mutants killed |
| I7 | `planted_scores` wrapped a negative position to the span's end, and raised `IndexError` past it | `E3 · none · unreachable` [M] | `ValueError`, as its sibling. 2 mutants killed |
| I8 | `ControlGrid`'s UTC check read the offset at one instant, so a zone reading UTC on 1 January moved `end` an hour in July | `E3 · none · unreachable` [M] | the start is held as UTC. 1 mutant killed |

**Also fixed**, from the lens's cut list: `part_streams`' docstring said the gate refuses an unregistered label's `None`; the stream audit passes it, and (a) demotes it. `check_scan_emissions`' docstring said it refuses an archive drawn on another stream; it reads the seed the driver states, so it refuses a record, not a draw.

**Past the cap, left:** `production_keep_mask` at n = 3 or fraction 0.999; `whitener` at a null direction; `knn_archive_p`'s kept fields overwrite through `os.replace`, with no reader; four refusal types on hand-built shapes; `ControlGrid(start, 2.5)`.

**Noticed, not a defect.** T_full's variance on (a-i)'s fields is about 0.975 against the model's 1.0075. Normal scores sum to zero, which removes the field's mean; weighted as T weights events, that predicts 0.970 of the model, and 0.967–0.973 is measured. The lens named the mechanism and did not measure it. The fall is uniform across the shifts, so the null is unaffected (`docs/phase4_diagnostics.md` 2026-10-30).

**Handed on.**
- To the vacuity lens: both K2 checks compare recomputations. A record's stream is a table lookup at write time, and the emission's seed is what the driver says it passed. Each detects code on another table, not a draw that ignored its seed.
- To the linear lens: read I1's fix against the `scripts/` round's S3 and L3 together.
- To chunk 3: `compose` accepts a positive record off the plan's task table, and the gate audits `positive_n_reps` but not `first`; the `AttributeError` and `KeyError` refusal types sit in its code; lens 2's `part_streams` case for diurnality without fidelity stands.
- To a `scripts/` follow-up: `_emit_one` records `replicate_seed(replicate)`, not a seed the emitter reports.

**What I got wrong while fixing.** My first test for I2 passed for the wrong reason, and mutation caught it. It recorded one relative path beside `/abs/a`, which a mismatch refuses with or without the new guard, so removing the guard survived. It never tested the failure I2 is about, where the paths resolve to one place. Each case now resolves to the one archive, so only the refusal can stop it, and the mutant fails all three. The lens also wrote one scratch file into the repo root through a relative path and moved it straight away; I confirmed nothing tracked changed and nothing new is under `results/`.

### Lens 7 — vacuity (at `268d7f1`, after the surface's campaign)

**Five findings, all `E4`, no E1, no owner decision. All fixed.** The lens read all 154 tests of the four files (2,518 lines), examined 292 assertion and `pytest.raises` lines, and ran 55 perturbations, probes and fix checks after four clean controls. It flagged 14 candidates and retracted 8 when their perturbation failed the test or a sibling's; the other 6 merged into 5 findings. I re-ran each perturbation against the old tests, where each passed, then against each fix, where each fails, 9 checks. `TestBursts`' 6.4 GB test was never run.

| # | finding | class | disposition |
|---|---|---|---|
| V1 | `test_a_missing_or_unplanned_chunk_is_refused`: `replicate_field`'s planned-set check could be deleted with all 95 scan tests and all 130 composer tests green. On a two-chunk span a missing chunk empties an end day and an extra with scores repeats a window, and each of those later checks raises `ValueError` too. A middle chunk whose score file is gone reaches only this guard, and without it a replicate's field would be ranked over part of the span | `E4 · none · latent` [M] | a new test splits the span into three chunks: a middle gap, and an empty unplanned chunk, each with the ends scored and no window repeated, against a control that passes. With the guard deleted it fails |
| V2 | `test_a_record_without_the_digest_is_read_on_its_planted_totals` kept `seconds_sha256`, added two weeks after the record its docstring names, and that digest refused first. The totals comparison, the one refusal standing between the 2026-10-16 recall record and a pre-repair calendar, could be dropped with all 18 emission tests green | `E4 · none · latent` [M] | the fixture drops both digests, as that record has neither. Dropping the totals check fails it |
| V3 | `test_an_emission_off_its_replicate_s_seed_is_refused` (lead 3) names "`replicate_seed` on stream 70", but its fixture computes the good seed with the function the check compares against, and 70 is read nowhere. Moving the archives to stream 71, drawing on another replicate's seed than the driver records, or moving `knn_archive_field` off its table all passed every test, while the verdict went on echoing 70 and each record its table's stream | `E4 · record · latent` [M] | two tests with the stream as a literal, on the draw: `test_a_replicate_is_drawn_on_stream_70` (the seeds, and the emitted trial sums against the emitter at that seed) and `test_a_knn_archive_is_drawn_on_its_stream` (`weekly_1` rebuilt from 44). All three moves fail them, and so does moving the table's base |
| V4 | `test_rejects_a_partial_block` at 299: numpy's broadcast raises the same type, so the guard could be deleted. Only lengths 1 and 2 reach no numpy error | `E4 · none · unreachable` [M] | parametrized over 1, 2 and 299. With the guard deleted, 1 and 2 fail |
| V5 | `test_a_holdout_smaller_than_k_raises`: `knn_scores`' partition refuses any corpus below k with the same type when anything is scored | `E4 · none · unreachable` [M] | a second test scores nothing, where only the guard refuses; without it the call returned all NaN |

**Past the cap, fixed (text and one case):** `test_a_malformed_statistic_is_refused` said all eight cases "returned a coefficient, or an `IndexError`". Measured with I4's checks off, four did, and four raise a `ValueError` type either way. The not-a-float strength test could not fail on the type at the integer 1, so it gains the integer 10, which equals the planted ratio and only the type refuses. `TestStreams` now says that stream numbers, not key shapes, keep families apart (`SeedSequence` pads a key to four words, so `[seed, s, x, 0]` is `[seed, s, x]`, measured), and that its list is closed (`power_sweep`'s bare `[master_seed, 808, …]` is outside it, disjoint today). The provenance test's era half says it reads the script alone.

**Left, record only:** `test_guards` tests one of `knn_archive_p`'s two refusals (without the empty-headline guard, the refusal comes as the same type after a full archive is built); `TestComposite`'s straddle bound is 31 times the measured gap, with the inside assertion carrying the test; a `0 < p <= 1` beside the reproducibility half; `seeds == [replicate_seed(r) …]` re-calls a pure function, which the stream-70 test now pins.

**Leads checked, not findings:**
- **Lead 1, the shape pins:** the provenance file caught 1 of 5 shape changes and `test_phase4_fields.py`'s value tests caught all 5. The pins compare the port with the adoption script's own literals, an independent source. Redundant, not vacuous.
- **Lead 2, `TestStreams`:** it fails on any collision among its six tables; a seventh table is a roster limit, now stated.
- **Leads 4 and 5:** no `TestTheCampaignCells` test is a golden or reads its own output, and the hand-written oracles are independent of the module's code path.

**Handed on.** To chunk 3's vacuity lens: the record-stream half of K2, and the same question as V3 for the placement streams 30–33, whose draws live in `phase4_enrichment_control`.

### Lens 8 — line by line, pass A: the source (at `2c56291`)

The chunk is 4,603 lines, so the linear lens takes two passes, as its plan said. Pass A read all 1,998 source lines, with the code they call and are called by, and treated as new `8f534b0`, `c67f8a6`, `4e614db` and `265803a`.

**Six findings, no E1, and no recorded number or verdict moves.** Five are fixed and one is declined. I re-ran each before adopting it, and each code fix fails when reverted at its call site, 7 checks.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | a chunk's scores could compose under a commit that did not compute them: I1's failure, one step out. A finished block's `chunks_scanned` claim cannot be removed, and the driver still writes it in every block, so `_legacy_claims` is not legacy. Lost scores, then a rescan that fails between its scores and its record, left the new scores beside the old claim, read as done and composed as the old commit's. Every interleaving of two jobs holds with no fault (0 mismatched pairs in 3,696 runs); one fault breaks it. It takes two faults, and no recorded scan shows either | `E3 · record · latent` [M] | a chunk a finished block claims, whose scores are gone, is refused before any scan, and moving the block record aside allows the rescan (of the block's other chunks too, where they have no record of their own: pass B, L2). Any failure writing a record now removes the scores just written, not only `FileExistsError`. Both revert-checked. **Left:** a double-submitted block, plus a SIGKILL inside the window between the two writes |
| L2 | **my adjudication was wrong.** The `prefix` reason on `phase4_fields.py:176`, "extra normals are drawn after the ones read", is false: the holdout, structure and placement read that generator next, so both mutants moved every replicate's draws (p-values differing by up to 0.69 on a 90-day grid). The two rows at `synthetic.py:355` are true: nothing draws after them | `E4 · record · actual` [M] | a test pins the generator's state after the call to n + 2 normals, and kills both. The campaign now reads **193 closed, 240 declined, 87.8 %**; the README, §4 and `review_process.md` are corrected, with a dated note |
| L3 | a dead worker, or a `KeyboardInterrupt` raised in one, blocks a scan block until walltime: `mp.Pool` replaces the worker and loses its task, so `imap_unordered` never returns. It costs up to about 63 h × 12 cores, about 756 core-hours or $7.56. `ProcessPoolExecutor` would raise at once | `E3 · none · latent` [M] | **declined.** It fails safe and visibly, writes nothing wrong, and costs compute only. Chunk 3's lens 3 declined the same idiom on the same grounds, and every fork pool in the repository shares it, so a fix belongs to one change across all of them, if anyone asks for it |
| L4 | `check_scan_emissions(seed=…)` compared the plant at the default seed whatever it was given. Harmless until `265803a`'s `seconds_sha256`, after which it refused a correct record and passed a wrong one. Production's plan is always `RNG_SEED` | `E3 · none · unreachable` [M] | the seed is passed, with a test both ways |
| L5 | I4's refusals stopped one step short: a negative Σx², which flips the variance response's sign, and moments no sample has were accepted, beside "refuse statistics no scan could have written" | `E3 · none · unreachable` [M] | Cauchy–Schwarz on both pairs, which also excludes the negative sums. The 12 recorded rows of `s1_phase4_control_v3` pass, the largest ratios 7.5e-7 and 0.59 against a bound of 1. Each clause revert-checked |
| L6 | three texts: K2 left the stream comment fused onto `EMIT_RECORD`; `realise_structure`'s Raises omitted non-finite amplitudes; and "(lens 3, I2)" named another round's finding from the one this document's I2 is | `E5 · none · actual` [M] | corrected |

**Hand-offs answered.**
- **I1 against S3 and L3:** L1.
- **`_burst_window_fraction`:** no defect beyond the memory. An interval form is byte-identical on 200 of 200 draws at 200 days and 10× the burst rate, overlaps included. The optimisation is declined on price (`docs/optimization_ledger.md`), and the mechanism and figures are recorded there.
- **`SeedSequence` padding:** no pair collides in 237,431 normalised keys across the families. The only shape that can collapse is (b)'s `[s, p, m, 0]`, and nothing draws a three-word key on streams 30–33.

**Two questions the lens could not reach, read on Atlas.**
- `os.link` had never run on Atlas, since it postdates the re-run's code. A `link` on `/hpctmp` works, so `write_exclusive` will not fail there after a 9-h scan. Vanda was not probed.
- My I2 row was wrong that the recorded scans carry no `fit.json`: each tree has four. They name no archive and there are no chunk records, so its conclusion holds, and the row is corrected.

**The campaign's rows for these modules.** All 81 were read, and those classed `invariance` were replayed on a 30-day archive. The two L2 rows are the only false reasons. Two more were imprecise and are reworded: a burst start of −1 is a wrap at probability about 1/horizon, not a one-second shift, and the stored index is read back as a column.

**Cut list, left:**
- `mkstemp` makes published chunks mode 0600, which matters only on shared storage;
- `path.unlink` races are closed by L1's `missing_ok`;
- a chunk whose lag is all zero leaves `y_prev` stale, unreachable at `CHUNK_DAYS` = 14;
- `knn_field_path`'s temporary is named by pid, with deterministic content;
- a dead `astimezone`;
- the last two positions' burst fraction divides by 900, and they are never scored;
- a stray `chunk_12.parquet` is skipped, and an index of 1,000 or more reads as missing;
- `fit_structure_response` ignores extra keys.

**Handed on.** To pass B: `test_a_replicate_reads_the_stated_field`'s docstring says "drawn by hand", and it calls the function it checks, which is why L2's mutants survived.

### Lens 8 — line by line, pass B: the tests (at `eb758b0`)

Pass B read all 2,708 test lines, with the three source modules, the scan driver, and the parts of the enrichment control and the adoption scripts the tests read. It treated as new `6c8dfaf`, `2c56291`, `eb758b0`, `8f534b0`, `c67f8a6`, `4e614db` and `265803a`.

**Eight findings, no E1, and no recorded number or verdict moves. All fixed.** The code under L1, L3, L4, L5 and L7 was correct throughout: these are tests that could not have told. I re-ran all nine of the lens's code mutants against the old tests, where each passed, and against the new ones, where each fails.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | no test takes the archive simulator past its first chunk against a reference. Every grid in the file is within one chunk, and production's main set runs 392. Making every chunk read day 0 passed all 191 tests in the kNN and composer files, with the variance response falling from 0.144 to −0.010 on a 60-day fit. Restarting the lag at each chunk passed too. The two 20-day composer tests compare the same path on both sides | `E4 · none · latent` [M]; `E4 · record · actual` for the campaign's reason | two tests: a variance ramp over 30 days against each day's blocks computed directly, and `CHUNK_DAYS` monkeypatched to 1 giving the same bytes on a lagged archive. The second makes the adjudication reason on `CHUNK_DAYS`, "pinned under smaller chunks", true; it was false when written. Those two mutants were equivalent all along, so the 87.8 % stands |
| L2 | **a flaw in my pass A fix.** Its test kept chunk records the recorded scans do not have, so "a chunk with its scores and its claim is done" never read the claim, and `recorded_chunks` could drop claims with the test green: a resubmitted block on a recorded tree would have been refused for "gone" scores that were present. The fixture also hid the next step: on the recorded shape, moving the block record aside as the refusal advised removes and rescans every other chunk of the block, about 100 core-hours and no wrong number, which the Raises text denied | `E4 · none · latent` [M]; `E5 · none · actual` | a test on the recorded shape: scores and a claim, no chunk records, through the resubmission, the refusal and the move. The Raises text and the refusal's message now say what the move costs |
| L3 | no test composed the tree today's driver writes, a record for each chunk and a block claiming it. Every fixture had one or the other, so a change refusing the pair would first have shown at the lock-in composition, after the scans. `test_a_chunks_own_record_is_read_before_the_block_claims` had no claim to read before, and two fixtures said "as the driver does" of the driver before 2026-10-21 | `E4 · none · latent` [M]; `E5 · none · actual` | `test_today_s_driver_tree_composes`, with the claim at the same commit and at another. The old test is renamed, and both fixtures say they build the recorded scans' shape |
| L4 | `test_own_chunk_records_naming_no_commit_are_refused` was refused by the emission record, so its 180 chunk records were never read, and a null head at the chunk site raised `TypeError` unseen | `E4 · none · latent` [M] | a test with the emission and fit at a real commit reaches the chunk's check. The old docstring says which check fires |
| L5 | §6.8 item 5's "once where two overlap", the one point where the port departs from the adoption builder, had no test in the simulator. Multiplying per burst passed all tests. Overlaps are real, 0 to 6 pairs per main-set draw, though about 3.3e-5 of seconds | `E4 · none · latent` [M] | two overlapping bursts through the simulator and the score-level fraction. Both mutants fail it |
| L6 | pass A's hand-off: `test_a_replicate_reads_the_stated_field` still said "drawn by hand", and calls the functions it would pin. It pins their order and the stream, not their draws. No other test in the four files claims a hand-drawn oracle | `E5 · none · actual` [M] | the docstring says so and names the test that pins the draws |
| L7 | I2's fix emptied `test_one_archive_spelled_through_a_symlink_is_one_archive[False]`: the job resolves the path at write, so the case compared two identical strings, and the composer's resolution at the chunk site could go unseen | `E4 · none · unreachable` [M] | the linked spelling is written into the record by hand, as a record from before I2 may hold it. Removing the resolution fails it |
| L8 | six texts: the malformed-statistics docstring I corrected in lens 7 had gone stale at pass A's four new cases; "eighth's K8" is the seventh entry's; `…refused_by_the_digest_only` names one digest of the two that refuse; `chunk_000.json` called "a stray file" is chunk 0's record; "`replicate_seed` on stream 70" where 70 is not read; and bare citations colliding in one file (`lens 8, L1` named a `scripts/` and a `controls/` finding) | `E5 · none · actual` [M] | each corrected. Both test modules now say that a bare citation names the `scripts/` round, and this round's are qualified. The two `scripts/` "L3"s name their chunks |

**Checked and not a gap:** the seconds digest is pinned alone by two tests, so L8's digest rename needs no new test.

**Cut list, left:**
- `test_phase4_fields.py:90-95` copies the scan's holdout rule and never compares it with the scan (measured equal on a 2-day archive, 57 of 57; each side is pinned to the rule on its own);
- a block claim at another commit than the chunk's own record composes silently, which `test_today_s_driver_tree_composes` now pins as the rule;
- non-finite amplitude is tested on `era` only and negative on `seasonal` only, of six;
- the "not scan parts" refusal, and a missing fit record, have no test;
- a repeated-window case sits under a "missing or unplanned" name;
- `test_chunks_are_ordered` pins one chunk;
- one truthy `assert`, and two re-imports.

**What I got wrong.** L2 is a defect in a fix I wrote and committed earlier the same day: I built its fixture from today's driver and did not check it against the recorded scans, in the pass that had just corrected my claim about their shape. The malformed-statistics docstring (L8) went stale the same way: pass A added cases beneath a sentence I had just counted.

**Chunk 2 is done:** its five lenses ran, on the surface's adjudicated campaign. Its two E1s, K1 and I3, were lenses 1 and 3's, each decided by the owner, and no recorded verdict moved.

## 3. Chunk 3: the composer and the genuineness gate (3,390 lines)

Opened 2026-10-30 at `4e614db`; the opening, the list of the four definitions neither earlier round read, and the preconditions are in `docs/review_process.md`. Roster: commitments, claims and invariants, then, after the surface's mutation campaign, vacuity on `phase4_control_run`'s tests and linear on the chunk. The four unread definitions get the seams, reuse and conformance questions in lenses 1–3's briefs.

### Lens 1 — commitments (at `1df23aa`)

**Eight findings: 3 E1 and part of a fourth, 3 E2, 1 E3, 1 E5. Five owner decisions** (K1, K2, K5, K6, K8; amendment 2026-10-30, seventh entry). None moves a recorded number or verdict, because the gate is unwired. §6.8.6 is listed `reconciled` and K1–K6 all come from it, so that mark did not cover this content. I re-ran each finding: the gate and outcome probes (K2, K3, K5), the 30-seed sweep (K4), the eight composition probes and the 83 records (K7), and K1's stored tables, regenerating four replicates exactly (36 of 36 values).

| # | finding | class | disposition |
|---|---|---|---|
| K1 | the instrumental trigger chose windows by leverage on the statistic, so it collapsed a uniform effect; "must survive at §9.2 magnitude" could not hold, the floor being the median ES there. **The lens's headline row, the global decile at 16 of 16, overstated the rule:** five binding sentences name only the decile inside the flagged tertile, and one loose sentence and the registry's statement let the global one trigger | `E1 · verdict · latent` [M] | **owner: choose on integrity, measured first.** `docs/phase6_diagnostics.md` 2026-10-30, 200 replicates: 5 of 163 at ρ_w against 83 and 153 of 163 for leverage's two readings. The sliver has real power on an effect it holds, 186 of 187 at the weakest arm. The validation's uniform arm moves to 2ρ_w. Cascaded to §6.8.6, §7.4, Appendix A and `proposal_v2.tex` |
| K2 | no rule below the floor: ES_full ≤ 0 raised, 16 of 30 nulls, though the gate runs "regardless"; below the floor every leave-out was already under it, so a distributed effect triggered with nothing dropped and routed to Outcome 7, even on a null | `E1 · verdict · latent` [M] | **owner: third state.** A trigger needs ES_full ≥ the floor; below it the gate reports and returns `not_applicable`, `outcome.py`'s own value, pinned by a test. §7.2's cell keeps its route as a mixed pattern. The registry's verdict slot is now 3 |
| K3 | one verdict over all axes and no per-axis field: a gate that could not trigger read as survived, which §4.3 item 2 forbids, a test pinned it, and the registry counted it built | `E2 · verdict · latent` [M] | per-axis rows with `AxisStatus`; a gate with no admissible subset on any axis has no verdict. The test flips. `s1-genuineness-gate-inoperative-axis-report` registered |
| K4 | the control's verdict read two verdicts alone, so an archive with no anomaly passed: the concentrated arm never reached its floor. Its `c` was fixed at 1.0 | `E2 · record · latent` [M] | `discriminates` is §6.8.6's sentence conjunct by conjunct, each pinned on hand-built reads. The default carrier is 6 SD at this small geometry; `c` is passed through. A first version kept a family conjunct the name already implies, and two mutants showed it was dead, so it went |
| K5 | "pre-named" was whatever the caller passed: one subset per axis of any share, so a tertile satisfied the instrumental axis and an omitted egg read as survived. No subset builders existed, and the two tertile axes were one index slice. Three definitions were not in the protocol | `E2 · verdict · latent` + `E1` [M] | **owner: mean rank, tenth of the tertile.** `SubsetFamily` fixes each subset's axis and whether it can trigger; the gate refuses a roster short of any family, or naming an egg or year it was not told of. `integrity_subsets` and `leverage_decile` built; the second equals direct removal |
| K6 | a failed validation had no consequence: no verdict, no gate read, no §10 row | `E1 · record · latent` [V] | **owner: a §10 row and a gate read.** 200 replicates, each half in ≥ 190, the carrier 0.1 SD; a failure or a missing verdict demotes 6 and 7. Built: `runners/genuineness_validation.py`, a driver and a PBS job, on fresh streams 120 and 121; the gate re-derives the decision from the counts and reads the floor and c against the event-set verdict's. 24 mutants killed. **Not yet run:** it needs §9's floor, so a lock-in today demotes both outcomes |
| K7 | `compose` never read the task table: a record composed with its own replicate ids, sizes and magnitudes, and a stage-2 arm labelled stage 1 slipped another response past the re-fit | `E3 · record · unreachable` [M] | committed `265803a`. `_records` refuses a record off the table or with other jobs; the 83 recorded records pass. The fixtures wrote records no task writes, and now write what a task does |
| K8 | the structure response's design and (b)'s grids and read rule could not be recovered from the protocol | `E5 · record · actual` [V] | **owner: two Appendix A rows**, as built |

**Past the cap.** Fixed: the recall plant's seconds are digested, so stream 34 can be contradicted, since its echo was a constant (`265803a`); the module docstrings' stale floor, arms and §7.8 citation; §9.3 in `__init__`; the exempt commit's stage-2 record; the RBF arm's drifted line numbers. Left: `recall_overlays` is not threaded `seed`, which cannot change the record; `fit_response` reads the record before any stream check; the `implemented`-through-an-unwired-gate convention, handed to the linear lens.

**Disclosed, not resolved.** Near the floor the gate is noisy whatever chooses the sliver: a uniform effect triggers on a calendar year in 28 of 163 replicates clearing the floor at ρ_w, and in 0 of 200 from 1.5ρ_w. A real effect at GCP scale would route to Outcome 7 about one time in six on that axis alone. §6.8.6 says so, and the report gives ES_full / floor beside the verdict. No cut moved.

**Handed on.**
- To lens 2 (claims): the rewritten docstrings of both modules, and §6.8.6's new sentences against the code.
- To lens 3 (invariants): `_records`' `TypeError` on an extra task key; `_network_z`'s inline z-score; the integrity builders on tied and constant metrics.
- To the vacuity lens: `_positive`'s count now matches a task's; `test_two_response_records_are_an_error` now raises at the table check, not at `fit_response`'s count.
- To the linear lens: K7's check beside K2's stream checks.
- Outside the surface: whoever wires the gate owes the egg axis's measured share and re-matched baselines (`s1-genuineness-gate-subset-roster`).
- To the round's close: an older amendment (`docs/amendments.md`, the entry citing "`proposal_v2.tex` §7.4 (Outcome 13 in "Named Outcomes"…)") numbers Named Outcomes §7.4; the built proposal has it at §7.2. The cascade gate confirms a section exists, not that it is the right one.

**What I got wrong while fixing.** Three things, all caught by a check that was meant to.
- My first K7 test passed without the table check, because other routes refused its records. My second "kill" of that mutant was false: the unmutated test failed too, opening a file its fixture never writes. I had skipped the control run. The third needed a true stage-2 record beside the relabelled one, which is the lens's actual case.
- `discriminates` first kept a conjunct another implied (above).
- The burst design note's table had a rounding slip, 4.41 for 4.42×10⁻⁷, which the generator's test found.

**Built alongside** (`1ab1093`): the burst measurement's two generators and four injection kinds, before the campaign as the owner asked. Their driver and PBS job are still owed.

**The K6 runner, built while lens 2 was held up by API overload,** was the work the round owed before the campaign, so lens 2 reads it too. Reading my own tests before running them turned up an `if` that made one assertion conditional and a call to a helper that did not exist; the review of the mutant list turned up that nothing tested the two arms' streams apart. All three are fixed. A guessed queue name in the PBS job (`parallel24`) was caught against the repo's other jobs before anything was submitted.

### Lens 2 — claims (at `5125b85`)

**Eight findings: 1 E2, 6 E5, 1 E4, no E1. Two owner decisions** (C1 and C2–C6 together; amendment 2026-10-30, eighth entry, binding text). C1 changes a routing on 320 of the assembly's 7,200 cells; nothing else moves a number. The lens read the runner built while it was held up, and every count in the 2026-10-30 tables reproduced from the stored rows, so the measurement stands and the defects are in the words around it. I re-ran each finding through the lens's predicates and the outcome probe, and C8's replicate myself.

| # | finding | class | disposition |
|---|---|---|---|
| C1 | "the code carries all of it" was false: `not_applicable` routed exactly as `survived`, 0 of 600 probed cells differing, so Outcome 6 came back reading "gate survived" for a gate with no verdict. The seventh entry made that a legitimate input and the code did not change. §7.4 gave Outcomes 4, 6 and 12 a gate conjunct and Outcome 1 none | `E2 · verdict · latent` [V] | **owner: all four go to §7.5,** and Outcome 1 gains the conjunct. `SECTION_7_5_GATE_NOT_APPLICABLE` and a typed `base_pattern`; 320 cells move (32, 32, 64, 192). 9 mutants killed, control clean |
| C2 | the proposal's "if none does, it survives as genuine" held below the floor, the misreading K2 closed | `E5 · record · actual` [M] | **owner: reworded,** PDF rebuilt |
| C3 | §6.8.6's "clean Phase 5" names no §7.2 cell: Phase 5 is not an input to §7.2. The cell is class P | `E5 · record · actual` [M] | **owner: reworded** |
| C4 | "no production path runs it" and "nothing composes it" went false with `5125b85` | `E5 · record · actual` [M] | **owner: reworded** in §6.8.6 and the registry |
| C5 | "the smallest pre-named window-fraction" is false beside a 3.3% sliver, and the only true decile left cannot trigger | `E5 · record · actual` [M] | **owner: reworded.** The value and its test stand |
| C6 | "every leave-out was already below it": 8 of 144 sub-floor sliver leave-outs clear the floor | `E5 · record · actual` [M] | **owner: reworded** to the worst year's, below it on all 144 |
| C7 | "within Table 1's spread" holds only up to 57 active eggs | `E4 · record · latent` [M] | docstring and design note state the condition |
| C8 | the validation's cost and memory were cited to an entry holding neither, and "about 250 MB" is 1.76× low as peak RSS | `E5 · record · actual` [M] | measured and added to the entry; the comment and docstring cite it. "8 GB is ample" holds |

**Past the cap.** Fixed: a lock-in today demotes Outcome 6, and Outcome 7 only once it is implementable, since the reachability pass skips it first (registry, `docs/review_process.md`); the diagnostics' "held on every replicate" read 5 of 29 other eggs, and the registry's "20 of 20" with it; `__init__` omitted §6.8.6's gate-validation; `TINY`'s comment said 3 replicates; `build_injected_archive`'s figures had no seed or geometry and did not reproduce, so the docstring now cites the entry; the roster's owed list omitted the count-tertile builder and the egg's measured share.

**Queued for the owner, with the next binding-text question.** Both are sentences in §6.8.6 outside what C2–C6 asked:
- "about half of nulls" (`pre_registration.md`, the seventh entry, `genuineness.py`): measured 121 of 200, 95% CI 0.534–0.673, excluding ½.
- "a uniform effect survives (200 of 200)" omits the entry's "The eggs are not in these counts". Eggs ran at 2ρ_w only, 20 replicates.

**Disclosed, not resolved.** A below-floor effect backed by both Phase 4 and Phase 5 is not called Strong confirmation, though the joint evidence is real. The owner took that cost knowingly: it is in the eighth entry, and every reading is reported beside the label.

**Handed on.**
- To lens 3 (invariants): `_axis_report` ignores `share_cap`, so at 0.02 the verdict reads `not_applicable` beside axes reading `survived`; `min_es_without` includes non-triggering subsets, so an axis can read SURVIVED with `clears_floor=False`; `assemble_base_outcome` returns Outcome 7 for any `TRIGGERED` input whatever the verdict, so a composer must map a null to `NOT_APPLICABLE` off §7.7's antecedent.
- To the vacuity lens: `test_per_outcome_cell_counts` pinned C1's defect, a reminder that an exhaustive count is a golden, not a check of the rule.
- To the linear lens: C1's fix against §7.5's label rule; `_ReplicateSpec.injection`'s comment says injection arms take distinct `arm` slots, while the burst design's pairing needs the driver to pass one slot.

**Checked before adopting.** C3's "A marginal" stands: §7.1 makes an effect below the floor marginal at best, so the cell cannot have a clean Test A. C1 has a reason the lens did not give: the proposal's Outcome 1 already requires a clean rejection, which clears the floor. C8's measurement was re-run. No finding was withdrawn.

### Lens 3 — invariants (at `e74cb8a`)

**Eight findings: 3 E1, 2 E2, 3 E3. Four owner decisions** (I3, I4, I6 and lens 2's two queued sentences; amendment 2026-10-30, ninth entry, binding text). None moves a recorded number or verdict, because the gate is unwired. The lens ran about 320 degenerate inputs and the 7,200-cell outcome space, each probe with a positive control. I re-ran every finding through its script or the aggregator's fixtures before adopting it.

| # | finding | class | disposition |
|---|---|---|---|
| I1 | any non-enum gate, Phase-5, locus, zone or verdict input matched no `is` and read as Outcome 1, including `GateVerdict.TRIGGERED`, whose values equal `GenuinenessGate`'s, and `None`. The guard said these arrive from JSON and checked only the booleans | `E3 · verdict · latent` [M] | `__post_init__` refuses each with `TypeError` |
| I2 | a trigger gave Outcome 7 whatever the verdict: of 2,400 Outcome-7 cells, 1,440 held no rejection and 192 a rejection the mismatch refusal should have stopped. §6.8.6 says "a null is not routed to Outcome 7" | `E2 · verdict · latent` [M] | the verdict is read first, and a trigger only on a rejection surviving Test D. Outcome 7 holds 768 cells |
| I3 | §10's row stopped at Outcomes 6 and 7, so 1, 4 and 12 stayed confirmatory with the validation failed or missing | `E1 · verdict · latent` [V] | **owner: the row covers 1, 4, 6, 7, 12** |
| I4 | tied metrics padded the sliver with ordinary windows: the first 15 on a clean archive. It could reach Outcome 7 | `E1 · verdict · latent` [M] | **owner: a window tied with the flagged tertile's least-atypical is not in the sliver.** An empty sliver is inadmissible, so its axis is non-triggering by construction |
| I5 | the §6.8.6 row accepted 500 of 200 and a 5-row stream echoing 200 | `E3 · verdict · unreachable` [M] | counts must be the registered run's, read on the stream |
| I6 | the axis minimum read all subsets, so `survived` sat beside `clears_floor=False`, on both surviving replicates of four at ρ_w; the axes ignored `share_cap` | `E1 · number · latent` [M], `E3 · record · unreachable` [M] | **owner: admissible subsets,** the all-subset minimum beside it. The cap is threaded through |
| I7 | a below-floor rejection with a NEITHER locus was refused as if the protocol's clauses disagreed, and one with no Phase-5 verdict did not name the gate, on 256 cells. §7.7 settles both | `E2 · record · latent` [M] | both take the gate's route, `base_pattern` `None`. A caller who gave no locus is still refused. **My own fix in lens 2 pinned the opposite** |
| I8 | malformed records reached `compose`'s caller as `TypeError`, `KeyError` and `AttributeError`, and a non-mapping echo crashed `aggregate_verdicts` | `E3 · record · unreachable` [M] | `_records` checks the task against the table, one value a job and the provenance, raising `ValueError`; the echo and the driver's event-set read refuse |

**Past the cap.** Fixed: `_contiguous` never read the list's length, closed by I8's check; `positive_control` took NaN and 7.0 as p-values; `ValidationPlan` had no range check, and a bad floor or c ran the whole pool before failing; `part_streams` left the archive stream out for diurnality alone; `leverage_decile` accepted NaN and inf; `build_injected_archive` left windows in no year when they did not divide; `n_replicates=0` passed with nothing counted; `__init__` omitted `SubsetFamily` and the two builders. **Declined:** a dead worker hangs `pool.map` until the walltime. Every fork pool in the repository shares it, 8 GB looks ample, and it fails safe, with nothing written.

**Handed on.**
- To the vacuity lens: the exhaustive cell counts are goldens, and `7: 2400` pinned I2 as `test_per_outcome_cell_counts` had pinned C1. `test_the_verdicts_are_the_outcome_map_s` pins equal values, the shape behind I1.
- To the linear lens: `_gate_read` and `run_gate_on_archive` are parallel assemblies with different year rules.
- To whoever wires the gate: map `GateVerdict` to `GenuinenessGate` by value, decide a rule for total-outage windows, which `from_window` refuses, and measure the tie mass.
- To the owner's next run: `PRECOMMIT_SHA` must be edited in the PBS file, since the script assigns it and `qsub -v` cannot set it.

**What I got wrong while fixing.** Lens 2's fix pinned a refusal §7.7 had settled (I7): I read `undetermined` as "leave it alone" without asking whether the clauses still disagreed once the gate had no verdict. My first enumeration totals were wrong too, 5,280 for 5,240, caught by the test. Lens 3's predicted 1,512 refusals did not count its own I7, which moves 192 of them, so 1,320 is right.

**Built while the campaign runs:** the burst measurement's driver and job (`scripts/study1_burst_power.py`, `scripts/hpc/calibration/study1_burst_power.pbs`), not yet run. Its U arm reproduces `run_bracket_curve` exactly at the same seed and geometry. Six of its first 30 mutants survived, and one of two more, all from my tests, not the driver: fixtures gave Test A and Phase 5 one count, so neither could be told from the other, and two refusals passed for a later reason. All 32 are killed now. Its PBS job is pinned to a commit before the driver and must be re-pinned, by editing the file, after the pilot's commit.

### Lens 7 — vacuity (at `302db20`, after the surface's campaign)

By the roster, this lens reads `phase4_control_run`'s tests, plus the outcome-map tests handed to it. It read all 95 tests of `test_phase4_control_run.py` and the hand-off tests in `test_genuineness.py`, `test_outcome.py` and `test_phase4_enrichment_control.py`, examined about 210 assertions, and ran 77 distinct perturbations: 29 survived and merged into 8 findings, 44 were retracted and 4 went to the cut list. A rate limit stopped it partway; it resumed from its saved state on a scratch copy I had checked was unchanged.

**Eight findings, all `E4`, no E1, no owner decision, and no recorded number or verdict moves. All fixed.** I re-ran all 33 perturbations against the old tests, after clean controls of the four files. 25 passed, which confirms the findings. Of the 8 that failed, the counts goldens alone caught three, as V2 says, the count and name tests beside V8 caught its one, and P8 is the lens's own retraction. Against the new tests, all 33 fail, and so does the past-the-cap pin's perturbation. One claim was overstated: the lens said a kNN task's values were untested under a wrong replicate or model, but `test_a_knn_task_keeps_every_archive_s_field` catches both through the kept fields' names. V3's kNN half is a saturated assertion beside a working one, and its response half stands.

| # | finding | class | disposition |
|---|---|---|---|
| V1 | `test_the_verdicts_are_the_outcome_map_s` compared the two enums' value *sets*, so swapping `TRIGGERED` with `SURVIVED`, or `NOT_APPLICABLE` with `TRIGGERED`, passed it and all 216 tests in the four genuineness and outcome files. The docstring's own case, "a not-applicable gate must not become a trigger", is such a swap | `E4 · verdict · latent` [M] | name-to-value equality, and `NOT_APPLICABLE` and `TRIGGERED` each mapped by value to their own member. Both swaps fail it. The gate is unwired today |
| V2 | three routing rules were pinned only by the exhaustive cell counts: Outcome 8 reached without a Phase-5 verdict, Outcome 8 outside the null zone, and the verdict/zone mismatch refusal firing in the indeterminate zone each failed only the counts, which re-pin by being updated. The module docstring says the per-clause tests carry the routing | `E4 · verdict · latent` [M] | two exhaustive rule tests over the input space, with §7.4 Outcome 8 and §7.7's "the 1 / 8 split is fixed by the Test A verdict" as oracles. All three fail them; the docstring is now true |
| V3 | `run_task`'s response wiring was tested on a fixture where the response moves no p-value (`weekly_1` replicates 1 and 2 read 0.6364 and 0.2273 at `RESPONSE` and at zero), so a type-I or ToD worker reading a zero or halved response, and a response job computing one kind or the wrong replicate, passed everything. A worker dropping the response would test (a-ii)'s seven arms as null arms under a record stating the fitted response | `E4 · verdict · latent` [M] | a uniform response of 2.0, asserted to differ from zero and from half, for the type-I and ToD workers, and a response task against `response_statistics` for each kind. The kNN task's saturated value assertion now reads `diurnal_1`'s replicates 3–4, which differ |
| V4 | the only stream pin, `test_a_replicate_reads_the_stated_field`, compared one p-value on a lattice of 22, where stream 101 and design stream 1 both read 0.1818. Nothing pinned the structured arms (110–116), the placements (30–33) or the recall plant (34) to their numbers on the draw. Chunk 2's V3 in the other module | `E4 · record · latent` [M] | the block's scores and gaps compared with a rebuild from the literal key, for eight arms, four placements and the recall plant. All six stream moves fail. They confirm the code at `302db20` draws the registered streams, not what the `95acd4d` records drew |
| V5 | since K7 the table check refuses before the commit checks, so the null-head and commit-mixing refusals could be deleted unseen, and the table test's edits kept the old task's jobs, so the jobs check refused every case before the table was read | `E4 · record · latent` [M] | the commit tests build on two kNN blocks that are both on the table, with an attested mirror; the table test rewrites each record as its task writes it, with a mirror that composes |
| V6 | no test composed a whole run: eight arms, seven cross-checks, the ToD-matched placement and the three scan parts. Dropping the ToD placement, two models or diurnality each passed | `E4 · none · latent` [M] | `TestTheWholeRun`, composing as no stand-in with every part read, and a mirror in which a rejecting ToD placement fails (b) |
| V7 | `test_a_driver_in_another_checkout_is_refused` reached the dirty-flag refusal, not the mismatch check, which could be deleted | `E4 · record · latent` [M] | a second checkout nested in the code repository's ignored `.venv/`, which git reads as a clean path, so only the mismatch check refuses; the code's own driver starts |
| V8 | `test_stage_two_is_what_needs_the_response` read `A & (M − K)`, and K is every structured model, so it asserted `not set()` | `E4 · none · latent` [M] | stage 1 holds no (kind, label) that needs the response. A stage-1 structured arm fails it |

**Past the cap, fixed:** the exempt commit `RECORDS_BEFORE_STATED_STREAMS` could be set back to `64b64ad`, the value lens 2's C2 corrected, with every test green, since the tests read the constant. A test now pins it to `95acd4d`'s full SHA, with `docs/phase4_diagnostics.md` 2026-10-16 as its oracle.

**Cut list, left:** `load_calendar` moving every start by an hour passes a test that reads event ids (production's digest check refuses it); the provenance test's host and worker count are unread; a test reads its own fixture log rather than the driver's output, which fails loud at composition. Lead 7's fixtures match the recorded shape.

**Chunk 3's vacuity lens is done.** Its linear lens follows.

### Lens 8 — line by line, pass A: the source (at `2a2fd8b`)

The chunk is 4,678 lines, so the linear lens takes two passes. Pass A read all 2,107 source lines, including §6.8.6's gate-validation runner (`runners/genuineness_validation.py`), which this round built and no line-by-line reading had covered. It also read the code the source calls and is called by: `outcome.py`, the enrichment control's blocks and composer, the aggregator's §6.8.6 row, the event-set engine's arm slots, and both drivers. It treated `265803a`, `3be88d0`, `5125b85`, `e74cb8a` and `8a93f37` as new.

**Eight findings, one E1 the owner decided (L4, binding text). No recorded number or verdict moves.** I re-ran each before adopting it, and each code fix fails when reverted at its call site, 8 checks.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | the §6.8.6 lock-in row checked the validation's τ against the runner's own literal 3, while every other row reads `SUBPATH_TAU_HEADLINE`. The runner's three other literal geometry values are checked against their canonical owners. With τ_s* moved to 5 in a copy, the event-set row expected 5 and the §6.8.6 row 3, and a validation at 3 passed the echo audit | `E4 · verdict · latent` [M] | the runner reads τ_s* from its one definition, and the row reads it as the others do. A test pins both by their source, every `sub_window_tau` row of the table included. Reverting either fails it |
| L2 | **two more adjudication reasons were mine and false.** The `invariance` reason on `genuineness.py:293:100` and `:294:106`, a term common to every window that shifts every leverage alike, holds in exact arithmetic. In float64 the mutated constant, multiplied by m(m−1) or mn instead of divided, is coarser than the whole leverage spread: at the registered geometry 14 and 40 of the decile's 45 windows changed | `E4 · record · actual` [M] | a test against direct removal, at a common effect near 1 and a per-window spread of 3e-5, kills both, and none of the other nine mutants on those lines. The campaign reads **195 closed, 238 declined, 87.9 %** |
| L3 | three `default` reasons on `genuineness_control.py` were untrue as stated. The docstring's "0 of 10 at 3" reads 5 of 10 at 11 eggs and 1 of 10 at 59 s, and no test passes `es_floor_fraction`. The claims hold at the real defaults | `E4 · record · actual` [M] | the docstring states the count's sensitivity, and the three reasons say what was measured; the fraction mutant reads the same 10 of 10 and 0 of 10 |
| L4 | **for the owner:** a gate-`not_applicable` rejection whose decomposition localises nothing (192 cells, `NEITHER` locus) is labelled "mixed patterns" by §7.7's sentence, while the same rejection with a surviving gate is refused as having no clause, and §7.5 defines "mixed patterns" as falling between named outcomes | `E1 · record · latent` [V] | **owner, 2026-11-05: refused, as their surviving-gate twins are** (amendment 2026-11-05, second entry; §6.8.6, §7.7, `proposal_v2.tex` §5.1 and its PDF). A gate with no verdict localises nothing. Chosen over the label "unanticipated patterns" and over leaving §7.7 as written. The 192 carry no pre-committed label, as their twins do not, and each still states Phase 4's corroboration. 5,240 cells reach a named outcome before and after; §7.5 falls from 640 cells to 448, and refusals rise from 1,320 to 1,512. This reverses the `NEITHER` half of lens 3's I7 |
| L5 | the validation's PBS header said a failure "demotes Outcomes 6 and 7", which the ninth entry made 1, 4, 6, 7 and 12; `genuineness.py` named the small control as the gate's validation and not the registered runner | `E5 · record · actual` [M] | both corrected |
| L6 | since K7 three of the composer's count guards cannot fire in production: a second record for a placement or the response, and a response short of its archives, are refused by the table check first. The commit and stream refusals stay reachable | `E3 · none · unreachable` [M] | **kept**, as the stated contract, each marked as owned by the table check; the four tests named for them say the table check refuses those cases. **Dependents checked:** only the driver's `compose` and `fit_response` reach them |
| L7 | the small control and the runner each aggregate their eggs themselves, not through `Window.network_z_series` as the floor's baselines do, while the control's docstring said every piece was "reused verbatim … rather than a parallel one". They agree today to 1.8e-15 relative | `E4 · none · latent` [M] | two tests pin each against the bridge on the same trial sums at 1e-12, and the docstrings say so. A 2⁻²⁰ drift in either fails its test. Re-plumbing through the bridge is not taken: it would move the runner's output by an ULP for no measured gain |
| L8 | `fit_response` read a response value's fields unchecked, so a malformed record reached the caller as `TypeError` or `KeyError`, one step past I8 | `E3 · record · unreachable` [M] | a value that is not a statistics record is refused with `ValueError`. **Narrowed:** the lens also proposed refusing a value of another kind; `fit_structure_response` already does, so that half would have been a second guard of the same type. A test pins each refusal apart |

**Hand-offs answered.**
- **K7 beside K2:** see L6. The commit and stream refusals stay reachable in production; only the tests had masked them, which lens 7's V5 fixed.
- **C1 against §7.5:** C1 agrees with §7.5 on the 448 cells with a base pattern, or that §7.5 already reads. The 192 others are L4.
- **`_ReplicateSpec.injection`:** both statements are true in their scope. The seed leaves the injection out, so arms sharing a slot draw one stream, which pairs the burst arms; every in-repo control has its own slot; and the burst driver shares one under its own seed, as its header says.
- **`_gate_read` against `run_gate_on_archive`:**
  - their year, baseline and statistic rules differ, all harmless on iid synthetic windows, and the runner states its rules;
  - at its defaults the small control's year axis cannot trigger at all (four years at a quarter each), so only the registered read tests a year.

**Cut list, left:**
- `load_calendar(expect_sha=…)` has no production caller;
- `SeedSequence([RNG_SEED, 120])`, `era_uniformity`'s replicate 120, spawns the same children as the validation's uniform replicate 0, though no registered count shares a draw;
- `__post_init__` checks 3 of 14 fields, behind the config check;
- an empty egg axis raises `ValueError` from `min()`;
- an off-table task computes before it is refused;
- two comments.

**Should have belonged to:**
- L1 to the seams lens and L7 to the reuse lens, neither on this chunk's roster;
- L2 and L3 to the campaign's adjudication;
- L4 and L5 to the claims lens;
- L6 and L8 to the invariants lens.

### Lens 8 — line by line, pass B: the tests (at `8392c09`)

The last lens on this surface. It read all 3,320 test lines, with the four source modules, `test_outcome.py` and `outcome.py`, the drivers, and the enrichment control's stream tests. It treated as new `2a2fd8b`, `3b08d21`, `6c8dfaf`, `8392c09` and the chunk's lens commits.

**Eight findings, and one question for the owner (L1, a proposed E1 touching §7.2, §7.4 and a recorded measurement).** The other seven are fixed. I re-ran 24 perturbations against the old tests and the new. The 19 no test saw pass the old and fail the new; four of the routing mutants failed only the cell-count goldens before and now also fail a rule test; and the record-response check, already caught, is caught by one more test.

| # | finding | class | disposition |
|---|---|---|---|
| L1 | **for the owner:** Outcomes 13, 11 and 2 are assigned on the §7.2 verdict alone, though §7.4 writes zone conjuncts the assembly does not read, and `OutcomeInputs` has no B or C zone. A marginal Test A with enrichment reads Outcome 13, with a basis stating "null or indeterminate zone". An Inconclusive verdict never reaches §7.5, which §7.2 names. Every Suggestive null reads Outcome 2, though 6 of its 8 §7.2 cells have an indeterminate B or C, not "all tests clean null" | `E1 · verdict · latent` [M] | **decided by the owner 2026-11-06**, below |
| L2 | `test_outcome.py`'s "the per-clause tests above them carry that" was still false after V2 closed three rules: four more rules failed only the counts. Reading the no-verdict route in the marginal zone alone gave a clean Test A Outcome 1, and every test of that route was marginal. `test_outcome_4_is_exactly…` asserted the stale "not TRIGGERED", and its "and no other" had no assertion | `E4 · verdict · latent` [M] | exhaustive rule tests for the no-verdict route, Outcome 5 and the §11 refusal, and the Outcome-4 test made an iff that reads `SURVIVED` |
| L3 | the registered validation's year, sliver, integrity-tertile and decile leave-outs had no oracle. Each removing nothing or one window, and the sliver being the best tertile's, passed all 41 tests. A year or sliver that removes nothing reads a share of 0, cannot trigger, and raises the uniform arm's count in §6.8.6's verdict | `E4 · verdict · latent` [M] | the replicate's own draws are rebuilt, a permutation then the metrics, and each leave-out's share and effect are checked against the Gram-matrix statistic, in both arms |
| L4 | the small control's tests named for c and for the sliver read neither: every leave-out could stay at the default c, and the sliver could be any windows of that share | `E4 · none · latent` [M] | one leave-out of each kind against `effect_size` at c = 1, and the sliver's effect against its mask |
| L5 | §6.8.6's driver was the only verdict driver no test ran, and the lock-in gate reads the commit it stamps. Its moved-while-running refusal, its stamp at start, and its start check could each go unseen. It was built after the `scripts/` round closed | `E4 · record · latent` [M] | `TestTheDriverVouchesForItsVerdict` drives `main` through all five of its refusals and the stamp |
| L6 | `test_both_arms_must_hold` read one arm, so `passed` could drop the uniform half, and the test beside it was saturated at `pass_count` 2 of 1 replicate | `E4 · record · latent` [M] | the carrier held with the uniform arm surviving, triggering and not applicable, and `pass_count` 1 |
| L7 | three guards' other halves went unread: `unmoved`'s cleanliness, so a record computed with `src/` edited would carry the clean commit; `fit_response`'s cross and kind conjuncts; and `_record_commit`'s `unknown` sentinel | `E4 · record · latent` [M] | a test or case for each, and each fails when its half is dropped |
| L8 | nine false or stale texts, including **my pass A docstring** naming the table check where the plan check refuses; "// 3" and "// 10" in a tertile test, gone since `3be88d0`; a stale "left alive" note citing removed lines; **"a statistic near 2" in my leverage test**, where the statistic is near 0.002 and its terms are near 2; and `outcome.py`'s "576 cells in all" | `E5 · none · actual` [M] | each corrected, and `test_a_stage_two_record_run_with_another_response_is_an_error` now runs such a record, where it had duplicated its neighbour |

**L1, decided 2026-11-06.** The owner took the option that follows §7.4 with Outcome 11 widened to the residual (amendment 2026-11-06; `docs/phase6_diagnostics.md` 2026-11-06). `OutcomeInputs` now requires the B and C zones. Outcome 2 reads all three, Outcome 11 is the residual, and a clean B or C without Test A and enrichment beside a marginal Test A go to §7.5. A non-rejecting verdict the §7.2 table does not give for the zones is refused. 14 of 15 revert checks fail the new tests; the 15th, `window_robust=False` in that check, is equivalent, because Test D gates only a rejection. **My estimate below was wrong by a wide margin in one place:** "of order 280 of the 1,450", from uniform-p arithmetic, was about 400 in rate (28.2%). Test C's gap cell, which uniform p cannot see, adds 11 points of that: under the null its fold interval excludes 0.5 on 16.5% of replicates. That is held as a new question for the owner, and nothing was changed for it. The paragraph as it stood before the decision:

I read the routing and the text, and it stands: §7.2 itself names the splits the code does not make ("toward Outcome 2/11", "to Outcome 11 / §7.5"). The assembly is unwired, so no verdict moves. The recorded table in `docs/phase6_diagnostics.md` 2026-10-10 comes through this function (Outcome 2: 1,450; 11: 422; 13: 13). By uniform-p arithmetic only, about 0.6 of the 13 would be marginal Test As, barely touching 0.016, and of order 280 of the 1,450 have an indeterminate B or C, which moves the 2/11 split and not the event-linked total. Every lens before this one read the routing against the verdict, not §7.4's conjuncts, because `OutcomeInputs` has no field that would prompt the question.

**Cut list, left:** two tests in the wrong class (`test_knn_blocks_compose_into_the_model_s_cross_check`, `test_files_that_are_not_task_records_are_ignored`); a `first-missing` id that is present and null; `_report`'s and `_temporal`'s unused parameters; two message pins against CLAUDE.md's rule; the "correlated pair" reason, stale since 2026-07-29; `test_each_arm_has_its_own_stream`, whose 120 and 121 have no binding oracle; "the aligned first" in the recall test, which reads nothing because the aligned placement draws nothing there; and `assemble_base_outcome`'s Returns, which omits `section_7_5`.

**What I got wrong.** Two of pass B's texts are from my pass A hours earlier. Separately, seven of my adjudication reasons fell across this surface's two source passes, each written from reading and not from a run: a reason stated from reading alone is weak evidence.

## 4. The surface's one mutation campaign (`ctlrest`)

Run once for all three chunks, as the owner's reduced roster set it (`44022c0`), after every lens before it. The setup, scoring and adjudication are in `scripts/hpc/mutation/campaigns/README.md`, and each mutant left alive has its reason in `ctlrest/adjudication.tsv`.

**Scored 2026-11-03, adjudicated 2026-11-05.** Atlas `1031066` at `0316745`, 2,025 mutants: **78.0 % first pass** (1,525 of 1,956 decided), **87.9 % after the new tests** (1,720 of 1,957). 195 mutants were closed by tests written for them, each killed on replay. 238 are equivalent or declined, each with a reason. *(This read 87.7 %, 191 and 242 until chunk 2's linear lens, L2, and 87.8 %, 193 and 240 until chunk 3's, L2.)* 64 errors and 3 hangs were loud. **No `src/` defect was found: every gap was in the tests.** The gaps that mattered:
- the leap rule was never tested on a century year;
- the kNN archive's window feature, distances, lag and scores were tested only against the module's own consistency;
- the validation runner's statistic and leave-outs had no independent oracle;
- the production task table that names the 2026-10-21 verdict's records was unpinned.

**Handed on.**
- To chunk 2's linear lens: `_burst_window_fraction` builds per-second arrays, several alive at once: 6.4 GB RSS for `TestBursts`' 3,000-day grid. It scales with the span's seconds. Atlas holds it, so this is not a defect. But the one test that needs it decides nothing a 7.8 GB workstation can replay beside a second shard.
- To the mutation harness (`scripts/mutation/covmap.py`): the coverage map cannot see lines run only inside fork-pool workers. A survivor there was selected by its module's file entry, not by the tests that reach it.

**What I got wrong while adjudicating.**
- I read six OOM kills as runaway mutants. They were one unmutated test that peaks at 6.4 GB, run on two shards at once. Four of the six are killed once it is deselected.
- My kNN lag test passed for the wrong reason: from day 1 of four, the mutated slice wraps onto the right two days.
- I kept the replay's state in `/tmp`, and two WSL restarts cost two partial replays.
- When rebuilding, I took the survivor list from Atlas's slimmed result records, which lack the line spans. The first relaunch scored every mutant `harness_error` and was discarded within a minute.
- A completion waiter took its PID from a `pgrep -f` pattern that matched its own command line.

None of these reached a verdict.

## 5. The round closed, 2026-11-06

| chunk | lines at opening | lens passes | numbered findings | E1 |
|---|---|---|---|---|
| 1: generators, criteria, anchor | 3,515 | 9 | 65 | 1 |
| 2: the Phase-4 library | 3,715 | 6 | 40 | 2 |
| 3: the composer and the gate | 3,390 | 6 | 48 | 8, and part of a ninth |
| **the surface** | **10,620** | **21** | **153** | **11, and part of a twelfth** |

Each E1 went to the owner with its evidence before any edit, and each decision is an amendment of 2026-10-30 or 2026-11-05 or 2026-11-06. No finding moved a recorded verdict. One recorded table was re-read: the split of Outcomes 2 and 11 in `docs/phase6_diagnostics.md` 2026-10-10.

**What it changed.**
- **§6.8.6 was not really reconciled.** Its instrumental trigger chose windows by leverage on the statistic, which collapsed a uniform effect. It now chooses on the §6.9.4 integrity metric, a gate with no verdict is no longer read as a survival, and its validation is required at lock-in.
- **The §7.8-D3 anchor quarantine** had the wrong boundary, and it was widened lens after lens, then found every script and notebook by walking the project.
- **§7.4's Outcomes 2 and 11** now read what they say (amendment 2026-11-06).
- **The mutation campaign** went from 78.0 % to 87.9 % and found no `src/` defect: every gap was in the tests.

**The round's gate step, X1: declined, with the number.** The question was whether the binding-quote gate should read a quotation attributed only by a §-number. I measured it with the gate's own pairing and window across Study 1's `src/`. It reads 55 more fragments, of which 35 are in the pre-registration and 20 are not. Of the 20:
- 7 are paper titles in a `References` block;
- most of the rest are another document's §-numbers (the proposal, the Phase 1 spec, Study 2's binding text), history a docstring reports as superseded, or words in quote marks that quote nothing.

None was a stale quotation of binding text, so the widening would have caught nothing and needed an allow-list about as long as its findings. A §-number does not name a document, and the gate's rule of attributing by document name stands. One phrase with no source in any binding document, in `enrichment._lag_correlations`, lost its quote marks. X1's own docstring, `genuineness_control.py`, names `pre_registration.md`, so the gate reads it.

**The red test from chunk 2's pass B, fixed.** `test_the_chunk_size_does_not_change_a_lagged_archive` asserted equal bytes and passed only under a thread cap, which my test runs always set. At OpenBLAS's 12 threads, 147 of 380,160 cells differ by at most 4.2×10⁻¹⁴ relative: the matrix product's split between threads depends on its shape, and a shorter chunk has another. At 1, 2 and 4 threads every cell is equal, and each chunking repeats exactly at each of those counts and at 12. Every one of the 46 calibration jobs pins one thread, so no recorded run is exposed. The test now reads `allclose`, its oracle being the lag's continuity, and it still fails when the lag restarts at each chunk. The simulator was left alone: pinning threads there would change a production path to satisfy a test.

**What the round got wrong.**
- Seven of my adjudication reasons were false, each written from reading and not from a run.
- A completion waiter took its PID from a `pgrep -f` pattern that matched its own command line, and a subagent's did the same and sat for 25 hours until the owner asked.
- I read six OOM kills as runaway mutants. They were one unmutated test at 6.4 GB.
- Two WSL restarts cost two partial replays, because the state was in `/tmp`.
- My L1 estimate, "of order 280", was about 400 in rate, because uniform-p arithmetic cannot see Test C's gap cell.
- The red test above was mine, and my own runs could not show it.

**Carried out of the round.**
- **For the owner:** Test C's fold interval excludes 0.5 on 16.5 % of complete-null replicates, 45 of the 48 with p ≥ 0.20 from below, and that alone holds 41 replicates out of Outcome 2 (`docs/phase6_diagnostics.md` 2026-11-06).
- **Owed measurements:** the burst run (pilot first, its PBS re-pinned), and §6.8.6's gate validation after §9.
- **Cut lists, left as each lens recorded them.** Chunk 3's pass B includes two tests in the wrong class. `assemble_base_outcome`'s Returns was fixed with L1.
- **To the mutation harness:** the coverage map cannot see lines run only inside fork-pool workers.

