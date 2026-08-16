# Multi-agent review of `docs/proposal_v2.tex` — triage

**Date:** 2026-08-16
**Document reviewed:** `docs/proposal_v2.tex` @ `dc0160c` (580 lines, last edited 2026-07-14)
**Method:** four independent agents — mathematical consistency, logical/philosophical coherence,
completeness, and a currency/cascade audit against the amendment log — each with web access,
`docs/papers/`, and the `src/` tree. Raw reports in `.review-wip/` (gitignored).

**Raw finding count:** 113 (math 24, completeness 37, logic 16, currency 30 + 6 proposal-only).
**After deduplication:** 47 distinct defects.

Findings marked **[V]** were verified independently by the orchestrator, not taken on the
reviewing agent's word. Findings marked **[A]** rest on the agent's evidence alone and should be
re-checked at fix time.

---

## 0. The one-paragraph summary

The proposal is not under-designed; it is **un-propagated**. Between 2026-06-01 and 2026-08-03 the
pre-registration was amended 30 times and changed a further 9 times with no amendment entry at all;
`proposal_v2.tex` absorbed two of those changes. `src/gcpsig/` implements the *current* protocol in
every single case checked — **no analysis is invalidated and nothing needs re-running**. 43 of the
47 defects are transcription from a `pre_registration.md` section or a code constant that can be
cited by `file:line`. Only 4 require a decision.

That is the good news. The bad news is that staleness has crossed three lines it does not usually
cross: the proposal now specifies parameters **the code refuses to execute** (§1.1, §1.2), states a
decision rule **the protocol has ruled unevaluable** (§1.5), and makes a scientific claim **the
protocol has explicitly retracted** (§1.6).

---

## 1. Tier 0 — blocking

Fix before the document is shown to anyone. Each is either unexecutable, or asserts something the
project has retracted in writing.

### 1.1 The φ-scaling grid is two amendments behind, and excludes the value that was selected [V]
*C1 · M2 · S2 · L8*

```
proposal_v2.tex:215     c ∈ {1.5, 2.0, 3.0}
paths/signature.py:83   LOCKED_PHI_C_GRID = (0.25, 0.5, 1.0, 1.5, 2.0, 3.0)
pre_registration.md:807 "tie set {0.5, 1.0} within 2 SE → selected c = 0.5"
```

The proposal's grid does not contain the selected value, and is narrower even than the retired
pre-amendment grid `{1.0, 1.5, 2.0, 3.0}`. `pre_registration.md:807` states outright: *"The
extended-below-1 grid was load-bearing — the retired {1.0…3.0} grid would have missed the
optimum."* `CLAUDE.md` carries a dated history block about this exact class of error, and records
that Study 2 once copied a stale grid and "failed confidently, not loudly". A third stale copy sits
in `commitment_registry.yaml:1026`. **Fix all three.**

**Compounding:** §3.4 (line 127) still argues the *rationale* for `c > 1` — *"the path scaling
X → cX with c > 1 amplifies the higher-order terms … raising sensitivity at exactly the levels
where a surviving effect must reside."* The 2026-07-11 amendment measured the opposite: under the
sub-path construction the informative coordinates sit at levels 2/4 and mild **down**-weighting
recovers pooled power (0.40 → 0.80 at τ_s = 5 s). The measured power-by-c is
`{0.25: 0.26, 0.5: 0.86, 1.0: 0.79, 1.5: 0.54, 2.0: 0.35, 3.0: 0.18}` — monotonically *decreasing*
above c = 0.5. The proposal's stated reason for using the φ-kernel is backwards.

### 1.2 Truncation depths include two the code rejects [V]
*M2 · C10*

```
proposal_v2.tex:215      L = 2, 3, 4, 5, 6
paths/signature.py:57    LOCKED_DEPTHS = frozenset({4, 5, 6})
paths/signature.py:124   if depth not in LOCKED_DEPTHS: raise ...
```
Also missing: which depth is the headline (L = 5), and which kernel is the headline (linear;
RBF is the robustness check).

### 1.3 Phase 2 describes the construction that failed its power gate [V]
*C2 · S1*

