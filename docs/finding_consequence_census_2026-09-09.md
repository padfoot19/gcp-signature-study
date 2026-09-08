# Finding census, consequence axis — every recorded finding, classified by what is at stake

Axis definition and the convergence argument: `docs/finding_taxonomy.md`, *A second axis:
consequence*. The E-class census is `docs/finding_census_2026-08.md` and this does **not**
supersede it — they are orthogonal axes over the same corpus, and that document is stale on its
own axis (it says 43 unreconciled where the registry says 33).

Compiled 2026-09-09. **The purpose is to test a claim, not to illustrate it.** Where the record
cannot support a classification, the row reads `unclassifiable` rather than a guess.

## Tags

`none` · `record` · `number` · `verdict`, each qualified `actual` / `latent` / `unreachable`.
A full classification reads `E3 · verdict · latent`.

## Evidence tiers

Reusing `finding_census_2026-08.md`'s scheme, with one tier added for the rounds whose
per-finding record lives in commit bodies rather than write-ups.

| tier | evidence | confidence |
|---|---|---|
| **A** | the write-up's own organising structure *is* the consequence partition | high — classified per finding |
| **B** | per-finding E-class column plus a named number-mover | high for the named, medium for the rest |
| **C** | per-finding identity, consequence stated only as a **global negative** | medium — the negative is load-bearing and defensible |
| **D** | per-finding record in the **commit bodies**, not the write-up | high for the named movers, medium for the tail — re-extraction, not re-derivation |
| **E** | no per-finding record exists | **`unclassifiable`** |

---

## Tier A — the consequence partition is the document's structure

### `mmd/` (2026-08-27) — 20 findings, of which the write-up names 4 as number-changing

| # | finding | E | stake | why |
|---|---|---|---|---|
| 1 | a non-finite statistic yields the **floor** p-value (`nan >= nan` is False for every draw) | E3 | **`verdict · latent`** | `gcpsig.mmd` is the shared engine for Test A (§6.1), Test B and §6.7. `p = 1/(B+1)` is inside §7.1's *clean rejection* band, from data carrying no information |
| 2 | the `σ = 1.0` fallback triggers on `median == 0`, needing only half the pairs to coincide | E3 | **`verdict · latent`** | the write-up traces it to the **§6.7 Phase-5 RBF headline** returning a null with no power and no error |
| 3 | `RNG_SEED` severable from the default seed path with the suite green | E4 | `number · latent` | §11 commits that all randomness flows through it; severing changes every seeded number, but crosses no threshold by itself |
| 14 | `TestRankSymmetry` never read `res.p_value` | E4 | **`none`** | **this is the axis refining the write-up.** A test that cannot catch an off-by-one does not itself move anything; the off-by-one would. The write-up's binary conflated *moved a number* with *would have failed to notice one moving* |
| #4, #11 | the second cancellation site; `cdist` | — | `none` | measured, priced and **declined** in `optimization_ledger.md`; production sits five orders below where the error appears |
| the other 14 | mostly E4 test gaps | E4/E3 | `none` | consistent with the class-level argument, and not individually re-verified |

**Refinement: 2 `verdict`, 1 `number`, 1 `none` — against a headline of "four that changed a
reported number."** The headline is not wrong so much as coarse; #14 is a verification gap.

### `alternatives/` (2026-09-02) — §1 vs §2 is an explicit partition

| # | site | E | stake | why |
|---|---|---|---|---|
| 1 | `timing_archive` denominator was the delivering-egg axis | E1 | **`verdict · latent`** | §6.9.4 is a **primary** battery test and the sole trigger for Outcome 10. `p = 1.0000 → 0.0010` |
| 2 | periodogram was `\|rfft\|²/T`; §6.9.6 specifies area = variance | E2 | `number · latent` | §6.9.6 is **exploratory** — §6.9's preamble: exploratory tests "do not gate any §7.4 outcome" |
| 3 | absolute band power ∝ within-window coverage | E1 | `number · latent` | §6.9.6, exploratory |
| 4 | every stratum contrasted against the whole baseline pool | E1 | `number · latent` | §6.9.5 day-of-week, **exploratory** |
| 5 | the §8 excluded-out-of-bound arm drove coordinate 2 to a structural zero | E2 | **`verdict · latent`** | §6.9.4 again — a primary coordinate feeding §7.7 attribution |
| §2's ~7 | UTC vs wall-clock strata; the Nyquist top-bin closure; shared bootstrap streams; the stale-`c_phi` xfail reason; a tautological set assertion; the Outcome-8 §6.9.9 caveat | mixed | `none` / `record` | the write-up states they changed no number. **One §2 item is a documented false claim** (§5 of that write-up) — item granularity there is not trustworthy |

