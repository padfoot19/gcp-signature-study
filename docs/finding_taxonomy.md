# Finding taxonomy — what converges, what does not, and why

Written 2026-08-27, after ~2 weeks of code review, because the rounds had stopped feeling like
progress. Early ones read as relief; recent ones read as evidence of a bottomless pit, with the
concrete fear that re-reviewing a closed surface would simply produce fifteen more findings.

That fear is **half right**, and the half that is wrong is the half that matters. Finding
classes differ in the one property that decides whether review can ever end: **the size of the
pool they are drawn from.** Counted together, the classes that cannot converge make the ones
that can look hopeless.

## The organising principle: the denominator

| class | what it is | denominator | converges? |
|---|---|---|---|
| **E1 Protocol** | the protocol itself is wrong, unjustifiable, or under-specified; fixing it **changes a rule** | claims in `pre_registration.md` + the proposals — **finite, and frozen by pre-registration** | **yes, and countable** |
| **E2 Conformance** | protocol and code disagree; one is brought to the other, no rule changes | commitments × implementations — finite; grows only when code is added | yes, per surface |
| **E3 Robustness** | code implements the protocol correctly on the intended path, misbehaves outside it | the input space — **unbounded** | **no**, and that is acceptable |
| **E4 Verification** | the apparatus that *checks* the code is broken — a test that cannot fail, a gate with an empty roster, a measurement that could not have come out the other way, a docstring that is false | tests + gates + claims — regenerates with every test written | no; measured by mutation, not by review yield |
| **E5 Record** | the written record disagrees with reality — a measurement recorded under a superseded construction, a cascade logged as discharged, a stale PDF | dated records × changes since — bounded by the cascade gates | bounded |

## Worked examples, all real

* **E1** — the §5.1 origin restart (2026-08-19). The τ_s\* = 3 rationale — "the smallest scale
  whose sub-paths carry both lag-1 and lag-2 dependence" — was false of *any* implementation,
  because the construction discarded one increment per sub-window. The protocol changed.
* **E2** — the B floor unwired at §6.7 and §6.9.4 (2026-08-27). The protocol was right and said
  B = 10,000; the code guarded only `B ≥ 1`. Nothing about the protocol changed.
* **E3** — a non-finite statistic returning `p = 1/(B+1)`, the *smallest attainable* p-value.
  Correct on every input the pipeline actually produces; catastrophic on one it does not.
* **E4** — `test_known_value` pinned the RBF closed form at σ = 1.0, the single σ at which
  `2σ² = 2` and the bandwidth mutant is indistinguishable from the original. The one test
  guarding the bandwidth was pinned at the one value that could not see it.
* **E5** — the 2026-07-08 entry recording a cascade as discharged while citing §8 for text that
  lived in §7.3. The claim stopped anyone looking again for five weeks.

## The assignment rule

Apply **in order**; the first match wins. Without an order, E2 and E4 collide constantly.

1. Did a **rule change** — a threshold, a construction, a decision criterion? → **E1**
2. Did code and protocol **disagree**, with no rule changing? → **E2**
3. Was the **checking apparatus** wrong rather than the code? → **E4**
4. Did the **written record** disagree with reality? → **E5**
5. Otherwise — code correct on the intended path, wrong outside it → **E3**

Two conventions that matter, because both were live disputes when this was written:

* **A fix that hardens code against an input the pipeline cannot produce is E3, not E2**, even
  when it lands in a module the protocol names. The protocol did not ask for it.
* **A defect in a test that was written to check a protocol commitment is E4, not E2.** The
  commitment is implemented; its *verification* was not.

## Why this dissolves most of the anxiety

**E3 and E4 rarely threaten the science — but that is a property of most findings in those
classes, not of the classes.** The NaN → floor p-value defect was real and severe in shape, but
no NaN ever reached a reported result — it is hardening, not a retraction. A test that could not
fail did not make a number wrong; it made a number *unguarded*.