§5.1.2 (lines 196–208) specifies one whole-window cumulative-sum signature per window. The
2026-07-11 route-(c) amendment replaced this with the τ_s\* = 3 s **sub-path expected signature**
(m = 300 disjoint sub-windows, cumsum restarted per sub-window, coordinatewise mean, dim 1364).
`proposal_v2.tex` contains **zero** occurrences of "sub-path" and zero of "1364".

This is not cosmetic. `pre_registration.md:276` records that the construction the proposal still
describes **failed** the corrected §6.8.3 power gate — *0.04 at ρ_w, ρ\* nonexistent* — at every
level and every φ-scaling. The sub-path construction is what resolved it (0.95). A reader following
§5.1.2 builds the feature vector that was measured not to work. `features.py:68` has implemented
the replacement since July.

### 1.4 The level-1 interpretation rule is measurably dead; Outcome 12 is unreachable [V]
*C4 · L2 · S4 · S5 · S6 · M5*

`pre_registration.md:701`:
> Under the §5.1 sub-path construction the discriminating information is not at level 1. The direct
> measurement (F2) shows a coherent directional (mean-shift) effect and a correlational (inter-egg)
> effect **both have level-1 share ≈ 0** … *(This supersedes the level-1 > 60% / < 40% rule …, whose
> directional branch was unreachable and its correlation branch fired for the wrong reason.)*

The proposal carries the retired rule in **three** places: the §7.4 interpretation rule (line 384),
Outcome 12's defining condition (line 353), and the decision tree's `L1 dom.` edge (line 452).
Outcome 12 as written **cannot occur**. Re-base on the level-2 (correlation) / level-5 (directional)
shares per `pre_registration.md:701–709`, and carry across the asymmetric-confidence note (level 5
is the noisiest coordinate; a borderline directional read is reported with the full level profile,
not forced).

### 1.5 §7.3's combination rule is the retired rule — and the amendment log believes it was fixed [V]
*C3 · M6 · S7 · L7*

```
proposal_v2.tex:372      "at least three of the five Phase 3 tests in the 'clean rejection' zone"
pre_registration.md:622  "Test E was removed (2026-06-01); the retired '≥ 3 of {A,B,C,D,E}' rule is
                          superseded … (C and D were uncountable as written — C had no p or effect
                          floor, D is a robustness curve, not a rejection)"
```

Three errors in one sentence: **five** tests where four exist (a Test-E fossil, also at line 315),
a counting rule over two tests that have no zone to be counted in, and the outcome set `{1,4,5,7}`
where §7.4 has `{1,4,6,8,12}`.

**The process failure that let it survive** — `amendments.md:509` asserts:
> proposal_v2.tex **§8**'s "≥ three of the five Phase 3 tests" is superseded (see the S4 erratum).

The text is in **§7.3 line 372**, not §8; §8 already had an unrelated governance note dated the same
day; the S4 erratum says nothing about combination rules. The cascade was **recorded as done and was
not done**. See §5.

### 1.6 The XOR argument's premise is false of the hardware, and Outcome 8's novelty claim is retracted [V]
*L1 · S11 · S16*

Line 149 asserts each egg XORs against *"an **independent** mask"*, and concludes that because the
masks are unsynchronised, inter-egg covariance is *"algebraically removed at the hardware"*.

`pre_registration.md:376` — the masks are **deterministic**: PEAR `1010`, Orion `01`, Mindsong
560-bit. `pre_registration.md:378–380` carries a dated correction:

> **This cancellation is marginal/aggregate, not pairwise** … **What XOR does *not* cancel —
> deterministic-periodic-mask pairwise correlation (correction, 2026-07-08).** Two eggs carrying
> period-2 alternating masks at a fixed relative phase re-express a slow shared common-mode
> modulation as a pairwise output correlation … sign-balanced and hence aggregate-invisible. This
> is precisely the **Outcome-8 signature**, reached by an **instrumental** route.

Two consequences:

1. §3.6's disjunction ("a level-2 effect must be post-XOR or non-common-mode") is **not exhaustive**
   — it omits the common-mode-via-relative-mask-phase route that §6.9.9 exists to test.
