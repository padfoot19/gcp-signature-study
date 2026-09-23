# Testing instructions

How to write a test in this repository that is worth the line count.

Every rule below was **earned** — each one names the incident that produced it,
with the measurement where there is one. None of it is generic testing advice;
generic advice is available elsewhere and did not catch any of these. The
evidence sits in `docs/test_provenance_audit.md`: an oracle audit of every test
(§2), a mutation campaign over 1,690 resolvable survivors (§10), a
spec-conformance pass against the cited literature (§12), and two rounds of
adversarial bug injection (§13).

The audit's founding question was whether the suite was *"students setting their
own final exam question paper, and then passing with flying colours."* Mostly
it was not. Where it was, the pattern was almost never a missing test — it was a
test that existed, ran, passed, and could not have failed.

---

## 1. Before writing the test: name the oracle

Write down what tells you the expected value is right. There are only four
acceptable answers, and they are not equally strong:

| oracle | strength | example |
|---|---|---|
| a mathematical identity | strongest — convention-free | Chen's identity; `S¹²−S²¹ = Σ(Δx)²` for lead-lag |
| an analytical reference | strong | Brownian level-2 diagonal `= T/2`; Wilson endpoints solving the score equation |
| a published definition, quoted | strong | Gretton Lemma 6; Phipson & Smyth `(1+#≥)/(B+1)` |
| a primary-source document | good, with limits | `basket_CSV_v2.html` column layout |

If the answer is **"whatever the implementation currently returns"**, you are
writing a change-detector, not a correctness test. That is sometimes the right
thing — see §5 — but it must be labelled, because it will pass just as happily
on a wrong answer as on a right one.

**Cite the oracle in the test's docstring.** A future reader must be able to
check your expected value without re-deriving it.

---

## 2. Assertions that cannot fail

This is the single largest category the audit found, and the most damaging,
because coverage tools and mutation scores both count these as covered.

### 2.1 The name claims more than the body asserts

The worst instance found, and the one that survived every earlier phase:

```python
def test_runs_and_passes_on_synthetic_null(self) -> None:
    ...
    # K-S verdict is computed; pass/fail is statistical not deterministic.
    assert 0.0 <= result.ks_p_value <= 1.0     # no run can fail this
```

The §6.8.1 uniformity control — the gate for Phases 3–5 — was never checked to
*pass*. Adversarial bug `B11` destroyed its per-simulation independence and the
whole 2,499-test suite went green. Yet at those exact parameters the control
separates the cases by **562×** (clean `ks_p = 0.0562`, broken `ks_p = 0.0001`).
The instrument worked perfectly. Nothing read it.

> **Rule.** Read your test's name back as a sentence and find the assertion that
> makes it true. If there isn't one, the name is a lie or the test is missing
> its point.

Note the excuse in that comment, because it is seductive and it is wrong: "pass/
fail is statistical not deterministic". The seed was **fixed**. The verdict was
deterministic. It is non-deterministic only *across* seeds, which that test did
not vary.

### 2.2 Range assertions on a bounded quantity

`assert 0.0 <= p <= 1.0` on a p-value, `assert auc >= 0.0`, `assert
isinstance(result, Foo)` after a constructor that is typed. These are satisfied
by construction. Assert the *value*, or a bound tight enough to separate right
from wrong.

### 2.2a Identity (`is`) as a witness that two things share one source

```python
assert inspect.signature(f).parameters["tolerance"].default is TOLERANCE   # vacuous
assert clean._FILENAME_RE is _gcp_format.DAILY_FILENAME_RE                 # vacuous
```

Both look like they pin "this reads from the one declared home". Neither does, and
**the reason differs each time, which is why the rule has to be about identity rather
than about any one interning mechanism**:

- CPython **deduplicates equal float constants within a module**, so the first
  assertion is `True` even when the signature carries a bare `0.05` literal. Caught
  2026-09-09 when the pin survived reverting its own fix.
- `re.compile` consults `re._cache`, so **recompiling a byte-identical pattern returns
  the same object**. The second assertion is `True` even when the module declares its own
  `re.compile(...)` of the same string. Caught the same day, in the round that removed the
  duplicate — measured: `re.compile(p) is re.compile(p)` → `True`.

The interpreter is free to share any immutable it likes, and it does so more the more
alike the two spellings are — so identity is *weakest* exactly where the duplicate is
most exact, which is the case you are trying to catch.

> **Rule.** To pin that one name is bound to another, assert it **on the source**
> (`inspect.getsource`), not on the object. Identity answers "are these the same object
> right now", never "did this come from there".

