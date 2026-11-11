# Test provenance audit — 2026-08-12

An audit of whether this repository's test suite constrains its code or merely
accompanies it.

**Motivation.** Every test here was written by an AI agent, in the same session,
immediately after that same agent wrote the code under test. In the requester's
words: *"students setting their own final exam question paper, and then passing
with flying colours."* No part of the suite had ever been checked against an
oracle it did not itself author.

Two instruments were used, because neither is sufficient alone:

1. **Mutation testing** — 8,570 injected defects across 121 modules, measuring
   whether the suite notices when the code is wrong.
2. **Oracle provenance audit** — 1,531 test functions graded on *where the
   expected value came from*, by thirteen independent reviewers.

The second exists because the first is structurally blind to the failure mode
that motivated the audit. A golden value recorded from the implementation is
*killed* by every mutant that changes the output, scoring perfectly while
validating nothing. Mutation testing cannot see that; only reading the oracle
can.

---

## 1. The headline

> **Correction, 2026-09-23 — 75.3% is not reproducible either.** Two defects in the
> records beneath it, both found by the review of the harness itself
> (`docs/mutation_harness_review_2026-09-23.md`, round 2, invariants lens):
>
> 1. **717 kills ran no test.** Every `killed` the `timeouts` (570) and `uncapped` (147)
>    cluster phases wrote has empty output and took 0.07–0.38 s, on selections of up to
>    47 test files. Jobs 979296[] and 979297[] ran under the interpreter with no pytest
>    that `2fa2eda` found in the first `fullsuite` attempt the same day; that commit's
>    "no published number was ever affected" was true of `fullsuite` and false of these
>    two. The clean `fullsuite` run let **78 of the 147** `uncapped` ones survive the
>    entire suite. Scored `error` — the harness's own rule for exit 1 with no output
>    since `2fa2eda`, now applied at the merge too — the audited records give **71.5%
>    (4,750 / 6,643)**, with the 576 timeouts undecided again. No resolution of the
>    unknowns reproduces 75.3%: the 570 re-opened timeouts and the 34 `uncapped` kills
>    without a clean verdict can put it anywhere in **[65.9%, 74.2%]**.
> 2. **1,055 of the 1,323 "unreached" mutants were reached.** Coverage names a
>    multi-line statement by its first line, and the zero-coverage pass looked mutants up
>    by their own line: the `8` in `date(1998, 8, 5)`, inside a `frozenset` literal
>    every importer executes, was "unreached" — **1,017** such mutants at the audited
>    tag (first counted as 973, before decorator lines; seams lens S2). **38** more sit in
>    `reduce_staged`'s forkserver workers, which coverage did not follow into the child
>    process (§6 recorded them and adjusted the count, not the rate; seams lens S3). Before
>    that pass rewrote them, 875 of the 1,017 and all 38 had been recorded `survived`.
>    Restoring only the 38 gives **71.1% (4,750 / 6,681)**. A seeded sample of 30 of the
>    others, run at the audited tree: 20 survived, 3 killed, 7 timed out — so correcting
>    this lowers the rate further, by an amount not yet measured.
>
> The Tier-2 figure moves with (1): 90.0% (6,492 / 7,213) is **87.5% (5,810 / 6,643)** on
> the same basis, and 112 of the survivors it implies were never adjudicated, because
> they were recorded killed. (2) is in neither figure. Both numbers stand as bounds, not
> results, until the owed re-run (§9) decides the 570 re-opened timeouts, the 393
> quarantined `fullsuite` mutants (the 34 among them) and the 1,055 reached ones — with
> a coverage map re-measured at the tag, since the recorded shards cannot be verified
> against any tree (seams lens S2). Both defects ran in the direction that flatters
> the suite, as the 2026-08-17 one did.

> **Correction, 2026-08-17.** This section reported **79.5%** for five days. The true
> figure is **75.3%**. The `fullsuite` pass contributed nothing, and the +301 kills
> credited to it came from a job whose compute nodes had run out of `/var/tmp`: pytest
> could not create its `tmp_path` roots, exited 1 with a full traceback, and the harness
> scored every one of those runs `killed`. Details in "The `fullsuite` pass was
> contaminated" below. The error ran in the direction that flatters the suite, and it
> was mine.

| | | |
|---|---|---|
| **Mutation kill rate, as audited** | **75.3%** | 5,432 / 7,213 decided mutants |
| **After Tier 2 strengthening** | **90.0%** | 6,492 / 7,213 — measured, §10 |
| Mutants on lines no test executes | 1,285 | coverage-map proven (adjusted, see §6); 686 distinct lines before adjustment. **1,055 of the 1,323 were reached — see the 2026-09-23 correction** |
| Undecided (timeout) | 0 | all 576 settled on the cluster |
| **Tests with a real oracle (A/B)** | **1,023** | **67%** |
| Weak oracle (C) | 469 | 31% |
| **Circular or vacuous (D/F)** | **33** | **2%** |

The kill rate is quoted after the three cluster phases that removed the
compute-bound caveats this report originally carried. Each pass is strictly
stronger than the last on the mutants it touches, and the rate rose monotonically
as the limits came off:

| After pass | Kill rate | Decided | What it removed |
|---|---|---|---|
| coverage-exact | 71.0% | 4,715 / 6,643 | — (laptop campaign) |
| `timeouts` | 73.3% | 5,285 / 7,213 | the 180 s budget; 570 of 576 killed |
| **`uncapped`** | **75.3%** | **5,432 / 7,213** | the 8-covering-test cap; 147 more killed |
| `fullsuite` | 75.3% | 5,432 / 7,213 | covering-test selection entirely — **no change** |

*The `timeouts` and `uncapped` rows are the evidence-free kills of the 2026-09-23
correction: on the records that ran a test, the table reads 71.0% → 71.0% (576
undecided) → 71.0% → **71.5%**, the last because `fullsuite`'s 35 genuine kills were
masked by those phases' records, not "no change".*

### The `fullsuite` pass was contaminated

`fullsuite` exists to answer the obvious objection: that a "survivor" might merely be a
mutant whose killer lives in a test file the selection missed. It was meant to re-run every
survivor against the entire suite. **It re-ran 1,535 of the 1,928 cleanly** — see the
correction at the end of this subsection.

It first ran as Atlas job **979356**, which exhausted the compute nodes' `/var/tmp`.
pytest could not create its `tmp_path` roots, failed, exited 1 with a full traceback —
and `run_tests` scored exit-1-with-output as `killed`. 393 of those verdicts were
preserved into the merge as "legitimate". They are not.

The two populations cannot both be right:

| Source | killed | survived | kill rate |
|---|---|---|---|
| preserved from 979356 (`/var/tmp` exhausted) | 310 | 83 | **78.9%** |
| clean re-run, 979382 + 979843 | 35 | 1,457 | **2.3%** |

The tell is runtime. Reaching a genuine failure means running much of a ~40 minute
suite; the clean run produced **no kill faster than 60 seconds**. The contaminated run
produced 109 under 60 seconds and 81 under 30 — the signature of pytest dying during
setup. Quarantining the preserved file and re-merging, the clean `fullsuite` pass
changes **zero** verdicts: all 35 of its kills were already dead from earlier passes.
*(2026-09-23: "already dead" by the `uncapped` pass's evidence-free kills — §1's
correction of that date. On the records that ran a test, these 35 are `fullsuite`'s own,
and the pass moves the rate from 71.0% to 71.5%.)*

**What this does to the conclusion.** The headline falls from 79.5% to 75.3%. But the
substantive finding is *strengthened*, not weakened: the whole suite kills essentially
none of the covering-test survivors beyond what the covering tests already killed. So
selection was not manufacturing survivors — on the evidence of the 1,535 the clean run
covered.

**Correction (2026-09-23): the quarantine did not cascade.** The two populations in the
table above are *disjoint* — the clean re-run was built to skip the 393 while they were
still thought legitimate, and nothing re-ran them once they were quarantined. So of the
**1,781** audited survivors, **1,422** faced the whole suite cleanly and **359** have
covering-test verdicts only. Three figures in this report were written before the
correction and carried the contaminated merge: "~1,480" survivors (the 79.5% merge's count;
the audited count is 1,781), "the 345 that die" in §9 (310 + 35 — the 310 are the
quarantined kills; 35 died), and "the same population" in `run_slice.py`. The table's
1,451 was job 979382 alone; with 979843's six it is 1,457. Recounted with
`final_report.merge` over `~/gcpsig-review` and intersected with the quarantined file
(claims lens C1). The 359 have not been re-run; the prediction committed before any
re-run is that at most 3 would die, since the clean pass killed 35 of 1,492 and every
one of those was already dead — a move of at most 0.05 points. *(Written the same day,
before round 2 found the 35 "already dead" only by evidence-free kills; the prediction's
count — at most 3 of the 359 die — still stands, and its denominator is now the 71.5%
basis, where 3 kills move the rate by at most 0.05 points too.)*

**How it was caught.** Not by me. A Tier 2 agent working an unrelated chunk noticed that
two identical mutations on adjacent lines of always-1-D arrays had been scored
differently by the campaign — one killed at 482 s, one survived at 2,365 s — re-ran the
kill, found it did not reproduce, and recommended sweeping short-runtime kills before
the rate was quoted. That one observation, offered as an aside at the end of a report
about something else, is what unpicked the headline.

`run_slice.py` now refuses to score an environment fault as a kill
(`_infrastructure_failure`). Runtime is deliberately *not* a criterion — a fast kill is
legitimate when a mutant breaks an early import — only the fault signature is.

**The crude worry is not borne out.** Tests that simply assert whatever the code
produced are 2% of the suite. Where the project claims a mathematical oracle it
usually has one: the shuffle-product test builds its expected value from an
independent recursive Reutenauer implementation; `network/test_statistics.py`
derives identity, equicorrelation and rank-1-block spectra in closed form; the
MMD estimator is checked against a brute-force double loop; the permutation
p-value `(1 + #ge)/(B + 1)` is both correct and genuinely pinned.

**The real problem is the 31%, and it is not randomly distributed.**

---

## 2. The systemic finding

Thirteen reviewers, working independently on disjoint shards, converged on one
sentence in different words:

> **The suite is rigorous on pure functions and self-referential at the joints.**

The `controls_runners` reviewer put it most precisely: *"composed runners are only
ever run in the state that passes, and their verdict booleans are asserted True
and never False."*

This follows mechanically from how the code was written. Write `f`, then test `f`
against Chen, or Gretton, or Yor — a reference you can look up. Wire `f` into `g`
into `h`, and there is no reference to look up, so the test degrades into "call it
and check the shape."

The consequence is that **the suite is strongest where a bug is least
consequential and weakest at the gates that decide whether a result is
reportable.**

### 2.1 Four mechanisms behind the weak tests

Each was found independently in more than one shard.

**Fixtures that route execution past the code under test.** The most damaging,
because coverage looks fine. In `tests/supervised`, the only test asserting on
`level_share` uses a fixture with `total_mmd_squared = -0.0141`; a negative total
takes the `else` at `test_b.py:387`, so the live share computation at `:381` never
executes — 52 surviving mutants from that one cause, including the level
off-by-one. In `tests/anomaly`, only 9 of 76 enrichment tests enter the bootstrap
resample loop (13 return early on `events=[]`). In `families`, all 53
`_top_decile_mean` calls have k=1, so family #2's frozen primary operator never
averages. In `l2`, the corpus substrate lands on a lattice of spacing
1/MAD_SCALE, so rescaling maps lattice points onto lattice points and 1.349
becomes exactly 2.0 — which strict `>` rejects, leaving elevated bins at 70 → 70.

**Tests that never call project code.** `paths/test_signature.py:284`
(time-reversal) exercises `iisignature` directly and deletes the arrays it builds;
`supervised/test_test_c.py:397` builds its own sklearn `StratifiedKFold`. Both are
counted as project validation while touching zero `gcpsig` lines.

**Assertions that bound only the non-rejecting direction.** `TestFwerCalibration`
asserts `family_rate <= 0.12`, which passes if every adjusted p-value is 1.0.
`uniformity.py`'s gate is exercised only on N(0.5, 0.03), five times its critical
value.

**Boundaries probed near, never at.** `gcam.py:397` admits `wc:-1`; `gcam.py:363`
drops `abs` and stores `-1e300` as `-inf`; `bin_manifest.py:233` likewise. The
`binning` reviewer named this as its shard's systemic pattern.

---

## 3. Findings that touch pre-registered commitments

These are separated from ordinary test debt because they bear on protocol
compliance, not code quality. **18 tests carry a `spec_contradiction` flag.**

### 3.1 The Phase-1 gate predicate is unconstrained

`acquisition/validate.py`'s `tolerance_passed` predicate in `reproduce_stouffer_z` (line 573 at the time; docstrings have since moved it) decides whether the project reproduced GCP's
published Stouffer Z = 7.31:

```python
tolerance_passed = not math.isnan(z_value) and abs(z_value - target_z) < tolerance
```

The coverage map confirms this line **is executed** by `tests/acquisition/test_validate.py`.
All five of its mutants survive — including `<` → `>`, which inverts the gate so it
passes precisely when Z is far from target; `-` → `+`; and the removal of `abs`.

The test that would exercise it, `test_reproduce_stouffer_z_full_archive_target_7_31`,
is `xfail(strict=False)` against a nonexistent `data/processed`: it XFAILs in 1.8
seconds having computed nothing. Blocked-by-data is honestly disclosed. The
untested predicate is not — and it could have been tested on a synthetic report
with a known Z at any time, needing no archive.