2. Outcome 8 (line 345) claims *"A finding here would be genuinely novel."*

   > **Correction (orchestrator, at fix time).** My first pass overstated this as "retracted".
   > It is not: `pre_registration.md` §7.4 Outcome 8 uses the same words. What the proposal is
   > missing is the **qualification** — §6.9 preamble and §6.9.9 establish that the identical
   > signature is reachable by an *instrumental* mask-phase route, and `pre_reg:717` routes a base
   > Outcome 8 through the §6.9.9 coordinate *before* any novelty claim. The defect is an
   > unqualified claim, not a contradicted one. Fixed by adding the routing, not by deletion.

**Also missing from Outcome 8** (S16): the 2026-07-18 set-scale control measured that a *clean*
network-null ∧ Phase-5-reject window is **absent** under the locked thresholds — the pre-committed
reported-finding branch — and the resulting binding obligation to report the signed aggregate-shift
statistic whenever set-level Test A rejects (which also amends **Outcome 1**).

### 1.7 The synthetic-injection magnitude is a unit error of 10²–10³ [A, arithmetic V]
*M1 · S10*

Line 241 sweeps ρ *"spanning the GCP's per-event network-variance effect (≈ 1/3 σ)"*. This equates
a per-event **Stouffer z** with a per-second **pairwise correlation** ρ. The conversion must carry
the time-aggregation factor `√(T₀/2)` and the network size N. Read literally at the N = 6 the
calibration used, ρ = 0.067 — against the measured anchor ξ₀ = 4.26 × 10⁻⁵, that is ~1573× high.
The pre-registration replaced this with the bracket `[ξ₀ = 4.26e-5, ρ_w = 5.4e-4]` (new §6.8.7,
`amendments.md:690`). This is the only Tier-0 item that is a genuine mathematical error rather than
staleness.

### 1.8 The library hierarchy is inverted against the locked backend [V]
*C6 · S13*

Lines 293–297 make **pySigLib** the *"primary library"* and **sigkernel** the *"Primary tool for
Test A"*, with iisignature demoted to *"stable CPU baseline for cross-validation of pySigLib
outputs."* `CLAUDE.md` states the reverse — iisignature is **Primary, all signature computation goes
through it**; pySigLib/sigkernel/KSig are optional supplementary. The do-not list forbids exactly
this swap: *"Do not silently swap Study 1's locked signature backend."* The proposal is the only
document in the repository asserting the inverted hierarchy.

---

## 2. Tier 1 — substantive

