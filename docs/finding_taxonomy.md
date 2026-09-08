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

**E3 and E4 do not threaten the science.** The NaN → floor p-value defect was real and severe in
shape, but no NaN ever reached a reported result — it is hardening, not a retraction. The same
is true of every E4: a test that could not fail did not make a number wrong, it made a number
*unguarded*.

The question that actually causes the dread — *did we get the analysis wrong?* — is an **E1
question**. And E1 is drawn from a pool that is finite and, by pre-registration, frozen.

**E4 is the class most likely to feel bottomless**, because every test written can add one. That
is precisely why it is measured by `scripts/mutation/` rather than by review yield: "0
survivors" is a statement about E4 and about nothing else, and it is achievable.

## The E1 denominator is already written down

`docs/commitment_registry.yaml`'s `coverage.section_scope` classifies every
pre-registration section. As of 2026-09-08: **24 reconciled, 42 not** — but 8 of those 42 are
container headings and narrative prose that carry no rules. So E1 and E2 can only hide in
**33 commitment-bearing sections** (34 until 2026-09-08, when the `network/` round reconciled §6.7).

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

See `docs/finding_census_2026-08.md` for the measured per-round classification, and
`docs/review_process.md` for where this sits in a round.