### 2.3 Recomputing the formula from the module's own output

```python
n_ge = int(np.sum(res.permutation_distribution >= res.observed))
assert res.p_value == pytest.approx((1 + n_ge) / (B + 1))
```

This looks like it pins Phipson & Smyth. It does not: on a continuous statistic
exact ties have probability zero, so `>` and `>=` agree on every fixture. The
tie rule was mutated to `>` and **all thirteen tests in the file passed**
(§12.2). Ties had to be built deliberately — a degenerate statistic where every
permutation ties, and a quantised one where only some do.

> **Rule.** If your reference computation reads the module's output, ask what
> input would make the two disagree, then supply that input.

### 2.4 Saturated fixtures

Parameters where the measured quantity is pinned at a boundary, so the
assertion cannot discriminate:

- `TestTestCFloor` at `m_events = 4` — AUC exactly 0.5 for every seed.
- `TestSelectionAndThreshold[selection]` at `ρ = 0.5` — power 1.0, Type-I 0.0
  for every seed.

Both asserted "a different seed gives a different result". Neither could fail.
Both were written **during this audit**, by reviewers who had just finished
cataloguing this exact defect — which is how easy it is.

> **Rule.** Before committing a fixture, perturb it. If the assertion holds for
> every seed *and* for a deliberately broken implementation, the parameters are
> saturated. Widen them and record why in the test, so nobody shrinks them back.

### 2.5 The test exercises the validator, not the path that calls it

A guard can be perfect, fully tested, and **never invoked**. The test is green
either way, so nothing distinguishes a wired guard from an unwired one.

This appeared **twice in a single review round** (2026-08-22), in code written the
same week:

```python
# gcam.py — the guard
def load_frozen_dimensions() -> tuple[GcamDimension, ...]:
    data = json.loads(_config_path().read_text())
    dims = tuple(...)
    _verify_frozen_config(data, dims)     # <- delete this line
    return dims

# the test
def test_the_frozen_config_must_agree_with_itself() -> None:
    gcam._verify_frozen_config(good, dims)          # calls the FUNCTION
    with pytest.raises(ValueError, match="column_order"):
        gcam._verify_frozen_config({**good, ...}, dims)
```

Delete the call site and every assertion still passes — the test never goes
through `load_frozen_dimensions`. The same shape held for
`_validate_theme_flag_bits` in `fields.py`. Both validators were deletable from
their loaders with a **2,510-test suite fully green**.

What exposed it was mutating the **call site** rather than the function. A
function-level mutation (`return` early, invert a comparison) kills the direct
test and looks like coverage. Only removing the *call* asks the question that
matters: does the guard run on the path production takes?

This is the same failure the commitment registry exists for at protocol level —
"a tested primitive with no caller reads as covered" — reappearing at function
level, where no registry is watching.

> **Rule.** For every guard, write one test that drives the **real entry point**
> against a deliberately bad input, not just the validator against a bad
> argument. And when mutating, mutate the call site: delete the invocation, not
> the implementation. If the suite stays green, the guard is decoration.

Note the near-miss that makes this worth its own rule: a test that *does* call
the real loader is not automatically enough. `test_the_committed_theme_config_
passes_its_own_validation` calls `load_theme_flag_bits()` — but the committed
config is valid, so removing the validation changed nothing it could see. The
entry point must be driven with input the guard is supposed to **reject**.

---

### 2.6 Two guards, one exception type: asserting the type pins neither

**The rule.** When a second guard downstream raises the *same* exception type for the same
input, `pytest.raises(ThatType)` no longer tests the guard you named — it tests that
*something* refused. Find an input, or a fixture, where the two guards differ by type, and
assert against that. Then add the mirror case, so a guard that rejects *everything* fails too.

**The incident (2026-08-24, `paths/window.py`).** `build_window` gained a guard rejecting a
`t_start` off the whole-second grid, and separately an invariant refusing a window that
reports active eggs while holding no measurement. Both raise `ValueError`. The tests for the
first guard ran against a populated archive and asserted `pytest.raises(ValueError)` —
**deleting the guard entirely left all 47 tests in the file green**, because the invariant
caught the same input two hundred lines later and raised the same class. The tests looked
like a specification of the guard and were a specification of nothing.