| # | Defect | Sources | Authority |
|---|---|---|---|
| 2.1 | Phase 5's primary object is the retired signature Gram, not `M_b` (per-second cross-egg correlation). The line-234 erratum covers only the *exploratory* half. | C8 · S3 · M10 | `pre_reg:254`, `network/phase5.py:191` |
| 2.2 | §3.2/§3.3 claim characteristicness, universality and *exact* Type-I control for objects the locked protocol does not use (untruncated + normalised kernel). Pre-reg §7.8-D1 already scopes this as an over-claim; §7.8-A5 names a non-empty blind class (lags in (τ_s, T]). Permutation test is *super-uniform*, exact only when α(B+1) ∈ ℤ. | L3 · S15 · M7 | `pre_reg` §7.8-D1/A5; C&O 2022 §1.1 |
| 2.3 | The four decision zones are not a partition — `p ≥ 0.20` with an effect-size CI excluding zero falls in **no zone**. Protocol has five zones. §7.3 also says "three zones" then lists four. | M4 · C21 · S8 | `pre_reg` §7.1 (`amendments.md:501`) |
| 2.4 | §6.2 prices a Goursat-PDE kernel on 1-minute-downsampled paths — neither the locked method nor the locked resolution — and asserts "a single GPU workstation", a compute model retired 2026-07-22. Omits a factor of ~300 from the sub-path construction. | C18 · S14 · M17 | `amendments.md:1074`; `CLAUDE.md` Compute model |
| 2.5 | §4 points at `noosphere.princeton.edu` (does not resolve; live host is `global-mind.org`) and asserts the archive *"is publicly available"* — the data CGI has 404'd since 2026-05-06. The project's strongest pre-registration defence is that the archive was provably unobtainable; the proposal contradicts it. | C17 · L14 · S24 | `freeze_provenance.md` §2 |
| 2.6 | Line 228's *"immune to **every** form of event-selection bias"* is false for the one form the line-273 table uses it to answer: the enrichment statistic takes the curated registry as ground truth. Pre-reg takes the honest position (§7.8-D3(ii): pedigree "inherited, not re-derived"). | L6 | `pre_reg` §7.8-D3 |
| 2.7 | The experimenter-disparity significance is wrong by ~200×. Line 75 claims `p ≈ 5 × 10⁻⁴`; the two-sample test of the difference gives **z = 1.66, two-sided p = 0.097**. Check whether May & Spottiswoode reported 5e-4 for a *different* quantity before rewriting. | M9 · C36 | orchestrator arithmetic [V] |
| 2.8 | Line 215 says "**unbiased** sig-MMD²"; check against `mmd/statistic.py`. Relatedly, "relative share" of an unbiased MMD² can be negative or exceed 1, so §7.4's percentage thresholds are ill-posed. | M7 · M11 | `mmd/statistic.py` |
| 2.9 | Roster drift: battery has **five** primary tests (proposal says four — §6.9.9 missing, and it is Outcome 8's only attribution route); injection battery has **five** generators (proposal says four — generator (v) missing, Outcome 8's only positive control). | C27·S12·C19·S9 | `pre_reg` §6.9.9, §6.8(v) |
| 2.10 | Test B's family-wise control is stated **backwards** — proposal has Bonferroni primary with max-statistic as contingency; §6.2/§10 have the reverse. | C15 · S18 · M15 | `pre_reg` §6.2 |
| 2.11 | Outcome cross-reference errors: "Outcomes 10 or 11" for mundane attribution should be "9 or 10"; strong-rejection set `{1,4,5,7}` should be `{1,4,6,8,12}`; caption's `{1,4,6,8}` should include 12 (the line-469 governance note already says so but the caption was never edited). | M14 · S19 · C16 | `pre_reg` §7.4, §7.7 |
| 2.12 | Outcome criteria drift: O1's rejection criterion and "multiple kernel scalings" (only one c is selected); O3's p-band replaced by a structural route; O6/O7's genuineness gate is now mechanical with a second route. | S20·S21·S22 | `pre_reg` §7.4, §6.8.6 |
| 2.13 | §7.6 scope-of-claim lists **four** assumptions; the protocol now has **thirteen** (§7.8 A1–A7, D1–D3, …). Outcome 2's "full null" inference is contradicted by §7.8-A7 (a null is weaker evidence against an effect concentrated in a minority of events). | L4 · S17 | `pre_reg` §7.8 |
| 2.14 | Test A as written produces a 40-cell p-value grid (5 depths × 4 windows × 2 kernels) with **no headline cell and no multiplicity control**, so §7.3 cannot zone it. | M3 | `pre_reg` §6.1 |
| 2.15 | Permutation exactness asserted without its exchangeability condition, which `pre_reg` §7.8 discloses as **not fully met** (era/epoch). | M18 | `pre_reg` §7.8 (F10) |

---

## 3. Tier 2 — completeness (pure transcription)

Each has its answer at a cited `file:line`; none requires judgement.

| # | Gap | Where the answer lives |
|---|---|---|
| 3.1 | **Tuning / main set never defined**, though used 5× as defined objects. The whole pre-registration claim rests on the split. | `pre_reg` §4.3 — Tuning 1998-08-01→1999-12-31 / Main 2000-01-01→2014-12-31 / Replication 2015; plus the 2026-07-29 split-asymmetry disclosure |
| 3.2 | `\ref{sec:calibration}` (line 390) is **dangling** — renders "Section ??" — and there is no calibration section at all. Every locked threshold lives in pre-reg §9, unmirrored. | `pre_reg` §9 |
| 3.3 | Phases 1, 2, 3 have **no gate criterion and no failure branch**, though §7.5 claims the framework is complete. | `CLAUDE.md` phase table; `pre_reg` §11; `acquisition/validate.py:492` |
| 3.4 | Baseline matching names four criteria, gives no tolerance, count, or failure rule. | `pre_reg` §5.2 |
| 3.5 | Phase 4 scan parameters all missing; enrichment null left as an unresolved "hypergeometric **or** bootstrap". | `pre_reg` §6.6 |
| 3.6 | Test D produces a curve and no verdict; Test C has no p-value or effect floor. | `pre_reg` §6.3, §6.4 |
| 3.7 | Event-window definition, override table, T-window placement rule — all absent. | `pre_reg` §5.2 |
| 3.8 | Egg roster characterised only as a count; roster change over time never treated. | `pre_reg` §4.1 |
| 3.9 | Phase 1 says **remove** out-of-bound trials; protocol says **flag and retain**. Boundary inclusion also differs from the code. | `pre_reg` §4.2; parser code |
| 3.10 | Replication-set rule covers four of five possible main verdicts. | `pre_reg` §7.3 |
| 3.11 | §9 blinding promise exceeds what the protocol enforces (`pre_reg:82` does not extend blinding to Phase 3) and what `freeze_provenance.md` supports. | `pre_reg:82`; `freeze_provenance.md` |
| 3.12 | §9 promises single-command reproduction, enumerates no deliverable; is cited as home of the honest-reporting commitment, which it does not contain. | `CLAUDE.md` recipes |
| 3.13 | §5.1 Overview mislabels Phases 3–5 and drops Phase 5. | self-evident |
| 3.14 | Robustness/sensitivity analyses never assembled as a list. | `pre_reg` §10 |

