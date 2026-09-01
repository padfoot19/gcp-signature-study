# Finding census — every green surface, classified

Classification scheme and the convergence argument: `docs/finding_taxonomy.md`.
Compiled 2026-08-27. **The purpose is to test a claim, not to illustrate it** — if the E1 trend
does not fall, this file says so.

## Evidence tiers, stated because they are not equal

**7 of 9 green surfaces left no dedicated write-up.** `docs/review_process.md` §4's rule that
triage goes to `docs/<surface>_review_<date>.md` postdates most rounds, so much of what follows
is archaeology from commits and amendments rather than a reading of recorded findings.

| tier | evidence | surfaces | classification confidence |
|---|---|---|---|
| **A** | full per-finding write-up | `mmd/`, `scripts/` | **high** — each finding classified individually |
| **B** | fix commits carrying F-numbers | `paths/`, study2 `projection/`, `sweep/`, `anomaly/` | **medium** — findings grouped by commit theme; individual counts approximate |
| **C** | amendments and commit subjects only | `binning/`, `families/`, `supervised/` | **low** — themes only; individual findings not recoverable |

A count marked *approx.* is a count of *themes*, not of findings. It is not comparable
finding-for-finding with a Tier A row, and the E1 column is the only column compared across
tiers — because an E1 always leaves a trace in `amendments.md`, whatever the round recorded.

## The E1 trend — the number this file exists to produce

E1 is countable across all tiers because a protocol change **must** produce an amendment entry
with a `Sections affected` field naming a rule. That is a stronger evidence base than the total
counts, and it is why this column is trustworthy where the others are not.

| round | date | E1 | evidence |
|---|---|---|---|
| `proposal_study2.tex` review | 2026-08-07 | see below | four entries, largely propagation |
| `proposal_v2.tex` review | 2026-08-16 | **4** | the write-up's own §6: "Decisions required (the only 4 non-transcription items)"; **43 of 47 were transcription** |
| §5.1 sub-path construction | 2026-08-19 | **1** | not a review round — found while measuring. The largest E1 the project has had |
| `paths/` | 2026-08-25 | **1** | §4.5 gains a fifth matching criterion |
| `scripts/` | 2026-08-25 | **0** | its amendment changed the §7.6 cut's *provenance*; the cut is unchanged |
| `mmd/` round 1 — mutation + inline lenses + generic pass | 2026-08-27 | **0** | its only amendment: "Sections affected: none. This is tooling and log discipline, not protocol" |
| `mmd/` round 2 — the three lens agents | 2026-09-01 | **1** | K1: §10's Test-B contingency, amended 2026-09-01 |

**The trend, with round 2 included: 4 → 1 → 1 → 0 → 0 → 1.**

It does not fall monotonically, and the exception is the most informative row in the table.

### What K1 shows: E1 tracks reconciliation, not review rounds

K1 did not come from re-reading `mmd/` code. It came from reconciling **§6.2 and §10 against
each other for the first time** — the commitments lens's cadence fired because those sections
had never been walked. The defect was a protocol contradiction that had sat there since the
document was written, in a section the E1 burn-down had *classified as unable to hold one*.

That reframes the convergence claim, and sharpens it:

> **E1 appears when a protocol section is reconciled for the first time, not when code is
> re-reviewed.**

Three pieces of evidence, none of which was arranged to support it:

* `mmd/` round 1 examined the same code with the mutation harness, the claims lens and a
  generic pass, and found **0** E1. Round 2 differed by exactly one thing — a lens that walks
  the *protocol*.
* K1's section, §10, and the §2.3 statement it contradicts, had never been reconciled.
* The round's other 19 findings — every E2, E3, E4 and E5 — came from the code and the tests.
  **None of them was an E1.**

So a third `mmd/` round should still yield 0 E1, because its sections are now read. The E1 that
remains is in the **43 unreconciled commitment-bearing sections**, which is what
`e1_surface.carries_commitments` counts. **E1 tracks the burn-down, not the review calendar** —
and that is a claim the burn-down can now falsify: if a surface whose sections are all
reconciled yields an E1, this is wrong.

*(The surface count was 30 when this file was first written. Auditing the `no_rules` list on
2026-09-01 — prompted by K1 sitting in it — found 13 of 21 misclassified, so the real figure is
**43**. The count did not grow because the protocol grew; the first count was 43% too low, from
classifying sections by their group labels instead of reading them.)*

Two honest qualifications, without which this table would overclaim:

1. **The rounds covered different surfaces.** `mmd/` yielding 0 E1 shows *its* protocol surface
   (§6.1, §6.2) was sound; it says nothing about §6.9 or §7.8. Convergence is per-surface, and
   the global claim rests on the burn-down denominator, not on this trend alone.
2. **`mmd/` still produced 2 E2s** — the B floor unwired at §6.7 and §6.9.4. Both sections sit
   in the unreconciled list. So the protocol was right and unread, which is exactly the state
   the burn-down exists to end.

## Tier A — per-finding

### `mmd/`, 2026-08-27 — 20 findings

| class | n | examples |
|---|---|---|
| E1 Protocol | **0** | — |
| E2 Conformance | 2 | B floor unwired at §6.7 and §6.9.4; the call-site opt-in mechanism behind them |
| E3 Robustness | 4 | NaN → floor p-value; σ fallback collapsing the RBF arm; the second cancellation site; `B_PREREG` rebindable |
| E4 Verification | **11** | the σ = 1.0 saturated fixture; `_validate_sample` guards untested at their call sites; `RNG_SEED` severable with the suite green; `TestRankSymmetry` never reading `p_value`; the `slow` marker on the fast test; `PermutationResult`'s unenforced invariant |
| E5 Record | 0 | — |
| *perf, declined* | 3 | two duplicates of an existing ledger row; `cdist` measured 4.9× slower |

**E4 is 55% of this round.** That is the shape of a surface whose *code* is sound and whose
*checks* were not — and it is the single best explanation for why review has felt endless while
the science has not moved.

### `scripts/`, 2026-08-25 — 23 findings

| class | n | examples |
|---|---|---|
| E1 Protocol | **0** | — |
| E2 Conformance | ~3 | two B-floor aborts; `derive_bin_status` missing `slice_file_present` |
| E3 Robustness | ~4 | non-atomic checkpoints; `_GEOM` fork-dependence; the permanently-skipping sentinel |
| E4 Verification | ~9 | the origin-defect harness comparing the fix against itself; `knee()` reporting a failure as a pass; the GPW SHA computed and discarded; `--verify` comparing the tree to itself |
| E5 Record | ~7 | `hash(label)` seeding under a recorded cut; the second frozen lift; six `--seed` defaults; two dangling doc references; three measurements whose harness was amended underneath them |

`scripts/` is the E5-heavy round, which follows from what the surface *is*: 5,029 lines whose
only product is recorded measurements.

## Tier B — grouped by commit theme (counts approximate)

| surface | date | E1 | dominant classes | evidence |
|---|---|---|---|---|
| `paths/` | 2026-08-25 | **1** (§4.5) | E2, E4 | `7330123`, `d81eaf1`; the §4.5 and origin-restart amendments |
| study2 `projection/` | 2026-08 | 0 | E2, E4 | `592c47b`, `111b6d2`, `8abe18b`, `a3099d0` — "guards the frozen artifacts never had", "close two untested claims" |
| study2 `sweep/` | 2026-07 | 0 | E2, E3 | `7b5fa6f` (tie rule at the threshold), `34854a3` (one-sided guard; contrast compared the wrong pair) |
| study1 `anomaly/` | 2026-07 | 0 | E4, perf | `49bb077` |

## Tier C — themes only

`binning/`, `families/`, `supervised/`: fix commits exist but do not enumerate findings, and no
write-up survives. **Marked `unclassifiable` rather than inferred.** What *is* recoverable is
the E1 column — no amendment in the relevant windows changes a rule attributable to these
rounds — and that is the only claim made for them here.

## What the census actually shows

1. **E1 falls to zero, and it is the smallest class throughout.** Even the largest E1 event
   (§5.1, 2026-08-19) was found by *measurement*, not by code review.
2. **E4 dominates the recent rounds** — 55% of `mmd/`, ~39% of `scripts/`. This is the class
   whose denominator regenerates with every test written, so it will keep producing findings,
   and its findings do not threaten a reported result.
3. **The two E2s in `mmd/` both sit in unreconciled sections.** That is the burn-down's case in
   one line: the protocol was right and nobody had read it against the code.

**So the answer to "will a second pass on `mmd/` find fifteen more?"** — it did find twenty
more, and **nineteen were E3, E4 and E5**. The one E1 came from the protocol lens reading two
sections nobody had reconciled, not from the code. That is the distinction that matters: a
re-review of *code* converges; a *first* reconciliation of a protocol section is where E1 lives,
and there are 43 of those left to do. Those are different discoveries, and counting them together is
what made the work feel bottomless.