*(2026-11-11: that test is now `test_section_11_reproduction_on_the_full_archive` and runs
§11's two checks, which amendment 2026-11-10 (seventh entry) put in place of a band on 7.31
(`gcpsig.acquisition.reproduction`). The predicate above is still `reproduce_stouffer_z`'s
and is still pinned by `TestToleranceGateDecides`.)*

This is the review's signature case: **the line has coverage.** `pytest --cov`
with `fail_under = 80` reports it green. Only mutation testing separates
"executed" from "checked".

### 3.2 The tests defend a divergence from pre-registration §6.6 — **resolved 2026-08-21**

| Source | Says |
|---|---|
| `pre_registration.md:248` | holdout windows **remain** in the ranked corpus and top-k enrichment, "no holdout-vs-corpus exclusion — **matching `gcpsig.anomaly`**" |
| `scan.py:451-453` | `if t in holdout_set: continue` — dropped before scoring |
| `phase4_diagnostics.md:345-350` | "Decision 3 — no holdout exclusion **in the Scorer**… the §6.6 **'exclude holdout from scoring'** discipline lives in the chunk-3 scan driver" |

Reconstructed: §6.6 once said "exclude holdout from scoring" and `scan.py`
implemented it faithfully. §6.6 was later rewritten to say the opposite, asserting
it matches `gcpsig.anomaly`. The code never moved. No entry in
`docs/amendments.md` covers holdout scope.

`test_scan.py:202` and `:489` pin the exclusion, so the suite guarantees the
mismatch is never discovered by accident.

*Ambiguity worth recording:* "matching `gcpsig.anomaly`" may have been written
about the scorer primitive (`score.py`), which genuinely has no exclusion. But
"ranked corpus" and "top-k enrichment" are driver-level concepts, so the natural
reading describes the driver, under which it is false.

**Resolution.** The behaviour is kept and the citation is narrowed. §6.6 binds Study 1's
Phase 4; `docs/proposal_study2.tex` is Study 2's binding document and fixes no holdout
scope, so this is a design choice rather than a breach. It is also the stricter one:
Study 2 residualizes per stratum, so a scored bin that had contributed to its own
stratum's mean would be measured against a norm it helped set — negligible at Study 1's
global geometry, not negligible for rare strata. What was actually defective was the
**citation**: `HOLDOUT_FRACTION`'s comment claimed §6.6 wholesale while matching only the
fraction. Both it and the module docstring now state which half they take and which half
they depart from, and the divergence is recorded in
`docs/study2_translation_a_diagnostics.md`. No test changed.

### 3.3 A second contradiction: cleaning bounds — **resolved 2026-08-21**

`pre_registration.md:110` defined out-of-bound as `> 145 or < 55` (strict);
`clean.py:406` and `test_clean.py:60` both pin `>=`/`<=`. `phase1_acquisition_spec.md`
§6.1 states the narrowing "is logged in amendments.md if and only if…" — it wasn't.
Magnitude is negligible (~2 trials archive-wide, zero in the fixture); the paper
trail was owed regardless.

**The obvious remedy would have introduced a defect.** Changing the code to match the
binding document was the wrong move: checked against the source, GCP's own data page
says *"All trialsums that deviate by 45 or more from the theoretical mean of 100 are
removed and replaced by nulls"* (`global-mind.org/gcpdata.html`). "45 or more" is
`|sum − 100| ≥ 45`, i.e. `≥ 145 or ≤ 55` — **exactly what the code does**. The
pre-registration's paraphrase was the error, and it attached *"per GCP convention"* to a
comparison GCP does not use. §5 is amended; the code is untouched.

A second inaccuracy surfaced in the same sentence: GCP *removes* out-of-bound trials and
replaces them with nulls, while this project *retains* and flags them, reporting the
exclusion as a §8 sensitivity analysis. That is a defensible departure — an invisible
pre-processing step becomes a reported robustness check — but it is a departure, not an
instance of GCP's convention. The amended wording claims GCP's authority for the bound
only.

**Method note.** This is the one item in §3 where reading the primary source changed the
answer rather than confirming it, and it is a caution about the rest: a contradiction
between code and a binding document does not tell you which one is wrong.

### 3.4 Study 2's blinding boundary is not a guard

CLAUDE.md: *"Blinding is structural, not conventional. Modules under
`src/gcpsig/anomaly/` must not have any import path that reaches the event
registry. A pytest test enforces this."*

**For Study 1 this holds.** `tests/anomaly/test_blinding_boundary.py` is a genuine
transitive import walk; a probe harness confirmed it catches a 3-hop indirect leak
`scan.py → controls.leakhelper → registry`. Three bypasses pass — `importlib` and
cross-package relative imports (both disclosed in its docstring) and an eager
import in a **parent package `__init__.py`** (undisclosed: the walk never adds
ancestor packages).

**For Study 2 it does not.** `tests/study2/gdelt/anomaly/test_blinding_boundary.py`
is an **AST token scan with no transitivity**. A bypass harness caught the control
and then passed **11 of 11 bypasses**: `getattr`, `__dict__`, `vars`, `asdict`,
`attrgetter`, cross-package field read, `importlib`, and all four idiomatic sibling
imports including plain `from gcpsig.study2.gdelt.anomaly import enrichment`.
Line 88 excludes `__init__.py`, which references the unblinder via PEP-562 laziness
that no test pins.

The `controls` anchor quarantine (§7.8-D3) is transitive like Study 1's, but has
the same ancestor-package hole, closed today only by untested PEP-562 laziness.

### 3.5 Frozen constants that nothing pins

- **`ANNIVERSARY_MAX_LAG_DAYS = 3.0`** can be set to `399.0` *or* `0.0` with all 59
  golden digests unmoved. The corpus draws commemorative lags from
  `integers(400, 4000)`, so Δ is only an on/off switch and its pre-committed value
  is unconstrained anywhere in [0, 400).
- **`PERSISTENCE_GAP 1 → 4`** and **`values > theta` → `>=`**: likewise unmoved.
- **`DEFAULT_START` / `DEFAULT_END`** (`acquisition/span.py:33-34`) — the analysed
  span — have every mutant surviving, with no test pinning them or tying them to
  `binning.grid`.
- **`LOCATION_LOG10_TOLERANCE = 0.25`** was selected by `location_rule_calibration`,
  which has **zero callers repo-wide** and scores 0 killed / 39 survived. The
  provenance of a locked value rests on dead, untested code.
- **The §6.8.6 10% cap** is circular: asserted as `ADMISSIBLE_SHARE ± 0.001`
  against the constant imported from the module under test; the 0.10 → 0.11 mutant
  survives.

### 3.6 The Outcome-8 control's defining property is unverified

Generator (v)'s whole point is Σlᵢ = 0, so the common factor cancels in the
aggregate. `test_synthetic.py:300` is supposed to pin it. Rescaling the positive
loadings ×1.1 and ×1.25 (Σlᵢ = +0.22, +0.55, cancellation genuinely broken) leaves
**all four assertions passing**. `_balanced_sign_vector` has no direct test.

### 3.7 The XOR response contains no XOR

`controls/runners/xor_ablation.py` performs no XOR operation, and its source
comment claiming "XOR-on vs XOR-off" was false. **Corrected 2026-08-21**: the comment now
says what the control does — it runs Test B on two substrates chosen so XOR *would* cancel
one and not the other (a marginal bias, a common-mode level-1 effect, against a temporal
correlation living at level ≥ 2), and the ablation is in the choice of substrate rather
than in any toggle. That is a real answer to the cancellation critique; it was just not
the answer the comment described. `TestPerLevelXor` in
`tests/supervised` likewise contains no XOR. Both are the project's answer to
Bancel's cancellation critique.

Related, and the sharpest single mutation result in the review: **`engine.py:78`,
`:209`, `:210` — every `np.abs` mutant survives, because no fixture anywhere
produces a negative-going Z.** The reviewer constructed one (top-30% bins pinned
to the grand mean) and measured `sup|Z| = 2.78` versus `sup(Z) = −0.99`, with the
peak moving 7.8% → 46.6%. The sup-envelope's two-sidedness and `peak_index` are
untested **in exactly the deflationary direction the XOR critique concerns.**

### 3.8 The Phase-4 Type-I control cannot fail

`phase4_enrichment_control.py:325` computes the Type-I rate as
`np.mean(np.asarray(p_shuffled_event) < alpha)`. On a boolean array `np.median`
returns 0.0 unless *more than half* the reps are false positives, so the
`mean`→`median` mutant survives. Verified numerically: **a 41.7% Type-I rate — 42×
nominal — still yields `ti_se = 0.0 ≤ tol` and `passed = True`.** Line 324 and the
`and`→`or` at 335 also survive. `test_null_path_type_i_within_nominal:129` asserts
`measured_fp_rate == null_substrate_type_i`, a tautology: both names are `ti_ns`.
**No test anywhere makes `TypeIResult.passed` False.**

`run_era_uniformity_check` (§7.8-D2) returns `ks_pooled`, `ks_block`, `type_i_*`
and **no test reads any of them**; `p < alpha` → `p > alpha` survives.

`uniformity.py`'s §6.8.1/§6.8.2 gate has measured blindness: at the pre-registered
n=200 a permutation test with **double** the nominal Type-I passes ~80% of the
time; at the end-to-end test's n=50 a 5× inflation passes ~28%. That end-to-end
test never reads `result.passed`.

---

## 4. Goldens generated by the implementation

**56 tests** carry the `golden_from_implementation` flag. Two were proven rather
than inferred, by regenerating the fixture and comparing digests:

- **`tests/fixtures/registry_sample.json`** —
  `json.dumps(registry_to_json(parse_registry_html(html)), indent=2) + "\n"`
  reproduces it byte-for-byte (md5 `2afc6453…`), same commit as the parser.
  `test_html_parser_output_matches_canonical_json_exactly:58` is a pure D. The
  other 43 registry tests read the *real scraped HTML* and survive as A/B.
- **`tests/study2/gdelt/l2/test_golden_reference.py:265`** — regenerating with the
  test's own expression reproduced the committed file byte-for-byte (md5
  `a2c27a63…`), confirmed by commit `76d0ca8`.