---

## 4. Tier 3 — errata

- Alden et al. (2025) authors are **Alden, Horvath & Issa**, not "Alden, Z., Cass, T. & Salvi, C."
  `proposal_v2.tex:558` is the **only** wrong instance in the repository — all six code modules and
  `phase3_diagnostics.md` are correct. *(Three independent sources: C20, M21, orchestrator [V].)*
- `~550 billion bits` is low by ~an order of magnitude — the document's own 5.6 M trials/day × 200
  bits × 17 y gives ~7 × 10¹². **[V]**
- Python 3.10+ → **3.11+** (floor raised 2026-08-04; the 3.10 claim was demonstrably false).
- Six bibliography entries never cited; one has the wrong year and volume.
- Symbol collisions: truncation depth is called both `L` and `N`; three other symbols carry two or
  three meanings.
- Title-page byline is `[Author Name]`; front matter is placeholder.
- Line 207's "per-egg paths for Phase 5 only" no longer matches the implementation.
- The cited GARCH power result was obtained at a scaling outside the document's own grid.
- The Mahalanobis-invariance argument for the unscaled Phase-4 scan is stated as exact; it is
  asymptotic.
- Outcome thresholds (`p < 0.01`, `p ≈ 0.01–0.05`) contradict the §7.3 zone cuts (0.005, 0.05).

---

## 5. Process findings — the reason this happened

**5.1 A cascade was recorded as done and was not done.** `amendments.md:509` claims the §7.3 rule
was superseded in the proposal, cites the wrong section (§8, not §7.3), and points at an erratum
that does not mention it. This is the single failure mode a cascade audit exists to catch.

**5.2 Nine protocol changes landed with no amendment entry at all** — §7.8-A5/A6/D1/D2/D3, the §3.2
blinding-scope acknowledgment, the §4.1 host correction, the §6.3 Test-C zoning additions, and the
Python floor. An audit walking only the amendment log would have missed eight stale items.

**5.3 Adopt the Study-2 rule for Study 1.** The 2026-08-07 Study-2 review established: *every
amendment entry's "Sections affected" field must either name the binding proposal explicitly or
state that there is no cascade.* Extend it to `proposal_v2.tex`, and consider a CI check in
`tests/audit/` that fails when an amendment entry names neither.

**5.4 A defect *inside* the pre-registration, surfaced while fixing §1.6.** `pre_reg` §6.7 makes the
Phase-5 primary matrix the per-second cross-egg correlation matrix `M_b` and explains at length why
the signature Gram was retired (its spectrum is pegged, λ_max ≈ N, PR ≈ 1). But `pre_reg` §7.4
Outcome 8 still describes *"the pairwise **signature-kernel** matrix"*. The two sections of the
binding protocol disagree. §6.7 is the test specification and should win; the proposal has been
written to `M_b` accordingly. **`pre_registration.md` §7.4 Outcome 8 needs the same edit** — this is
a pre-registration defect, not a proposal one, and it is not in any tier below.

**5.5 The committed PDF is not reproducible from the committed source.** Internal `CreationDate` is
**2026-06-06** — it predates its own commit (2026-06-12) *and* the `.tex`'s last edit (2026-07-14),
so it is missing both `.tex` changes since plus ~31 protocol changes. *(A stronger claim — that the
PDF carries a real byline where the `.tex` reads `[Author Name]`, implying it was never built from
committed source — is **[A] unverified**: `pdftotext` is not installed here.)* Rebuild from source
after the fixes land; `latexmk -pdf` works in-repo per `latex-toolchain-local`.