The fix used *ordering* as the discriminator, not wording: run the same calls against an
**empty archive directory**. With the guard, the request is rejected before the archive is
consulted (`ValueError`); without it, execution reaches the year check and raises
`FileNotFoundError`. A second test asserts that an *aligned* `t_start` does reach the year
check, so a guard that rejected every input would fail as well. Both mutants now die.

Note what this does **not** license: pinning the message with `match=` to tell the two apart.
That trades one weak test for a brittle one (see the type-vs-message rule in `CLAUDE.md`).
Reach for a fixture where the *types* differ, and only if none exists consider whether the
distinction belongs in the type system rather than in prose.

### 2.7 The experiment ran where the cause could not appear

The same defect one level up: not an assertion that cannot fail, but a
*measurement* that cannot come out the other way.

On 2026-08-04 a CI run reported two L2 salience digests differing from the golden
reference. The leading hypothesis was numpy's AVX-512 SIMD kernels for `log1p`. A
diagnostic probe was written, committed, and run — and it reported `AVX-512
ABSENT`. The hypothesis was recorded as **not supported** and the divergence filed
as "a transient fault on that one Azure runner".

`ubuntu-latest` draws from a mixed pool. The refuting run had landed on a host
with no AVX-512 to dispatch to, so it could not have exhibited the mechanism
whether or not the mechanism was real. What it actually established is that a
non-AVX-512 runner agrees with the other non-AVX-512 machines. Three weeks and
three more red runs later — two microarchitectures, identical divergent digests —
the hypothesis was exactly right (`docs/environments/cluster-atlas-gcpsig-env.md`,
2026-08-25).

The same table carried a second one. `NPY_DISABLE_CPU_FEATURES="AVX2 FMA3"`
"changes no digest locally" — true, and vacuous: numpy 2.4 dispatches on target
*levels* (`X86_V3`, `X86_V4`, …), so those two feature names disable nothing on
this build. The knob was never turned, and nothing said so.

> **Rule.** Before recording a negative result, state what the run would have
> looked like if the hypothesis were **true**. If you cannot, or if the answer is
> "the same", you have not tested it. For anything hardware-, version- or
> environment-dependent, that means checking the machine *has* the property in
> question, and that the knob you turned is connected to something.

The cheap version of this rule is one line of output: the probe now prints its
dispatch set and any suppression in force, so a future negative result carries the
evidence that it was capable of being positive.

### 2.8 The pattern was tested against fixtures you wrote, not the document you scan

A gate whose discovery step is a **pattern over a real document** — a regex across
`amendments.md`, a heading walk over `*_diagnostics.md` — inherits its author's
assumptions about how that document is written. The synthetic fixture and the
pattern come from the same mind, so the fixture is written in the shape the pattern
expects. It is §3's problem in miniature: agreement between two things you wrote.

**Twice, in one project, on the same file.**

*2026-08-19.* `_QUOTED_CLAIM` in `gcpsig.audit.amendments` was written to match a
section reference followed by whitespace or `'s`. It passed its own power test —
which used exactly that separator. Writing the same wrong attribution with a colon,
or wrapping it in Markdown bold, defeated it. Found while drafting an amendment that
happened to use the bold-and-colon form; a one-character edit walked past the gate.

*2026-08-27.* `_CITATION` in `gcpsig.audit.measurement_cascade` forbade newlines
between a filename and its date. Thirty-two tests passed. Then the first real
"Measurements affected" field was written into the log, which wraps at ~95
characters — the filename ended one line, the date began the next — and the gate
reported "names no dated diagnostics entry" about a field that named one.

Note the second one's timing, because it is the load-bearing part: **the pattern was
broken for the whole interval in which no real instance existed.** The gate's own
real-document check could not fire, because the document had nothing to find. Every
green run in that window measured the fixtures alone.

> **Rule.** A pattern that scans a real document must be exercised **against that
> document**, on an instance written the way the document actually writes them —
> wrapped, punctuated and marked up as it really is. Do not accept your own
> single-line fixture as coverage. And when a gate lands before its first real
> instance, say so in the commit: until one exists, the real-document check passes
> vacuously, and the fixtures are all the evidence there is.

The cheap version is one assertion: pull a **known real instance** out of the live
document and assert the pattern finds it, so the coverage is the document's
formatting rather than your memory of it.

## 3. Self-consistency is not conformance

Comparing two of our own code paths catches **divergence between them**. It says
nothing about whether either matches the specification.

- `test_features_entries::test_matches_path_api` compares the paths route
  against the features route. It dies if you mutate one φ site — and passes if
  you mutate all four coherently. Only `TestPhiScaling`, which asserts `c^n`
  against the level structure directly, pins the exponent. (Measured: §12.1.)