*(Corrected 2026-09-09. This read "E3 and E4 **do not** threaten the science", as a class-level
property, and the evidence contradicts it in both directions. `alternatives_review_2026-09-02.md`
classifies a **number-changing** finding as **E2**; `audit_review_2026-09-08.md` records two **E1**s
of which "Neither changes a reported number; both were blocking something." The E-class does not
predict consequence, which is why consequence is now its own axis — see* **A second axis** *below.
The original sentence's own hedge — "real and severe in shape, but no NaN ever reached a reported
result" — was the distinction trying to get out.)*

The question that actually causes the dread — *did we get the analysis wrong?* — is an **E1
question**. And E1 is drawn from a pool that is finite and, by pre-registration, frozen.

**E4 is the class most likely to feel bottomless**, because every test written can add one. That
is precisely why it is measured by `scripts/mutation/` rather than by review yield: "0
survivors" is a statement about E4 and about nothing else, and it is achievable.

## The E1 denominator is already written down

`docs/commitment_registry.yaml`'s `coverage.section_scope` classifies every
pre-registration section. As of 2026-10-08: **58 reconciled, 8 not** — and all 8 of those are
container headings and narrative prose that carry no rules. So no commitment-bearing section is
left unreconciled for E1 and E2 to hide in: **0 remain** (34 until 2026-09-08, when the `network/` round reconciled §6.7; 33 until 2026-10-06, when §7.6 was reconciled; 32 until 2026-10-07, when §6.6 was; 31 until §6.8 was, 30 until §6.8.7 was, 29 until §6.1 was, 28 until §6.4 was, 27 until §6.2 was, 26 until §6.5 was, 25 until §7.1 was, 24 until §7.5 was, and 23 until §7.8 was, the same day; 22 until 2026-10-08, when §10 was, 21 until §11 was, 20 until §12 and §12.1 were, 18 until §13 and the Lock-in clause were, 16 until §8 was, 15 until §9.3 and §9.4 were, 13 until §4.1, §4.2 and §4.4 were, 10 until §5.2 and §5.3 were, 8 until §3.2, §3.3 and §3.4 were, and 5 until §1.3 and §2–§2.3 were, the same day). *(The first sentence read "As of 2026-09-08: 24 reconciled, 42 not" until 2026-10-07 — the count before §6.7 left that day, never updated by it or by §7.6.)*

*(This read "13 reconciled, 51 not … ~30" until 2026-09-08, and both halves moved. §6.9's ten
sections were reconciled on 2026-09-01, and the 21-carry-no-rules figure is **retracted** — it
was computed by reading the group labels rather than the sections, and an audit of all 21 found
13 misclassified. The universe also grew 64 → 66 the same day, which is not protocol growth:
it classified **numbered** headings only, so `## Appendix A — Locked Hyperparameter Table` —
40+ pre-committed values — was outside the denominator entirely.)*

That is the bottom of the pit. Reconciling a section either finds an E1/E2 or proves none is
there; either way the bound shrinks, and `check_section_scope` stops it silently regrowing.

`gcpsig.audit.commitments.check_section_scope`'s own docstring already names the gap this
closes: *"this cannot find a commitment sitting in a section nobody has reconciled… It catches
the second occurrence, not the first. What finds the first is reading the document, which stays
an agent's job."* The burn-down turns that unbounded agent job into a bounded checklist.

## What a round reports

The headline convergence number is **E1 count**, not total findings. A surface whose sections
are all reconciled and which yields 0 E1 is **E1-closed**: re-reviewing it is expected to yield
E3 and E4 only.

So the honest answer to *"will a second pass on `mmd/` find fifteen more?"* is: **it may well
find more E3 and E4 — and it should find zero E1.** Those are not the same discovery, and
conflating them is what made the work feel endless.

---

# A second axis: consequence

Everything above answers **"will review ever end?"** It does not answer **"does this finding
matter?"**, and the two are independent — demonstrably, in both directions (see the correction
under *Why this dissolves most of the anxiety*).

The project has in fact been using a consequence axis all along without recording it.
`docs/review_process.md`'s cap rule ranks findings by *"a claim whose falsity would change a
reported number outranks one that would not"* — so every round has sorted on this axis and then
thrown the bit away, which is why no round's ranking is recoverable afterwards.

**Word tags, not letter codes**, because `S1`–`S8` is already the seams lens and
`C`/`F`/`I`/`K`/`L`/`R`/`V` are the others. A full classification reads **`E3 · verdict · latent`**.

| tag | what is at stake | worked example |
|---|---|---|
| **`none`** | nothing reported changes | a redundant `_as_square_matrix` re-coercion; a zero-eigenvector guard unreachable for any admissible input |
| **`record`** | nothing *computed* changes, but the record misstates how something was decided or what was checked | a `References` block claiming "the spec's stale sentences were annotated" when the section it names had none; two docstrings quoting `CLAUDE.md` for rules never in it at any commit |
| **`number`** | a reported quantity moves; no verdict does | Recipe #1.5's sign array; the logged 1/IPR diagnostic |
| **`verdict`** | a reported verdict moves | Recipe #2's coverage bias — Z **+0.79** against a ±0.05 gate band; `composite_z` returning `-inf` from 10 zero-scoring events of 388 |

**`verdict` subsumes the label-permutation case, and this needs saying because it is easy to
miss.** The `SUMMARY_NAMES` field-order swap left every p-value numerically identical while
`power_sweep` routed the §7.4 Outcome 1/6/8 discrimination on `eff["spectral_radius"]` — which
now carried the participation ratio. A reported quantity is a **named** quantity; permuting the
labels moves all of them. It survived all 80 tests on its own surface and surfaced 12 minutes
away as *"the Outcome-8 control failed"*.

## The reachability qualifier — `actual` / `latent` / `unreachable`