**Refinement: 2 `verdict`, 3 `number` — against a headline of "5 changed a number."** The three
`number` rows are on tests the protocol itself declares non-gating. That is the distinction the
old binary could not make, and it is the difference between *a reported figure moved* and *a
conclusion could have moved*.

---

## Tier B — per-finding E-class, consequence partly named

### `alternatives/` (2026-09-01) — 11 lens findings

| # | E | stake | why |
|---|---|---|---|
| K1 | E1 | **`verdict · latent`** | §9.4 scoped power to §6.9.1–4, making §6.9.9's §10 demotion trigger unreachable; §7.7's Bonferroni divisor was α/4 for a five-primary battery — both move attribution |
| K5 / C4 | E1 | **`verdict · latent`** | the §6.9 preamble bound *every* test to α = 0.05 and a verdict envelope; four subsections state they have no sharp null |
| K8 | E1 | **`verdict · latent`** | §6.9.4's denominator self-referential and identically zero under one reading — the same primary test as 09-02 #1 |
| C1 | E2 | **`verdict · latent`** | the only real-archive hookup wired `np.zeros_like` for `out_of_bound`; `review_coverage.tex` calls this "the defect that would have changed a number" |
| K7 | E2 | `number · latent` | `c_phi=1.0` default is *no φ-scaling at all* against §9.1's selected c = 0.5 |
| K2 / C3 | E3 | `number · latent` | §6.9.6, exploratory: an all-masked egg makes the periodogram silently undefined |
| K6 / C6 | E2 | `record · actual` | §6.9.5's mandated composition unimplemented **and undisclosed** — `phase5_diagnostics.md` recorded its auxiliary need as "none" |
| K4 | E4 | `record · actual` | the registry gate froze its own ratchet, making two sections permanently unreconcilable |
| K3 / C2 | E5 | `record · actual` | all three records enumerating the battery omit §6.9.9, a primary test |
| C7 | E5 | `record · actual` | a docstring states "≥80% power" as achieved; the calibration has not run |
| C8 | E5 | `record · actual` | wrong symbol name in a docstring |
| the 19 mutation gaps | E4 | `none` | the write-up states it: "None of the 19 threatens a reported number" |

### `alternatives_protocol_questions` (2026-09-02) — 4 questions

All four carry before/after measurements. Q1 (§6.9.4 roster) is `verdict · latent`; the other
three are `number · latent`. The document states the global qualifier itself: *"no recorded
measurement is disturbed by any option here"* — pre-registration is DRAFT and the archive
inaccessible, so **`latent`, not `actual`**, for all four.

---

## Tier C — per-finding identity, consequence as a global negative

| round | n | stake | the negative it rests on |
|---|---|---|---|
| `proposal_v2` (2026-08-16) | 47 | `record · actual` ×43, `verdict · latent` ×4 | *"`src/gcpsig/` implements the current protocol in every single case checked — no analysis is invalidated and nothing needs re-running. 43 of the 47 defects are transcription."* The 4 are the round's "Decisions required", which are protocol changes |
| `proposal_study2` (2026-08-07) | ~55 | `record · actual` | a document review; its 12-row table is titled *"Specification gaps that can move the number"* — **specification ambiguity, not a recomputation**, so it is `record` under this axis |
| `adversarial_review_response` (3 passes) | ~56 | `none` / `record` | *"none blocks the calibration or alters a result, and all are pre-lock — no real-archive analysis has run"* |
| `scripts/` (2026-08-25) | 23 | **mixed, and the corpus's strongest `actual` rows** — read individually below | not a global negative; this round is re-classified per finding |

The three document reviews are the strongest `record` evidence in the corpus, and they are also
the reason the `record` cell exists: 43 of `proposal_v2`'s 47 were transcription defects in a
**binding** document, none of which moved a number and all of which damaged the line-by-line
auditability `CLAUDE.md`'s first integrity rule promises.

### `scripts/` re-classified — and the worked example the axis needed

This round does not take a global negative, because it is the one round that reached a **live,
recorded decision cut**: `pre_registration.md` §7.6's directional locus,
*level-5 ≳ 0.45 ∧ level-2 ≲ 0.10*, plus its Appendix A row.