**What a recorded golden still buys, stated precisely:** real regression value
against unintended change — `MAD_SCALE 1.4826 → 1.0` moves 15 of 20 salience
digests while all 10 chunk-equivalence tests stay green *(corrected 2026-09-11 from "all 12" —
the file's total test count at `76d0ca8`, of which 10 were equivalence tests)*. What it cannot buy is any
protection against a bug present on the day it was recorded. §3.5 lists three
constants it lets through.

A third case is subtler. **`study2/gdelt/acquisition/synthetic.py` is a structural
mirror of the parser**: all three generators fill *exactly* the position set
`schemas.COLUMNS` reads — 31 positions, zero filled-but-ignored, zero
read-but-blank — and it imports `EXPECTED_NCOLS` from the module under test. Same
commit, `242f863`. A codebook-derived generator could not know which subset this
project keeps, so the parse tests are round-trips through one number written twice.
The reviewer closed the hole out of band by downloading real GDELT CDN slices
(`20151113223000.{export,mentions,gkg}`) and verifying all 31 positions, the
61/16/27 widths, `;`-delimited V1THEMES, 7-field V1.5TONE, `wc:`-prefixed GCAM, and
that idx6 is the V2.1 counts variant. Its verdict:

> **"The code is right; the tests could not have told anyone."**

---

## 5. Claims weaker than the documents that cite them

**The byte-identical L1 claim.** `scripts/hpc/README.md` cites
`test_split_matches_coupled.py` as proof that the split fetch/reduce pipeline
produces L1 byte-identical to the coupled one — the claim that makes the entire
cluster run a build-record deviation rather than a protocol change. The test does
compare real bytes, but over 5 parquet files totalling 53,506 bytes, **of which
exactly one — 10,173 bytes, one row — is L1**, backing a claim about 221 GiB
across 20,220 partitions. Per the coverage map it reaches 145 lines of
`reduce_staged.py` and **zero that `test_reduce_staged.py` does not already
reach**. It exercises no resume, no chunk sequence, no raw-deletion assertion
(`delete_raw` defaults True and runs unchecked), no `use_masterfilelist`, and no
EMPTY/ERROR path — where staging ERROR is a real divergence, since
`reduce_staged.py:269` writes no row where the coupled pipeline writes one.
`_manifest_status` projects to status alone, so `n_rows_parsed`, `n_kept`,
`n_bytes` and `http_status` are never compared despite the docstring promising
"same manifest outcomes."

**A stale binding document caused a real past failure and is still stale.**
`CLAUDE.md:51` states the φ grid as c ∈ {1.0, 1.5, 2.0, 3.0}; the code,
`amendments.md:901`, and `test_phi_c_grid.py:21` all say (0.25 … 3.0). Study 2's
grid was once silently copied from Study 1's pre-amendment values and "failed
confidently, not loudly". `test_phi.py` now catches a stale grid — but
`test_the_frozen_grid_contains_the_reference_and_only_positive_scales` **passes on
it**, which the reviewer named the false-confidence test.

**A diagnostics claim refuted by the file it cites.** `phase1_diagnostics.md` item
6 cites `basketdata-1998-08-21.csv` as evidence that "late-day rows omit the final
field", justifying the padding branch at `parse.py:333-334`. All 86,400 rows have
exactly 7 fields, and no test reaches that branch.

**Fixes that shipped without regression tests.** Of the three documented binning
defect waves, `8b1b0f2` and `2f4e474` have real provenance; **`8b88fe8` added zero
tests** for its four binning fixes — including `assign_bins` counting a corrupt
1430 date as bin 94. `test_assign.py` is untouched since `411159d`, its `_dt64`
helper forces `datetime64[ns]` (the one dtype where the guard cannot fire), and the
`TypeError` body at `assign.py:72-76` has no coverage repo-wide. Separately,
`structure/readout.py:83`'s `abs()` was added after external review found
`G_z = −100` classified as `T_global`, and has no regression test.

---

## 6. What this review got wrong

Recorded because an audit that hides its own errors is worth what it says the
tests are worth.

**The first-pass mutation numbers were systematically pessimistic and I reported
them before correcting.** Test selection initially used a mirror heuristic
(`src/gcpsig/a/b.py` ↔ `tests/a/test_b.py`), which records a mutant killed by a
test in another file as `survived`. Correcting against an exact coverage map moved
the kill rate **53.2% → 71.0%** and reversed several module verdicts:

| Module | first pass | coverage-exact | settled (all passes) |
|---|---|---|---|
| `paths/features.py` | 36% ("weakest in the project") | 100% | **100%** |
| `network/phase5.py` | 49% | 100% | **100%** |
| `sweep/provider.py` | 0% | 92% | **92%** |
| `streaming/reduce_staged.py` | 7.6% ("weakest module") | 42% | **46%** |
| `phase4_enrichment_control.py` | 22% | 41% | **61%** |

The last column is after the cluster phases. The direction is the point: every
correction to this measurement, at every stage, moved it *upward*. A cheap
instrument on this problem is biased against the suite, not for it — which is the
opposite of the bias an audit like this most needs to guard against, and worth
stating plainly since the audit's own credibility rests on which way its errors
went.

**A worked example of the same error at finding level.** I reported that mutating
`MAD_SCALE` survives the whole suite. It does not — `l2/test_golden_reference.py`
catches it. My claim came from the mirror pass, which never ran the `l2` tests. The
real finding turned out narrower and more interesting (§3.5).

**`power_sweep.py:1809` was not a defect.** I reported `max`→`min` as a live bug in
the φ-scaling `c` selection rule. The value is used only in an f-string failure
message; selection happens at `tied_sorted[0]` on `:1830`. Effectively an
equivalent mutant.

**An early reclassification rate of "65%" was quoted from n=23.** The true rate
over 2,060 re-runs is 23.3% ± 1.8%.

**The subprocess-coverage caveat was smaller than implied.** Pool-worker bodies run
in forkserver subprocesses where `coverage` sees only the `def` line. That accounts
for **38 of 1,323** unreached mutants (2.9%), not a material share; the adjusted
figure is 1,285. *(2026-09-23: the adjustment took the 38 out of the unreached count
but left them out of the rate too, though the mirror pass had recorded all 38
`survived`; and a larger share was hidden in the same count — 1,017 of the 1,323 sit on
continuation or decorator lines of executed statements, which the zero-coverage pass
could not match to coverage's first-line keys; §1.)*

**The harness itself failed silently on first run.** `gcpsig` is installed editable
and `_editable_impl_gcpsig.pth` hard-codes the original source path, so the copied
tree's tests imported unmutated code and every mutant reported `survived` — a
harness with zero power printing a perfect score. A self-check caught it;
`assert_import_provenance` now aborts loudly on recurrence. A separate bug had the
mirror rule mapping `_verdict.py` to `test__verdict.py`, reporting 19 modules as
untested when their tests plainly existed.

---

## 7. How much to trust the reviewers

Each A/B grade was required to name a concrete source mutation the test would
catch. These were then executed against the real suite.

**837 predictions; 568 landed on a line carrying a generated mutant; 535 — 94% —
were supported.** Per-shard refutation counts ran from 0 (`anomaly`, 58/58) to 10
(`study2_sweep`, 74/84).

Two limits. "Supported" means *a* mutant at that line was killed by the suite, not
necessarily by the specific test named — weaker than the ideal, since another test
may be doing the work. And 269 predictions targeted lines the generator produced no
mutant for (string content, exception types, structural edits), so they are
unchecked rather than confirmed.

Reviewers also refuted themselves. The `controls_core` reviewer graded
`test_synthetic.py:484` a B, predicted it would catch a broken (timestamp, egg_id)
pairing, ran the mutant (`np.tile`→`np.repeat` at `synthetic.py:908`), watched it
pass, and downgraded to C.

---

## 8. What this review does not establish

- **It does not show the code is wrong.** Every finding is about whether a test
  *would notice* a defect, not whether one is present. Where the code was checked
  against an external source it was generally correct — most pointedly the GDELT
  parser (§4) and the GCAM codebook selection, re-derived against GDELT's published
  codebook including its sha256.
- **576 mutants are undecided — re-opened 2026-09-23.** It was retired on
  2026-08-15, when the `timeouts` cluster phase reported 570 killed and 6 error
  and this caveat read "it resolved overwhelmingly toward *killed*". Those 570 ran
  no test (§1, correction of 2026-09-23): the caveat is exactly where it was.
- **Survivors are not automatically test gaps.** An equivalent mutant is
  semantically identical to the original and unkillable by any test. Adjudication
  was per-survivor by the shard reviewers, not automatic. The `fullsuite` phase
  settles the *other* half of this caveat for 1,422 of the 1,781 survivors — those
  were re-run against the whole suite and essentially none died (§1, after removing
  the contaminated verdicts). The other 359 sit in the quarantined set and were never
  re-run cleanly, so for them the caveat stands (§1, correction of 2026-09-23). The equivalent-mutant question is untouched by that and
  is what Tier 2 (§10) addresses.
- **49 mutants (0.6%) are undecided on the cluster, by decision** — 32 at first
  writing, the union across all three phases once each had run. They error there
  with `span mismatch`, and all sit in the three files that carried uncommitted
  working-tree edits at audit time — `projection/fields.py` (33),
  `projection/gcam.py` (10), `families/human_impact.py` (6). The mutant list was
  generated from the working tree; the cluster runs committed state only, so the
  recorded character spans land on different bytes there. `apply_mutant` compares
  `src[start:end]` against the recorded original and refuses to splice on
  disagreement — the guard working rather than failing: without it the harness
  would have applied *some other* mutation while recording this one. Their
  laptop verdicts, taken against the tree this report describes, stand, and
  `final_report.py` enforces that: a cluster `error` may not overwrite a decided
  laptop verdict, or these 49 would vanish from the denominator and flatter the
  rate. Re-tagging so the cluster could decide them would change the audited tree
  and defeat the purpose the tag exists to serve, so they are knowingly left
  (decision recorded 2026-08-12, count updated 2026-08-15).
- **One shard died rather than finishing, and it was luck that it was visible.**
  `fullsuite` shard 5 hit a drifted line past the end of the deployed file,
  raised `IndexError` where the loop caught only `ValueError`, and took the
  remaining six mutants with it — six mutants in six unrelated files, lost to
  queue position alone. They were recovered (job `979843[]`, all six survived the
  whole suite) and the harness was fixed. The reason it belongs in *this* section
  rather than a changelog: the same fragility had a silent form. Had the
  exception come from anywhere between splicing the mutation in and restoring the
  file, the loop would have carried a mutated file into every subsequent mutant
  and produced plausible numbers instead of a traceback. Nothing in the campaign
  would have caught that. Both are closed by `82e9ce9`, but the audit should
  record that the instrument was one exception type away from a failure mode it
  could not self-detect.
- **Grades are per test function.** A weak test in a well-covered area may be
  harmless; a weak one on a gate may not. §3 exists because the grade alone does
  not carry that distinction.
- **The suite was audited as it stood on branch `review/test-provenance`**, with
  uncommitted working-tree edits present in `clustering/cluster.py`,
  `projection/fields.py`, `projection/gcam.py` and their tests.

---

## 9. Reproduction

```bash
python scripts/mutation/inventory.py    tests              out/inventory.jsonl
python scripts/mutation/generate.py     src/gcpsig .       out/mutants.jsonl
python scripts/mutation/covmap.py       --repo . --out out/cov --shard 0 --of 4
python scripts/mutation/covmap.py       --repo . --out out/cov --merge
python scripts/mutation/run_slice.py    --repo . --mutants out/mutants.jsonl \
                                        --covmap out/cov/covmap.json --out out/results.jsonl
python scripts/mutation/report.py       out 'results.jsonl'
```

That reproduces the *method*. It does not reproduce the §1 headline: `final_report.py`
merges five passes from the 2026-08 campaign's own layout (`PASSES` in that file —
`results_%d.jsonl`, the coverage-exact re-checks, `hpc_results/`, `fullsuite/`), and
refuses a root that lacks any of them. Until 2026-09-23 this block ended
`final_report.py out`, which crashed on the file above; placing the cluster files at the
root instead, as `scripts/hpc/mutation/README.md` then said, printed 71.0% with 576
undecided and no warning (claims lens C2).

The three cluster phases that produced the §1 table run on Atlas as PBS job
arrays, one shard per subjob:

```bash
python scripts/hpc/mutation/prepare_phases.py ~/gcpsig-review $OUTDIR
scripts/hpc/mutation/run_mutation.sh timeouts  24   # 1 h budget per mutant
scripts/hpc/mutation/run_mutation.sh uncapped  12   # MAX_COVERING_TESTS=0
scripts/hpc/mutation/run_mutation.sh fullsuite 96   # whole suite per mutant
```

`final_report.py` merges all five passes in order, each under an explicit
override policy (`PASSES` in that file). Operational detail — job IDs, the
preserved-verdict file, the shard-5 incident — is in
`scripts/hpc/mutation/README.md`.

**Regenerate `mutants.jsonl` after any edit to `src/`.** Mutants are recorded as
character spans, so an insertion shifts every span below it and the harness
reports `error` for all of them — 40 of 82 in `xor_ablation.py` after Tier 2
extracted one function from it. Generation is an AST pass over the whole tree
and takes about half a minute (27–29 s for 12,833 mutants, measured 2026-09-23 —
"about a second" before `3acfff1` added a compile check per candidate), so there
is still no reason to work from a stale catalogue.

`run_slice.py --selfcheck` verifies the harness distinguishes a real break from a
no-op before any campaign is trusted. Wall clock for the laptop campaign was
roughly 14 hours on 12 cores with BLAS pinned to one thread per worker; per-mutant
median 2.8 s. `fullsuite` cost **1,123 core-hours** across 1,928 mutants, median
37.8 min each — every input is a known survivor, so `-x` early exit fires only
for the 35 that die, and the rest pay the entire suite. (The `timeouts` and
`uncapped` records do carry `seconds` — 0.07 to 0.38 s for every kill, which is how
they were found to have run nothing; see §1's 2026-09-23 correction. Their real cost
is unknown because they never ran.)

Per-test grades, one JSONL per shard, are at `~/gcpsig-review/audit/`.

---

## 10. Tier 2 — adjudicating the survivors (in progress, 2026-08-15)

The `fullsuite` phase established that the survivors are not a selection
artifact (§1) — for the 1,422 of the 1,781 it re-ran cleanly; the 359 in the
quarantined set were not re-run (§1, correction of 2026-09-23). What it cannot say is which of them are **test gaps** and which
are **equivalent mutants** — semantically identical to the original and unkillable
by any test. That distinction is per-survivor judgement, and this section records
both the policy and the running result.

### The triage that ordered the work

Survivors were mapped onto the symbols named in `docs/commitment_registry.yaml`,
because a survivor on a pre-committed decision rule is a different kind of problem
from one on a progress message. **34 sit directly on registry symbols** — a lower
bound, since the registry names primary functions and not the helpers they call.
Those were adjudicated first.

### What the closed gaps had in common

Three patterns account for nearly all of them, and none is an isolated oversight.

**Boundaries are tested from far away.** Guards are exercised with values deep
inside the rejected region — an epoch index of `-1000`, a diurnal label of exactly
`N_DIURNAL_STRATA` — which proves the guard fires but not *where*. Widening
`epoch < 0` to `epoch < -1` still rejects -1000, so nothing notices that -1 has
become legal. Where a rejected case is uniform (`min` and `max` coincide), reading
the wrong statistic is invisible too.

**`abs()` is everywhere and pinned nowhere.** The codebase uses `abs()`
deliberately for two-sidedness — `|G_z|`, `|Z| ≥ floor`, `|S − μ̂₀|`, `|ρ|` — and
the fixtures are uniformly one-sided positive. Every one of those `abs()` calls
could be deleted with the suite green. The sharpest instance: `classify_direction`
took its `abs()` in response to an external review that found `G_z = −100`
classified as `T_global`, and **nothing was added to hold the fix**.

**Estimator scale is invisible to invariant-style tests.** Every dCor assertion in
the suite — `dCor(x, x) == 1`, affine invariance, `< 0.4` for independent data — is
invariant under squaring, so returning `dCor²` as `dCor` passed. Likewise
`_se_of_difference`, which sets the width of the 2-SE band that selects the
pre-registered φ-scaling `c`, had no test at all: all twenty mutants on its four
lines survived.

### The equivalent mutants, and why they are left alive

**61 `frozen=True` → `frozen=False` flips survive project-wide. 52 are left alive
deliberately.** A dataclass constructed per call and discarded is unaffected by
`frozen`; nothing mutates it, so the flip changes no observable behaviour. Writing
52 `pytest.raises(FrozenInstanceError)` tests would add ~4 points of kill rate and
no ability to detect a real defect — which is the ornamental testing this audit
exists to identify, so it is not done. The seven **module-level singletons** are a
different case: every caller shares the object, so one stray assignment rewrites a
pre-committed definition process-wide with no traceback. Two are named in the
commitment registry. `tests/audit/test_frozen_artifacts.py` discovers them by AST,
so a new unfrozen shared artifact fails on arrival, and carries a power test so a
broken scan cannot pass vacuously.

Also left alive, and documented where they live: two mutants on
`augment_strata_with_epoch`'s `composite.min() < info.min` and two on
`split_by_time`'s `universe.n - midpoint < 1`. Both branches are unreachable and
the code says so. Killing them would mean testing an impossibility.

### Result

**Every survivor is now adjudicated.** 1,060 of the 1,690 resolvable survivors were
closed (62.7%); the remaining 721 are argued equivalent in writing, module by module,
in the twelve chunk reports under `~/gcpsig-review/tier2/`. The campaign kill rate
moves from the audited 75.3% to **90.0%** (6,492 / 7,213), measured by re-running the
entire original survivor population against the final tree rather than summing chunk
reports.

| Area | closed |
|---|---|
| `paths` | 4 / 4 |
| `alternatives` | 101 / 123 |
| `audit` | 4 / 5 |
| `anomaly` (Study 1 Phase 4) | 13 / 17 |
| `controls` | 355 / 497 |
| `supervised` | 45 / 69 |
| `study2` | 448 / 809 |
| `acquisition` | 90 / 165 |

Twelve chunks: nine worked by parallel agents against
`~/gcpsig-review/TIER2_BRIEFING.md`, three worked directly. **No agent made a `src/`
change.** The only two source edits in all of Tier 2 are the pure extractions
described below, both made deliberately and both flagged.

### How much to trust the equivalence rulings

721 mutants are left alive on the argument that no test could kill them. That is a
large claim, and one accident measured it: the chunk partition was **not disjoint**.
91 mutants in chunk M had already been adjudicated by chunks A, B, C, E or I, and M
worked them without knowing. All 91 had been ruled EQUIVALENT by the first reader.
**Two independent agents, with no sight of each other's reasoning, agreed on 90 of
91.**

That is the only inter-rater measurement available here, it was unplanned, and it is
the answer to the obvious sceptical question — whether "equivalent" was ever a polite
word for "not attempted".

### Per-module detail

Measured by re-running the affected survivors, not asserted:

| Module | survivors closed |
|---|---|
| `sweep/structure/readout.py` | 8 / 8 |
| `sweep/split.py` | 15 / 17 (2 equivalent) |
| `sweep/roster.py` | 7 / 13 |
| `anomaly/enrichment.py` | 34 / 65 |
| `controls/runners/event_set_calibration.py` | 85 / 93 |
| `controls/runners/power_sweep.py` (helpers) | 31 / 31 |
| `controls/runners/xor_ablation.py` | 74 / 82 |
| `controls/runners/uniformity.py` | 66 / 101 |
| `controls/runners/era_uniformity.py` | 20 / 24 |

The `xor_ablation` and `uniformity` figures are whole-module, measured against a
catalogue regenerated after the source edits, so they include mutants the original
survivor list never flagged.

The leverage is high because a test written for one boundary usually kills its
neighbours: three tests on `_se_of_difference` killed all twenty of its mutants,
and five on `wilson_ci` killed thirty-four of thirty-five.

### The measurement was wrong before it was right

The first version of this table under-reported, and the cause is worth recording
because it is a defect in the *instrument*, not in the suite.

**A coverage map is exact only about the tests that existed when it was built**,
and it is built once per campaign. Every test written during Tier 2 lands in a
file the map does not associate with the line under test, so selection routes the
mutant elsewhere and the harness reports `survived`. Measured: the map lists only
`test_outcome8_control.py` for `_interp_threshold_crossing`; Tier 2 added
`TestInterpThresholdCrossing` to `test_power_sweep.py`; the harness scored **0 of
17** where a direct run of the actual test file scored **17 of 17**.

The bias falls specifically on newly-written tests — backwards for a campaign
whose purpose is to check whether new tests add anything. `select_tests` now
always unions the mirror file into a coverage-map selection, which can only turn
`survived` into `killed` and so cannot flatter a verdict. Re-measured under the
fix, the same 31 mutants score 31 killed. The `fullsuite` headline in §1 is
unaffected: it runs the whole suite and does no selection at all.

The `contrasts.py` and `dedup_key.py` zeros reported earlier were the same
artifact.

### The child-seed routing, resolved by finding the right seam

Chunk D flagged `timing_archive`'s five sub-tests — joint-linear, joint-RBF, and one per
metric — as taking their permutation streams from `seeds[0..4]` with **nothing pinning
which stream went where**. Routing joint-RBF to the linear headline's seed is not a
validity problem (each test stays independently calibrated) but it would make the
"robustness check" share a permutation assignment with the result it checks, which is
less independent than the source's "child streams … spawned per sub-test" implies. D
concluded it "needs a code assertion, not a test", since no output invariant
distinguishes the routing and the only alternative oracle was a recorded p-value.

A later chunk found the seam D had missed: **spy on `permutation_test` and record the
seed each call receives.** `TestSubTestSeedRouting` asserts the five observed seeds equal
`_child_seeds(base, 5)` in the documented order. Re-measured: **10 of the 11 mutants on
those lines now die**, including all four D flagged. The survivor is
`_child_seeds(seed, 5)` → `6` — `SeedSequence.spawn` is prefix-deterministic, so the
first five children are the same whether you ask for five or six, and the mutant is
equivalent. (`5 → 4` does die: `seeds[4]` then raises.)

Worth recording as a method point. "No output invariant distinguishes it" was true and
still did not mean untestable: the property lived at a *call boundary* rather than in a
return value, and monkeypatching that boundary is a legitimate oracle rather than a
contortion — the same move that closed `split_calibration`'s tallies.

### A pattern in the Phase-6 controls

Two of them — the Phase-4 Type-I gate (§3.8) and the XOR ablation — had their
**defining property computed inline inside an expensive runner**, reachable only
through inputs that always produce the expected answer. In both cases no test
could make the verdict wrong, and in both the fix was the same: extract the rule
verbatim so it can be exercised on values a test chooses. The XOR case is the
starker one. Its whole content is that substrate (ii) is read on levels 2..depth
*only*, because an XOR-cancelling structure is invisible to level 1 — and
widening the range to include level 1, which lets the blindness under test count
as a detection, was not caught by anything.

### What was found in the Phase-6 controls, beyond the counts

Three findings there are about the protocol rather than about testing technique.

**`B = 10,000` was not pinned.** `CLAUDE.md`'s do-not list states plainly: *do not use
B < 10,000 for any pre-registered permutation test.* `TestPreRegDefaults` pinned the
module constants but not the defaults in `run_xor_ablation`'s **signature**, which is
what a production call receives — so `B: int = 10_000` could have become 9,999 with the
suite green. The rule was enforced by convention, not by the suite.

**The two XOR substrates could have shared a randomness stream.** Their indices enter
the `SeedSequence` entropy vector precisely so they do not, and nothing asserted the
indices differ — so collapsing them, which makes the ablation compare a run against
itself, passed.

**The reported summary statistics were interchangeable.** `mean`, `median`,
`fraction_below_0.05` and `fraction_below_0.01` are written into the verdict artifact
and read by whoever judges the control, but the only test used an evenly spaced grid
where mean and median are both ≈ 0.5, with ±0.02 tolerance on the fractions.

**Not yet adjudicated:** the remaining survivors. 525 of them are scientific code and
are under parallel adjudication (six chunks; brief at
`~/gcpsig-review/TIER2_BRIEFING.md`, reports under `~/gcpsig-review/tier2/`). The
~292 in `study2/gdelt/streaming/` and `acquisition/` are deliberately deprioritised:
their output is verified byte-for-byte by other means (md5-checked L1/L2 artifacts,
0.0000% spillover), so a defect there surfaces as data corruption rather than a
silently wrong answer, and mutation coverage is the weaker instrument for them.

## 11. The flagged calls, resolved (2026-08-21)

Seven chunk reports ended with a "least confident calls" section — adjudications
their author declined to close, each naming what would settle it. Those are worked
through here. Three were **overturned** on evidence the chunk did not have, three
were **confirmed** and given the justification they were missing, and one was a
convention that several chunks had followed without anyone writing it down.

Each verified kill below was checked the same way: apply the mutant to `src/`, run
the named test, confirm it fails, restore. A verdict reached by reading is not
recorded as a kill.

### 11.1 Overturned — the equivalence did not hold

**`parse.py` `row[3:] → row[2:]` (chunk K).** Chunk K called this equivalent because
column 3 of the type-12 header is blank in the one real file we hold, and the
`cell != ""` filter downstream absorbs it — while flagging that it rested on a single
observation. The project's own restatement of the format settles it the other way:
`docs/phase1_acquisition_spec.md` §4 reads *"columns 4 onward are the egg IDs"*, which
fixes the offset **positionally**. Column 3 being blank is a fact about the sample, not
the reason the slice starts at 4. So the mutant violates the documented format and the
empty-string filter was hiding it rather than justifying it — a GAP.
`test_parse_egg_ids_start_at_column_four_not_column_three` probes the offset with a
*numeric* column 3, which the filter cannot absorb. The mutant does not raise: it
fabricates a third egg and returns `[100.0, 99.0, nan]` for a two-egg file, misattributing
every trial column. Chunk K's stated worry, confirmed live.

**`acquire.py` flush schedule, three mutants (chunk M #1).** Chunk M asserted the
*guarantee* (never more than `flush_every` slices unpersisted) rather than the *schedule*,
which leaves every over-eager mutation alive on the reasoning that flushing more often
cannot lose data. That reasoning is incomplete. `write_manifest` rewrites the manifest
**whole**, so `flush_every` is a cost knob as much as a risk knob, and its docstring says
*"persist the manifest after this many processed slices"* — a schedule. Under the `<=`
mutant the condition holds on every iteration and the full manifest is rewritten once per
pair: quadratic over the 1.17 M pairs of a real pull, which is not a cheaper cadence but
an intractable one. A knob that flushes every slice whatever its value has stopped being
a knob. The assertion is now `snapshots == [2, 4, 4]`, and all five counter mutants die —
the three that were deliberately left alive plus the two already closed.

**`arcs_validation.py:245` `replace=False → True` (chunk M #5).** Chunk M left it alive
because at the frozen parameters a collision is rare rather than reliable, while noting
it had applied the opposite bar three lines above at `244:82`. The inconsistency is the
argument. Two tests now: one states the promise (`n_planted` arcs occupy distinct start
bins), the other makes it deterministic — asking for more arcs than there are start
positions must *raise* rather than silently stack them, which separates the two draws
with certainty rather than by luck. Chunk M was right that the distinctness assertion
alone is probabilistic; it caught the mutant at the seed used, but the over-subscription
test is what closes it.

### 11.2 Confirmed — but the reason was missing, not the verdict

**`download.py`'s twelve operational tunables (chunk K).** Chunk K's condition was
explicit: *"If GCP's `wget.html` specifies a `--tries` or timeout the way it specifies
`--limit-rate`, [9]/[10] and [8] should be reclassified as GAP."* It does not.
`docs/phase1_diagnostics.md` §"Source-of-truth: GCP's wget protocol" enumerates exactly
four things taken from that page — daily URL, year manifest URL, the `--limit-rate=125k`
polite rate, and the identifying User-Agent — and was written while the page was still
reachable, so its silence on the rest is evidence rather than omission. The equivalences
stand. The distinction is now marked in `download.py` itself, between the constants an
external document fixes (pinned, with citations) and the ones we chose (deliberately
unpinned), so the next auditor does not re-derive it.

**`_values_equal`'s tolerances (chunks F and N, independently).** Both flagged
`rel_tol=1e-9` / `abs_tol=1e-12` under 10 % scaling as their least confident equivalence,
and both were right to leave them alive: separating `1e-9` from `1.1e-9` needs a pair
differing by 1.05e-9 relative, which the aggregator never sees, so the fixture would pin
an arbitrary digit. What was missing is that the digits being arbitrary is only defensible
if the *band* is not. `TestValuesEqualToleranceBand` now pins the band — JSON round-trips
and adjacent representable floats of every locked value are absorbed; differences between
distinct pre-registered values (adjacent φ-grid points, a substituted α, B downgraded by
an order of magnitude) never are. Verified to discriminate correctly: ±10 % on either
constant still passes, while `1e-3` or `1e-16` fails. The gap between float noise and the
finest real distinction is about seven orders of magnitude, which is the actual reason
±10 % cannot matter.

**`power_sweep.py:1353` (chunk J).** Chunk J closed this but called it the weakest gap in
the chunk and offered to drop the test, on the grounds that a collapsed entropy key amounts
to common random numbers — arguably benign. Two things say keep it. First, CRN cancels in a
*paired* comparison, and this is not one: each ratio is read on its own against the fixed
threshold 1, so a single unlucky null realisation would tilt every arm's verdict in the same
direction at once, converting an independent per-arm risk into a common-mode one across the
whole {1, 6, 8} routing. Second, `round(x * 1e6)` is not a local choice — it is the module's
documented float-to-entropy resolution (module docstring, "Seeding scheme"; used again for
the sweep's cell keys at `power_sweep.py:1629-1630`), so a millionth of separation is the
finest difference the stated scheme promises to resolve. The test pins a stated convention,
not an accident. Docstring re-aimed to cite it, and a second test added at the separations
production actually uses, since a key that collapsed only at coarse separations would have
passed the original.

### 11.3 Stated rather than tested — the derivation had to exist first

**`day_of_week.py:178` `base_seed + d` (chunk N).** Chunk N called this
equivalent-*in-contract*: `- d` changes which stream each stratum gets while satisfying
every documented property, so pinning `+` would fix an arbitrary implementation choice.
Their prescription — *"state it in the docstring first, then test the stated rule"* — is
what was done. The Notes table now gives the derivation (`base_seed + d` for weekday
index `d`, `+ 100` / `+ 200` for the contrast arms) and says why the rule is worth
stating: the CIs are reported numbers, so a reader holding the seed must be able to
re-derive a named stratum's interval. Two properties are load-bearing (offsets pairwise
distinct; the `d`-block disjoint from 100/200) and the rest is convention, and the
docstring says which is which. `TestPerStratumSeedDerivation` then tests the stated rule
against `_bootstrap_ci` directly; `- d`, `* d` and a constant offset all die.

This also confirmed the wart chunk N noticed in passing: the headline contrast's
`_effect` calls are recomputed after the strata, and only `.mmd_squared` survives from
them — which is seed-independent. Their CIs are discarded and their seeds are consequently
unpinnable, so two bootstraps run for nothing in the default scheme. Recorded at the site
rather than optimised away: the module computes a reported quantity, so a change belongs
in `docs/optimization_ledger.md`.

**`run.py:577` `reduce_parallel and workers > 1` (chunk L #1).** Chunk L ruled equivalent
on output-invariance and stood by it, while naming the second-order effect that nagged:
under the mutant the dispatch never reaches `_run_mp`, so
`test_reduce_parallel_matches_sequential` keeps its name and silently compares the
sequential path *with itself* — "the exact species of ornamental coverage this audit
exists to find." That is the finding, and it is worth more than the mutant. The fix is a
guard inside the equivalence test: spy on `_run_mp`, assert the parallel arm reached it,
*then* compare. A three-case dispatch table on `(reduce_parallel, workers)` was added
alongside, per chunk L's own prescription. All three dispatch mutants now die — and the
`< 1` variant is caught by the equivalence test itself, which is the guard working.

### 11.4 The convention nobody had written down

Chunks I, K and M each drew the same line independently: **an exception's type is
behaviour; its message text is not.** Chunk K closed `registry.py` `[79]`/`[126]` because
a `KeyError` escaping where the module contracts a `ValueError` is what a caller's
`except ValueError` sees, and left `parse.py [65]` and `registry.py [105]` alive because
both branches raise `ValueError` and only the wording differs. Chunk M followed the same
rule on `timegrid.py:196` and `universe.py:68`. Chunk K flagged it as *"the one judgement
call running through several adjudications here, and it is worth overruling as a set if
you disagree with it."*

Nobody disagrees — it is the right line, and it is now stated in `CLAUDE.md` so it is a
convention rather than a coincidence three reviewers happened to share. The reason to
prefer it: an exception type is part of the call contract and a caller can branch on it,
whereas asserting message text pins prose and makes every clarifying reword a test
failure. The consequence is deliberate and worth naming — the project's own diagnostic
messages are often much better than the ones a mutant produces (`"slice stamp must be
exactly 14 digits; got 'x'"` versus strptime's), and this rule declines to defend that
quality in tests. Where a message genuinely carries contract — a value a caller parses,
not prose a human reads — that is a reason to promote it to a typed field, not to pin the
string.

## 12. Spec conformance against the primary literature (2026-08-21)

The mutation campaign asks whether a test can *fail*. This asks a different
question: whether the code implements the **published method it cites**, or
merely something self-consistent that we then validated against itself. Mutation
testing is structurally blind to that — a coherent misreading of a paper passes
every mutant, because every route agrees with every other route.

Method: for each externally cited method, compare the implementation against the
published definition, check whether the citation points at the right result, and
then **test by mutation whether a divergence from the publication would be
caught**. Verdicts reached by reading alone are marked as such.

### 12.1 Conformant, and pinned by a test that would catch a divergence

| Method | Source | Verdict |
|---|---|---|
| Unbiased MMD² | Gretton et al. 2012, Lemma 6 | Matches exactly: `1/(n(n−1))Σ_{i≠i'} + 1/(m(m−1))Σ_{j≠j'} − 2/(nm)Σ_{i,j}`. The cross term correctly uses all `nm` pairs. |
| Median heuristic | Gretton et al. 2012 §8; C&O 2022 §7.1 | Median of pairwise **distances** (not squared distances) on the pooled sample. `test_known_sample` discriminates: `{0,1,4}` gives 3, the squared convention would give 9. |
| φ feature weight `c^n` | pre-registration §6.1 | Pinned directly by `TestPhiScaling`. Verified: mutating **all four** independent φ sites coherently to `c^{2n}` — `signature.py:298`, `features.py:181`, `features.py:238`, `test_b.py:156` — still fails `test_c_two_scales_level_n_by_two_to_the_n`. The exponent does not rest on the routes agreeing with each other. |
| Lead-lag layout | Morrill et al. 2021 §3.2 | Produces `(x₁,x₁), (x₂,x₁), (x₂,x₂), (x₃,x₂), …` of length `2n−1` with leads in `[0,d)` and lags in `[d,2d)` — the paper's literal `φ(x) ∈ S(R^{2d})`. Pinned by explicit expected arrays. |
| Moving block bootstrap | Künsch 1989 | `⌈N/ℓ⌉` blocks, starts drawn uniformly with replacement from the `N−ℓ+1` positions `[0, N−ℓ]`, concatenated and truncated to `N`. Correct including the inclusive upper endpoint. |
| Level additivity | pre-registration §6.2 | `Σ_n MMD²_(n) = MMD²_total` under the linear kernel, tested across three `c` values. |
| Stouffer per-second Z, chi² = ΣZ² (Recipe #1) | `global-mind.org/recipe.html` steps 3–5 | z uses the **theoretical** moments (mean 100, var 50 = the Binomial(200, ½) trial), and the per-second combination divides by the count of **valid** eggs at that second, not the roster size. Pinned to `TRIAL_SIZE`, which `parse._check_format_meta` validates against every real file. |
| Equivalent chi² on 600 df | `recipe.html` step 6 — *"p-values are identical"* | **Verified numerically, 2026-09-09.** Worst relative p-value error `3.7e-13` over df ∈ {10 … 232800} × chi²/df ∈ {0.2 … 3.0}. Upper tail saturates past `p < 5e-324` (onset 44.5–68.9 sd above the null mean) — disclosed in the function, `E5 · record · latent`. |
| Composition: Σ chi²_600 → Z on 600·N df | `recipe.html` step 6 + Stouffer | **Null-calibrated end to end, 2026-09-09.** Composite Z is N(0,1) across five configurations including heterogeneous window lengths (60–3600 s) and egg rosters (4–60): KS *p* 0.11–0.93, rejection rate 0.0503 vs 0.0500 at 4,000 replicates. `docs/phase1_diagnostics.md` 2026-09-09 (second entry). |
| GDELT Event (export) and Mentions column manifests (Study 2) | GDELT Event Codebook V2.0 pp.2–11 | **Checked 2026-09-14.** All 18 kept positions and both field counts (61, 16) match a transcription from the PDF made independently of `schemas.py`. Pinned by `test_schemas.py::test_every_kept_column_sits_at_its_codebook_position`; before it, moving `mention_doc_tone` from 13 to MentionDocLen at 12 survived 223 tests. The codebook's "(integer)" tag for MentionSourceName is wrong, and the code follows the field description. `docs/study2_acquisition_diagnostics.md` 2026-09-13 §8. |
| GDELT GKG 2.1 column manifest (Study 2) | GDELT GKG Codebook V2.1 pp.5–15 | **Checked 2026-09-14.** All 13 kept positions and the field count (27) match; pinned by the same test. Two properties of the data are recorded beside the manifest: the Translingual stream the protocol's corpus includes was never acquired, so no committed record carries the `-T` marker (an open acquisition defect, registry `s2-acq-04`); and V1LOCATIONS' country codes are wrong before 2015-03-01 16:00 UTC, as codebook p.8 warns. Both in `docs/study2_acquisition_diagnostics.md` 2026-09-13 §8. |
| One-sample K–S against U(0,1) (`calibration_utils.ks_uniformity_test`, §6.8.1/§6.8.2) | Kolmogorov 1933 / Smirnov 1948; scipy's exact distribution | *(Added 2026-09-27, `controls/runners` chunk 3, conformance lens.)* Two-sided, exact at n = 200, pass iff p > α. On the permutation-p lattice its size holds for B ≥ 99 (0.046–0.053) and breaks at B = 19 (0.28, a B the lock-in gate refuses). No pin is needed at the locked B. |
| Exact one-sided binomial rate conjunct (`uniformity.type_i_rate_check`) | §6.8 item 1 (amendment 2026-09-26, seventh entry) | *(Added 2026-09-27.)* `binomtest(alternative="greater")`. Edge 16 of 200, size 0.0444 (0.0443 on the lattice). The normal and Poisson approximations part from it only off n = 200, so it is pinned at 201 and 204 (`test_the_conjunct_is_the_exact_binomial_off_200`). |
| Stationary Gaussian AR(1), substrate (ii) (`synthetic.TemporalCorrelationGenerator`) | textbook AR(1) | *(Added 2026-09-27.)* The cold-start and unscaled-innovation alternatives are separated by Var(Y₀) and Var(Y₁). Pinned by `test_synthetic`'s stationary-marginal test. |
| Bernoulli-offset marginal bias, substrate (i) (`synthetic.MarginalBiasGenerator`) | the GCP recipe, σ² = 50 per trial | *(Added 2026-09-27.)* An offset of 0.05 gives 1.414σ per egg-second, against the 0.05σ a σ-unit reading would give. Pinned by `test_synthetic`. |
| §5.1 sub-path expected signature, as §6.8.1/§6.8.2/§6.8.4 use it | Chevyrev & Oberhauser; §5.1 | *(Added 2026-09-27.)* Exact to 0.0 against an independent reconstruction from the §5.1 text. The no-origin and whole-window-time alternatives are separated. A non-restarted cumulative sum cannot be, by translation invariance. |
| XOR mask algebra | Bancel 2017, as read in proposal §3.6 and pre-registration §6.9 | *(Added 2026-09-27.)* A tilt constant within a trial is erased before a deterministic mask: its mean, its across-seconds ACF and its pairwise correlation. Only bit-rate components survive, and bit-scale structure becomes a variance change. Two binding sentences departed from this and were corrected (amendment 2026-09-27). |
| Permutation p = (1 + #≥)/(B + 1) | Phipson & Smyth 2010 | *(Added 2026-09-27.)* Lattice-uniform when the number of possible permutations far exceeds B. The paper supports the formula and its validity, not any property of a K–S test on the resulting stream. The tie rule is in §12.2. |
| Wilson score interval (`event_set_calibration.wilson_ci`, §9.2(d)) | Wilson 1927; registered for §9.2(d) (amendment 2026-09-30) | *(Added 2026-09-30, `controls/runners` chunk 4, conformance lens.)* Equals an independent Wilson implementation to 3.3×10⁻¹⁶ over every k ≤ n ≤ 400 and the edge counts at n = 1,900. `TestWilsonInterval::test_both_endpoints_solve_the_score_equation` separates it from Agresti–Coull, Clopper–Pearson, continuity-corrected Wilson and Wald (residuals 5×10⁻¹⁷ against 7×10⁻³ to 4×10⁻²). Report only. |
| ρ\* by first crossing, linear in log₁₀ ρ (`interpolate_crossing`) | §6.8.7 (amendment 2026-09-30); log-dose interpolation, Reed & Muench 1938 | *(Added 2026-09-30.)* Every recorded ρ\* reproduces bit for bit; linear in ρ would move the final ρ\* +3.6%. Pinned by `TestHelpers::test_interpolate_crossing_midpoint` and `TestInterpolateCrossingEdges`, which kill the linear-in-ρ mutant. |
| Median relative SE from quartiles (`calibration_utils.median_relative_se`) | McGill, Tukey & Larsen 1978; the asymptotic 1/(2f(m)√n); type-7 quartiles, Hyndman & Fan 1996 (amendment 2026-09-30) | *(Added 2026-09-30.)* Unbiased at n = 200; about 7% low at n = 15, disclosed in §6.8 (`docs/phase6_diagnostics.md` 2026-09-30). Pinned by an independent Monte Carlo test against the sample median's true spread (`test_calibration_utils`), besides the restatement test that kills a dropped √(π/2). |
| Type-7 quartiles, producer and gate | Hyndman & Fan 1996 | *(Added 2026-09-30.)* numpy's default percentile and `statistics.quantiles(method="inclusive")` agree to 2.2×10⁻¹⁶. The "exclusive" (type 6) alternative reads the IQR 1.15× wider at n = 15; the gate's method is pinned incidentally by a Test-C median test. |
| Exact one-sided binomial + Bonferroni, the dead-harness reading (`power_sweep._harness_informative`) | Appendix A's dead-harness row (amendment 2026-09-28); Dunn 1961 | *(Added 2026-09-30.)* Edges 63 of 900 on 7 points, 59 of 800 on 16, 64 of 900 on 11, equal to the exact-rational tails (scipy within 7.7×10⁻¹⁵ relative). The "P(X > k)" and mid-p alternatives give 62/58/63; `test_outcome8_control.py`'s 63/62 pair separates both. |
| Matched-pairs variance of a difference in proportions (`power_sweep._paired_var_num`) | Agresti 2013, *Categorical Data Analysis* 3rd ed., the matched-pairs chapter | *(Added 2026-09-30.)* Equals the cell form π₁₊(1−π₁₊) + π₊₁(1−π₊₁) − 2(π₁₁π₂₂ − π₁₂π₂₁) to 1.4×10⁻¹⁷ over 20,000 random tables, and var(a − b)/n to 2.8×10⁻¹⁷. Pinned by chunk 1's paired-tie tests. |
| ρ_w = Z₀/((N − 1)√(T/2)) (`anchor.rho_window_equivalent`) | Bancel & Nelson 2008 Eq. 4.10, via `docs/references/bancel_anchor_provenance.md` | *(Added 2026-09-30.)* Exact at (30, 900 s). The N and √T alternatives are 3.4% and √2 off. Pinned by `test_anchor.py` to 1e-12. |
| Within-block restricted permutation, §7.8-D2's mitigation (iii) (`era_uniformity.block_restricted_level_permutation_test`) | Good 2005; Winkler et al. 2015, "Multi-level block permutation"; Phipson & Smyth 2010 for the p | *(Added 2026-10-01, `controls/runners` chunk 5, conformance lens, F3.)* One event label redrawn per matched block, a (k+1)^M group. Separated from the free permutation by between-block heterogeneity: block means drawn N(0, 3²), 20 blocks of 4 + 1. The block null holds Type-I at 0.053 (K–S p 0.66), while the pooled null's p-values pile toward 1 (mean 0.986). Homogeneous, the two agree (0.046, 0.045). Pinned by `TestBlockRestrictedNullUnderBetweenBlockHeterogeneity`; the draw-by-draw test only restates the scheme. |
| Unpooled two-sample covariance of the lag excesses (`TestBResult.lag_excess_covariance`, §6.2 / §7.8-C2) | Welch 1947; James 1954 | *(Added 2026-10-01, chunk 5, F4.)* `Cov_e/n_e + Cov_b/n_b`, not Hotelling's pooled `S_p(1/n_e + 1/n_b)`. The two are equal at `n_e = n_b`, the only geometry tested until now, so a pooled mutant passed all four suites. At 20 vs 80 windows with unequal spreads, the pooled SE is 0.59–0.71 of the unpooled one. Pinned by `test_the_covariance_is_the_unpooled_two_sample_form`. At production (450 vs 4,500) the forms differ by about 1–17% in SE, and no recorded reading moves. |
| Clopper–Pearson interval, as quoted in §7.6 (4 of 198, 95%) | Clopper & Pearson 1934 | *(Added 2026-10-01, chunk 5, F8.)* 0.55–5.09%, as quoted. The alternatives give 0.79% (Wilson), 0.69% (Jeffreys), 0.61% (Agresti–Coull) and 0.06% (Wald) at the lower end, so the quoted interval is CP's. Computed in the document, not in code. |
| Cluster-robust SE of a window-weighted mean, CR1 (`phase4_enrichment_control._clustered_mean`, §6.8.5 scan recall) | Liang & Zeger 1986; Cameron & Miller 2015 §VI.A; Cochran 1977 ch. 6 (ratio estimator, f = 0) | *(Added 2026-10-02, `controls/runners` chunk 6, conformance lens F1–F3.)* `R/(R−1)·Σ_r(S_r − ȳn_r)²/N²`. `test_unequal_runs_by_hand` (runs [1], [3, 3]: 8/9) separates it from CR0 (0.628) and CR2 (0.943); equal runs cannot separate CR1 from CR2. On the registered placements CR1 reads the SE 1.7% low (one run holds 17%), and the difference's z has t-like tails: three SEs read equal placements unequal 0.46% (40,000 null replicates; 0.46% on a 10,000 re-run), and CR2 with Satterthwaite df ≈ 56 (critical 3.139) 0.24% (0.20% on the re-run). Clusters are runs of contiguous planted windows, as amended 2026-09-28; event-level clusters change nothing here. `docs/phase4_diagnostics.md` 2026-10-02, second and third entries. |
| Box–Pierce Q (`enrichment.box_pierce`; Outcome 5, §6.8.5 (a-iv)) | Box & Pierce 1970; Ljung & Box 1978 | *(Added 2026-10-02, chunk 6, F4.)* `D·Σ_{l≤7} r_l²`, r_l about the mean, missing days dropped pairwise. The 5 harmonic coefficients are deterministic regressors and cost no degrees of freedom: on 4,000 main-set fields of (a-i)'s model mean Q is 6.89 (χ²₇: 7; χ²₂: 2, KS p ≈ 0). Ljung–Box differs by 0.11% at D = 5,479. The bands 18.42 and 38.94 agree with χ²₇'s and χ²₂₁'s 99th percentiles (18.48, 38.93) within their 2,000-field basis's Monte Carlo error (pooled SD 0.70; sizes 0.0102 and 0.0100 under χ²). Pinned by `test_matches_the_definition`, which kills the Ljung–Box form. *(Amended 2026-10-21/22, the `scripts/` round, chunk 2, lenses 3 and 6: "missing days dropped pairwise" described the estimator replaced by amendment 2026-10-21 (fourth entry). A day with no value now leaves its pairs out of each lag's sum and each lag's squared correlation is scaled by (D − l)/pairs, Dunsmuir & Robinson 1981's standardisation of Parzen 1963's pair-normalised autocorrelation, which keeps χ²₇ under scattered gaps (rate above 18.42 0.0107 at 30% missing, against 0.0004 for the dropped-pairs form and 0.0730 for the scaled-sum form; `docs/phase4_diagnostics.md` 2026-10-21 third entry, 2026-10-22 second entry). Bit-identical with no day missing. Pinned by `test_a_missing_day_leaves_its_pairs_and_scales_each_lag`, which kills the scaled-sum form, and `test_with_no_day_missing_q_is_the_sized_statistic_bit_for_bit`.)* |
| One-sided exact binomial fail-at (`phase4_enrichment_control.binomial_fail_at`; §6.8.5 (a), (a-iii)) | `scipy.stats.binomtest(alternative="greater")` | *(Added 2026-10-02, chunk 6, F6.)* Equal to the count derived from `binomtest` on 307 cells. 133 at 9,900 (6.12×10⁻⁴ ≤ 6.25×10⁻⁴ < 8.41×10⁻⁴); 22 at 1,000 (6.52×10⁻⁴, family 0.00455, power 0.993 at 0.035). The P(X > c) and mid-p alternatives are killed by `test_counts_and_cuts` and the ≤-boundary test. |
| Rank-based inverse normal, offset ½ (Hazen / rankit) (`enrichment.build_aggregate_score_field`, §6.6) | Hazen 1914; Beasley, Erickson & Allison 2009 | *(Added 2026-10-02, chunk 6, F7.)* Binding since amendment 2026-09-25 (seventh entry). At a test fixture's n ≈ 432 the Blom, Tukey and van der Waerden forms differ by 2–7% at the top rank, and the test pins Φ⁻¹((n − ½)/n) at rel 1e-12; at production n all four have variance within 2×10⁻⁵ of 1. |
| Harmonic de-seasonalisation, OLS on day means (`enrichment._deseasonalise`, §6.6) | harmonic regression; §6.6 (binding) | *(Added 2026-10-02, chunk 6, F8.)* The window-weighted alternative (day means weighted by their counts) is killed by the gapped-grid brute-force transcription test. |
| Distance correlation, the V-statistic (`study2.gdelt.anomaly.enrichment.distance_correlation`) | Székely, Rizzo & Bakirov 2007; Huo & Székely 2016 for the algorithm only | *(Added 2026-10-10, `study2/gdelt/anomaly` conformance lens; checked against the standard definitions, the PDFs not on disk.)* The V-statistic exactly: on x = 0..5, y = [0, 2, 1, 3, 5, 4] it gives 0.920924, against 0.785714 for the bias-corrected, U-centred R\*. On the n = 30 test fixture, 0.4345 against 0.0978, so a U mutant fails both V oracles. Huo & Székely's Ωₙ is the U-centred product, a different quantity; only their sorting machinery is shared. |
| Equal-tailed two-sided Monte Carlo p (`enrichment._two_sided_p`) | Phipson & Smyth 2010 for the tails; Gibbons & Pratt 1975 for the doubling | *(Added 2026-10-10.)* On the pinned null [−.3, −.1, 0, .1, .2, nan] with observed −0.2 it gives 4/6, against 3/6 for the absolute fold. Size 0.0053, 0.0268 and 0.0742 at α = 0.01, 0.05 and 0.10 (20,000 replicates, B = 199): valid, and conservative under skew. |
| Holm's step-down (`enrichment.cross_axis_reading`) | Holm 1979 | *(Added 2026-10-10.)* Separated on the two pinned p-vectors from the off-by-one in each direction, from no stopping, from Hochberg and from Bonferroni. The liberal mutant fails `test_holm_steps_down_and_stops_at_the_first_survivor`. |
| Running median of daily means (`enrichment._slow_baseline`) | Tukey 1977; the binding text's "daily means" | *(Added 2026-10-10.)* One day of [0, 0, 0, 10] then days of 1s and 2s gives 2.0, where a median over the window's bins gives 1.0. Medians over bins and over daily medians are both killed by the three-bins-per-day oracle, and a [d−14, d+13] window by the daily one. Until 2026-10-10 the first two passed every test. |
| Midrank Spearman (`enrichment._pooled_rho`) | Spearman 1904 | *(Added 2026-10-10.)* Equal to SciPy to 1e-16. The textbook `1 − 6Σd²/(n(n²−1))` differs by 3.6e-4 with ties, and the named test now separates the two; before 2026-10-10 it sat at ρ = 1. |
| Shao's variance norm at Study 2's seam (`study2/gdelt/anomaly/corpus.py`) | Shao et al. 2023 §3, Thm 3.1, Def. 3.2 (on disk) | *(Added 2026-10-10.)* Shao assumes mean-centred data. The residualized corpus has mean 2e-15, so the centred and un-centred Gram readings agree at the seam (1e-15 relative), where off it they differ by 0.59. Study 1's scorer has its own row below (2026-10-22). |
| The Study-1 scorer, kNN-Mean of Shao's squared variance-norm distance (`anomaly.score.KNNAnomalyScorer`, `variance_norm.score_query`; §6.6 step 2) | Shao et al. 2023 Def. 3.2 and §5.1.1 Algorithm 1 (on disk); Angiulli & Pizzuti 2002 (kNN-Mean) | *(Added 2026-10-22, the `scripts/` round, chunk 2, lens 6, F2.)* At k = 1 it is Shao's Algorithm 1: 2.2×10⁻¹⁴ against an independent pseudo-inverse transcription, 0 on ‖z‖₂ = 0 and +∞ off the span, as on p. 8. For k = 50 it averages Shao's *squared* distance where Angiulli & Pizzuti sum metric ones; at production geometry the two rank 20,000 null queries alike (Spearman 1.00000, top 1% shared at 0.995) and have equal AUC to four decimals in three effect cells (`docs/phase4_diagnostics.md` 2026-10-22), and the squared form is registered (amendment 2026-10-22). The library's 44-dimensional span route equals it to 4.98×10⁻¹⁵. |
| ρ_w under the GCP's own event Z (`anchor.rho_window_equivalent`) | Bancel & Nelson 2008 Eqs. 4.1–4.2 and p. 10 (the event Z is the normal score of the network-variance χ²), Eq. 4.10 | *(Added 2026-10-30, the `controls/` round, chunk 1, conformance lens, F2.)* By quadrature, E[Z] at ρ_w is 0.33218 at N = 30 and N = 65 (T = 900 s), 0.5% below Z₀; Bancel 2015's √(N(N−1)) form gives −2.2% and −1.3%, the N form −3.8% and −2.1%. Pinned to 1% (`test_rho_w_reproduces_z0_under_the_gcp_event_z`); each alternative fails it at both N. §6.8.7 had called Bancel's form the exact one (amendment 2026-10-30, second entry) |
| The anchor values against the in-hand sources | Bancel 2015 pp. 1, 7, 8, 11; Bancel & Nelson 2008 p. 16 | *(Added 2026-10-30, F3.)* Every value is verbatim, and the hashes match `bancel_anchor_provenance.md` §1. Z₀ = 0.334 is the formal result on 439 events; ξ₀ = 4.26×10⁻⁵ the reduced 381-event set's; Table 1's 0.000042 the 356 standard-analysis events'. The text had paired them as one set's (amendment 2026-10-30, second entry); no value moves |
| The field reading's time structure, against Bancel 2015's Test 3 | Bancel 2015 pp. 12–14 | *(Added 2026-10-30, F1.)* Every generator draws its seconds independently, so Test 3's ξ_ij(t)ξ_ij(t+1) is ρ²; measured at ρ = 0.3 over 400,000 s, 0.0913 (Gaussian (ii)) and 0.0896 (integer (ii)) against 0.090. Bancel's 2.1×10⁻⁵ is about 11,600 ξ₀². **Not conformant as described:** §6.8.7 read the field model as uniform in time; the owner had it disclosed, and power against bursts measured before lock-in without a gate (registry `s1-burst-shape-power-disclosure`). Pinned for both forms of (ii) |
| `bracket_grid` | §6.8.7; Appendix A | *(Added 2026-10-30.)* 11 points from 1.420×10⁻⁵ to 1.629×10⁻³, both anchors exact; an `endpoint=False` grid tops out at 9.62×10⁻⁴, separated by `grid[-1] == 3ρ_w` |
| Generator (ii), Gaussian one-factor (`InterEggCorrelationGenerator`) | §6.8 item 3(ii) | *(Added 2026-10-30.)* Pairwise correlation 0.2993 at ρ = 0.3 (a loading-ρ reading gives 0.09); lag-1 −0.0002 (a per-window factor gives 0.3); network variance 2.4957 against 2.5; 400,000 s × 6 eggs |
| Generator (ii), integer (`SharedCoinInterEggGenerator`) | §6.8.5(b); Appendix A | *(Added 2026-10-30.)* Integer sums with an exact Binomial(200, ½) marginal (by conditioning); correlation 0.2992; lag-1 0.0000; variance 1.0013. A per-egg selection at √ρ meets the same text, which does not choose between them |
| Generator (iii), variance inflation s = 1 + (N−1)ρ (`VarianceInflationGenerator`) | §6.8 item 3; Appendix A | *(Added 2026-10-30.)* Variance 2.5003, correlation −0.0001, network variance 2.4995 against (ii)'s 2.4957, one common s |
| Generator (iv), ω the SD of log σ² (`SharedVolatilityGenerator`) | §6.8; amendment 2026-09-28 | *(Added 2026-10-30.)* Cov(z_i², z_j²) 0.8972 against 0.8965 (ω read as the SD of log σ gives 11.94); variance 0.9991 (uncentred would be 1.377); E[z⁴] 5.713 against 5.689; lag-1 of z² −0.0004 (a persistent volatility would be > 0); 10⁶ s |
| Generator (v), sign-balanced (`SignBalancedInterEggGenerator`) | §6.8 item 3(v) | *(Added 2026-10-30.)* N = 30: mean pairwise −0.01019 (−ρ/29), λ_max 9.694 against 9.700; N = 31: −0.00968, 9.690 |
| Generator (i), mean shift (`MeanShiftGenerator`) | §6.8 item 3(i) | *(Added 2026-10-30.)* Mean 107.074 at δ = 1, in per-egg σ units (network-Z units would give 101.29); variance 49.705 against 49.750 |
| `replicates_for_cut` and the n ≥ 800 step allowance | §6.8, "Replicate counts" | *(Added 2026-10-30.)* 1,900 / 400 / 900 / 9,900 / 900 / 100, each the smallest n with SE(n) at or below the bound; a "tenth of the cut" reading gives 25 at 0.80, separated by the test's (0.80, 400). The exact-lattice false-fail per equal step at ½ is 0.0214 at n = 800 and 0.0736 at 400 |
| The monotone rule (`monotone_within`) | §6.8 item 3 | *(Added 2026-10-30.)* Adjacent steps only: a 0.04-per-step drift passes where a global reading would fail; a step of exactly 0.05 on counts passes |

One citation is imprecise rather than wrong: `statistic.py:6` attaches "Gretton
et al. 2012, eq. 3" to the *unbiased estimator*, but eq. 3 is the population
quantity and Lemma 6 is the estimator. The `References` block below it gets this
right ("§2 (Lemma 6, Eq. 3)"). Not corrected in code — the formula is right and
the reference section is right — but noted so a reader checking the citation
does not conclude the implementation drifted.

### 12.2 Three gaps, each confirmed by mutation and now closed

**The Phipson & Smyth tie rule was unpinned in Study 1.** The p-value is
`(1 + #{T_perm ≥ T_obs}) / (B + 1)`, and the published point of that formula is
that the observed value is one of the permutation outcomes, so it must be
counted — with `>` the estimator is anti-conservative and no longer exact at
finite `B`. **Mutating `≥` to `>` left all thirteen tests in
`tests/mmd/test_permutation.py` passing.** The reason is instructive: the one
test that checks the formula recomputes `n_ge` from the module's *own* returned
distribution, and on a continuous statistic exact ties have probability zero, so
both rules agree on every fixture in the file. A tie has to be built
deliberately. `TestPhipsonSmythTieRule` now does it two ways — a degenerate
statistic where every permutation ties (p must be 1, not `1/(B+1)`) and a
quantised statistic where only some tie. Both kill the mutant.

This one is worth dwelling on: **Study 2's sweep had exactly this rule found,
named, centralised and tested** in `7b5fa6f` ("name, centralise and test the tie
rule at the threshold"). The fix went in where the problem was noticed, not
where the rule lives — and Study 1's *primary pre-registered test statistic* kept
the hole for another six days. A convention fixed in one study is not fixed in
the project.

**The Alden reconciliation was argued in prose and never checked.** The
pre-registration specifies φ-scaling at the **feature** level (`c^n`) followed by
a vanilla MMD; Alden et al. (2025) §2.4/§3 define the φ-MMD as a level-*additive*
sum `Σ_n φ(n)·Γ_n`. These are different formulas.
`docs/phase3_diagnostics.md` reconciles them: under the **linear** kernel they
coincide when `φ(n) = c^{2n}`, because the inner product squares the feature
weight. That argument is what licenses citing Alden for a construction we do not
implement literally, and nothing executed it. `TestPhiScaling` pins the feature
weight and `TestAlgebraicIdentity` pins additivity, but additivity holds for
*any* self-consistent weighting, so neither reaches the bridge.
`TestAldenPhiMmdEquivalence` now computes Alden's side independently — per-level
unbiased MMD² on **raw** blocks, weighted by `c^{2n}` — across the locked φ grid
and both headline depths, plus a case asserting the squaring is load-bearing
(unsquared `φ(n) = c^n` must *not* reproduce our statistic). The equivalence
holds to float precision. It says nothing about the RBF kernel, where the two
formulations genuinely differ and the pre-registration takes ours; the headline
result is the linear one, which is where the equivalence lives.

**Lead-lag was validated as a transcription, not as a method.** The layout tests
pin our reading of Morrill's column ordering against itself, exactly and well.
What they cannot see is the failure mode that matters: the literature carries
several lead-lag variants (different lag depths, different orderings), and a
self-consistent transcription of the *wrong* one satisfies every one of them.
The transform exists because the level-2 signature of the transformed path
exposes quadratic variation, which a plain signature cannot see —
`S^{(1,2)} − S^{(2,1)} = Σ(x_{k+1} − x_k)²` — and that identity is
convention-free. Now tested, along with its shuffle-product companion
`S^{(1,2)} + S^{(2,1)} = (x_n − x₁)²`. Both were established numerically before
being asserted.

Honest scope: these two identity tests add **no mutation coverage** over the
layout tests, which already pin `lead_lag` exactly. Their value is a different
kind of assurance — checking the transform against the paper's *claim* rather
than against our reading of the paper's notation. Measured against two real
alternative conventions: a lead/lag swap fails 5 of 8 cases, a
lag-by-zero variant fails 5 of 8. The `n = 2` and `n = 3` cases pass under both,
being too short to separate them, which is why the parametrisation runs to
`n = 20`.

A correction the verification forced on this section's own first draft: the
symmetric identity was written up as fixing the sign of the antisymmetric one.
It does not — `S^{(1,2)} + S^{(2,1)}` is symmetric in the two channels and so is
*invariant* under a lead/lag swap, which the mutation run showed directly (all
five antisymmetry cases fail, all three symmetry cases pass). It is a control on
the level-1 endpoints, not a second orientation check, and the docstring now says
so.

### 12.3 What this section does not establish

It checks the methods the code **cites**. A method used without citation is
outside its reach, and so is the question of whether the cited method is the
right one for the problem — that is the proposal's argument, not the test
suite's. It also rests on the published definitions as they are known to the
reviewer; where a paper's own notation is ambiguous (Alden's φ indexing is the
live example) the reconciliation is now executable, but the *reading* behind it
is still a reading.

## 13. Adversarial bug injection (2026-08-21/22)

Mutation testing asks whether a test *can* fail, using mechanical single-token
edits. This asks whether the suite would catch a bug **a competent person would
actually write** — a wrong axis, a stale variable, a plausible-but-wrong
normalisation, a leaked future value, a missing pipeline stage, a scope that
should have been pooled. Several of those span two lines or two functions, so no
single-token operator produces them, and a codebase can hold a high kill rate
while remaining blind to every one.

Two rounds, 26 bugs, each targeting a **reported or pre-committed quantity** and
each written to survive review: shape-preserving, type-correct, superficially
reasonable. Every bug carries a `prediction` recorded **before** the runner was
executed, and each catalogue was committed before its results existed (`a51fabd`,
`d2e09d6`), so neither could be tuned afterwards to flatter the suite. Each bug
was applied to a clean tree, run against all 2,499 tests, and restored;
`scripts/mutation/adversarial_bugs.py` holds the catalogue and the runner.

### 13.1 The baseline run found the first defect, before any bug was injected

Establishing a clean-tree baseline — so that a pre-existing failure could not
masquerade as a caught bug — returned **red**.
`tests/audit/test_amendment_cascade.py` had been failing since `2eb5529`, three
commits earlier, because the three amendments in that commit shipped with no
*Sections affected* field. Those were this audit's own amendments. The affected
test suites had been run; `tests/audit/` had not.

One of the three was a substantive cascade, not just a missing field.
`proposal_v2.tex` stated the out-of-bound rule with **strict** inequalities in
two places, inheriting exactly the error the amendment had just corrected in the
pre-registration — GCP's published rule is "deviate by 45 or more", so a trial
sum of exactly 145 is out of bound and the strict form silently retains it. The
same sentence also attributed the *retention* to "GCP convention" when GCP
replaces such trials with nulls and the retention is this project's deliberate
departure; calling a departure compliance is the worse of the two errors. Fixed
in `1dc158f` and disclosed inside the amendment rather than quietly repaired.

The gate caught a real undisclosed cascade in an amendment written by the same
audit that documented the gate's rationale. That is the strongest single piece
of evidence in this report that the CI gates are load-bearing rather than
decorative.

### 13.2 Round 1 — 14/14 caught, and therefore uninformative

| class | bug | verdict |
|---|---|---|
| semantic substitution | z-score by empirical rather than theoretical moments | caught |
| off-by-one | time augmentation on `[0,1]` rather than `[0,1)` | caught |
| formula | network average divided by `n` rather than `√n` | caught |
| composition | cumulative sum dropped from the path pipeline | caught |
| indexing | level-0 scalar included in the feature vector | caught |
| statistical invalidity | permutation within samples rather than pooled | caught |
| estimator substitution | biased V-statistic for the unbiased MMD² | caught |
| scope | median heuristic over X only | caught |
| formula | Stouffer per-second divided by `n` rather than `√n` | caught |
| selection inversion | bootstrap top-k taking the k lowest | caught |
| lookahead leakage | current bin included in its own trailing baseline | caught |
| contract violation | holdout rows scored against the corpus they fit | caught |
| inclusivity | bin index ceiled rather than floored | caught |
| stale variable | `linear_gram(Xa, Xa)` in the cross term | caught |

**All 14 predictions were "caught" and all 14 were caught, which makes the round
close to worthless as evidence.** An experiment whose outcome you predict
correctly in full has no discriminating power: it confirmed the prior that the
core numeric paths are defended, and tested nothing. Recorded as a round that
failed to be an experiment, rather than presented as a 100 % score.

Three catches were informative about *how* the suite defends things, and those
are the round's real output. Dropping the cumulative sum preserves shape and
dtype, so only a semantic property test could see it — the catcher was
`TestNullArchiveSanity::test_signal_archive_drifts_more_than_null`. Breaking the
permutation pooling was caught by a **power** test rather than a calibration one,
because the broken null makes every p-value ≈ 1 so nothing ever rejects. And the
top-k inversion was caught by a test chunk N wrote during this audit.

### 13.3 Round 2 — aimed at the thin areas, 10/12 caught

Round 2 targeted where this report itself says coverage is thin: the heartbeat
arithmetic chunk L explicitly declined to cover, summary fields §2 recorded as
mutually indistinguishable, tie-breaks and boundaries documented only in prose,
and numeric shifts small enough to sit inside a fixture's tolerance. Predictions
were **8 missed / 4 caught**. The outcome was **2 missed / 10 caught** — eight of
twelve predictions wrong, seven of them in the suite's favour (B11 was the one wrong the
other way: predicted caught, missed). *Recounted 2026-09-23 against the predictions
committed before the run (`d2e09d6`) and `adversarial_results_r2.json`; this read "seven
of twelve, six" until then — claims lens C4.*

That asymmetry is the round's main finding and it is a finding about the
reviewer, not only the suite: **the areas identified as thin by reading this
report were, with one exception, not thin.** Reading a report about a suite and
reading the suite are different activities, and the report is the weaker source.
Coverage added during Tier 2 accounted for three of the seven surprises —
`test_each_summary_statistic_is_the_one_it_claims_to_be` (B03),
`test_last_row_wins_matches_dict_update` (B06) and `test_percentile_rank_ties_and_nan`
(B10) all caught bugs predicted to slip. (`TestDifferenceCiLevel`, listed here until
2026-09-23, caught B02, which was predicted *caught*.) B06's catch has a caveat of its
own: its anchor sat in `GeidMapBuilder.from_pairs`, which no production path calls, so
the tie-break the L2 artifact depends on was probed only in dead code — found by the
`l2/` chunk-2 review and re-anchored onto the one production reduction
(`docs/study2_l2_diagnostics.md`, 2026-09-13).

Two catches deserve a caveat rather than credit. The trailing-window off-by-one
and the dropped MAD scale factor were both caught **only** by
`test_l2_matches_the_frozen_golden_reference`. A golden snapshot detects
*change*, not *wrongness*: it would have flagged a deliberate improvement
identically, and it pins the MAD constant only in the sense that the frozen
numbers moved — not by asserting the MAD-to-σ consistency the constant exists
for. §4 of this report already names goldens as the weak oracle class; here they
are doing load-bearing work in `study2/gdelt/families/`.

### 13.4 The one real gap, and why it survived

**`B01` (heartbeat cadence off by one) was missed, as predicted, and is left
alive.** It shifts when a progress line is logged and changes no result. Chunk L
declined to close ~30 such survivors on the ground that a progress log is not a
result; this confirms the gap is exactly where the report says it is, and the
judgement stands.

**`B11` was missed and should not have been.** The bug gives every simulation in
a cell the same event draw, destroying the per-simulation independence of the
§6.8.1 uniformity control — the control that gates Phases 3-5. The full suite
passed.

The diagnosis is sharper than "no coverage", and it is measured. At the *exact
parameters the existing test already used*, the control separates the two cases
by **562×**: clean `ks_p = 0.0562` (passes), broken `ks_p = 0.0001` (fails). The
instrument worked perfectly. **Nothing read it.** The test asserted

```python
# K-S verdict is computed; pass/fail is statistical not deterministic.
assert 0.0 <= result.ks_p_value <= 1.0
```

— an assertion no run can fail — while being named
`test_runs_and_passes_on_synthetic_null`. The stated reasoning does not hold:
the seed is fixed, so the verdict is deterministic; it is non-deterministic only
*across* seeds, which this test does not vary. What made the vacuous form look
reasonable was a genuinely thin margin — `ks_p = 0.0562` at `n = 50` sits a hair
above the 0.05 threshold — so asserting the verdict would have looked brittle.

Closed by raising `n_simulations` 50 → 100, which moves the clean margin to
`ks_p = 0.0875` on the same seed, and asserting both the boolean verdict and a
numeric floor of 0.01 — an order of magnitude clear of the broken case in one
direction and 8.75× clear of the clean case in the other, so a failure message
distinguishes "drifted" from "collapsed". The Phase-5 arm's verdict was vacuous
in the same way and is asserted too. Verified in both directions: clean passes,
`B11` fails.

> *Note (2026-09-26, corrected the same day):* these numbers are the whole-window echo's, the arm
> it then ran. On §5.1's τ_s = 3 feature (`controls/runners/` review, chunk 3, K1) the same test
> gives clean `ks_p = 0.561` and the catalogued B11 `0.0005`, so it **still kills B11**. The
> separation depends on which draw B11 freezes, though: 6 of 8 frozen draws fall below 0.01, and
> two do not. Independence is now also pinned structurally, by
> `test_each_simulation_draws_fresh_windows_and_a_fresh_seed` (`docs/phase6_diagnostics.md`
> 2026-09-26, third entry, §3). A first version of this note said the K–S "no longer separates"
> B11. That rested on one emulation frozen at a seed of my choosing, one of the minority draws,
> rather than on the catalogued edit — the review's claims lens caught it (chunk 3, round 2, C2).

This is the single most valuable result of the campaign, and it is worth being
precise about why the earlier phases missed it. Mutation testing could not
produce this bug — it is a five-line insertion across a seeding derivation, not
a token flip. The Tier-2 survivor adjudication never reached it because no
mutant landed there. And §2's oracle audit read the test's assertions without
asking whether the *named* claim was among them. It took an injected defect
aimed at a control's independence to expose that the control's own verdict was
never checked.

### 13.5 What this campaign does not establish

Twenty-six bugs is a sample, and one chosen by the same person who wrote much of
the recent test coverage — the round-2 prediction record (8 of 12 wrong) is
direct evidence that this reviewer's model of the suite is unreliable, which
cuts both ways: the blind spots that remain are, by construction, the ones not
imagined here. A campaign of this shape cannot find a defect in a quantity
nobody thought to attack.

The attributions are also weaker than they look. Runs used `-x` under
`pytest-xdist`, so the recorded "first failure" is whichever worker reported
first, not the nearest or only catcher — verified on `A12`, where the recorded
catcher was incidental and three tests including the correct
`test_scan_holdout_is_fit_only` actually fired. Counts of *how many* tests catch
each bug are therefore not available from this data.

---

## 2026-08-25 — the call-site deletion operator, and a section-scope gate

Two additions from the multi-agent review design (`docs/review_process.md`). Both target
defect classes this audit already named but could not measure.

### The mutation harness had no call-site deletion operator

`scripts/mutation/generate.py` visited `BinOp`, `Compare`, `BoolOp`, `Constant`, `AugAssign`
and `Call` — every operator mutated an expression's **value**. None removed a statement-level
invocation. So the class `docs/testing_instructions.md` §2.5 is *named after* — a guard tested
through the validator rather than through the path that calls it — was structurally
unmeasurable: mutating inside the guard is caught by the validator's own tests, and the call
site was invisible. That class appeared twice in one review round, and again on 2026-08-25.

Added `_Collector.visit_Expr`: an `ast.Expr` whose value is a `Call` becomes `pass`. Filed
under **`generic`**, not `domain`, deliberately — statement deletion is a textbook operator,
which is the property the module docstring claims for that family.

**Measured on `src/gcpsig/paths/` immediately:** 336 mutants, 6 from the new operator, 3 of
them the target shape (`_validate_depth(depth)` at three call sites).

Adjudicating those three is the calibration worth recording:

| call site | mutant | verdict |
|---|---|---|
| `truncated_signature` | 6 tests fail | **killed** |
| `signature_levels` | 180 pass | **equivalent** — calls `truncated_signature`, which validates again |
| `phi_scaled_signature` | 180 pass | **equivalent** — same |

So the operator fires on the right class and produces survivors needing adjudication, at 2 of
3 equivalent in this sample. The equivalence has a familiar shape: a second guard downstream
raising the same exception type masks the deleted one — §2.6 in a third form, after the
`t_start` and `_level_offsets` cases the same week.

### `commitment_registry.yaml` gained a machine-checked scope statement

The `coverage` block carried an honest prose scope statement — *"NOT yet reconciled
section-by-section: §5 variables, §6.1-6.7 test specs, §9 calibration rules …"*. Prose cannot
fail, so it could drift from the registry it describes with nothing to say so.

`gcpsig.audit.commitments.check_section_scope` now enforces two things over
`docs/pre_registration.md`'s **64** numbered sections:

1. every section is classified `reconciled` (13) or `unreconciled` (51) — so a section added
   to the protocol later must be classified before the gate passes;
2. every `reconciled` section is cited by at least one Study-1 entry, with citations
   attributed by nearest preceding document name (an entry may cite `proposal_v2.tex §8` and
   `pre_registration.md §5` in one string, and counting the first would invent coverage).

Seven power tests, including the near-miss that must **not** trip: an `unreconciled` section
that *does* carry an entry is fine — registering ahead of a sweep is exactly what the
registry's "add an entry when a commitment is made" rule asks for.

**Honest limit, and it is the important one.** This cannot find a commitment inside a section
nobody reconciled. §4.5 (baseline matching) and the §8 out-of-bound arm were both unregistered
for months inside sections candidly listed as unreconciled, and this gate would have passed
throughout. It catches the *second* occurrence, never the first. Finding the first is reading
the document.

The gate runs only for the real registry (`path is None`): a synthetic registry in a
`tmp_path` has no pre-registration to be scoped against, and running it there would measure a
fixture against the project's actual protocol.

---

## 2026-09-08 — the `audit/` campaign: the gates' own tests, and eight branches nothing called

The fifth mutation campaign, run as part of the `audit/` review round (rounds 1–4 of that round
are commits `0c531d8`, `64c2784`, `da787d8`, `8d509b2`). It is the first campaign over
`src/gcpsig/audit/` — the surface holding the CI gates that report green for everything else,
and the one surface whose failure mode is *silent*: a gate that stops checking looks exactly
like a gate with nothing to report.

**Method.** 300 mutants over the five modules (`generate.py src/gcpsig/audit`), 299 generic and
1 domain, run with `GCPSIG_MAX_COVERING_TESTS=0` against a hand-built file-level coverage map
naming all seven `tests/audit/` files for every module, plus the three
`tests/study2/gdelt/**` files that import `byte_identity`. No cap, so no mutant was scored
against a subset of its covering tests. Five shards, separate workdirs (the 2026-08 corruption
incident: two `run_slice.py` processes sharing one workdir *inflate* the kill rate).

**Result.**

| | mutants | killed | rate |
|---|---|---|---|
| first run | 300 | 241 | **80.3%** |
| after the tests below | 300 | 267 | **89.0%** |

The prior four campaigns scored 93%, 91%, 92% and 92%. This surface starting eight points lower
is the expected shape for code that had never been reviewed, and the gap was concentrated in
one place.

**The finding: eight of `check_registry`'s violation branches could each be replaced by `pass`
with the whole suite green.** Duplicate id, unknown status, an absence with no note, a built
status with no symbols, a built status with nothing exercising it, `implemented` with an empty
`wired_into`, a symbol that does not resolve, an `exercised_by` file that is not there — and,
separately, the `report.violations.extend(check_section_scope())` that wires the scope gate into
the registry gate at all.

Several of those properties *were* tested. They were tested by looping over `load_registry()`
directly — `test_every_entry_has_a_unique_id_and_known_status` asserts ids are unique and
statuses valid, over the registry, never through the gate. That is `docs/testing_instructions.md`
§2.5 exactly: *"test every guard through its real entry point, not just the validator directly —
mutate the call site to check, because a guard nothing calls is decoration and a green suite
cannot tell the difference."* The rule was written after this happened twice in one review round;
this is the third and fourth time, in the module that polices everyone else.

Also closed, each by one test:

- `_symbol_resolves`' final `return False` flipped to `return True` — making *every* unresolvable
  symbol resolve, so the registry's symbol check could not fail at all. The existing
  `test_absent_symbols_do_not_resolve` uses paths whose module *does* import, so it exercises the
  inner return and never the outer one. Needs a symbol with no importable prefix.
- `_code_identifiers` dropping `names.add(node.attr)`, so a module composing a helper as
  `mod.helper(...)` would stop counting as wired — a false failure, which `_references_any`'s own
  docstring calls worse than a false pass.
- `_check_e1_surface`'s `carries_commitments ∩ no_rules` check (the scope-level both-ways check
  is a different one, one level up, and was tested).
- `check_dispositions` dropping `seen.add(...)`, so a repeated citation is reported twice. The
  dedup one level below, in `citations()`, was pinned; this one was not.
- `_located_citations`' backward search — `opened[-1] → opened[-2]` and `preceding[-1] →
  preceding[0]`, both of which misattribute a date-first citation to a neighbouring measurement's
  date. Nothing had two boundaries or two dates in the backward window.
- `AmendmentEntry.line` (five mutants). It is only ever rendered into a failure prefix, so nothing
  read it back; a wrong line sends an operator to the wrong entry of a 3,500-line log. Now
  asserted against the real document — every entry's recorded line holds its own `## ` heading.
- `MIN_QUOTE_CHARS`' comparison, by a test that sits *on* the boundary rather than far from it.
- The **ceiling is now tight**: `_check_e1_surface` fails only when `remaining >
  E1_SURFACE_CEILING`, so raising the constant by one was invisible. A ceiling above the truth is
  a ratchet with slack, which is what the constant exists to prevent, so `remaining ==
  E1_SURFACE_CEILING` is asserted and reconciling a section must lower both in one commit.

### The 33 left alive, and why

- **21 are message text.** `quote[:60]`, `heading[:72]`, the `[:16]` digest truncation, the
  `', '.join(...) or 'none at all'` phrase, `enumerate(entries, start=1)`'s position number, the
  `other` study number in a violation string, and all four `format_report` line appends. CLAUDE.md:
  *"an exception's type is behaviour; its message text is not."* Killing these means pinning prose.
- **10 are equivalent.** `re.split(text, 1)` against maxsplit 0 or 2 — element `[0]` is the same
  either way; `pos < X` against `pos <= X` where a document marker and a `§` reference cannot begin
  at the same offset (twice); `not dotted or not all(parts)` against `and`, equal for every string;
  `_wired_into_own_study`'s early `return True`, unreachable through its guarded call site;
  `heading[:10]` against `[:11]`, since `"2026-08-19 " >= "2026-08-19"`; `str.replace(field, "", 1)`
  against count 0 or 2, with one occurrence in the string; and `text.count("\n", 0, …)` against
  start 1, equivalent for a document that does not begin with a newline — which this one does not,
  and the test that covers it is run against the real document per `testing_instructions.md` §2.8.
- **2 are `MIN_QUOTE_CHARS` itself, deliberately not killed.** The boundary test references the
  constant symbolically, so mutating it moves the test with it. Killing the constant's value would
  mean pinning `18` as a literal — a golden test over a tuned, documented and revisable threshold,
  which is the class `testing_instructions.md` warns detects change rather than wrongness.

**Two mutants were adjudicated against a ruling already in this document rather than closed.**
`@dataclass(frozen=True)` flipped to `False` on `AmendmentEntry` and on `Commitment` both survive.
§10 above already decided this class: a dataclass constructed per call and discarded is unaffected
by `frozen`, and *"writing 52 `pytest.raises(FrozenInstanceError)` tests would add ~4 points of
kill rate and no ability to detect a real defect — which is the ornamental testing this audit
exists to identify, so it is not done."* Neither record is a shared module-level singleton — that
class is the one `tests/audit/test_frozen_artifacts.py` covers — so the ruling applies unchanged. A
test for these two was written during this campaign and then **deleted** on finding the ruling.

**What this campaign does not establish.** It perturbs code that exists, so it cannot see a
missing guard; every defect that changed a reported number in this round came from the lens agents,
not from here. Across five campaigns the harness has produced source-side coverage gaps and zero
findings that changed a number, and that division of labour is the reason both instruments run.