Nearly every finding in this corpus is counterfactual. The GCP data CGI has 404'd since
2026-05-06, so no Phase 1–5 result exists to be wrong. Without this qualifier a `verdict` finding
would be indistinguishable from one that has already corrupted something.

- **`actual`** — a value already recorded is wrong. **This class is not empty:** §9's provisional
  pre-lock values are live (ρ\* = 4.11×10⁻⁴, threshold 2.59×10⁻⁴, the joint-RBF floor 2.239×10⁻³, which read 2.82×10⁻³ here until 2026-09-25),
  and every dated `docs/*_diagnostics.md` measurement is a reported number.
- **`latent`** — would be wrong when the gate runs. The default here, and not a synonym for
  harmless.
- **`unreachable`** — no production caller takes the path as configured.

`docs/amendments.md`'s **`Measurements affected:`** field is already this qualifier for the
amendment-producing subset, with a controlled vocabulary (`unaffected` / `re-run` / `superseded` /
`unmeasured` / `basis` / `none`) gated by `tests/audit/test_measurement_cascade.py`. It is the
existing instance, not a parallel scheme — an `actual` finding that produced no cascade entry is
either a missed cascade or a misclassification.

## Convergence — three different mechanisms

The classes converge for **different reasons**. That is why they are separate cells rather than a
severity scale.

**`verdict` converges — but not by E1's argument.** The defect pool is not finite; it is a defect
space, like E3. What *is* finite is the **stake surface**: roughly 35 verdict slots over closed
alphabets, frozen by pre-registration — §7.1's five zones across four zoned tests, §7.2's five
combined verdicts (a *total* function over 128 cells), §7.4's thirteen named outcomes, §7.7's five
precedence-ordered attribution rules, §7.6's three loci, Test D's binary, the §6.6 and §6.8.6
gates, and the §6.9 battery's three-value alphabets. There is exactly one open node, §7.5's
"mixed" / "unanticipated" labels — and §7.5 is a **sink**: nothing routes out of it into a stamp,
so its open-endedness does not propagate back into the closed part of the graph.

So the stopping rule is not *"no defect remains"*. It is a checklist that terminates: **every
verdict slot has an independent oracle pin, a demonstrated mutation kill, and a degenerate-input
battery.** Enumerated and ratcheted in `commitment_registry.yaml`'s `coverage.verdict_surface`,
pinned by `VERDICT_PIN_CEILING` — the `E1_SURFACE_CEILING` idiom.

**`number` converges only when scoped.** Unscoped it inherits four genuinely open clauses:
`specification flexible` (§6.9.7, §6.9.8), `permitted flexibility` (§6.9 preamble), and §6.8.6's
`R_s` roster, whose cardinality is **data-sized** — one per contributing egg and per calendar
year, so ~90 values that cannot be counted before the archive is read. Scoped to
**decision-bearing** numbers it is small and frozen: the five §7.1 cutpoints (p = 0.005 / 0.05 /
0.20, effect size against the §9.2 threshold, whether the bootstrap CI contains zero), the ~7
anchor-gated floors, and the §6.8.6 `R_s` minimum. The protocol itself puts almost everything else
outside: *"level shares are interpretive (§7.6), not zone input"*, *"reported but is not part of
the sharp-null decision"*, *"No entry gates any §7.4 outcome."*

**`record` converges by gating, not by reading.** Its pool — every claim every document makes — is
unbounded. But claims of the form *"X cites Y"*, *"X was annotated"*, *"this cascade is
discharged"* are **machine-checkable**, and this project already checks four classes of them:
`test_amendment_cascade`, `test_measurement_cascade`, `test_appendix_a`, `check_registry`. The
burn-down is therefore *how many claim-classes carry a gate*, which is finite and enumerable. Every
`record` finding is a candidate gate.

**`none` does not converge, and must not be chased.** This is what the taxonomy already says about
E4, restated on the axis that makes it actionable: a finding whose worst case is nothing is not a
reason to re-review a surface.

## Why the two number classes come apart in the code, not just on paper

**No reported number reaches the aggregator.** Numbers are thresholded inside each control runner,
and only booleans cross the verdict-file boundary — `_collect_pass_through_failures` reads
`passed`, `phase5_passed`, `synthetic_injection_passed`, `phase5_injection_passed` and nothing
else. Exploratory analyses are structurally incapable of emitting a verdict: they carry no
`CONTROL_ID` and no verdict writer, and a test asserts their absence from every aggregator gating
set.

Co-occurrence is concentrated in **one** place. The §9.2 threshold is *"the value consumed by the
§7.1 zones, the §6.3 AUC floor, the §6.7 Phase-5 floor, the §6.8.6 gate floor, and the §9.4
injection sizing"* — one number moving five verdict floors at once. A finding on that number is
`verdict` even though it looks like `number`.

---

See `docs/finding_census_2026-08.md` for the measured per-round E-class classification,
`docs/finding_consequence_census_2026-09-09.md` for the consequence classification, and
`docs/review_process.md` for where both sit in a round.