| # | finding | stake | why |
|---|---|---|---|
| 1.1 | the origin-defect harness compared the fix against itself | **`record · actual`** | the harness `amendments.md` names as the **sole basis** for the live 2026-08-19 origin-restart amendment had been printing a hard-coded conclusion its own table contradicts. The evidentiary basis of a binding amendment was void — and the amendment stood on it |
| 3b.1 | two harnesses seed from `hash(label)`, which Python salts per process | **`record · actual`** + **`verdict · latent`** | see below |
| 3b.2 | all-zero level shares medianed into the §7.6 cut | **`verdict · latent`** | at the 80/80 contrast geometry the degenerate rate is **36%**, and a "profile" of zeros is exactly what §7.6 concludes |
| 3b.3 | `verify_gpw_raster.py` computes a SHA-256 and discards it | `none` | Study-2 input validation; admits both the 2010 and 2020 rasters, but no Study-1 verdict reads it |
| the other 19 | | `record` / `none` | 14 of the round's 23 were fixed by 2026-08-27 |

**3b.1 is the worked example, and it is why the two tags are separate fields rather than one
ranking.** A binding threshold was recorded as derived from a seeded, reproducible harness. It was
not: `--seed` did not determine the draws. That splits cleanly —

- the **record** was wrong *then*, in a binding document, about how a live cut was obtained:
  **`record · actual`**;
- the **cut** was only ever at risk: **`verdict · latent`**.

They discharge by **different acts**, and both were performed. The record was corrected by an
amendment (2026-08-25). The verdict was discharged by **re-measurement**, not by argument — 200
replicates at §9 scale, and *the cut is unchanged*: directional L2 0.019 / 0.001 and L5 0.594 /
0.856, clearing ≳ 0.45 with margin, with the weakest cell's level-5 **minimum** over 200 replicates
at 0.5931. The degeneracy of 3b.2 was priced the same way: **36%** at the 80/80 contrast geometry
→ **1%** at the §9.2 stage, where dropping the degenerates moves the medians in the fourth decimal
→ **0/200** at the production 450/4,500 geometry.

Neither discharge substitutes for the other. Had only the re-measurement run, a binding document
would still say the cut came from a seed that did not determine it; had only the amendment been
written, a cut with a broken derivation would still be locked. **One finding, two stakes, two
fixes** — the single ranked bit `review_process.md:457` used to keep cannot express that.

---

## Tier D — per-finding record in commit bodies

### `audit/` (2026-09-08) — 45 findings