---

## 6. Decisions required (the only 4 non-transcription items)

**D1 — Bancel's actual conclusion is named but never tested.** *(L5, HIGH, DESIGN)* Line 77 names
the goal-oriented / DAT-like experimenter effect as Bancel's conclusion, then §5.4 handles it as a
selection-bias critique. A label-free scan does not address a hypothesis whose content is "the
effect is structured by whatever analysis is performed" — under it, *this study's* statistic carries
the effect too, so Outcome 1's pattern is predicted equally by the GCP hypothesis and by Bancel's.
Line 330's *"the strongest possible independent confirmation"* is therefore unsupportable as
written. Repo-wide grep confirms the hypothesis appears only as a description of Bancel's position
and never as a battery candidate, outcome, or scope assumption. `pre_reg` §6.9 criterion (ii)
("physical-causal pathway to RNG hardware") silently excludes it — defensible scoping, nowhere
disclosed.
*Options:* (a) disclose as a §7.8 scope limit and soften Outcome 1; (b) add a battery coordinate;
(c) argue it is out of scope for a retrospective reanalysis and say so explicitly.
**Recommendation: (a).** It is honest, cheap, and consistent with how §7.8 already handles A5/D3.

**D2 — The decision tree has no leaf for two reachable patterns**, one of which is the study's own
advertised strongest evidence. *(L10, MEDIUM-HIGH, part DESIGN)*

**D3 — "Multiple-comparison ledger" is a phantom object** *(C25, MEDIUM, DESIGN)* — referenced at
line 234 as a known thing, defined nowhere, no referent in the code. Study 2's review met the same
pattern ("GKG coverage mask") and **deleted** rather than defined it. Same call recommended unless
a ledger genuinely exists.

**D4 — §5.4's experimenter-selection rebuttal assumes the effect under test** *(L11, MEDIUM,
DESIGN)*: the salience-gradient explanation presupposes a salience-graded real effect. The stated
reason for refusing a salience-ranked test ("would smuggle in a metric of salience") is contradicted
by the companion study, which built exactly such a metric. Note this interacts with §2.7 — if the
disparity is only p ≈ 0.10, the rebuttal is arguing against something that is not significant.

---

## 7. Proposal-only exposures

Commitments living **only** in the proposal, unmirrored in the pre-registration. Silence is not a
conflict, so these are real exposure rather than defects.

| # | Commitment | Note |
|---|---|---|
| P1 | Per-event side-by-side Stouffer Z table (line 243) | HIGH — the first thing a sceptic asks for |
| P2 | Report the Phase-5 matrix diagonal / individual-egg variances (line 145) | **Now unimplementable** — `M_b` is a Pearson correlation with unit diagonal |
| P3 | Analyst-level blinding across path construction and signature computation (line 485) | `pre_reg:82` does not extend it to Phase 3 |
| P4 | "Run the entire pipeline" on the pseudorandom control | scope broader than §6.8.1 |
| P5 | Release of signature feature matrices | low |
| P6 | *(runs the other way)* `pre_registration.md` cites "Appendix B" for GCP-3.0 targets in four places; the proposal's successor appendix is **Appendix A** | fix in the pre-reg |

---

## 8. Suggested order of work

1. **Tier 0** (§1.1–1.8) — eight items, all transcription except 1.7. Do 1.1 across all three
   stale copies including `commitment_registry.yaml:1026`.
2. **Decisions D1–D4** (§6) — needed before Tier 1 can close, since D1 changes Outcome 1's wording
   and D4 changes §5.4.
3. **Tier 1** (§2) — fifteen items.
4. **Tier 2** (§3) — fourteen transcriptions; consider adding the missing calibration section (3.2)
   as a new §, since it is the largest single hole.
5. **Tier 3** (§4) — errata sweep in one pass.
6. **Process** (§5) — the cascade rule and its CI check; then rebuild the PDF.
7. Record the whole pass as a dated entry in `docs/amendments.md`, whose "Sections affected" field
   names `proposal_v2.tex` explicitly (per §5.3).