- `TestAlgebraicIdentity` pins `Σ_n MMD²_(n) = MMD²_total`. That holds for *any*
  self-consistent weighting, so it could not reach the claim that reconciles our
  construction with Alden's published φ-MMD. That bridge was argued in prose for
  months and never executed (§12.2).
- Cross-library agreement is explicitly **secondary** in `CLAUDE.md` for the
  same reason: two libraries implementing the same recursion can share a
  misreading of a convention.

> **Rule.** For anything implementing a published method, at least one test must
> compute the published side **independently** — not by calling our code a
> second way.

---

## 4. Transcription tests vs. purpose tests

Pinning a published *layout* checks that we copied it correctly. It cannot catch
copying the wrong thing correctly.

The lead-lag transform had excellent layout tests — explicit expected arrays,
block ordering, multivariate cases. All of them confirm our reading of Morrill
et al.'s column layout against itself. The literature carries several lead-lag
variants, and a self-consistent transcription of the wrong one satisfies every
one of those tests. What separates them is the identity the transform exists
for: `S¹² − S²¹ = Σ(x_{k+1} − x_k)²`, which is convention-free.

> **Rule.** When a construction has a *reason* — a property the paper introduces
> it to deliver — test the property, not only the shape.

---

## 5. Golden references detect change, not wrongness

A frozen snapshot compared against current output will flag a deliberate
improvement exactly as loudly as a regression, and it can only ever say "this
differs from what it used to be".

In adversarial round 2, two bugs in `study2/gdelt/families/` were caught **only**
by `test_l2_matches_the_frozen_golden_reference`: a trailing-window off-by-one
and the dropped MAD→σ scale factor. The golden noticed the numbers moved. Nothing
asserted the MAD consistency property the 1.4826 constant exists for.

Goldens are legitimate for large composite artifacts where no closed form exists.
When you use one:

- Say in the docstring that it is a change-detector and what it does **not**
  establish.
- Pair it with at least one property assertion on the same output.
- Never generate the golden from the implementation you are testing in the same
  commit that introduces the behaviour.
- **Say which machine it is true on.** Byte-identity of anything built on `log`,
  `exp`, `log1p` or a float reduction is a property of the code *and* the
  instruction set — one ULP between numpy's AVX-512 and AVX2 kernels is enough to
  change every byte of a digest. The L2 golden gate spent three weeks failing
  intermittently for this reason and nothing else (§2.7). Pin the dispatch, or the
  gate is partly a CPU detector and a red run tells you nothing about the code.

---

## 6. Numerical and library traps that cost real time here

**Tolerance boundaries are not where you think.** `0.1 + 1e-9` differs from `0.1`
by `9.999999994736442e-10`, which is *inside* `atol=1e-9`. A test written to kill
a tolerance mutant let it live. **Three independent reviewers hit this in the
same week.** Use exactly-representable offsets — `1.0 + 2**-20` — when landing on
a boundary.

**Any negative reshape dimension is inferred.** `reshape(-2)` is byte-identical
to `reshape(-1)`; numpy does not require the sentinel to be `-1`. A mutant
flipping that constant is equivalent, not a gap.

**Square fixtures hide row/column mix-ups.** A 2×2 array cannot distinguish
`arr.shape[0]` from `arr.shape[1]`. `time_augment` was tested on one; the
non-square case is what pins the allocation.

**Probabilistic assertions pass by luck.** "Planted arcs occupy distinct start
bins" caught a with-replacement mutant at seed 11 — by a birthday collision that
would not recur. The deterministic companion (over-subscription must *raise*) is
what actually closes it. State which of your assertions is which.

**`argpartition` orders nothing beyond position k.** Off-by-one in the pivot is
often invisible below numpy's introselect threshold (n ≈ 40), where it
insertion-sorts and happens to fully order.

---

### A hand-rolled mutation check can silently test the *original* code

Python invalidates a `__pycache__/*.pyc` on **mtime and size**, not content. A
mutation that preserves byte length — `n < 2` to `n < 1`, `<` to `<=`, a digit
swap, which is most of them — written within the filesystem's mtime granularity
can leave the stale bytecode in place, so the interpreter runs the *unmutated*
module and the check reports `survived`.

Measured 2026-08-27 while adjudicating an `mmd/` finding: an ad-hoc loop that
wrote a mutant, ran pytest, and restored the file reported that **both** halves of
`if n < 2 or m < 2:` were untested. Clearing `__pycache__` between runs showed only
the `m` half was. The false half would have become a test asserting something
already true.