The write-up gives per-lens counts only; the findings are in the six lens commits (`I1`–`I8`,
`S1`–`S8`, `R1`–`R6`, `V1`–`V7`, `L1`–`L8`, and round 1's eight in prose).

**Stake: 0 `verdict`, 0 `number`, and the round says so itself** — of its two E1s,
*"Neither changes a reported number; both were blocking something."* The surface is the **gate
machinery**, so its findings are overwhelmingly `record` (gates making claims that were not true)
and `none` (gates whose verdict nothing read). Classified at round level from the round's own
evidence; the tail is not individually re-verified.

### `network/` (2026-09-08) — 55 findings, 3 E1

The first round on a **primary verdict layer** (§6.7 Phase 5), and the stake profile shows it.

| finding | E | stake | why |
|---|---|---|---|
| coverage contamination of the spectral summaries | E1 | **`verdict · latent`** | joint-RBF primary verdict at `p = 1/(B+1)` on null data, at an imbalance inside §4.5's own ±0.10 |
| D²'s imputation artefact | E1 | **`verdict · latent`** | an archive gap manufactured Outcome 8's nonlinear signature; D²'s K-S stream is a conjunct of `phase5_passed`, which demotes Outcomes 1/6/8 |
| D²'s estimator convention | E1 | **`verdict · latent`** | same route; 5.6 sd between arms with identical true coupling |
| the exact-active-egg-set guard (K1) | E2 | **`verdict · latent`** | a §4.5-legal count mismatch drove the primary verdict to its floor |
| the joint headline kernel unpinned (K5) | E4 | **`verdict · latent`** | reversing §6.7's argued-for kernel assignment left all 51 tests green |
| `SUMMARY_NAMES` field order (R2) | E4 | **`verdict · latent`** | **the label-permutation case.** Every p-value numerically identical; `power_sweep` routes the Outcome 1/6/8 discrimination on `eff["spectral_radius"]` |
| the remaining ~49 | E3/E4/E5 | `record` / `none` | `review-linear`'s seven are explicitly *"none changes a reported number"* |

### `acquisition/` chunk 1 (2026-09-09, in progress) — 22 findings so far

| finding | E | stake | why |
|---|---|---|---|
| Recipe #2 scores coverage, not deviation | E1 | **`verdict · latent`** | Z **+0.79** against a §11 gate band of ±0.05 — the largest measured consequence in the corpus |
| `composite_z` saturates to `±inf` | E3 | **`verdict · latent`** | ten zero-scoring events of 388 (2.6%) drive the Phase-1 gate to `-inf` |
| the deflation tail collapses to `0.0` | E3 | **`verdict · latent`** | and `0.0` is the exact input that produces the above |
| §4.2's >30%-null exclusion absent | E2 | `verdict · latent` | event admissibility for the **formal** analysis |
| §11's tolerance 10× "rounding tolerance" | E1 | `verdict · latent` | the §11 gate's own decision cut |
| the rotten-egg sidecar provenance | E2 | `record · actual` | the cleaned archive could not say whether a pre-registered exclusion ran |
| the stale spec §9, the `CLAUDE.md` misattributions, the `configs/registered.yaml` citation | E5 | `record · actual` | ×8 |

---

## Tier E — `unclassifiable`

| surface | n | why |
|---|---|---|
| `paths/` | 15 (incl. **the project's largest E1**) | **no write-up has ever existed** — confirmed against full git history. `review_coverage.tex` asserts "15 findings, on-surface closed" against no record, and `review_process.md` already retracted the "2 of 15 = 13%" figure drawn from it |
| `binning/`, `families/`, `supervised/` | — | Tier C in the E-class census: commit subjects only. That census marked them `unclassifiable` and so does this one |
| study2 `projection/`, `sweep/`, `anomaly/`, `l2/` | — | fix commits with F-numbers; no consequence record |

**Marking these `unclassifiable` rather than inferring is the point.** `paths/` is the one round
that produced a protocol-changing finding and the one round with no per-finding record — so the
surface most likely to hold a `verdict` finding is the one whose stake cannot be stated.

---

## What the census shows

**1. The `verdict` class is small and it clusters on verdict-bearing surfaces.** Every `verdict`
finding in the corpus sits on a primary test, a primary verdict layer, or a gate:
§6.9.4 (`alternatives/`), §6.7 (`network/`), §11 (`acquisition/`), and the shared MMD engine
(`mmd/`). None is on an exploratory test. **This is the convergence claim made empirical** —
`verdict` findings track the verdict surface the way E1 tracks the reconciliation burn-down.

**2. The old binary was coarse in a specific, correctable direction.** Both Tier-A rounds
over-counted: `mmd/`'s "four that changed a reported number" is 2 `verdict` + 1 `number` + 1
`none`, and `alternatives/`'s "5 changed a number" is 2 `verdict` + 3 `number` on tests the
protocol declares non-gating. The conflation is always the same — a *verification* gap counted as
a number change, or an *exploratory* number counted alongside a decision-bearing one.

**3. `actual` is concentrated in `record` — but not for the reason it first appears, and the
difference matters.** The tempting argument is *"the archive has 404'd since 2026-05-06, no Phase
1–5 result exists, therefore nothing can be `actual`."* **That argument is false**, and the census
found it false: **verdict-bearing numbers already exist pre-lock.** They are calibration-derived,
not archive-derived — §7.6's two locus cuts, §9's provisional `ρ* = 4.11×10⁻⁴`, threshold
`2.59×10⁻⁴` and joint-RBF floor `2.82×10⁻³` — and they are live in a binding document. §7.6's was
put at genuine risk by two `scripts/` findings.

What is true is narrower and better earned: **every recorded cut that a finding put at risk was
re-measured, and every re-measurement discharged it.** §7.6 survived at 200 replicates with a
1.32× worst-replicate margin; the degeneracy that threatened it measured 0/200 at production
geometry. So the `actual` residue is `record` — but by *measurement*, not by the absence of
anything to damage. **The project's realised damage to date is to its audit trail rather than its
results, and that is a result, not a tautology.**

**4. `record` is the largest class, and it is the one with a mechanisable fix.** It converges by
gating, and this corpus is a list of candidate gates.

## Filed during compilation — two findings the census produced rather than classified

Both were found by reading the reporting surface to build the axis, not by a review round. Filed
here so they are not absorbed silently.

### 1. Outcome 13 is in the protocol and not in the code — `E2 · verdict · latent`

§7.4 defines thirteen outcomes; outcome 13 (*label-free enrichment without supervised rejection*)
was added by the 2026-08-16 amendment. `controls/runners/aggregator.py:840` iterates
`range(1, 13)` — outcomes **1–12** — and `_OUTCOME_NAMES` (`:205`) has exactly twelve keys. §7.2's
routing and §7.7's assembly do not mention it either (measured: zero occurrences in both section
bodies).

The function in question is a **reachability analysis**: for each outcome it records `reachable`
or `unreachable` with reasons. Outcome 13 is in neither dictionary — a third state the aggregator
does not otherwise have, and one no caller can distinguish from "not yet computed".

**The consequence is stated by the outcome's own rationale**, which is why this is `verdict` and
not `record`. §7.4-13 exists because, before it, that pattern occurring alone *"had no named home
and routed to §7.5 as post-hoc exploratory discussion"*, while the label-*using* positive carried
a pre-committed interpretation — *"inverting the evidential hierarchy the design itself asserts."*
The code as it stands reproduces exactly the pre-amendment behaviour the amendment was written to
remove. Registered as `s1-outcome-13-label-free-enrichment`, `status: absent`.

### 2. Three analyses cite §8 for a home §8 does not give them — `E1 · record · actual`

§8 *Robustness and Sensitivity* contains **five** bullets: depth, window and kernel robustness,
out-of-bound trial sensitivity, active-egg count sensitivity. Three sections cite §8 for something
not among them:

| line | what it claims §8 provides | what it is doing there |
|---|---|---|
| `:362` | *"registration selection bias (addressed by §8 stratification)"* | discharging a **named threat to validity** in the mechanism-admissibility criterion |
| `:807` | *"the per-event ranked effect-size distribution is reported (§8)"* | the **mitigation for threat C1**, homoscedasticity across events |
| `:824` | *"stratified by localised-origin vs diffuse-origin events (§8)"* | the **probes-B1 diagnostic** for finite propagation |

Two of the three discharge a named threat by pointing at a remedy that does not exist. That is
`record · actual`: the claim is wrong now, in a binding document, and it stopped anyone looking.

**It is E1 rather than E5 because the §8 citation is load-bearing for a partition.** §12 defines
the confirmatory/exploratory boundary as *"post-hoc stratifications **not specified in §8**"* →
exploratory; §12.1 then requires every exploratory analysis to enter the multiple-comparison
ledger, whose four categories are §6.7 D², §6.7 1/IPR, §7.8 supplementary, and §6.9.5–§6.9.8.
These three are in **neither** list. So the protocol requires three analyses that its own
confirmatory/exploratory partition does not classify — and §12.1 is explicit that entry *"is not a
judgement call"*. Either §8 gains three bullets or the ledger does; the gap itself is the defect.

## Method notes, and two traps

- **ID namespaces collide.** `F1` means four different things across documents; `M2` means two
  different things inside `proposal_study2_review`. Rows here are keyed by
  `(document, section, id)`.
- **Write-up disposition fields are not trustworthy.** The corpus contains records caught false
  late — a correction recorded that never ran (`alternatives_review_2026-09-02.md` §5), an
  "equivalent mutant" verdict retracted, docstrings citing a count measured against a dirty tree.
  `review_process.md` states the rule: *"A write-up's 'what this round fixed' is a claim about
  the repository, not a record of intent, and it is checked by nobody."* Every classification
  here inherits that exposure and none of it is independently re-verified.
- **The mutation mass** (19 + 26 + 2 + 1,060 Tier-2 survivors) is classified `none` by the
  project's own class-level argument — *"across five campaigns the harness has produced
  source-side coverage gaps and zero findings that changed a number."* **That is an accepted
  class-level claim, not a per-finding verification**, and it is recorded as such.

## Cross-check — run 2026-09-09

The test: every row whose stake is a **value** and whose reachability is `actual` must correspond
to a dated entry named in an `amendments.md` `Measurements affected:` field. A value-stake `actual`
row with no cascade entry is either a missed cascade or a wrong classification here.

**Result: the scope is empty and that is the finding.** The census contains **zero**
`number · actual` and **zero** `verdict · actual` rows. Every `actual` row is `record`, and a
document defect disturbs no measurement, so none is in scope for the cascade gate. The check
cannot fail today — worth stating plainly, because a check that cannot fail is exactly what this
project's testing rules refuse to count as evidence (`testing_instructions.md` §2.1). It becomes
load-bearing the moment the first value-stake `actual` row appears, which is the moment the
archive returns.

**The one case that did have a cascade corroborates the re-classification, independently of me.**
The 2026-08-25 amendment's `Measurements affected` field — written 2026-08-27, before this axis
existed — records `phase6_diagnostics.md` 2026-08-25 as **basis** ("the re-measurement itself"),
the prior 15-replicate derivation as **re-run** *"at 200 under a seed that determines its draws,
**and the cut is unchanged**"*, and the two degeneracy measurements as **re-measured**. That is the
`verdict · latent` half discharged by measurement and the `record · actual` half discharged by
amendment, already written down in the controlled vocabulary, by a gate that had no idea it was
doing so. **The axis is not new information about this round; it is the missing name for something
the record was already tracking.**