> **Rule.** Clear `__pycache__` between writes when you mutate a file in place and
> re-run in the same working tree. `find src tests -name __pycache__ -type d -exec
> rm -rf {} +`. Or use `scripts/mutation/run_slice.py`, which copies the repo to a
> fresh workdir per mutant and is immune by construction — the campaign results are
> not affected by this, only hand-rolled checks are.

### Two campaigns sharing a working copy report a suite that is stronger than it is

The failure above is a survivor invented from nothing. This one is worse, because
it runs the other way: it invents **kills**.

`run_slice.py` copies the repo into `--workdir`, then for each mutant writes the
mutation, runs the selected tests, and restores the file. Two processes doing that
in one workdir interleave. Process B's mutation is live while process A's tests
run, A's tests fail, and A records `killed` — power the suite does not have,
attributed to a mutant that was never the reason. The output is a clean-looking
results file with a good number in it.

Measured 2026-09-01, on the `alternatives/` campaign. A `nohup … &` inside a
backgrounded shell let the wrapper report exit 0 while the job kept running; a
second launch against the same `--workdir` ran alongside it for ten minutes.
**It was caught only by luck** — six mutants happened to land on spans the other
process had already rewritten, and raised `span mismatch`. Six errors out of 165
were the entire signal. On disjoint lines the run finishes clean, and the number
goes in a review write-up.

The tell, if you look: the working copy no longer matches the source repo.

    diff -r src/gcpsig/<pkg>/ <workdir>/repo/src/gcpsig/<pkg>/

Three files differed, each holding an unrestored mutation from the other process.

> **Rule.** One shard, one `--workdir`. `run_slice.py` now takes an exclusive
> `flock` on it and exits 2 rather than sharing, so this specific failure cannot
> recur — but the general shape can: **any harness that mutates a shared tree needs
> to own it.** And when a background launch reports success, check that the *job*
> exited, not the shell that launched it. `ps -eo pid,cmd | grep [r]un_slice`.

## 7. Process

**Run the whole suite before committing, not the files you touched.** Three
amendments written by this audit shipped without their `Sections affected`
field, and `tests/audit/test_amendment_cascade.py` stayed red for three commits.
The affected suites had been run; `tests/audit/` had not. It surfaced only
because the adversarial campaign needed a clean baseline (§13.1).

**Verify by re-running, not by reading.** The audit's own instrument was wrong
four times — a stale coverage map under-crediting new tests, span drift after
`src/` edits, `/var/tmp` exhaustion recorded as 310 kills, an uncaught
`IndexError` killing six innocent mutants. Every one was caught by re-running;
none by inspection. When you claim a test kills a bug, apply the bug, run the
test, watch it fail, restore.

**A convention fixed in one study is not fixed in the project.** The
Phipson & Smyth tie rule was found, named, centralised and tested in Study 2's
sweep (`7b5fa6f`). Study 1's *primary pre-registered statistic* kept the same
hole for another six days, because the fix went where the problem was noticed
rather than where the rule lives. When you fix a class of defect, grep for the
class.

**An environment fault is not a test result.** A node running out of `/var/tmp`
made pytest fail, which the mutation harness scored as "the mutant was killed" —
310 of 345 kills in one job, and the headline was wrong at 79.5 % for five days
before being corrected to 75.3 % — which was itself wrong, found 2026-09-23: two
earlier cluster phases had run under an interpreter with no pytest, and their 717
"kills" (empty output, 0.07–0.38 s each) had been merged as real. A record that
cannot show a test ran is not a kill, however it was scored at the time. Harnesses that infer a verdict from an exit
code must distinguish infrastructure failure from a genuine assertion failure.

**Exception type is behaviour; message text is not.** Assert the type — a caller
can branch on it. Do not `match=` on wording merely to close a mutant: that pins
prose and turns every clarifying reword into a failure. See `CLAUDE.md` for the
full rule and its acknowledged cost.

---

## 8. What this document does not establish

It is a list of the pitfalls **this exercise happened to find**. The adversarial
campaign's own round-2 record is the argument for humility: predictions were
wrong 7 times out of 12, and the areas identified as thin *by reading the audit
report* were mostly not thin. Reading a report about a suite is a weaker source
than reading the suite.

Following every rule here does not make a test good. It makes it not bad in the
specific ways already observed. The blind spots that remain are, by
construction, the ones nobody thought to look for.
