# Phase 4 Diagnostics

Running notes on under-specified points, decisions, and open questions
encountered while implementing `src/gcpsig/anomaly/`. Items here are
*implementation-time* clarifications; pre-registered protocol decisions
live in `docs/amendments.md` if and only if they alter §6.6, §3.2, §7.4
Outcome 5, or Appendix A of the pre-registration.

A separate file from `phase1_diagnostics.md` / `phase2_diagnostics.md`
/ `phase3_diagnostics.md` / `phase6_diagnostics.md` because Phase 4
(unsupervised anomaly scan) is a distinct module with its own design
questions and a structural blinding boundary that the rest of the
codebase does not have to honour. All four files use the same
date-tagged entry convention.

## 2026-05-15 — First chunk: variance-norm SVD primitive + blinding test

### Scope of this chunk

The SVD-fit-and-score primitive of the SigMahaKNN anomaly score (Shao
et al. 2023 §3.1 / §5.1.1 / Algorithm 1) plus the pytest test that
establishes the structural blinding boundary on `src/gcpsig/anomaly/`.
Nothing else.

Files added:

- `src/gcpsig/anomaly/__init__.py` — package docstring with the
  blinding contract; re-exports the new symbols.
- `src/gcpsig/anomaly/variance_norm.py` — `VarianceNormState`,
  `fit_variance_norm`, `score_query`, the three locked numerical
  thresholds (`ZERO_TOLERANCE`, `SUBSPACE_THRESHOLD`, and the
  `SVD_RCOND_FACTOR` factor backing the default SVD rcond — promoted
  from a private `_EPS_FLOAT64` in the 2026-05-15 micro-chunk below).
- `tests/anomaly/test_variance_norm.py` — 24 tests across API,
  validation, centring, the numerical-zero branch, Mahalanobis
  equivalence (the load-bearing correctness check), the
  out-of-subspace branch, and reproducibility.
- `tests/anomaly/test_blinding_boundary.py` — three tests under
  `@pytest.mark.blinding`: transitive AST closure check, single-
  unblinder invariant, registry-target-still-exists sanity guard.

Deliberately deferred to later chunks (named for the audit trail):

- **Chunk 2**: `k`-NN aggregation across the per-corpus-point
  distance vector this chunk produces. The pre-reg `k = 50` lock
  (Appendix A) is enforced there, not here.
- **Chunk 3**: sliding-window scan driver (900 s windows, 300 s
  stride per §6.6) that streams network-path signatures through the
  fitted scorer.
- **Chunk 4**: ranking step that turns the score series into a
  descending rank with deterministic tie-breaking on `window_start`.
- **Chunk 5**: enrichment / block-bootstrap step. This is the
  module that may import `gcpsig.acquisition.registry`; it lives in
  `src/gcpsig/anomaly/enrichment.py` per the
  `_UNBLINDING_MODULE = "enrichment"` sentinel in
  `tests/anomaly/test_blinding_boundary.py`.
- **Chunk 6**: Phase 6 controls runner sibling, mirroring the
  `synthetic_stand_in: true` discipline established by
  `run_shuffled_event_control` (see `phase6_diagnostics.md`
  2026-05-14 entry).
- **Holdout cache discipline** lands with the chunk-2 scorer. Phase
  4's corpus is the §6.6-specified 10 % uniform-random holdout of
  windows from the main set; serialising the fitted `VarianceNormState`
  to disk and verifying corpus-hash provenance is a scorer-level
  responsibility, not a variance-norm responsibility.

### Decision 1 — no φ-scaling on Phase 4 features

Phase 4 consumes the raw truncated signature `S^{≤5}` from
`gcpsig.paths.signature.truncated_signature(..., depth=5)`. No `c^n`
weighting. Two reasons, in priority order:

1. **Avoids inheriting the §9.1-locked `c`.** The φ-scaling
   parameter is selected on the tuning set per pre-reg §9.1 for
   Test A's MMD power. Routing it through the variance norm would
   couple Phase 4's structural-blinding boundary to a Phase 3 tuning
   hyperparameter with no methodological motivation in the
   SVD-Mahalanobis setting — and would mean changing `c` (now or
   under an amendment) would silently change Phase 4's anomaly
   ranking. Cleaner to keep the two phases independent at the
   feature level.
2. **Asymptotic basis-invariance (Shao 2023 Theorem 4.3).** The
   variance norm is invariant to non-singular linear transforms of
   the feature space in the asymptotic, full-rank limit. Multiplying
   signature level `n` by `c^n` is exactly such a transform — a
   diagonal rescaling of the 1364-D signature feature space — so the
   in-subspace branch's algebra is invariant to φ-scaling *in
   principle*. The truncated SVD interacts with scaling in finite
   samples (which singular directions are retained depends on
   relative magnitudes, and a rescaling can move some directions
   above or below the truncation threshold), so this is the weaker
   argument and goes second. It supports the choice but does not
   force it.

Pre-reg §6.6 reads "Compute the truncated signature `S^{≤5}(X)` of
the network path" and is silent on φ-scaling. The implementation
follows the literal reading. If the alternate reading (φ-scaling is
the locked feature representation across all of Phase 3/4) is ever
required, the implementation needs only to apply
`phi_scaled_signature(..., c=registered_c)` at the scorer level — no
change to `fit_variance_norm` / `score_query`. The diagnostics
parallel is `phase3_diagnostics.md` 2026-05-13 for Test C's analogous
§6.3 decision.

### Decision 2 — thresholds are pinned in-code, not tuning-set selected

Three numerical thresholds enter the algorithm:

- `ZERO_TOLERANCE = 1e-15` — the `‖z‖₂ → 0` branch tolerance, taken
  verbatim from Shao 2023 Algorithm 1 step 3(a).
- `SUBSPACE_THRESHOLD = 1e-3` — the residual-ratio threshold for the
  `+∞` branch (Algorithm 1 step 3(b)). Shao 2023 §5.1.2 names the
  threshold and describes its purpose but gives no numerical
  default. Picked here as the permissive choice: at `float64`
  precision after SVD operations, a query genuinely lying in the
  corpus span has residual ratio of order
  `max(n, m) · eps · σ_max / σ_min`, sitting comfortably below
  `1e-3` for any non-degenerate corpus. The `+∞` branch is the
  algorithm's principled flag for "this query excites a direction
  the corpus has never lit up" (Theorem 3.1 case 2, not a numerical
  artefact); a permissive threshold triggers it only when the
  geometric evidence is unambiguous.
- **Default SVD rcond** `max(n, m) · SVD_RCOND_FACTOR` — strictest
  defensible choice; matches `numpy.linalg.pinv`'s default convention
  exactly. Keeps every numerically distinct singular direction.

None of these are tuning-set selected. They are fixed module-level
constants with override keywords on `fit_variance_norm` and
`score_query` for unit tests that need to probe the branch
boundaries. The override knobs are *test-time only*; the chunk-3
scan driver and chunk-5 enrichment runner will call the public
functions with their defaults. The lock-in audit step (see
`phase6_diagnostics.md` 2026-05-14) will pick up any deviation by
inspecting the `config_echo` of the Phase 4 runner once it lands.

If a future revision needs different defaults (e.g., a much larger
corpus where the `max(n, m)` factor in `rcond` is too aggressive),
the change goes through `docs/amendments.md` because the §6.6
anomaly-score statistic's numerical behaviour is part of the
pre-registered test.

### Decision 3 — pairwise-difference formulation

`score_query` returns the per-corpus-point vector

```
d_i = z_i^T V Σ^{-2} V^T z_i,    z_i = S_i − S_y,    i = 1, …, n
```

with the zero / out-of-subspace branches of Shao Algorithm 1 step 3
applied per `i`. This is **not** distance-to-corpus-mean.

The motivation is that the next chunk's `k`-NN aggregator picks the
`k`-th smallest of these `n` per-corpus distances — a scalar `k`-NN
distance is only coherent when there is one distance per corpus
reference. Distance-to-mean collapses the corpus to a single point,
yields a scalar per query, and is incompatible with pre-reg §6.6's
`k = 50` formulation. Per Shao 2023 §2.1 ("Relationship to our
work") and §3.2.1 ("Comparison to Mahalanobis distance"), this is
also the right formulation on its own merits: the unit-circle
counterexample on p. 5 shows that distance-to-mean is an unhelpful
quantifier for anomaly even when the empirical covariance is
well-defined.

The corpus mean `μ` cancels exactly in `z_i = (S_i − μ) − (S_y − μ)
= S_i − S_y`, so the centring step shows up only in the SVD basis
`V` (the column span of the centred corpus), not in the difference
itself. Implementation forms `z_i = centred_corpus[i] − (S_y − μ)`
to reuse the centred-corpus rows that `fit_variance_norm` has
already paid for, but the result is the same vector as
`corpus[i] − S_y` modulo float64 noise.

### Structural blinding boundary

`tests/anomaly/test_blinding_boundary.py` enforces pre-reg §3.2 with
the same AST-walk pattern as `tests/supervised/test_test_c.py::
TestMmdIndependence` — but transitively, not just at depth one. The
transitive walk is the load-bearing part: it catches indirect leaks
via, e.g., importing something from `gcpsig.supervised.test_e` (which
does use the registry by construction). A direct-only check would
pass on `from gcpsig.supervised import test_e_helper` even if
`test_e_helper` itself imports the registry.

The unblinding-module sentinel `_UNBLINDING_MODULE = "enrichment"`
intentionally lives in the test file, not in the package: renaming
the file at the source must require a deliberate, code-reviewed edit
to the test, not a silent follow-through. A third sanity test
(`test_registry_module_actually_exists_or_is_reserved`) catches a
stale `_REGISTRY_MODULE` sentinel — if the registry module is ever
renamed and the sentinel is not updated, the blinding tests above
would silently pass against a non-existent target. The sanity test
fails the build before that can happen.

The transitive AST walk uses a path-keyed visited set to terminate
on import cycles, follows `import` and `from … import` statements
(treating each name in a `from X import Y` as both a potential
attribute and a potential submodule `X.Y`), and ignores relative
imports — no module in `src/gcpsig/anomaly/` currently uses them.
If relative imports are introduced later, the AST walk needs to
resolve them against the source file's package path; flagging here
so a future contributor sees the hole if they add `from . import
foo`.

### Open questions deferred to a later chunk

- **Holdout corpus provenance.** The variance-norm state stores the
  centred corpus rows directly so `score_query` can form pairwise
  differences without re-loading the holdout. For Phase 4 production
  use, the chunk-2 scorer needs (i) a serialisation of
  `VarianceNormState` to disk, (ii) a corpus-hash field on the state
  so the lock-in audit can verify the fitted state matches the
  declared holdout selection, and (iii) a documented cache discipline
  that refuses to overwrite a committed state without an amendment
  entry. None of this is in chunk 1; the variance norm is a pure
  in-memory primitive here.

- **Memory pressure at archive scale.** A 10 % holdout of the 15-year
  main set at 900 s / 300 s stride is on the order of 5 × 10⁵
  windows; `m = 1364` for `d = 4` × depth 5; `centred_corpus` alone
  would be ~5 GB at `float64`. The chunk-2 scorer will need a
  streaming variant or `float32` storage; chunk 1 keeps the
  primitive as a small in-memory dataclass because the tests use
  corpora of order 10²–10³ rows. The memory-pressure steering from
  `phase6_diagnostics.md` ("Memory pressure on the anomaly scan →
  stream signatures rather than holding the full feature matrix in
  memory; do not switch libraries") applies to the scan driver,
  not to this primitive.

- **`numerical_rank == min(n, m)` vs `min(n, m) − 1`.** After
  centring an `(n, m)` matrix on its row mean, the row space loses
  one degree of freedom (the all-ones direction in `ℝ^n`) but the
  column space generically retains all `min(n, m)` directions when
  `n ≥ m + 1`. The numerical rank reported by `fit_variance_norm`
  is therefore `m` for the typical Phase 4 case (`n ≫ m = 1364`).
  Flagged because: under-rank corpora (e.g., a synthetic
  rank-deficient generator like the one used in the test) will
  surface as `numerical_rank < min(n, m)` and the `+∞` branch
  becomes dominant for queries excluded from the reduced span. This
  is correct behaviour but worth a glance in the chunk-2 scorer's
  diagnostic logging.

## 2026-05-15 — Micro-chunk: `_EPS_FLOAT64` → public `SVD_RCOND_FACTOR`

The chunk-1 closing report flagged that `_EPS_FLOAT64` lived as a
private constant while its two siblings `ZERO_TOLERANCE` and
`SUBSPACE_THRESHOLD` were public. This micro-chunk promotes it to
`SVD_RCOND_FACTOR` and adds it to `__all__`, restoring symmetry across
the three numerical constants governing the variance-norm primitive.
The name follows the role (the per-element factor combined with
`max(n, m)` to produce the SVD rcond) rather than the underlying
quantity (`float64.eps`), which reads more cleanly in a config-echo
audit table.

The motivation is forward-looking: the Phase 6 sibling runner for
Phase 4 (chunk 6, not yet implemented) will record `config_echo`
entries for the three constants governing this primitive, mirroring
the lock-in audit discipline established by the existing §9.3 / §9.1
/ §9.2 runners (see `phase6_diagnostics.md` 2026-05-14). All three
constants need to be reachable as public names for that audit to
work end-to-end; promoting the rcond factor closes the last gap.

No behavioural change. Numerical value, default rcond computation
(`max(n, m) * SVD_RCOND_FACTOR`), and Mahalanobis-equivalence
contract are identical to chunk 1. A new
`test_default_rcond_consumes_public_svd_rcond_factor` monkeypatches
the public constant to `1.0` and asserts the fit collapses to rank 0
— a structural guard that the function body reads the public name at
call time, not a local shadow that could silently diverge.

## 2026-05-15 — Chunk 2: kNN-Mean scorer over the variance-norm primitive

### Scope of this chunk

The `KNNAnomalyScorer` wrapper that turns chunk 1's per-corpus-point
variance-norm distance vector into a single scalar anomaly score per
query, via the arithmetic mean of the `k` smallest distances. Plus
the locked `K_NEIGHBORS = 50` constant.

Files added:

- `src/gcpsig/anomaly/score.py` — `KNNAnomalyScorer` (frozen dataclass
  pairing a `VarianceNormState` with `k`), `K_NEIGHBORS = 50`,
  private `_knn_mean` helper.
- `tests/anomaly/test_score.py` — 26 tests across API, validation,
  kNN-Mean correctness, Mahalanobis cross-check, `+∞` propagation,
  relative-dispersion-decreases-with-k, self-scoring, batch-vs-single,
  reproducibility.

Deferred to later chunks: chunks 3–6 as listed in the chunk-1 entry
above. The scorer is generic — it has no holdout-vs-corpus exclusion
discipline, that lives in chunk 3.

### Decision 1 — kNN-Mean (Angiulli & Pizzuti 2002), not kNN-D (Ramaswamy 2000)

Pre-reg §6.6 reads "variance-norm-weighted k-nearest-neighbour
distance" without specifying the aggregation. Both formulations are
standard:

- **kNN-D** (Ramaswamy, Rastogi, Shim 2000): the score is the distance
  to the `k`-th nearest neighbour. A single order statistic.
- **kNN-Mean** (Angiulli & Pizzuti 2002): the score is the
  arithmetic mean of the distances to the `k` nearest neighbours.

The chunk-1 diagnostics record the rationale for the `k = 50` lift
away from Shao 2023's vanilla `k = 1` as "averaging over a small
neighbourhood for stable ranking." kNN-D does not serve that
motivation — it just picks which single point determines the score,
and would be the worst of both worlds: deviating from Shao's default
for a reason the formulation does not support. kNN-Mean genuinely
averages; the score variance decreases as `k` grows (for the
right framing — see decision 4 below), matching the rationale.

The choice is recorded here because pre-reg §6.6 is silent on it and
a future reviewer who reads "k-nearest-neighbour distance" might
default to kNN-D. The implementation follows the choice that matches
chunk-1's already-locked rationale.

### Decision 2 — `+∞` propagation via IEEE arithmetic, no special branch

Chunk 1's `score_query` can return `+∞` for queries that excite
directions outside the corpus column span (Shao 2023 Theorem 3.1 case
2). Under kNN-Mean, any `+∞` among the `k` smallest distances
saturates the mean to `+∞` by IEEE arithmetic — `np.mean` of a
sequence containing `+∞` returns `+∞`. No special-case logic is
needed.

Consequence: the saturation criterion is "any of the `k` nearest is
`+∞`", which is appreciably stricter than kNN-D's "the `k`-th nearest
is `+∞`" (which would require `n − k + 1` such comparisons). Under
kNN-Mean a single out-of-subspace point among the nearest neighbours
is enough to flag the query as a hard anomaly. Cleaner saturation
than kNN-D.

A subtlety worth recording for future test design: `+∞` is the
*largest* value in any ordering. For it to land among the `k`
smallest, the corpus must have at most `k − 1` finite distances
below it. The chunk-2 inf-propagation tests construct distance
vectors with exactly two finite values and the rest `+∞`, so the 3rd
smallest *is* `+∞`. My first draft had finite values padding the
top of the vector and the inf at index 2, expecting it to land in
the bottom-3 — wrong because partition + ordering puts inf at the
top. Documenting so the next contributor doesn't repeat the
mistake.

### Decision 3 — no holdout exclusion in the Scorer

The chunk-2 scorer is generic. Self-scoring (query happens to be a
corpus member) is well-defined: the corpus member's own zero
distance occupies rank 1, the kNN-Mean is taken over ranks 1
through `k`. The §6.6 "exclude holdout from scoring" discipline
lives in the chunk-3 scan driver, not in the primitive — the
driver knows which window indices were used to build the corpus
and skips them at scoring time. Putting the discipline in the
scorer would conflate two responsibilities and complicate the
chunk-1 / chunk-2 contract.

A self-scoring test pins this: scoring a corpus member produces a
finite score that includes the member's own zero distance at rank 1.

### Decision 4 — variance-reduction test uses **coefficient of variation**, not absolute variance

The kNN-Mean stability claim — averaging neighbours reduces score
dispersion — is naturally expressed in *relative* terms because the
score magnitude grows fast with `k` (the `k`-th order statistic of
squared Mahalanobis distance grows roughly as `k^{2/m}`). Absolute
variance can grow alongside the mean even as relative dispersion
shrinks. The chunk-2 test asserts that the coefficient of variation
(`std / mean`) of scores across queries decreases monotonically in
`k` (within 10 % Monte-Carlo slack between adjacent values), with an
endpoint contrast that CV at `k = 50` is appreciably smaller than at
`k = 1`.

The first draft of the test (absolute variance) failed
empirically: variance grew with `k` because the mean was growing
faster than the standard deviation. Switching to CV produces the
expected monotone-decreasing pattern (observed CV sequence at
`(k=1, 5, 25, 50)` was roughly `(0.72, 0.57, 0.49, 0.45)` —
appreciable reduction).

A second test-setup choice worth recording: **queries are drawn
concentrated near the corpus centroid** (scale 0.25 × the corpus
scale), not from the full corpus-side distribution. Concentrating
queries makes the across-query variance dominated by corpus-side
"which `k` points happen to be closest" noise rather than by
location-driven density variation. The kNN-Mean reduction acts on
the former; the latter would confound the test. Comment in the
test file points at this entry.

### Audit table: `K_NEIGHBORS` completes the Phase-4 constant set

The four numerical constants governing Phase 4's label-free modules
are now all public:

| Constant             | Module                                 | Pre-reg lock |
|----------------------|----------------------------------------|--------------|
| `ZERO_TOLERANCE`     | `gcpsig.anomaly.variance_norm`         | Shao A.1 3(a) |
| `SUBSPACE_THRESHOLD` | `gcpsig.anomaly.variance_norm`         | §5.1.2 (numerical default) |
| `SVD_RCOND_FACTOR`   | `gcpsig.anomaly.variance_norm`         | numpy `pinv` default |
| `K_NEIGHBORS`        | `gcpsig.anomaly.score`                 | Appendix A "Anomaly scan k-NN" |

The Phase 6 chunk-6 sibling runner will record all four in
`config_echo` for the lock-in audit step.

## 2026-05-15 — Chunk 3: sliding-window scan driver with holdout cache

### Scope of this chunk

The streaming scan driver that walks the parquet archive (real or
synthetic) at the locked 900 s / 300 s window geometry, manages the
10 % variance-norm holdout, and produces a `(window_start, score)`
DataFrame ready for ranking in chunk 4. Strictly label-free.

Files added:

- `src/gcpsig/anomaly/scan.py` — `fit_holdout_scorer`, `run_scan`,
  `build_window_starts`, `HoldoutFit`, `ScanResult`,
  `WINDOW_SECONDS`, `STRIDE_SECONDS`, `HOLDOUT_FRACTION`.
- `src/gcpsig/anomaly/_holdout_cache.py` — stdlib-only
  content-addressed cache (`cache_key`, `read_cache`, `write_cache`,
  `HoldoutCacheEntry`, `CACHE_SCHEMA_VERSION`).
- `tests/anomaly/test_scan.py` — 23 tests across constants, window
  index construction, holdout split, cache integration, streaming
  memory bound, end-to-end synthetic, null-distribution sanity,
  holdout-not-scored, end-to-end determinism, and one xfailed
  real-archive integration test.
- `tests/anomaly/test_holdout_cache.py` — 12 cache-discipline tests.

Deferred to later chunks (chunks 4–6) as previously named.

### Decision 1 — streaming, not batched

Back-of-envelope for the main set:

```
15 years × 365 days × 288 windows/day × 1364 features × 8 bytes ≈ 17 GB
```

That does not fit on a laptop. `run_scan` computes signatures one
window at a time and only retains the holdout's SVD basis (~10 % of
`n_windows × kept-rank`, where kept-rank ≤ 1364 but in practice
matches the holdout-corpus size at full rank) in memory. The full
feature matrix is never materialised.

Test 5 of the chunk-3 suite (`TestStreamingMemoryBound`) enforces
this with `tracemalloc`: on a ~1726-window synthetic archive the
batched signature matrix would be ~18 MB, the observed streamed
peak is ~12 MB, and the budget is set at 24 MB. A naive batched
implementation that materialises the `(n_windows, 1364)` matrix on
top of the same per-call overhead would push peak past 30 MB and
fail. (The 1.9 MB centred corpus from `fit_variance_norm` is
allocated *before* the scan begins, so it doesn't enter the budget
— only `run_scan`'s own working set does.)

### Decision 2 — holdout drawn once, cached, never scored

Two invariants are bundled here:

1. **Drawn once, cached.** Given `(start_date, end_date, seed,
   window_seconds, stride_seconds, holdout_fraction)` the holdout
   list is deterministic. The first call to `fit_holdout_scorer`
   writes the resolved list to disk under a 16-hex content-addressed
   filename; subsequent calls with the same parameters short-circuit
   the sampling and load from cache. Any parameter change produces a
   different cache key and a fresh draw — invalidation is automatic.
2. **Never scored.** Holdout windows are *fit-only*; scoring windows
   are *score-only*. This is the chunk-2 score-scale-stability
   discipline elevated to a structural invariant. The alternative
   ("score every window against a corpus it might belong to") biases
   the score scale of corpus members toward 0 (they have a zero
   distance to themselves at rank 1 of the kNN-Mean) and inflates
   the rank of non-corpus tail windows by comparison.
   `TestHoldoutNotScored::test_no_holdout_timestamp_appears_in_scan_output`
   pins this constructively.

The cache key is `sha256(json.dumps(payload, sort_keys=True))[:16]`
where the payload includes a `schema` field at
`CACHE_SCHEMA_VERSION = 1`. Bumping the schema invalidates older
cache entries automatically; `read_cache` treats a stale-schema file
as a miss (transparent forward upgrade).

The cache file is human-inspectable JSON — a reviewer auditing the
pre-registration lock-in can verify which windows entered the
variance-norm corpus by reading the file directly. The `parameters`
field round-trips the sampling configuration verbatim alongside the
holdout for audit provenance.

### Decision 3 — archive-shape-agnostic

`run_scan` and `fit_holdout_scorer` read only `{YYYY}.parquet` files
via `gcpsig.paths.window.build_window`. Synthetic data from
`PseudoArchiveEmitter` and the real cleaned archive go through the
same code path; no `if synthetic:` branch anywhere in the scan
module. The `synthetic_stand_in: true` discipline (see
`phase6_diagnostics.md` 2026-05-14) lives in the Phase 6 chunk-6
runner at verdict-file level, not in the scan code. This keeps the
scan module simple and means a future swap from synthetic to real
archive requires *only* a config-file change in the runner.

### Decision 4 — Phase 2 path construction is reused, not reimplemented

The scan calls into `gcpsig.paths.window.build_window` →
`Window.network_path()` → `gcpsig.paths.signature.truncated_signature`
end-to-end, exactly like Phase 3 Test A does. If Phase 2 changes
how the network path is constructed (e.g., a path-augmentation
amendment), the scan inherits the change without any modification.
This is intentional — the scan is the *driver*, not a parallel
implementation of the pipeline.

### Decision 5 — no φ-scaling, reaffirming chunk 1

Signatures fed to the scorer are raw `S^{≤5}` from
`truncated_signature(..., depth=5)`. No `c^n` weighting. Re-affirmed
here because the scan is the consumer of the chunk-1 / chunk-2
primitives — any φ-scaling decision would surface as scan-level code.
There is none.

### Decision 6 — no event registry imports

The blinding contract holds: neither `scan.py` nor `_holdout_cache.py`
imports `gcpsig.acquisition.registry`. The transitive AST closure
test in `tests/anomaly/test_blinding_boundary.py` picks both files
up automatically and verifies the property end-to-end. No code
change to the blinding test was required.

### Holdout-fraction-rounding edge case

`fit_holdout_scorer` computes `n_holdout = max(1, round(n_windows *
holdout_fraction))`. For very small archives this can be smaller
than `K_NEIGHBORS = 50`, in which case the `KNNAnomalyScorer`
constructor raises `ValueError` (chunk 2 validation). The scan does
*not* silently shrink `k`: the pre-reg's `k = 50` is locked, and a
too-small archive is a configuration error that should surface
loudly. Tests pass `k_neighbors=20` explicitly to work with the
~173-window synthetic holdout; production runs use the default.

### Streaming-memory test: chosen numbers

The 24 MB budget in `TestStreamingMemoryBound._MEMORY_BUDGET_BYTES`
was set after empirical observation: on the 6-day, 1726-window
synthetic archive, the measured peak `tracemalloc` allocation
during `run_scan` is ~12 MB. The streamed working set is dominated
by `iisignature`'s prepared-state cache for the `(d=4, depth=5)`
configuration (allocated on the first call, reused for all
subsequent windows) plus the per-iteration signature vector and
the final pandas DataFrame construction. The would-be batched
signature matrix is ~18 MB and stacks *on top of* the same overhead,
so a batched implementation would peak around 30 MB and fail the
24 MB budget.

First draft of the test had a budget of 8 MB and a secondary
`peak < batched * 0.5` contrast assertion, based on a back-of-envelope
estimate that did not account for `iisignature`'s prepared-state
cache. Observed peak 12 MB exceeded both bounds. Bumping the budget
to 24 MB (≈ 2 × observed peak) catches batched while staying robust
to sub-MB Monte-Carlo variation across CI machines. The secondary
contrast assertion was dropped because the observed gap between
streamed (~12 MB) and a hypothetical batched implementation (≥ 30
MB) is already comfortably enforced by the budget alone — keeping
the secondary assertion would have caused false failures whenever
`iisignature` happened to need a slightly larger prepared state,
without strengthening the structural claim.

Session-fixture refactor (same test pass, ~10 min faster on the
full suite). The chunk's end-to-end tests originally each emitted
the 6-day synthetic archive and ran a full scan, totalling
~17 minutes of `pytest tests/anomaly/`. After moving the archive,
the fitted scorer, and the scan result into session-scoped fixtures
in `tests/anomaly/conftest.py`, the anomaly suite runs in
~7.5 minutes. Tests that need a *fresh* archive or *fresh* scan
(notably the cache-integration and streaming-memory tests) still
build their own under `tmp_path`.

### Holdout strategy: single global fit

The variance-norm fit is computed once on a 10 % uniform sample of
all main-set windows, not stratified by year, active-egg count, or
any other variable. Three reasons:

1. **The pre-reg's literal wording.** §6.6 reads "10 % of windows
   sampled uniformly from the main set" — uniform, not stratified.
   The protocol uses explicit stratification language where it
   intends stratification (e.g. §8 "Active-egg count sensitivity:
   stratified analysis by number of active eggs"), and §6.6
   deliberately does not. Treating the literal wording as binding
   is the chunk-3 default.
2. **Network-path normalisation is designed for `N`-invariance.**
   `Z_net(t) = (1/√N) Σᵢ zᵢ(t)` (§5.1) normalises the per-second
   network signal by `√N(t)` so the variance is approximately
   constant regardless of how many eggs are active. Higher signature
   levels may carry residual `N`-sensitivity from cross-terms, but
   the magnitude is likely small relative to genuine anomaly signal
   and is testable empirically post-hoc.
3. **Stratified fitting is analytical-flexibility territory.**
   Stratum boundaries (`{4-15, 15-40, 40+}`? `quintiles`?
   `quartiles`?), cross-stratum rank comparison rules,
   mid-window egg state changes (`fit_holdout_scorer` would need to
   choose *which* stratum the window belongs to when the active-egg
   count changes during the window) — each of those is exactly the
   analytical decision the project's confirmatory / exploratory
   discipline is designed to prevent. Locking them all post-hoc
   would also require a pre-reg amendment.

**Forward reference.** Active-egg-count stratification is queued
as a §8-style supplementary robustness analysis to run *after* the
primary scan completes: refit per `{4-15, 15-40, 40+}` egg tertile,
compare top-k overlap against the global-fit top-k, report as
exploratory robustness clearly labelled. The analysis lives in a
post-primary chunk yet to be scheduled; recording it here so the
hook is visible.

### Seven-constant audit table is now complete

Phase 4's label-free modules now lock seven numerical constants, all
public, all in `__all__`:

| Constant             | Module                        | Pre-reg lock                                |
|----------------------|-------------------------------|---------------------------------------------|
| `ZERO_TOLERANCE`     | `anomaly.variance_norm`       | Shao 2023 Algorithm 1 step 3(a)             |
| `SUBSPACE_THRESHOLD` | `anomaly.variance_norm`       | Shao 2023 §5.1.2 (numerical default)        |
| `SVD_RCOND_FACTOR`   | `anomaly.variance_norm`       | numpy `pinv` default                        |
| `K_NEIGHBORS`        | `anomaly.score`               | Appendix A row "Anomaly scan k-NN"          |
| `WINDOW_SECONDS`     | `anomaly.scan`                | Appendix A row "Anomaly scan window"        |
| `STRIDE_SECONDS`     | `anomaly.scan`                | Appendix A row "Anomaly scan stride"        |
| `HOLDOUT_FRACTION`   | `anomaly.scan`                | §6.6 "10 % of windows sampled uniformly"    |

The Phase 6 chunk-6 runner will echo all seven into the lock-in
audit `config_echo`. Anything that subsequently changes one of
these constants is a pre-reg amendment.

### Fourth xfailed test on `main`

The new `tests/anomaly/test_scan.py::test_real_archive_one_month_scan_schema`
joins the three existing GCP-archive-blocked xfails. The xfail
reason cites the same archive-under-repair situation; the test
flips to xpass automatically once `data/processed/{2010}.parquet`
exists. The expected `pytest` summary count after this chunk
becomes `<N> passed, 4 xfailed`.

## 2026-05-15 — Chunk 4: descending rank with deterministic tie-breaking

### Scope of this chunk

The ranking step that turns chunk 3's `(window_start, score)`
DataFrame into a `(rank, window_start, score)` DataFrame, sorted
descending on `score` with secondary ascending sort on
`window_start` for deterministic tie-breaking. Chunk 5's enrichment
will consume the output. Strictly label-free.

Files added:

- `src/gcpsig/anomaly/rank.py` — `run_rank`, plus the input /
  output column tuples that pin the schema.
- `tests/anomaly/test_rank.py` — 21 tests: descending sort, tie-break,
  `+∞` handling, purity, determinism, schema, edge cases (empty /
  single-row), validation (missing columns, NaN), and an
  integration test that ranks the chunk-3 session-fixture scan
  output and cross-checks against an independent `sort_values`
  reference.

Deferred to later chunks (chunks 5–6) as previously named.

### Decision 1 — descending sort on `score`

Higher score = more anomalous = lower rank-index. Rank 1 is the
most anomalous window. Matches the pre-reg's §6.6 wording
"windows ranked highest by signature anomaly score" and the
chunk-3 score's "kNN-Mean of variance-norm distances → larger means
farther from the corpus → more anomalous" interpretation.

### Decision 2 — `+∞` lands at the top

Saturating windows (any `+∞` among the kNN-Mean's `k` nearest
distances, per chunk 2) rank above every finite-score window. There
may be multiple `+∞` windows; the secondary tie-break (decision 3)
determines their order among themselves.

Sanity-checked empirically: `pd.DataFrame.sort_values(by=['score',
...], ascending=[False, True], kind='stable')` places `+∞` at the
top of the descending sort, exactly as numpy's underlying stable
sort does. No special-case branch needed in `run_rank`.

### Decision 3 — tie-break on `window_start` ascending

When two or more windows share a score (including the `+∞`
saturation case), the earlier `window_start` gets the lower
rank-index. The load-bearing property is that the tie-break is
**deterministic and reproducible**, not the specific direction
("earlier wins") — which is convention.

Ascending matches the natural left-to-right reading of the score
series and produces stable rank diffs between runs that share an
initial date range: extending the date range later does not
re-order existing windows. The reverse convention ("later wins
on tie") would also be defensible, but the chosen direction is
pinned here so the choice is auditable and rank diffs across
chunks remain meaningful.

Tests `test_two_pairs_of_ties_resolve_by_window_start` and
`test_inf_ties_resolve_by_window_start` pin both halves: ordinary
finite ties and `+∞` ties resolve by the same rule.

### Decision 4 — output schema `(rank, window_start, score)`

`rank` is a 1-indexed `int64`. No further columns; chunk 5
attaches any metadata it needs at its own boundary. A
`test_no_extra_columns_pass_through` guard defends the contract
against future drift: if an upstream chunk ever attaches an
`is_holdout` (or similar) flag to the scan output, ranking strips
it. The ranking step is *not* in the business of
holdout-vs-scored bookkeeping or any other metadata.

The `rank` column is materialised from `np.arange(1, N+1,
dtype=int64)`, not from `pandas.DataFrame.rank`. The pandas
ranking method has tie-break behaviour ("dense", "min", "first",
etc.) we explicitly do not want to depend on; the arange form is
faster, obviously contiguous, and free of method-level
configuration.

### Decision 5 — `run_rank` is pure

`run_rank` returns a new DataFrame; the input is not mutated. The
implementation copies any column it re-orders, so concurrent
callers cannot race on the same input. `test_input_dataframe_unchanged_after_call`
takes a deep copy of the input before the call and compares it
to the post-call input — any in-place mutation surfaces here.

### Decision 6 — no top-`k` truncation in this chunk

The output is the full ranked frame. Chunk 5's enrichment owns the
`k = 500` selection (pre-reg Appendix A row "Enrichment top-k"),
not chunk 4. Two reasons:

1. **Layered ownership.** `k = 500` is an enrichment parameter, not
   a ranking parameter — the same ranked frame can feed multiple
   downstream analyses with different `k`. Forcing top-`k`
   truncation into ranking would couple the two.
2. **Forward compatibility.** A future §8 supplementary analysis
   that examines, say, the top-1000 or the bottom-500 windows can
   pick from the chunk-4 output without re-ranking. Keeping the
   full frame here is the cheaper structural choice.

### Audit table unchanged

The seven-constant audit table from chunk 3 is unchanged —
ranking introduces no new locked parameters. The chunk-5
enrichment step will lock at least one new constant (the top-`k`
threshold; pre-reg Appendix A row "Enrichment top-k", value
`500`), and additional ones for the block-bootstrap calibration
output (the §9.3 block length, already cached on disk by the
existing §9.3 runner). Those land in chunk 5's diagnostics.

### Forward-link to chunk 5

Chunk 5's enrichment will:

1. Consume a chunk-4 ranked DataFrame.
2. Apply `k = 500` top-`k` truncation.
3. Join event labels from `gcpsig.acquisition.registry` —
   triggering the structural blinding boundary's "exactly one
   unblinder module" clause. The unblinder module will be
   `src/gcpsig/anomaly/enrichment.py` per the
   `_UNBLINDING_MODULE = "enrichment"` sentinel in
   `tests/anomaly/test_blinding_boundary.py`.
4. Compute the hypergeometric / block-bootstrap enrichment p-value
   using the §9.3-calibrated block length.

Pre-reg §6.6 decision criteria: bootstrap `p < 0.01` **and**
precision-at-`k` ≥ 10 × archive event base rate. The named
outcome the chunk-5 result feeds (Outcome 5: "event-independent
anomaly structure", §7.4) is conditioned on whether enrichment
*fails* at these thresholds — a successful enrichment instead
feeds Outcome 1 / 3 via the joint Phase 3 + 4 + 5 pattern.

## 2026-05-15 — Chunk 5a: top-k selection, overlap counting, base rate (unblinding step)

### Scope of this chunk

The **unblinding** step. This chunk crosses the structural blinding
boundary established in chunk 1: `enrichment.py` is now the single
permitted importer of `gcpsig.acquisition.registry` inside
`src/gcpsig/anomaly/`, and the blinding test transitions from
"at most one importer" to "exactly one importer" enforcement.

Files added:

- `src/gcpsig/anomaly/enrichment.py` — the unblinding module.
  Public surface: `EventWindow`, `TOP_K_WINDOWS = 500`,
  `select_top_k`, `count_event_overlaps`, `compute_base_rate`,
  `EnrichmentObservation`, `compute_enrichment_observation`, and
  the adapter `from_event_registry` (the single concrete
  importer of `gcpsig.acquisition.registry` — see "Blinding
  boundary crossing" below).
- `tests/anomaly/test_enrichment.py` — 41 tests across the locked
  constant, `EventWindow` validation, `select_top_k`,
  `count_event_overlaps` (single, none, boundary, multi-window
  counted once, multi-event), `compute_base_rate` (analytical
  reference, edge cases), `compute_enrichment_observation`
  composition / `+∞` counting / precision arithmetic / 0/0
  conventions, determinism, purity, and a registry-adapter
  integration test exercising both `from_event_registry` and a
  caller-supplied inline adapter.
- `tests/anomaly/test_blinding_boundary.py` — upgraded:
  `test_enrichment_is_the_only_unblinder` now enforces "exactly
  one importer" (was "at most one"), and `_reaches_registry`'s
  transitive walk treats `enrichment.py` as a stop node so
  `__init__.py`'s re-exports of the enrichment surface don't
  trigger a false positive.

Deferred to chunk 5b: block bootstrap, p-value, decision rule,
verdict file. Chunk 6: Phase 6 controls runner sibling.

### Decision 1 — `TOP_K_WINDOWS = 500` (Appendix A row "Enrichment top-k")

Locked module-level constant. Distinct from chunk 2's
`K_NEIGHBORS = 50`; see "Naming distinction" paragraph below for
why the symbol distinction is load-bearing.

### Decision 2 — callable pattern for event input

`enrichment.py` consumes `Sequence[EventWindow]` directly. Callers
own the conversion from their event source — an
`EventRegistry`, an in-memory test fixture, a future
Phase 5 supplementary analysis. This mirrors Phase 3 Test E's
caller-supplied `is_nelson_attributed` classifier pattern
(`phase3_diagnostics.md` 2026-05-13): the analysis module declares
the shape it consumes; loading and adapter concerns belong
outside.

The shipped `from_event_registry` adapter handles the common case
(filter excluded events, flatten multi-window events to one
`EventWindow` per `(event, window)` pair, convert `datetime` →
`pd.Timestamp`). Callers wanting different behaviour (keep
excluded events, remap event IDs, alternative time-zone handling)
write their own adapter and pass the result to
`compute_enrichment_observation` instead. The `test_inline_adapter_pattern`
test demonstrates the alternative path.

### Decision 3 — overlap definition is strict half-open

An anomaly window `[w, w + window_seconds)` and an event window
`[e_start, e_end)` overlap iff `w < e_end AND w + window_seconds
> e_start`, both inequalities strict. Boundary cases (event
start equals anomaly end, or event end equals anomaly start) do
**not** overlap. This matches the half-open-interval convention
used throughout the project (`paths.window.build_window`'s
half-open slice, the chunk-3 `build_window_starts`
half-open enumeration). Pinned by tests
`test_boundary_event_start_equals_anomaly_end` and
`test_boundary_event_end_equals_anomaly_start`.

### Decision 4 — enrichment statistic counts distinct events

An event whose intervals overlap multiple top-`k` anomaly windows
is counted **once**. Pre-reg §6.6: "number of registered events
whose registry-specified window overlaps any top-k window". Not
the count of overlap pairs, not weighted by overlap duration.
Multi-interval events (`from_event_registry` emits multiple
`EventWindow` entries with the same `event_id`) are grouped by
`event_id` inside `count_event_overlaps`. Pinned by
`test_multi_window_same_event_id_counted_once`.

### Decision 5 — base rate formula

```
base_rate = (Σ_e c_e) / (n_events × n_windows)
```

where `c_e` is the number of distinct anomaly windows in the full
archive that any of event `e`'s intervals overlap. The natural
reading of "average over events of the per-event single-window
overlap probability". Hand-computed reference test
(`test_analytical_reference`) constructs a 5-window archive with
three events of known coverage (3, 2, 0) and asserts
`base_rate = 5/15`.

### Decision 6 — 0/0 convention: return `0.0`, not NaN

When `n_events_total = 0` or every event has zero archive
overlap, the precision-multiplier denominator (`base_rate`) is
zero. The implementation returns `0.0` rather than `NaN` or
raising. Justification: chunk 5b's decision rule
`precision_multiplier ≥ 10` then evaluates as `0 ≥ 10 → False`,
which is the methodologically right behaviour for "no events to
test against" (no enrichment can be declared without events).
`NaN` would be a downstream footgun (propagates through arithmetic
silently); `0.0` is the documented zero-information value.

### Decision 7 — no top-`k` truncation in ranking (re-affirming chunk 4)

The chunk-4 `run_rank` output retains the full ranked frame.
`select_top_k` is the only function that truncates, and it does
so based on the explicit `top_k` parameter (default
`TOP_K_WINDOWS`). Forward-compatible: a §8 supplementary analysis
that wants `top_k = 1000` or `top_k = 100` calls
`select_top_k(ranked, top_k=...)` without re-ranking.

### Decision 8 — `+∞` scores enter top-`k` by their existing rank

Chunk 4 already orders `+∞` at the top with deterministic
tie-breaking. `select_top_k` does not special-case `+∞`; it just
takes the first `top_k` rows by the chunk-4 order.
`compute_enrichment_observation` surfaces `n_inf_in_top_k` so a
heavily-saturated archive (where the kNN-Mean was hitting the
out-of-subspace branch frequently) is visible to the chunk-5b
verdict writer without changing the overlap logic. Pinned by
`test_n_inf_in_top_k_correctness`.

### Naming distinction: `TOP_K_WINDOWS` vs `K_NEIGHBORS`

The pre-reg uses the symbol `k` for two different parameters: the
kNN-Mean's nearest-neighbour count (Appendix A row "Anomaly scan
k-NN", `k = 50`) and the enrichment top-`k` (Appendix A row
"Enrichment top-k", `k = 500`). Pre-reg-symbol-reuse is the bug;
code-symbol-distinction is the fix. The two constants:

- `gcpsig.anomaly.K_NEIGHBORS = 50` — kNN-Mean neighbour count
  (chunk 2).
- `gcpsig.anomaly.TOP_K_WINDOWS = 500` — enrichment top-`k`
  (chunk 5a, this file).

A code reader who sees one of the two names cannot confuse it
with the other. The chunk-4 diagnostics forward-link to this
distinction.

### Blinding boundary crossing

This is the chunk that crosses the structural blinding boundary.
The `_UNBLINDING_MODULE = "enrichment"` sentinel in
`tests/anomaly/test_blinding_boundary.py` has been in place since
chunk 1 waiting for this file; from this commit forward the
blinding test enforces **exactly one** importer of
`gcpsig.acquisition.registry` inside `src/gcpsig/anomaly/`, and
that importer is `enrichment.py`.

Implementation note worth recording: as originally designed,
`enrichment.py` consumed only `Sequence[EventWindow]` and had no
import dependency on `gcpsig.acquisition.registry` — the callable
pattern made the registry a caller concern. That design satisfied
the *spirit* of the blinding contract (only one module knows about
events) but not the *letter* of the blinding test (it walks the AST
import graph). The resolution: ship a public adapter
`from_event_registry(registry) -> list[EventWindow]` in
`enrichment.py`, which both (a) gives callers a useful default
without forcing the callable-pattern boilerplate at every site,
and (b) creates the natural import dependency the blinding test
detects. The callable pattern is preserved because callers can
still bypass `from_event_registry` and pass their own
`Sequence[EventWindow]` directly.

A second subtlety: `__init__.py` re-exports the enrichment
surface (including `from_event_registry`), so the transitive AST
walk from `__init__.py` reaches the registry via `enrichment.py`.
Without special-casing, this would trip
`test_label_free_modules_do_not_reach_registry`. The walk now
treats `enrichment.py` as a **stop node**: import chains that
pass through it are intentional (re-exports are the only way
library users access the unblinder); chains that bypass it (e.g.
a hypothetical `scan.py → registry` import) are still flagged.

Future contributors who add a second registry importer inside
`src/gcpsig/anomaly/` should hit the "exactly one importer" test
immediately. The `_UNBLINDING_MODULE` sentinel lives in the test
file, not in the package, so renaming `enrichment.py` requires a
deliberate, code-reviewed edit to the test.

### Audit table grows to eight constants

| Constant             | Module                        | Pre-reg lock                                |
|----------------------|-------------------------------|---------------------------------------------|
| `ZERO_TOLERANCE`     | `anomaly.variance_norm`       | Shao 2023 Algorithm 1 step 3(a)             |
| `SUBSPACE_THRESHOLD` | `anomaly.variance_norm`       | Shao 2023 §5.1.2 (numerical default)        |
| `SVD_RCOND_FACTOR`   | `anomaly.variance_norm`       | numpy `pinv` default                        |
| `K_NEIGHBORS`        | `anomaly.score`               | Appendix A row "Anomaly scan k-NN" (50)     |
| `WINDOW_SECONDS`     | `anomaly.scan`                | Appendix A row "Anomaly scan window" (900)  |
| `STRIDE_SECONDS`     | `anomaly.scan`                | Appendix A row "Anomaly scan stride" (300)  |
| `HOLDOUT_FRACTION`   | `anomaly.scan`                | §6.6 "10 % of windows sampled uniformly"    |
| `TOP_K_WINDOWS`      | `anomaly.enrichment` (NEW)    | Appendix A row "Enrichment top-k" (500)     |

The chunk-5b enrichment runner will add the precision-multiplier
threshold (`10×`, Appendix A row "Enrichment precision
multiplier") and consume the §9.3 block-length from the existing
runner output. The Phase 6 chunk-6 runner echoes all eight in
the lock-in audit `config_echo`.

### Forward-link to chunk 5b

Chunk 5b will:

1. Consume `EnrichmentObservation` from this chunk plus the
   §9.3 block-length from `gcpsig.controls.runners.block_length`'s
   verdict file.
2. Compute the block-bootstrap p-value: under uniformly-random
   selection of `top_k` blocks of the §9.3-calibrated length from
   the full archive, what fraction of bootstrap replicates produce
   `n_events_overlapping ≥ observed`?
3. Apply the §6.6 decision rule: `bootstrap_p < 0.01 AND
   precision_multiplier ≥ 10` ⇒ enrichment is declared.
4. Produce the §7.4 Outcome-5 verdict ("Event-independent
   anomaly structure" — the scan finds anomalous periods that do
   *not* enrich for events, i.e. enrichment is not significant at
   these thresholds; a *significant* enrichment instead feeds
   Outcome 1 / 3 via the joint Phase 3 + 4 + 5 pattern).

## 2026-05-15 — Chunk 5b: block-bootstrap inference, decision rule, verdict

### Scope of this chunk

The inferential layer that completes Phase 4's analysis pipeline.
`bootstrap_enrichment_null` performs a moving-block bootstrap of
the score series with events held fixed; `compute_enrichment_verdict`
orchestrates the chunk-5a observation plus this bootstrap plus the
§6.6 decision rule, returning a structured `EnrichmentVerdict` with
one of four returnable :class:`VerdictZone` values
(plus the exception path `calibration_pending`).

Files touched:

- `src/gcpsig/anomaly/enrichment.py` — extended in place (no new
  module; same conceptual operation as chunk 5a). Adds
  `N_BOOTSTRAP_RESAMPLES`, `BOOTSTRAP_P_THRESHOLD`,
  `PRECISION_MULTIPLIER_THRESHOLD`, `BLOCK_LENGTH_CAP_SECONDS`,
  `CalibrationPendingError`, `VerdictZone`, `EnrichmentVerdict`,
  `bootstrap_enrichment_null`, `compute_enrichment_verdict`,
  `write_enrichment_verdict`.
- `tests/anomaly/test_enrichment.py` — extended with 38 chunk-5b
  tests across bootstrap correctness, p-value formula, calibration-
  pending paths, block-length sourcing, verdict-zone classification,
  envelope round-trip, end-to-end determinism, and integration with
  the chunk-5a `from_event_registry` adapter.
- `pyproject.toml` — added `yaml.*` to mypy's
  `ignore_missing_imports` overrides (PyYAML ships no type stubs).

Chunk 6 (Phase 6 sibling runner, `synthetic_stand_in` discipline,
lock-in audit wiring) is the only remaining piece. With chunk 5b
landed, Phase 4's analysis pipeline is feature-complete.

### Decision 1 — moving block bootstrap (Künsch 1989)

Pick `ceil(N / block_length)` block starts uniformly with
replacement from `[0, N − block_length]`, concatenate the
corresponding length-`block_length` slices of the score series,
truncate to exactly `N`. Standard Künsch resampling — not circular
block bootstrap, not stationary bootstrap (Politis & Romano 1994).
The choice matches the §9.3 calibration utility's
autocorrelation-based block-length selection, which is also
Künsch-flavoured.

### Decision 2 — score series moves, event windows stay fixed

The bootstrap null asks: "could the observed overlap count arise
from a score series with the same autocorrelation structure but
random alignment to events?" Implementation: `window_start` is
unchanged across resamples (so anomaly windows still occupy the
same time positions in the archive); the `score` column is the
resampled series. Per-resample ranks are recomputed against the
resampled scores; top-`k` is recomputed; overlap count against the
fixed event-window sequence is recomputed.

Test `test_events_not_resampled_under_shuffle_or_extension` pins
this by running the bootstrap with the same seed and two event
sequences that differ only in order, asserting the per-resample
overlap-count arrays are equal element-wise (events don't enter
the resampling logic).

### Decision 3 — boundary: drop incomplete tail; warn on short series

No circular wrap. Blocks may start anywhere in
`[0, N − block_length]` inclusive (so all sampled blocks are
full-length). The resampled series is built by concatenating
`ceil(N / block_length)` such blocks and truncating to exactly
`N`. A sanity warning fires when
`block_length / N > _BLOCK_RATIO_WARN_THRESHOLD` (= 10 %) — the
moving-block-bootstrap's edge effects become methodologically
meaningful past that ratio and the operator should consider
whether the series is too short for reliable inference. The
warning is a `UserWarning`, not an exception: inference proceeds.

The pytest configuration converts warnings to errors by default
(`filterwarnings = ["error", ...]`), so the two chunk-5b tests
that intentionally use a block-length > 10 % of `N`
(`test_block_starts_in_valid_range` and
`test_descriptive_only_via_block_length_at_cap`) wrap the call in
`warnings.catch_warnings()` and explicitly ignore `UserWarning`.
The warning behaviour itself is verified separately by
`test_block_ratio_warning_emitted`.

### Decision 4 — `B = N_BOOTSTRAP_RESAMPLES = 10,000` per pre-reg

Locked at pre-reg Appendix A row "Permutation count" (`B = 10,000`).
Production runs use the default; tests use small `n_resamples`
(200) for speed. One end-to-end determinism test could exercise
`B = 10,000` but practically `B = 200` already verifies the same
byte-identical-rerun invariant in seconds rather than minutes;
the full-`B` smoke is left to the chunk-6 production run on the
real archive.

Seeding: parent `np.random.SeedSequence(RNG_SEED)` spawns one
child per resample (chunk-3 precedent). Adding resamples does
not perturb seeds of existing ones, preserving the "same
resample index always gets the same block draws" invariant
across `B`-grid sweeps if a future chunk ever needs that.

### Decision 5 — Phipson & Smyth (2010) p-value correction

`p = (1 + #{count_perm ≥ count_obs}) / (B + 1)`. Right-tailed
because the alternative is enrichment (more overlap than null).
The `+1` in numerator and denominator is the Phipson & Smyth
correction that makes the p-value a valid empirical-CDF estimator
under the null; the minimum achievable value is `1 / (B + 1)`,
not `0`. Pinned by `test_extreme_observed_returns_minimum_p`.

### Decision 6 — decision rule: AND of two conditions

`enriched` iff `p < 0.01` AND `precision_multiplier ≥ 10`. The
0.01 and 10 are pre-reg-locked thresholds, surfaced as the public
constants `BOOTSTRAP_P_THRESHOLD = 0.01` and
`PRECISION_MULTIPLIER_THRESHOLD = 10.0` so the §6.6 decision rule
is auditable from the call site without re-reading the
pre-registration.

### Decision 7 — five-zone verdict taxonomy

The decision logic produces five named outcomes:

| Zone                          | Condition                                         | Note                                    |
|-------------------------------|---------------------------------------------------|-----------------------------------------|
| `enriched`                    | `p < 0.01` AND `precision_multiplier ≥ 10`        | §6.6 success                            |
| `not_enriched_low_precision`  | `p < 0.01` AND `precision_multiplier < 10`        | Statistically detectable but below practical-significance bar |
| `not_enriched_low_p`          | `p ≥ 0.01` (regardless of precision)              | Bootstrap null isn't rejected           |
| `descriptive_only`            | `block_length_seconds ≥ 23 h`                     | §10 contingency — overrides p and precision |
| `calibration_pending`         | (raises `CalibrationPendingError`)                 | Never returned in an `EnrichmentVerdict` |

`not_enriched_low_precision` is the load-bearing zone that the
two-condition AND distinguishes from `not_enriched_low_p`. A
reviewer asking "what does Phase 4 report when the bootstrap
rejects but the precision multiplier doesn't?" reads this row:
the statistical evidence is there, but the effect size is below
the pre-reg-mandated practical-significance bar.

`descriptive_only` precedence: if the block length is at or
beyond the §9.3 24-hour cap (using a 23-hour threshold for
one-hour slack), the verdict is descriptive_only regardless of
the actual p-value or precision. The p-value is still computed
and reported in the verdict — the §10 contingency says "Phase 4
enrichment p-values are reported with an explicit calibration
caveat and are descriptive only" — the zone label *is* the
caveat.

`calibration_pending` is an exception, not a returned zone. It is
included in the :class:`VerdictZone` `Literal` for completeness
so a future routing layer (e.g. the chunk-6 runner that catches
the exception and writes a descriptive verdict) has a canonical
name to use.

### Decision 8 — block-length sourcing (Option B)

`compute_enrichment_verdict` accepts `block_length_seconds: int | None`
plus `config_path: Path | str | None`. Three branches:

1. **Explicit `block_length_seconds` argument**: use it, record
   `config_source = "explicit"` in `config_echo`. The
   production-defaults discipline (see `phase6_diagnostics.md`
   2026-05-14) says: don't do this in production; tests and
   supplementary analyses may.
2. **`block_length_seconds is None`, `config_path` resolves**:
   read from the YAML key `phase4.bootstrap.block_length_seconds`.
   Record `config_source = "config_file"` and the resolved
   `config_file` path in `config_echo`.
3. **Block length unavailable**: raise
   :class:`CalibrationPendingError` with a message pointing at
   the §9.3 runner.

The lock-in audit step compares `config_echo` against expected
defaults (per `phase6_diagnostics.md` 2026-05-14); any
non-`config_file` `config_source` in production is a flag.

### Decision 9 — verdict envelope reuses `_verdict`

`write_enrichment_verdict` is a thin wrapper around
`gcpsig.controls.runners._verdict.write_verdict` with
`control_id = "phase4_enrichment"`. The chunk-6 runner will call
this with appropriate paths and notes. Refuses overwrite unless
`allow_overwrite=True`; the existing schema-version, timestamp,
git-commit envelope contract from Phase 6 carries over.

Test injection: `write_enrichment_verdict` forwards
`timestamp` and `git_commit` parameters so test runs can produce
deterministic envelopes (otherwise the timestamp would defeat
byte-identical rerun assertions).

### Decision 10 — JSON-serialisable verdict

`EnrichmentVerdict` is a frozen dataclass embedding the
`EnrichmentObservation` from chunk 5a; both are flat enough for
`dataclasses.asdict` to expand cleanly. The `config_echo` dict
is JSON-friendly by construction (only `int`, `float`, `str`,
`None`). The envelope writer's `_json_sanitise` normalises any
NumPy scalars that sneak in (defensive only — none should).

### Composition vs inheritance: `EnrichmentVerdict` has-an `EnrichmentObservation`

`EnrichmentVerdict` *composes* `EnrichmentObservation` as a field
(`observation: EnrichmentObservation`) rather than inheriting.
Frozen dataclass inheritance is supported but introduces field-
ordering constraints (subclass fields must follow superclass
fields, defaults must propagate cleanly), and the natural
reading at the call site is "give me the observation, plus
inferential layer on top" — composition matches that intent
without the inheritance footguns.

### Audit table grows to twelve constants

| Constant                          | Module                        | Pre-reg lock                                |
|-----------------------------------|-------------------------------|---------------------------------------------|
| `ZERO_TOLERANCE`                  | `anomaly.variance_norm`       | Shao 2023 Algorithm 1 step 3(a)             |
| `SUBSPACE_THRESHOLD`              | `anomaly.variance_norm`       | Shao 2023 §5.1.2 (numerical default)        |
| `SVD_RCOND_FACTOR`                | `anomaly.variance_norm`       | numpy `pinv` default                        |
| `K_NEIGHBORS`                     | `anomaly.score`               | Appendix A row "Anomaly scan k-NN" (50)     |
| `WINDOW_SECONDS`                  | `anomaly.scan`                | Appendix A row "Anomaly scan window" (900)  |
| `STRIDE_SECONDS`                  | `anomaly.scan`                | Appendix A row "Anomaly scan stride" (300)  |
| `HOLDOUT_FRACTION`                | `anomaly.scan`                | §6.6 "10 % of windows sampled uniformly"    |
| `TOP_K_WINDOWS`                   | `anomaly.enrichment`          | Appendix A row "Enrichment top-k" (500)     |
| `N_BOOTSTRAP_RESAMPLES` (NEW)     | `anomaly.enrichment`          | Appendix A "Permutation count" (10,000)     |
| `BOOTSTRAP_P_THRESHOLD` (NEW)     | `anomaly.enrichment`          | §6.6 decision rule (0.01)                   |
| `PRECISION_MULTIPLIER_THRESHOLD` (NEW) | `anomaly.enrichment`     | Appendix A "Enrichment precision multiplier" (10×) |
| `BLOCK_LENGTH_CAP_SECONDS` (NEW)  | `anomaly.enrichment`          | §10 contingency boundary (23 h, 1 h slack below §9.3's 24 h cap) |

The chunk-6 runner echoes all twelve in the lock-in audit
`config_echo`. The runner-kwarg discipline applies: production
runs use defaults; any non-default value shows up in
`config_echo` and the lock-in audit catches it.

### Bootstrap performance and vectorisation

Per-resample inner loop is vectorised end-to-end:

- Block-index expansion: `np.repeat(starts, L) + np.tile(arange(L), n_blocks)`
- Top-`k`: `np.argpartition` in O(N), unsorted within the top-`k`
- Overlap count: precomputed `(n_events, n_windows)` bool mask;
  per-resample reduction is `(event_masks & top_k_mask).any(axis=1).sum()`

The dominant cost is the `O(n_events × n_windows)` bool reduction
per resample. On the 6-day synthetic fixture (~1700 windows,
~2 events) the per-resample cost is sub-millisecond; `B = 10,000`
runs in seconds. Production scale (~5.3 M windows, ~500 events)
would be `O(500 × 5.3M) = 2.6 × 10⁹` ops per resample; at numpy
speeds (~1 ns/op vectorised) that's ~3 s/resample × 10,000 = 30,000 s
= 8 hours. **This is a performance concern for the chunk-6
real-archive run**, surfaced here for the runner chunk to
address. The natural fix is to chunk the resamples and parallelise
across cores (numpy releases the GIL for the bulk ops), or to
exploit the fact that `event_masks` is sparse (most rows have
few `True` entries) and use sparse-bool reductions. Both are
chunk-6 concerns; chunk 5b's primitives are correct and
test-passing at production scale of the synthetic fixture.

### Forward-link to chunk 6

Chunk 6 will:

1. Write a Phase 6 sibling runner under
   `src/gcpsig/controls/runners/` (e.g. `phase4_enrichment.py`)
   that loads the chunk-3 scan output, builds the chunk-5a
   `Sequence[EventWindow]` via `from_event_registry`, and calls
   `compute_enrichment_verdict`.
2. Write the verdict file via `write_enrichment_verdict` with the
   `synthetic_stand_in: true/false` discipline established by
   `run_shuffled_event_control` (per `phase6_diagnostics.md`
   2026-05-14).
3. Add the chunk-6 verdict to the lock-in audit step alongside
   the existing four Phase 6 verdicts.
4. Address the production-scale bootstrap performance concern
   noted above, either via parallelism or via a sparse-bool
   reduction.

## 2026-05-16 — Chunk 6: Phase 6 sibling runner for the §6.6 anomaly scan

### Scope of this chunk — and Phase 4's closing status

The Phase 6 sibling runner that wires chunks 1–5b into a single
end-to-end pipeline producing a verdict file with the established
envelope shape (`gcpsig.controls.runners._verdict`), the
`synthetic_stand_in` discipline, the twelve-constant `config_echo`
audit table, and lock-in audit integration.

**With chunk 6 landed, Phase 4 is feature-complete.** The remaining
items in this project's overall plan are §9.1 / §9.2 / §9.3
calibration runs on the tuning set, OSF lock-in, main / replication
confirmatory analyses, Phase 5 cross-egg network analysis, and the
final paper. None of these are blockers for declaring Phase 4 the
library complete; real-archive runs are gated only on the GCP
archive returning.

Files touched:

- `src/gcpsig/controls/runners/phase4_anomaly_scan.py` (new):
  `run_phase4_anomaly_scan`, `Phase4AnomalyScanResult`,
  `write_phase4_anomaly_scan_verdict`, `CONTROL_ID`,
  `VERDICT_ZONE_SEVERITY`, the six `_DEFAULT_*` constants
  (production defaults), and the six `_*` audit-table constants
  (twelve-constant `config_echo`).
- `src/gcpsig/controls/runners/aggregator.py`: added
  `PHASE4_ANOMALY_SCAN_CONTROL_ID` (hardcoded literal to break the
  circular import — see "Circular-import resolution" below); added
  it to `KNOWN_CONTROL_IDS`; extended `_audit_synthetic_stand_in`
  to also gate Phase 4; new `_audit_phase4_anomaly_scan` mapping
  `descriptive_only → BLOCKING` and `not_enriched_low_precision →
  WARNING` into the aggregator's findings list.
- `src/gcpsig/controls/runners/__init__.py`: re-exports
  `Phase4AnomalyScanResult`, `run_phase4_anomaly_scan`,
  `write_phase4_anomaly_scan_verdict`.
- `tests/controls/runners/test_phase4_anomaly_scan.py` (new):
  end-to-end synthetic runner, §9.3 provenance recording, missing /
  wrong-control_id / `passed=False` refusal paths, synthetic-stand-in
  flow, refuse-overwrite, twelve-constant audit, production-defaults
  discipline, determinism, severity-tier mapping, aggregator
  integration (descriptive_only → BLOCKING, low-precision → WARNING,
  enriched → no finding, stand-in REFUSAL), and the
  `test_real_archive_phase4_runner` xfail integration test (the
  fifth xfailed test on `main`).

### Decision 1 — single runner, single entry point

`run_phase4_anomaly_scan(...)` returns a `Phase4AnomalyScanResult`.
Mirrors `block_length.calibrate_block_length` / `uniformity.run_*`
/ `power_sweep.run_power_sweep` / `xor_ablation.run_xor_ablation`.
No new pattern.

### Decision 2 — no production-scale optimisation in chunk 6

The runner wires chunks 1–5b as-is. The 8-hour single-process
real-archive bootstrap ballpark surfaced in the chunk-5b
diagnostics is acknowledged here but not addressed. Production-scale
work — parallelism (multiprocessing or `joblib`), sparse-mask
reductions, batching the resamples — is a separate future chunk
informed by real-archive measurements once the GCP archive returns.

### Decision 3 — synthetic_stand_in is a runner kwarg, no default

`synthetic_stand_in: bool` is the only runner kwarg without a
default. Production calls must pass `False`. The value flows
through to both the top-level `Phase4AnomalyScanResult.synthetic_stand_in`
field and the `config_echo["synthetic_stand_in"]` key (the latter
is what the lock-in aggregator's `_audit_synthetic_stand_in` reads).
The aggregator refuses to lock until a Phase 4 verdict with
`synthetic_stand_in=False` exists, mirroring the existing §6.8.2
behaviour.

### Decision 4 — §9.3 verdict provenance, not raw integer

`block_length_calibration_path: Path` is required. Chunk 5b's
`compute_enrichment_verdict` accepted either a raw integer
`block_length_seconds` or a YAML config-file path; chunk 6 demands a
full verdict file with the §9.3 envelope (`control_id="§9.3"`,
`result.passed=True`, `git_commit`, `timestamp`).

Why the stricter interface: chunk 6's output is the lock-in
artefact. The input chain for a lock-in artefact needs to be
**auditable**. A raw integer block length carries no provenance;
the `_load_block_length_calibration` validator refuses to proceed
unless the verdict envelope is structurally correct, has the right
`control_id`, has `passed=True`, and surfaces a positive integer
`block_length_seconds`. The provenance dict it returns
(`{control_id, timestamp, git_commit, verdict_path,
block_length_seconds, autocorrelation_at_block, max_lag_evaluated,
series_length, passed}`) is recorded verbatim in the chunk-6
result so a reviewer auditing the verdict can re-trace the §9.3
runner's git commit without external context.

### Decision 5 — verdict envelope reuses `_verdict.write_verdict`

`write_phase4_anomaly_scan_verdict` is a thin wrapper around
`_verdict.write_verdict` with `control_id = "phase4_anomaly_scan"`.
Result body is `dataclasses.asdict(Phase4AnomalyScanResult)`, which
expands the composed `EnrichmentVerdict` and `EnrichmentObservation`
verbatim. JSON-serialisation handled by the envelope writer's
`_json_sanitise`; the runner contributes no NumPy types into the
result dict.

### Decision 6 — twelve-constant `config_echo`

`config_echo` records every consumed runner kwarg plus the twelve
pre-reg-locked constants from chunks 1–5b under their audit-table
names:

| Echo key                          | Canonical source                  |
|-----------------------------------|-----------------------------------|
| `zero_tolerance`                  | `gcpsig.anomaly.ZERO_TOLERANCE`            |
| `subspace_threshold`              | `gcpsig.anomaly.SUBSPACE_THRESHOLD`        |
| `svd_rcond_factor`                | `gcpsig.anomaly.SVD_RCOND_FACTOR`          |
| `k_neighbors`                     | `gcpsig.anomaly.K_NEIGHBORS`               |
| `window_seconds`                  | `gcpsig.anomaly.WINDOW_SECONDS`            |
| `stride_seconds`                  | `gcpsig.anomaly.STRIDE_SECONDS`            |
| `holdout_fraction`                | `gcpsig.anomaly.HOLDOUT_FRACTION`          |
| `top_k`                           | `gcpsig.anomaly.TOP_K_WINDOWS`             |
| `n_bootstrap_resamples`           | `gcpsig.anomaly.N_BOOTSTRAP_RESAMPLES`     |
| `bootstrap_p_threshold`           | `gcpsig.anomaly.BOOTSTRAP_P_THRESHOLD`     |
| `precision_multiplier_threshold`  | `gcpsig.anomaly.PRECISION_MULTIPLIER_THRESHOLD` |
| `block_length_cap_seconds`        | `gcpsig.anomaly.BLOCK_LENGTH_CAP_SECONDS`  |

The lock-in audit walks `config_echo` and refuses to lock if any
value differs from the runner's hardcoded defaults without a
`docs/amendments.md` entry. Adding the Phase 4 entries to
`PREREGISTERED_DEFAULTS` in the aggregator is queued as a small
follow-up; the current chunk-6 aggregator integration verifies the
synthetic-stand-in gate and the severity-tier mapping but does
not yet do the per-constant cross-check.

### Decision 7 — orchestrates chunks 1–5b in order, no new business logic

`fit_holdout_scorer` → `run_scan` → `run_rank`-via-`compute_enrichment_verdict`
→ verdict construction. The runner is composition only.

### Decision 8 — severity tagging via the lock-in aggregator

Per-zone mapping (see `VERDICT_ZONE_SEVERITY` in the runner module):

- **`enriched`** → no severity (the §6.6 success case).
- **`not_enriched_low_p`** → no severity (clean negative; the
  bootstrap null was not rejected).
- **`not_enriched_low_precision`** → `WARNING` (statistically
  detectable but below the pre-reg precision bar). The aggregator
  emits a WARNING-prefixed finding via `_audit_phase4_anomaly_scan`.
- **`descriptive_only`** → `BLOCKING`. Per pre-reg §10's "Phase 4
  block bootstrap fails calibration" contingency: the block length
  is at or beyond the §9.3 cap (with the 1-hour slack, `≥ 23 h`),
  so the bootstrap p-value is reported descriptively only and
  Phase 4 cannot lock.
- **`calibration_pending`** → `REFUSAL`. Never reaches the
  aggregator: the runner's `_load_block_length_calibration` raises
  `CalibrationPendingError` before constructing the verdict. The
  REFUSAL surfaces upstream as an uncaught exception in the
  pipeline-orchestrating CLI / runner harness, not as an
  aggregator finding.

### Decision 9 — refuse-overwrite discipline propagated

`write_phase4_anomaly_scan_verdict` forwards `allow_overwrite` to
`_verdict.write_verdict`. Production runs against the real archive
must use the default `allow_overwrite=False`; the verdict file is a
lock-in artefact and any deliberate re-run is visible in the
verdict file's git diff. Test `test_second_write_refuses` pins this.

### Decision 10 — two integration tests, one xfailed

- `TestEndToEndSynthetic` runs against a tiny `PseudoArchiveEmitter`
  pseudo-archive with `synthetic_stand_in=True`; verifies the
  verdict structure, envelope, and config_echo.
- `test_real_archive_phase4_runner` runs against the real archive
  (currently down), passes `synthetic_stand_in=False`, currently
  `@pytest.mark.xfail` — joins the four existing xfails, bringing
  the total to **five xfailed tests on `main`**. Switches to xpass
  when the archive is restored and a cleaned-parquet subset is
  materialised under `data/processed/`.

### Circular-import resolution

A subtle structural problem surfaced during chunk 6. The import
trace at module load for a test importing `gcpsig.anomaly`:

```
gcpsig.anomaly.__init__
  → gcpsig.anomaly.enrichment              (step 3 — start loading)
    → gcpsig.controls.runners._verdict     (chunk-5b backward dep)
      → gcpsig.controls.__init__
        → gcpsig.controls.runners.__init__
          → gcpsig.controls.runners.aggregator
            → gcpsig.controls.runners.phase4_anomaly_scan
              → gcpsig.anomaly.enrichment  (step 3 still mid-load — ImportError)
```

Resolution: keep the chunks 1–5b symbols in
`phase4_anomaly_scan.py` under `TYPE_CHECKING` (for static-typing)
and as **runtime imports inside function bodies** (for execution).
Constants (`TOP_K_WINDOWS`, `WINDOW_SECONDS`, `BLOCK_LENGTH_CAP_SECONDS`,
…) are hardcoded at module top under `_DEFAULT_*` / `_*` names,
with each line carrying a comment naming the canonical source in
chunks 1–5b. A `TestProductionDefaults` test pins each redeclared
constant against its canonical source so silent drift surfaces as
a test failure.

The `PHASE4_ANOMALY_SCAN_CONTROL_ID` constant is similarly
hardcoded in the aggregator (originally imported from the runner)
with the same drift-pin test
(`test_aggregator_and_runner_control_id_in_sync`).

This is the minimal-surgery fix. The bigger structural option —
moving `_verdict.py` out of `controls/runners/` to a parent package
to avoid the runners-package init being triggered by
`gcpsig.anomaly.enrichment.py`'s import — would touch every
existing runner's imports and was deemed disproportionate to the
benefit.

Reconsider the structural alternative if a second phase hits the
same import cycle. At that point the cost–benefit shifts: the
structural fix would touch two runners' worth of code rather than
every existing runner, and would eliminate two sets of constant
duplication (Phase 4's audit-table constants + ``CONTROL_ID``)
rather than one. Phase 5 is the natural place to re-evaluate.

### Performance note (production-scale, not addressed here)

The bootstrap inner loop is vectorised at the per-resample level
(`np.argpartition` + bool-mask reduction). At synthetic-fixture
scale (~1500 windows × few events) `B = 10,000` runs in seconds.
At main-set scale (~5.3M windows × ~500 events) the same code
extrapolates to roughly 8 hours single-process. Three plausible
paths to address this, listed in order of expected complexity:

1. **Resample-level multiprocessing** — `joblib.Parallel(n_jobs=-1)`
   over the resample loop. NumPy releases the GIL on the bulk ops,
   so a 4–8× speedup on commodity laptops is realistic. The
   per-resample state (top-k mask + event masks) is cheap to
   share via shared-memory NumPy arrays. Lowest disruption.
2. **Sparse-bool reductions** — most archive windows overlap few
   events; the `(n_events, n_windows)` boolean mask is sparse.
   `scipy.sparse.csr_matrix.dot(top_k_mask)` would compute the
   per-resample overlap count in O(nnz) rather than
   O(n_events × n_windows). Adds a scipy dependency to the
   anomaly path; modest disruption.
3. **GPU-accelerated argpartition** — `cupy.argpartition` over
   the resample-stacked score matrix. Requires the CUDA pipeline
   the rest of the project deliberately avoids; out of scope unless
   the project's compute model changes.

All three are queued as candidates for a separate future chunk
informed by real-archive measurements once the GCP archive
returns. Chunk 6 itself does not address production scale.

### Phase 4 closing status

The pipeline runs end-to-end against the synthetic pseudo-archive,
produces a structurally valid verdict, and integrates with the
lock-in audit aggregator. The five Phase 4 chunks plus the chunk-6
runner total roughly **8.6k lines** across `src/gcpsig/anomaly/`,
`src/gcpsig/controls/runners/`, and the corresponding test trees;
the twelve-constant audit table is the lock-in artefact for the
library's locked configuration; the structural blinding boundary
is enforced by a CI test that walks the import graph transitively.

Real-archive runs remain gated on GCP archive restoration. The
project-overall remaining items, recorded for completeness:

- §9.1 / §9.2 / §9.3 calibration runs on the tuning set.
- OSF lock-in (`docs/pre_registration.md`'s "lock-in clause"
  procedure).
- Phase 4 main / replication confirmatory runs.
- Phase 5 cross-egg network correlation.
- Final paper.

None of these are Phase 4 blockers. Phase 4 is library-complete.

### 2026-05-16 follow-up — `_NOT_YET_IMPLEMENTABLE_OUTCOMES` cleanup landed

> **Correction note (2026-07-08).** This entry predates the 12-outcome §7.4
> renumber (aggregator re-derivation 2026-06-14): the outcome it calls
> **Outcome 6 (Event-independent anomaly structure)** is **Outcome 5** in the
> canonical §7.4, and the live aggregator names, dependency wiring, and the
> test named below were correspondingly renamed (the reachability test is now
> `test_outcome_5_reachable_with_phase4_enriched_verdict`). The historical
> text is left as written to preserve the record of what was believed under
> the then-current (8-outcome) schema. In canonical §7.4, **Outcome 6** is the
> Phase-5 "Aggregate deviation without coordination," unrelated to Phase 4.

The chunk-6 entry above flagged that
`gcpsig.controls.runners.aggregator._NOT_YET_IMPLEMENTABLE_OUTCOMES`
still listed Outcome 6 (Event-independent anomaly structure) as
unreachable, even though Outcome 6 depends only on Phase 4 and
Phase 4 is now library-complete. This follow-up closes that flag.

**What changed.** Outcome 6 transitioned out of
`_NOT_YET_IMPLEMENTABLE_OUTCOMES`; Outcome 1's reason list lost the
"Phase 4 not yet implemented" line (only the "Phase 5 not yet
implemented" line remains). Outcomes 7 (depends on Phase 5) and 8
(depends on the post-hoc instrumental-confound diagnostics) stay
in the set. The aggregator's module docstring was updated to
reflect the new state.

**Test-suite ripples.** Three existing tests touched, two new
tests added:

- `TestAggregateVerdictsCleanRun::test_lock_in_permitted` — warning
  count dropped from 4 to 3; iteration over demoted outcomes is now
  `(1, 7, 8)`.
- Renamed `test_phase_4_and_5_outcomes_marked_unreachable` →
  `test_phase_5_and_post_hoc_outcomes_marked_unreachable`; iteration
  is now `(1, 7, 8)`.
- `test_implementable_outcomes_all_reachable` — added Outcome 6 to
  the reachable enumeration `(2, 3, 4, 5, 6)`.
- New `test_outcome_6_not_in_unimplementable_set` — direct constant
  assertion that pins the substantive change; also pins Outcome 1's
  reason-list shape.
- New `test_outcome_6_reachable_with_phase4_enriched_verdict` —
  behavioural complement; constructs a synthetic Phase 4 enriched
  verdict and asserts the aggregator does not flag Outcome 6 as
  unreachable.

**Forward-link to Phase 5.** Once Phase 5 (cross-egg network
correlation) lands, Outcomes 1 and 7 transition out in a similar
cleanup chunk. Outcome 8's "Apparent signal traced to instrumental
confounds" stays gated on the post-hoc instrumental-confound
diagnostics infrastructure, which is a still-later effort.

## 2026-07-08 — Phase-4 enrichment controls, §9.3 sup-window rule, diurnality diagnostic

Design record for the Phase-4 enrichment-calibration chunk (amendment
`docs/amendments.md` 2026-07-08). The review found the enrichment step has
**neither** a Type-I control (no null path through scan → rank → enrichment)
**nor** a positive-detection control (no planted-injection power), so an
enrichment null was uninterpretable — could-not-detect vs did-not-occur, the
defect generator (v) closed for Phase 5. This chunk closes it. **Commit split:**
commit A = the amendment + this entry + the outcome-numbering correction;
commit B = the code (sup-window rule, the control runner, the aggregator
marker) and its tests. Everything is **anchor-independent** — power *curves*
are recorded, nothing is gated on a "GCP-scale" magnitude — and no
real-archive/pseudorandom analysis runs (the pseudorandom wiring stays owed).

### Outcome-numbering correction (commit A)

A stale **8-outcome-schema** numbering survived in the Phase-4 prose: it called
**event-independent anomaly structure "Outcome 6."** Under the canonical
12-outcome §7.4 that outcome is **Outcome 5**; **Outcome 6** is the *Phase-5*
"aggregate deviation without coordination." The live aggregator (`_OUTCOME_NAMES`,
the dependency wiring, and the reachability test) was already correct — it was
re-derived to the 12-outcome schema on 2026-06-14 — so this was a docstring/prose
defect, **but a load-bearing one**: `enrichment.py`'s own module docstring said
"Outcome-6 verdict," exactly the kind of stale canonical-looking text that
mis-seeds a later reader (it did — a review prompt inherited "{1,3,5,6}" and
"the Outcome-6 route" from conversation memory contaminated by this prose).
Corrected in place: `anomaly/enrichment.py`, `anomaly/__init__.py`,
`anomaly/variance_norm.py`, and the live `phase4_diagnostics.md` refs (§7.4 →
Outcome 5). The 2026-05-16 historical-log entry is left as written under a dated
**correction note** — rewriting dated history to look consistent would falsify
provenance. **Lesson (for the survivor-grep discipline):** a *schema* renumber
owes the same grep-for-survivors an in-place *rename* owes; the 2026-06-14
renumber updated the code but not the prose, and this is that debt surfacing.

While correcting the number at `phase4_diagnostics.md` step 4 of the chunk-5b
recipe, an **inverted logic clause** was also fixed: it read *"event-independent
anomaly structure iff Phase 4 enrichment is significant"*, which contradicts
both canonical Outcome 5 ("periods that do **not** enrich for events") and its
own sibling sentence upstream. Corrected to "enrichment is **not** significant;
a significant enrichment feeds Outcome 1 / 3."

### §9.3 — first-crossing → sup-window block length

`autocorrelation_block_length` selected the **first** lag with |ACF| < 0.1. That
is blind to an ACF that dips below 0.1 at short lag and **re-rises** near 24 h —
the signature of diurnal periodicity — for which first-crossing picks a short
block the moving-block bootstrap then uses to *destroy* the diurnal dependence
(anti-conservative null). Amended to the **sup-window** rule: smallest L with
`sup_{L ≤ k ≤ cap} |ACF(k)| < 0.1` ≡ `(largest lag ≤ cap with |ACF| ≥ 0.1) + 1`,
else 1. Monotone from the right, so well defined; **coincides** with first-crossing
for a monotonically decaying ACF; cap and the 23-h descriptive-only downgrade
unchanged. A diurnal 24-h re-rise now drives L to the cap → descriptive-only (the
honest outcome — no short block reproduces diurnal dependence). Pinned by a
**periodicity-present** test (dip-then-re-rise ACF: old rule short, new rule not).

**Owed fix flagged, not folded (out of scope here).** The primitive treats the
array **index** as the lag unit — `max_lag = min(max_lag_seconds, n − 1)`
(`calibration_utils.py:311`) — but the anomaly-score series is **per-stride**
(300 s; `scan.py` `STRIDE_SECONDS = 300`), so lag *k* is *300k* seconds, not *k*.
`compute_enrichment_verdict` then does `block_length_windows =
block_length_seconds // stride_seconds` (`enrichment.py:993`), dividing the
§9.3-returned value (labelled "seconds" but actually a stride-unit lag count) by
the stride **again** — a double-conversion, and "24 h" (86 400) is compared
against a lag *count*, not seconds. This is **orthogonal** to first-crossing vs
sup-window; the sup-window change is implemented in the existing lag-unit
convention. The real-series wiring must express the cap and the returned block
length in the score series' true sampling unit (feed a max-lag in strides,
interpret the return as strides — or make the series per-second). Recorded here
as an owed fix; not touched in this commit, to keep the amendment and its test
about the rule change alone.

### Positive control — two generators, one placement difference

Generator-(ii)-shaped windows are planted into null differing **only in
placement**. **gen(1) event-aligned** (event-calendar times) → scan finds AND
enrichment detects. **gen(2) event-independent** (random non-event times) → scan
finds, enrichment **null** — the load-bearing arm (it proves the enrichment step
measures event-*alignment*, not anomaly presence, licensing a real null as
Outcome 5 rather than a power failure). The mapping is the {O1-conjunct / O3 /
O5} analogue of the {1, 6, 8} triad generator (v) completed: gen(1) validates
Outcome 1's "Phase 4 enrichment significant" conjunct (and makes Outcome 3's
"fails Phase 4 enrichment" arm interpretable — it has no outcome of its own);
gen(2) → Outcome 5.

- **Scan-recall equality (required reported metric).** Recall of the injected
  windows into top-k for gen(1) ≈ gen(2). The scan is label-blind, so equal
  recall **localises the entire discrimination in the enrichment step** — it
  makes the localisation a checked fact, not an assumption. (The Translation-A
  0.82-vs-0.83 pattern is the reference.)
- **ToD-matched gen(2) arm (two-way diagnostic).** Same windows at non-event
  times drawn from the event calendar's **time-of-day distribution**. Under the
  **plain** block-bootstrap null it may spuriously enrich (exposing the diurnal
  confound from a second direction, corroborating the diagnostic below); under
  the **ToD-preserving** null it returns to null (demonstrating the cure). Same
  machinery, different placement sampler.
- Yields **power-vs-magnitude** and **power-vs-k** curves (the latter the
  empirical operating point behind k = 500).

### Type-I (null-path) control and the diurnality diagnostic

**Null-path:** synthetic null RNG through the full scan → rank → enrichment path
against the real event calendar → enrichment p ~Uniform[0,1], Type-I ≤ nominal
0.01. Two arms: null-substrate + real events; and structured synthetic scores +
**ToD-preserving date-permuted** events — the §6.8.2 construction (the date
permutes, the window's clock-hour is intrinsic, so time-of-day is preserved by
construction) extended through Phase 4.

**Diurnality diagnostic:** measure the score series' ACF / diurnal structure on a
null with **diurnal network composition**; a positive finding **promotes the
ToD-preserving enrichment null to primary** (§6.6, conditional rule pre-committed
in the amendment — locked before the measurement; the Stage-B diagnostic selects
the branch). Which null is primary is a reported result.

### Aggregator owed marker

`_OUTCOMES_MISSING_PHASE4_CONTROL = {1, 3, 5}` — an **open** debt (non-empty,
unlike the *closed* Phase-5 frozensets), the outcomes that consume the Phase-4
enrichment verdict. A `_warning_entries_for_phase4_control` mirrors the
generator-(v) `_warning_entries_for_outcome8_power_control`: verdict absent →
WARNING "not run"; present but Type-I *or* the gen(2)-null/gen(1)-detect
discrimination failed → WARNING "reported finding"; both pass → cleared. The
pseudorandom-wiring debt stays machine-enforced via `_audit_synthetic_stand_in`
(REFUSAL until `synthetic_stand_in = False`). **Outcome 6 is never referenced**
(it is Phase-5) — pinned by a constant-assertion test.

### Constants — principles stated

- **k = 500** — registry-size-matched (≈ main-set event count, one top window
  per event) *and* corroborated by the power-vs-k curve. Principle + empirical
  operating point, not a post-hoc derivation.
- **10×** — practical-significance floor; the power-vs-magnitude curve shows
  where a real effect clears it.
- **0.01** — the one remaining **stated-not-derived** constant; its status is
  disclosed and its **measured FP rate from the null-path control** is reported
  against nominal 0.01 as a calibration check (not a re-derivation).

---

## 2026-08-14 — the scan's scoring kernel was ~1,900× its own estimate

**How this surfaced.** The HPC allocation audit carried Phase 4's kNN scoring at 213
core-hours across three rungs, labelled *"derived from a FLOP count rather than a run"* —
the one line in the Study-1 budget flagged as never having been measured. Measuring it
gave **135,335 core-hours for a single pass**.

**Why the estimate was wrong.** It counted `n·m` flops per query. `score_query` actually
computes

```
Z = state.centred_corpus - centred_query   # (n, m)
W = Z @ V                                  # n·m·k
Z_proj = W @ V.T                           # n·k·m
```

— `2·n·m·k` per query. The omitted factor is the rank `k ≈ 1364`, which is where the
1,900× lives. At the production corpus that is 91.9 s to score **one** window, against
5.3 M windows.

**The fix is the same defect this project has now found four times.** `Z = C − q`, so
`W = (C−q)@V = C@V − q@V`: the `C@V` half is the same matrix for every query in the scan.
Hoisted into `fit_variance_norm` as `corpus_projection`, alongside `corpus_sq_norms` and
`corpus_perp_sq_norms`. Per-query cost becomes `O(n·m + n·k)`.

| | per query at n_corpus = 530,000 | one scoring pass |
|---|---|---|
| as written | 91.93 s | 135,335 core-hr |
| hoisted | **3.70 s** | **5,449 core-hr** |

**25×.** Memory doubles — `corpus_projection` is a second 5.8 GB beside the centred corpus
at archive scale — which is the trade and is disclosed in `optimization_ledger.md` row 16.

### The bug the change introduced, and what caught it

Computing `‖C−q‖²` from the identity `‖C‖² − 2C·q + ‖q‖²` cancels catastrophically when the
query sits **on** a corpus point: a true ~0 becomes ~`sqrt(eps·‖C‖²)`, which trips the
out-of-subspace test and returns `+inf` where the answer is `0`. That is precisely the
regime the zero branch exists to catch.

It was caught by `TestZeroBranch::test_within_tolerance_of_corpus_point_returns_zero` —
**an existing test, not the adversarial fixture written for this change.** That fixture
made the *corpus* near-duplicate and swept queries offset by 0.3, so it never placed a
query near-coincident with a point and reported "0 branch flips" across three regimes. The
lesson is specific and worth keeping: *an adversarial fixture has to be adversarial in the
dimension the failure lives in*, and here that was the query, not the corpus.

Mitigated by an exact recomputation for rows below a cancellation floor. The suspect set is
the query's near-neighbours, so the `(n_suspect, m)` temporary costs nothing.

### What this does not fix

`score_batch` still loops in Python over queries, and its docstring defers batching to
*"chunk 3's scan driver"* — but `run_scan` loops `for t in starts:` and there is **no
chunking constant anywhere in `scan.py`**. That batching was never built. It would turn
5.3 M BLAS-2 calls into chunked BLAS-3, and is the obvious next step; the remaining 3.70 s
per query is memory-bandwidth-bound on `(n, k)` temporaries, so the headroom is real.

**Budget consequence.** Phase 4's line moves from 253 to ~16,400 core-hours for three
rungs — larger than the whole Study-1 bucket was. The allocation request needs re-cutting.

**Related.** `docs/optimization_ledger.md` row 16; rows 13–15 for the three earlier
instances of the same pattern in Study 2's sweep.

## 2026-08-28 — the scan's window count was inherited, not derived; re-measured on Atlas

**Why this was opened.** The HPC allocation carried Phase 4 at 5,449 core-hr/pass — 40 % of
the whole request, and the justification for a re-run reserve of equal size. That figure is
`5.3 M queries × 3.70 s/query at n_corpus = 530,000`. Tracing where 5.3 M came from found it
was never derived.

**The origin.** The chunk-1 memory note in this file (§ *Memory pressure at archive scale*,
2026-05) states that "a 10 % holdout of the 15-year main set at 900 s / 300 s stride is on
the order of **5 × 10⁵** windows". The arithmetic gives `(15 × 365.25 × 86400 − 900) / 300 + 1
= 1,577,878` windows, so the holdout is **157,788** — the note is **3.17× high**. That 5 × 10⁵
became `n_corpus = 530,000`, which at a 10 % holdout implies 5.3 M total windows, which set
the pass cost. §6.6 confirms the holdout rule ("10 % of windows sampled uniformly from the
main set") and the D2 limitation confirms the span (tuning set 1998–99 inside 1998–2015).

**Why the error compounds.** `score_query` is `O(n·m + n·k)`, so the per-query cost is linear
in corpus size. An over-counted window index therefore inflates the pass cost *twice* — more
queries, each of them more expensive.

### Measured — Atlas 993503 (parallel, `cnode-33-43-45`) and 993510 (serial, `cnode-33-43-49`)

Harness `scripts/hpc/bench/bench_phase4.py`; `~/gcpsig-env` (Python 3.11.15, numpy 2.4.6);
BLAS pinned to one thread; synthetic `N(0,1)` corpus at `d = 1364`.

| n | 993503 ms/query | ns/row | 993510 ms/query | ns/row |
|---|---|---|---|---|
| 10,000 | 36.9 | 3,686 | 129.4 | 12,936 |
| 40,000 | 300.1 | 7,502 | 518.4 | 12,959 |
| 80,000 | 656.7 | 8,209 | 1,008.2 | 12,602 |
| **157,788** (corrected) | **1,247.9** | 7,909 | **1,844.2** | 11,688 |
| 300,000 | 2,716.3 | 9,054 | — | — |
| **530,000** (assumed) | **4,820.2** | 9,095 | — | — |

**Pass cost: 5,449 → 547–808 core-hr** (`1,577,878 × 1.248–1.844 s`); three rungs
**16,347 → 1,641–2,425**. The allocation was re-cut on the conservative end.

### Three things the measurement caught that extrapolation would not

**The old per-query figure was itself wrong, in the other direction.** At n = 530,000 the
measured cost is **4.82 s/query**, not the 3.70 s the budget carried — 1.30× *low*. So the
two errors partly cancel: the naive correction (scale 3.70 s down by 3.36×) predicted an
11.3× saving; the measured saving is **6.7×**.

**Per-row cost is not constant.** It climbs 3,686 → 9,095 ns/row and plateaus above ~300k —
small corpora fit cache, large ones are memory-bandwidth-bound. Production n = 157,788 sits
**at the knee**. A linear extrapolation from either end would have been wrong.

**The two jobs disagree by 1.48× on identical code at identical n.** `cnode-33-43-49` is a
serial-queue node shared with up to 40 jobs per user; `cnode-33-43-45` was a 12-core parallel
allocation. For a bandwidth-bound kernel the queue *is* an experimental variable. Consequences
recorded elsewhere: `scripts/hpc/bench/sweep_scale.pbs` (which defaults to `-q serial`) now
carries the caveat, and the structure arm's 6.18 core-hr/config — same kernel shape, needs
~40 GB, so measurable only on a parallel node — is flagged in the allocation audit as the one
figure that may be optimistic for the same reason.

### What this does not establish

The corpus is synthetic `N(0,1)`, so its numerical rank is full (`k = 1364`). Real signature
features are correlated and plausibly lower-rank, which would make `corpus_projection` smaller
and scoring cheaper still — so these numbers are an upper bound on the production cost, in the
safe direction, but they are not a measurement of the production object. That needs the
archive.

## 2026-09-18 — the scan's feature spans exactly 44 dimensions, and the variance norm keeps all of them

All synthetic. Code: `scripts/study1_feature_span.py` (seed 2026091807); artifact
`results/feature_span_2026-09-18/span.json`. Local workstation, seconds.

**How this surfaced.** Setting up the Phase-4 power measurement (`scripts/study1_phase4_power_gcp_scale.py`,
Atlas job 1009265), a toy-scale fit of the production variance norm reported numerical rank **44
of 1,364**. The construction explains why, and this entry checks the explanation exactly rather than
trusting a 600-window fit.

### 1. Every coordinate is an exact polynomial of the sub-path's three steps

A τ_s = 3 sub-path has three one-second increments, and a signature word with *k* path letters is
homogeneous of degree *k* in them (`docs/phase6_diagnostics.md` 2026-09-18, third entry). So each of
the 1,364 coordinates at L = 5 should be a polynomial of degree ≤ 5 in three variables — at most 56
monomials. Fitted on 400 random sub-paths and checked on 400 **held-out** ones: maximum residual
**7.9 × 10⁻¹⁴**. Exact.

### 2. The span: 44 dimensions

Because every coordinate is homogeneous, the coefficient matrix is block-diagonal by degree, and the
span's dimension is the sum of the per-degree ranks:

| degree | monomials | rank |
|---|---|---|
| 1 | 3 | **3** |
| 2 | 6 | **6** |
| 3 | 10 | **10** |
| 4 | 15 | 14 |
| 5 | 21 | 11 |
| **total** | **55** | **44** |

The whole-matrix rank agrees (44), with a clean cut: the next singular value is exactly zero. So the
feature carries **every** moment of the three steps up to third order, all but one fourth-order
combination and about half of the fifth-order ones — and nothing else. A window's feature is the
average of these 44 statistics over its sub-paths.

### 3. The production fit keeps all 44 and drops only exact nulls

`fit_variance_norm` on window-level null features (its default truncation, `max(n, m) · eps` relative
to the largest singular value):

| corpus | numerical rank | smallest kept (relative) | largest dropped (relative) |
|---|---|---|---|
| 600 windows | 44 | 5.6 × 10⁻³ | 5.8 × 10⁻¹⁵ |
| 5,000 windows | 44 | 5.8 × 10⁻³ | 2.8 × 10⁻¹⁴ |

About twelve orders of magnitude separate what is kept from what is dropped: the truncation discards
nothing real and cannot be moved by the corpus size in the plausible range.

### What it bears on

- **What Phase 4 can see.** The scan is assumption-free *within* these 44 statistics — it compares
  windows on their sub-path averages with no choice among them — and sees nothing else of a window.
  Temporal structure longer than the sub-path moves none of their expected values, exactly as
  §7.8-A5 says of Test A; it can still reach a nearest-neighbour score through the window-to-window
  **spread** of the averages, the same route by which A5's RBF kernel is "not blind". Disclosed in
  §6.6 by `docs/amendments.md` 2026-09-18 (fourth entry).
- **The supervised tests share the span.** Test A's linear kernel on the 1,364 coordinates is a
  linear kernel on this same 44-dimensional space under a particular metric (φ-scaling reweights
  coordinates; it cannot add directions). Recorded here, not acted on: nothing in the supervised
  protocol claims more.
- **Cost.** The 2026-08-28 entry measured the scoring kernel on a full-rank synthetic corpus and
  called its figures an upper bound because real features were "plausibly lower-rank". They are rank
  44, so the `n·k` term of the per-query cost is ~31× smaller than benchmarked while the `n·m` term is
  unchanged — by the operation count, roughly half the recorded 547–808 core-hr per pass (derived,
  not measured; job 1009265's `seconds_per_query_median` measures it). Scoring directly in the 44
  span coordinates would remove the `n·m` term as well — offered and declined in
  `docs/optimization_ledger.md` (Declined), priced below any risk to exactness.

### What this does not establish

- **The production-size rank is pending.** Job 1009265 fits the variance norm on the production
  holdout size, 157,788 windows, and records its numerical rank in `meta.json`. Anything other than 44
  would be a finding of its own. *(Resolved 2026-09-19: 44 at 157,788 — see that day's entry.)*
- **Real archive features** are the same polynomials of real steps, so the span is a property of the
  construction and holds there too; the variance-norm spectrum inside it will differ.

## 2026-09-19 — Phase-4 enrichment power at GCP scale: none under the adopted criterion, and the precision bar that could not bind

Atlas job **1009265** (parallel, `cnode-33-43-25`, 12 cores; started 2026-09-18T23:33:05+08, exit 0 at
23:55:59; peak RSS 10.2 GB). Clone `~/gcpsig-p4power` at `f97d759`, `src/` and the script
byte-identical to `2c8800e` — the plan committed in `4a1789f`, with only the score stage's import
placement changed (the Atlas venv lacks PyYAML). Seed 2026091806. Artifacts:
`results/phase4_power_2026-09-18/{scores.npz, meta.json, analysis.json, analysis.hits.npz,
analysis.log}`. Code: `scripts/study1_phase4_power_gcp_scale.py` (`score` on Atlas, `analyse`
locally).

**Why it was run.** §7.4 Outcome 3's "fails Phase 4 enrichment" arm is in dispute
(`docs/amendments.md` 2026-09-18, third entry): is a robust rejection that Phase 4 does not enrich
*fragile*, or only *uncorroborated*? What it costs to read it either way depends on whether Phase 4
can detect a GCP-scale effect at all, and that had never been measured — the §6.8.5 control injects
into the anomaly score, not into RNG data, so its curves carry no physical scale. The project lead
asked for the measurement before deciding.

### What was measured

The production scorer — `fit_variance_norm` + `KNNAnomalyScorer`, k = 50 — fitted on **157,788**
null windows (the production holdout size), scoring 20,000 fresh null windows and 1,000 event
windows in each of 11 cells. Every window is a 900-s network z-series through the §5.1 feature, as
`scan._signature_for_window` builds it. 1× is a per-window z of Z₀ = 0.334 — the window-concentrated
anchor ρ_w; the field reading ξ₀ is below 1×.

- **Rank at production size: 44 of 1,364**, as the 2026-09-18 entry predicted exactly. Resolved.
- **Cost:** 0.415 s per query (median, 12 concurrent workers) — about 182 core-hr for a full
  1,577,878-window pass, against the 547–808 recorded on 2026-08-28 from a full-rank synthetic corpus.
  Better than the 2026-09-18 entry's operation-count estimate of "roughly half".

### 1. How far apart event and null windows are

| cell | score shift (null SD) | AUC P(event > null), 95% CI |
|---|---|---|
| netvar (inter-egg correlation) 1× | +0.14 | 0.551 [0.538, 0.572] |
| netvar 3× / 10× / 30× | +0.55 / +2.37 / +18.3 | 0.657 / 0.902 / 0.9997 |
| push (consistent direction) 1× | +0.06 | 0.510 [0.493, 0.527] |
| push 3× / 10× / 30× | +0.07 / +0.61 / +7.8 | 0.527 / 0.692 / 0.998 |
| push, netvar-matched (mean z 3.76) | +0.89 | 0.748 |

At GCP scale a correlation-type event window is weakly but genuinely separable from a null window;
a push matched on the window's mean z is not. **The analytic prior in the working notes — that the
shift would be ~0.2% of the null SD — was wrong by two orders of magnitude**, because it assumed
1,364 effective dimensions (§ the 2026-09-18 entry: there are 44).

### 2. The null's tail decides the rest — and the data fix it

Enrichment turns on whether event windows reach the archive's top 500 of 1,577,878 windows, the null
quantile 1 − 3.17 × 10⁻⁴ — observed directly here as about the 6th largest of 20,000 null scores. The
null scores are **heavily tailed** (skewness 4.0, excess kurtosis 54):

| upper quantile | empirical (SD above mean) | GPD tail fitted above the 99th percentile | Gaussian |
|---|---|---|---|
| 0.99 | 3.36 | 3.36 | 2.33 |
| 0.999 | 6.91 | 7.37 | 3.09 |
| **0.999683 (top 500)** | **10.21** | **10.60** | **3.42** |

The GPD model (shape 0.287) reproduces the data at the quantile that matters; a Gaussian tail puts the
threshold three times too close. **The GPD results are therefore the measurement; the Gaussian-tail
results are kept in `analysis.json` only as the light-tailed reference that shows how much the tail
decides** — under it, p-only power at 1× reaches 0.95 for 24-h events, which the data contradict.

### 3. Power of the §6.6 decision at the production geometry (GPD tail)

Monte Carlo at 1,577,878 windows, M = 450 events of one length, top 500; 200 replicates per cell,
2,000 null replicates per geometry for the p-value. Primary event model: event score = null score +
the measured mean shift; "loc-scale" lets the event distribution also widen (β = 1.05 at 1×). Each
entry is power **p < 0.01 alone / p < 0.01 and the event-hit odds ratio ≥ 10**.

| cell | 900-s events | 3-h events | 24-h events |
|---|---|---|---|
| netvar 1× | 0.000 / **0.000** (ls 0.025 / 0.000) | 0.010 / **0.000** (ls 0.025 / 0.000) | 0.010 / **0.000** (ls 0.120 / 0.000) |
| netvar 3× | 0.020 / 0.000 (ls 0.185 / 0.005) | 0.020 / 0.000 (ls 0.690 / 0.000) | 0.075 / 0.000 (ls 1.000 / 0.000) |
| netvar 10× | 0.155 / 0.005 (ls 1.000 / 1.000) | 0.410 / 0.000 (ls 1.000 / 1.000) | 0.990 / 0.000 (ls 1.000 / 0.980) |
| netvar 30× | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 1.000 |
| push 1× | 0.010 / **0.000** | 0.000 / **0.000** | 0.020 / **0.000** |
| push 10× | 0.020 / 0.000 (ls 0.110 / 0.000) | 0.035 / 0.000 (ls 0.335 / 0.000) | 0.120 / 0.000 (ls 0.990 / 0.000) |
| push 30× | 1.000 / 1.000 | 1.000 / 1.000 | 1.000 / 0.185 (ls 1.000 / 1.000) |
| push, netvar-matched | 0.020 / 0.000 (ls 0.410 / 0.025) | 0.030 / 0.000 (ls 0.985 / 0.000) | 0.295 / 0.000 (ls 1.000 / 0.000) |

**At GCP scale Phase-4 enrichment has no power under the criterion adopted on 2026-09-18** — zero in
every geometry, both event models and both effect types — and under p < 0.01 alone it sits at its
own false-positive rate, reaching 12% only for 24-h events when the event distribution is allowed to
widen. Detection begins near 10× and is certain by 30×.

What follows, recorded as consequences rather than decisions:

- **Phase-4 non-enrichment carries no evidence about a GCP-scale rejection.** It is what a real effect
  of the reported size produces. Reading Outcome 3's enrichment arm as *fragility* would label every
  GCP-scale robust rejection "fragile — amplified by GCP analytical choices" for a reason that has
  nothing to do with either. That decision is the owner's (next).
- **Outcome 1 is unreachable at GCP scale.** It needs Phase-4 enrichment, which needs an effect near
  10–30× the reported size. A real correlation effect at the reported size reaches Outcome 4 at best —
  the "partial" leaf written on 2026-09-18.

### 4. The precision criterion as coded, measured at the same geometry

`compute_base_rate` is the *per-event* single-window overlap probability, and the coded "precision
multiplier" divided precision-at-k by it. Under the null replicates above, with no signal at all, it
averaged **427, 458 and 431** (900-s, 3-h, 24-h events) — about M — against a bar of 10. The bar never
bound; the §6.6 decision was the bootstrap p alone. Read instead as a plain ratio to the chance count
it becomes unattainable once events are long (415 of 450 events needed at 24 h). The **event-hit odds
ratio** needs 8, 51 and 222 hits at the three lengths, sits at 1 under a random ranking, and equals
the plain ratio when chance is low. Adopted by `docs/amendments.md` 2026-09-19.

### What this does not establish

- **Every simplification overstates power**: scores are drawn i.i.d. per window, though an event's
  overlapping windows are correlated; every window touching an event carries the full effect; and the
  null is synthetic Gaussian RNG output, where the real archive's null tail also carries instrument
  anomalies that make the top 500 harder to reach.
- **The odds-ratio column was added to the analysis after the scores were computed**, because it is
  the criterion the owner adopted on 2026-09-18 pending this run. The two readings planned in
  `4a1789f` (as coded; plain ratio) are reported unchanged in `analysis.json`.
- **Event lengths are bracketed, not known**: the registry is not available (Phase 1). The conclusion
  at 1× does not depend on the length; where detection begins does.

## 2026-09-19 (second entry) — raising Phase-4 power at GCP scale: targeted statistics, a reweighted kNN, and the seasonal gap

The first entry today found that Phase-4 enrichment has no power at the GCP's reported size. The
project lead asked for ways to raise it. Three pre-committed measurements followed, each plan
committed before its production run:

- **Targeted statistics** — sensitivity, set-level power and Type-I error. Atlas array
  **1009364[]**, plan `58dbf5a`, `scripts/study1_phase4_targeted_power.py`.
- **The omnibus kNN reweighted toward low signature levels**, which the lead asked to see measured
  although I had not recommended it. Job **1009365**, `scripts/study1_phase4_lowlevel_knn.py`.
- **Three ways to close the seasonal gap** that the first measurement exposed. Array **1009481[]**,
  plan `af5b343`, `scripts/study1_phase4_seasonal_fixes.py`.

Nothing here is gated and nothing in the protocol moved with it; the choice is the lead's.

Provenance:
- 1009364[]: 21 subjobs, 2026-09-19 10:10–14:24 +08, clone `~/gcpsig-p4target` at `c69bc58`.
- 1009365: node cnode-33-43-22, 13:50–15:44, 10.9 GB, same clone.
- 1009481[]: 31 subjobs, 16:35–21:55, clone `~/gcpsig-p4season` at `63a8b22`.
- Every subjob exited 0. Code was byte-identical to its plan.
- Seeds: 2026091901 (windows), 2026091902 (archives), 2026091903 (kNN corpus).

Artifacts: `results/phase4_targeted_2026-09-19/`, `results/phase4_lowlevel_knn_2026-09-19/`,
`results/phase4_seasonal_2026-09-19/`, each with `evaluation.json` or `analysis.json`.

The event geometry is the real main-set calendar. The public registry page
(`global-mind.org/pred_formal.html`) was reachable on 2026-09-19. Its snapshot — HTML sha256
`ee5479c1…`, calendar sha256 `00f32529…` — was parsed by the production parser with the override
table, giving **443 events**. It is not committed: it is raw registry content. Durations run from 1 min
to 42 days, with a median of 6 h. Starts cluster at 00 UTC, at weekends and in December. This
replaces the bracketed lengths of the first entry *for these measurements only*; the Phase-1
definitive snapshot is still owed.

### Why the omnibus score cannot see a GCP-scale effect (from job 1009265)

- **It is blind to a push at first order.** Negating the network series multiplies each §5.1
  coordinate by (−1)^k, and the null is symmetric, so an assumption-free score treats a window and
  its mirror alike. The measured push d′ is 0.035 at 1×, with a CI spanning 0.
- **Its correlation response is first order but incidental.** d′ is 0.546, 0.572 and 0.547 of the
  optimum at 1×, 3× and 10×. The response comes from the null's outlying windows also being its
  high-variance ones.
- **No score can meet the top-500 criterion at 1×.** A window carrying 0.334σ is at most **3.2×**
  over-represented in the top 500 of 1.58 M, by the Neyman–Pearson bound; 10× needs 2.06× the GCP
  scale. An ideal score under the adopted rule has power 0.007. The statistic must aggregate over
  event windows instead.

### 1. Targeted statistics (1009364[])

Six signed functionals of each 900-s window, each an **exact linear readout of the §5.1 feature**.
The readout matched the direct computation to 4.6 × 10⁻¹³ on all 340,000 Part-A windows, and probe
windows in the simulated archives matched to ~10⁻¹³ *(in tasks 1 and 5–20; tasks 2–4 record 0.0 because
no probe ran there — probes sit on replicate 0, which only task 1 draws, and a gap that starts at 0.0
reads a check over nothing as a pass. the `scripts/` round, chunk 2, lens 7, V5)*:

| name | what it reads |
|---|---|
| H1 | Σx, the network mean |
| H2 | Σ(x² − 1), the GCP's netvar |
| H3 | Σ(x³ − 3x), skewness |
| H4 | Σ(x⁴ − 6x² + 3), excess kurtosis |
| L1 | within-sub-path lag-1 products |
| L2 | within-sub-path lag-2 products |

The batteries are T1 = {H2}, T2 = {H2, H1, L1} and T2+ = {T2, H4}, Bonferroni. H2 and H4 are
one-sided; the rest are two-sided on the event-set total. Each event's windows are aggregated by
archive-wide normal scores, and T = Σ z_e / √M. The null is every whole-day circular shift of the
calendar (5,473). The archive is 15 synthetic years, 1,576,512 windows.

**Per window (Part A)**: 20,000 windows per cell from the §6.8.3 generators at 30 eggs, through the
real feature. Each statistic is fully efficient for its matched generator:

| generator | matched statistic | d′ at 1× / 3× / 10× | efficiency |
|---|---|---|---|
| (i) push | H1 | 0.326 / 0.999 / 3.357 | 0.98–1.01 |
| (ii) inter-egg correlation | H2 | 0.338 / 1.013 / 3.349 | 1.00–1.01 |
| (iii) variance inflation | H2 | 0.331 / 1.006 / 3.352 | 0.99–1.00 |
| (iv) shared volatility | H4 | 0.339 / 0.997 / 3.331 | 1.00–1.02 |
| temporal AR(1) | L1 | 0.250 / 0.796 / 2.691 | 0.75–0.81 |

L1's lower efficiency is expected: only 600 of the 899 lag-1 pairs lie inside the sub-paths, and
√(600/899) = 0.82. Cross-talk is nil at 1×; the second-order terms appear at 10× as the algebra
predicts. The Gaussian null differs from the binomial null by at most 0.024. The network-level law
used in Parts B and C agrees with the multi-egg generators to within 2.44 SE across 96 comparisons.

**Set-level power (Part B)**: 400 replicates, p < 0.01, with each profile scored by its matched
window choice — *full* registered period for a spread effect, the *central* §5.3 window for a
concentrated one:

| effect | profile (window choice) | T1 at 1× / ½× | T2 at 1× / ½× | T2+ at 1× / ½× |
|---|---|---|---|---|
| netvar | spread (full) | 1.000 / 0.907 | 1.000 / 0.815 | 1.000 / 0.790 |
| netvar | concentrated (central) | 1.000 / 0.743 | 1.000 / 0.608 | 1.000 / 0.560 |
| push | spread / concentrated | ≈ α | 1.000 / 0.675, 1.000 / 0.542 | 1.000 / 0.627, 1.000 / 0.482 |
| temporal | spread / concentrated | ≈ α | 0.998 / 0.480, 0.968 / 0.287 | 0.998 / 0.455, 0.960 / 0.268 |
| volatility | spread / concentrated | ≈ α | ≈ α | 1.000 / 0.745, 1.000 / 0.557 |

- **The window choice matters as much as the statistic.** With the mismatched choice, power at 1×
  is 0.06–0.30.
- **Overlap and ranks cost nothing.** netvar spread at 1× raised T by 7.09, against the idealised
  0.334·√443 = 7.03.
- **The stationary Type-I is nominal**: at most 0.013.

### 2. The kNN reweighted toward low levels (1009365)

Literal φ-scaling before the variance norm is a no-op: measured on 4,000 queries, scores differ by at
most 5 × 10⁻¹⁵, Spearman 1. The reweighting therefore acts after normalisation. With Q_L the production
variance-norm distance on the feature truncated at level L, the reweighted distance is
Σ (w_L² − w_{L+1}²) Q_L. That is a positive combination of production `score_query` calls, so the
production variant V5 reproduces `KNNAnomalyScorer` bit for bit.

The setup was a corpus of 157,788 binomial-null windows, k = 50, and the same Part-A windows as §1:
5,000 per cell and 20,000 null. The truncated ranks are 1, 4, 12, 25 and 44. d′ at 1×:

| effect | V5 (production) | soft 0.75 | soft 0.5 | soft 0.25 | soft 0.1 | levels ≤ 2 |
|---|---|---|---|---|---|---|
| correlation (ii) | **0.203** [0.17, 0.23] | 0.206 | 0.178 | 0.122 | 0.099 | 0.089 |
| implied rank-sum power | 0.97 | 0.97 | 0.91 | 0.57 | 0.39 | 0.31 |
| push (i) | −0.001 | 0.005 | 0.011 | 0.015 | 0.034 | 0.044 |
| volatility (iv) | 0.174 | 0.159 | 0.117 | 0.050 | 0.028 | 0.024 |
| temporal | 0.017 | 0.022 | 0.031 | 0.033 | 0.040 | 0.036 |

- **At GCP scale the reweighting buys nothing.** Correlation sensitivity falls by up to half. No
  variant sees a push, since every variant is sign-symmetric. Volatility is lost.
- **At 3× the low levels win** for push (0.06 → 0.31) and lag (0.07 → 0.18), and mildly for
  correlation (0.54 → 0.59). But the targeted statistics of §1 already reach ~0.33 at 1×.
- **V5's correlation d′ of 0.203 agrees with job 1009265's 0.182**, whose CI was [0.134, 0.255].
- **The implied power is analytic**, not simulated: one fully carrying window per event,
  independent windows, M = 443.
- **The level-1-only variant V1 carries an artifact.** It is the window mean alone, and binomial trial
  sums put every mean on a lattice. A Gaussian-generated query falls between lattice points and looks
  anomalous, reading d′ ≈ 0.2 even for the Gaussian null. Only its push row, which is binomial, is
  interpretable. V2 and above are clean (Gaussian null ≤ 0.015).

### 3. The seasonal gap and three ways to close it (1009481[])

§1's Part C found that the day-shift null holds Type-I against era, diurnal, weekly and burst
structure, but not against a **seasonal variance swing in phase with the calendar's December
clustering**. *(Corrected 2026-10-21, the `scripts/` round, chunk 2, lens 2, C1: true at α = 0.01 only. Under the day
null `weekly_0.3` reads 0.078 at α = 0.05 (P = 1 × 10⁻⁴ under nominal; netvar, full set), and its
p-values are far from uniform (K–S 2.1 × 10⁻²¹; `weekly_1` 8.2 × 10⁻¹⁵¹, conservative at 0.005),
where the week null is uniform on both (K–S 0.50 and 0.36). That is the weekly failure the 2026-10-07
entries found on the adopted route and amendment 2026-10-10 closed with whole-week shifts; it sat in
this run's stored results, undisclosed. Recomputed from `results/phase4_targeted_2026-09-19/task_12.npz`
and `task_13.npz`.)* The fixes measured here:

- **Fix 1, a season-preserving null:** whole years ± 0–28 days, 798 shifts.
- **Fix 2, label-free de-seasonalisation before ranking**, then the day-shift null, in two forms:
  - `dsh`: a global annual + semiannual harmonic fit;
  - `dsl`: a local ±15-day baseline excluding the window's own day.
- **Fix 3, a Phase-1 measurement of the swing** — the annual-harmonic amplitude of the per-second
  variance, label-free from the archive's own H2 block sums — plus an adaptive rule.

The job re-ran §1's Part-B archives and its 16 Part-C models exactly: every p-value was reproduced,
with a largest gap of 0.0. It added seven new models.

**Type-I at α = 0.01** (1,000 replicates per model; H2, the netvar statistic, full window sets; T2 in
brackets for two of the methods):

| archive | naive | current (day null) | fix 1: year null | fix 2: dsh | fix 2: dsl |
|---|---|---|---|---|---|
| stationary | 0.009 | 0.008 [0.012] | 0.008 | 0.008 [0.012] | 0.010 |
| era 1× | 0.251 | 0.014 [0.010] | **0.032** [0.043] | 0.013 | 0.007 |
| weekly 1× | 0.107 | 0.000 | 0.000 | 0.000 | 0.000 |
| seasonal (Dec peak) 0.03× / 0.05× / 0.07× | 0.013 / 0.018 / 0.024 | 0.012 / 0.015 / 0.015 | 0.008 / 0.012 / 0.010 | 0.009 / 0.013 / 0.008 | 0.011 / 0.013 / 0.011 |
| seasonal (Dec peak) 0.1× / 0.3× / 1× | 0.036 / 0.124 / 0.899 | **0.027 / 0.034 / 0.035** | 0.012 / 0.008 / 0.008 | 0.015 / 0.013 / 0.010 | 0.015 / 0.015 / 0.012 |
| seasonal 1×, peak June / March | 0.000 / 0.000 | 0.000 / 0.000 | 0.004 / 0.001 | 0.013 / 0.011 | 0.012 / 0.012 |
| semiannual 1× | 0.000 | 0.000 | 0.000 | 0.009 | 0.008 |
| bursts | 0.074 | 0.013 | 0.013 | 0.014 | 0.012 |
| mix 0.1× / 1× | 0.101 / 0.570 | 0.013 / 0.034 | 0.010 / 0.013 | 0.010 / 0.008 | 0.009 / 0.003 |
| **New-Year bump 0.3× / 1×** | 0.126 / 0.934 | **0.110 / 0.760** | **0.064 / 0.209** | **0.102 / 0.751** | **0.077 / 0.666** |

The diurnal and era-0.1× models are nominal under every method and are omitted. At α = 0.05 the
current test is already inflated at 0.05× (0.074), and dsh is nominal there (0.047).

The power cost of each fix, for T2+ at ½× (400 replicates; T1 and T2 show the same pattern):

| cell | current | year null | dsh | dsl |
|---|---|---|---|---|
| netvar spread | 0.790 | 0.660 | 0.792 | 0.767 |
| netvar concentrated | 0.560 | 0.432 | 0.560 | 0.562 |
| push spread | 0.627 | 0.522 | 0.630 | 0.623 |
| volatility spread | 0.745 | 0.605 | 0.743 | 0.723 |

What the fixes do:

- **Fix 2 with the harmonic fit (dsh) is nominal under every smooth seasonal shape** — any amplitude,
  any phase, semiannual — and under era, weekly, diurnal, bursts and both mixes, **at no power cost**.
  *(Corrected 2026-10-21, C1: not under weekly at α = 0.05 — `dsh` reads `weekly_0.3` at 0.078, as
  `raw` does, since de-seasonalisation by day of year cannot touch a weekday profile.)*
- **The current test fails in both directions.** Under anti-phase, quadrature and semiannual structure
  it becomes conservative (Type-I 0.000), which costs power. dsh corrects both directions.
- **Fix 1 (the year null) trades the seasonal failure for an era failure**: 3–4× nominal under
  year-to-year drift. Year shifts produce only about 15 distinct year alignments, so with strong drift
  the observed calendar tops all of them about one time in 15. It also costs power (0.79 → 0.66).
- **The local baseline (dsl) is nominal, at a small power cost** (0.79 → 0.77).
- **Fix 3's estimator is unbiased**: at 0.03, 0.05, 0.07, 0.1, 0.3 and 1× it returns those values,
  with SD 0.006×. On stationary archives it floors at 0.007.
- **Fix 3's adaptive rule works but is dominated.** With τ = 0.03× it switches on 98–100% of seasonal
  archives, about 1% of stationary ones, and at most 1% of the effect archives, so power is
  unchanged.
  But it can only be as good as the fix it switches to, and dsh costs nothing on its own. **"Always
  de-seasonalise" dominates "measure, then decide".**

**The New-Year bump defeats every method.** 34 of the 443 events (7.7%, median length 26 h) overlap
29 December – 4 January. A variance bump fixed to those dates — +0.47% for seven days at 0.3× —
inflates H2 to 0.064–0.110 at α = 0.01 under every method, and to 0.21–0.76 at 1×. It moves no other
statistic.

It is not a defect of these fixes. A recurring fixed-date event cannot be told from an instrument
feature on the same date by any label-free method: both recur on the date every year. dsh cannot
remove a seven-day feature by design; dsl removes about a fifth of it; the year null keeps alignment
only at small offsets. The annual-harmonic estimator barely registers it (0.013 at 0.3×).

**Central windows are much less exposed**: H2 is 0.021–0.022 at 0.3× and 0.023–0.028 at 1×. Slow or
calendar-fixed structure accumulates over long full-period sets exactly as a spread effect does.
Phase 3 shares the exposure: its matched baselines cannot sit on another year's New Year, because
those windows are themselves event windows.

### What this does not establish

- **Synthetic archives.** Per-second network z is drawn from the network-level law; Part A checked
  that law against the multi-egg generators at window level, not binomial discreteness at archive
  scale.
- **The real archive's structure is unknown.** Every amplitude above is a stress level, not an
  estimate. The tolerances — about 0.03× for a seasonal swing under the current test at α = 0.05, and
  somewhere below 0.3× for a New-Year bump — are what a Phase-1 measurement would be compared against.
- **One narrow shape was modelled.** Other fixed-date clusters, and structure seasonal in some years
  only, were not.
- **The kNN's set-level power and Type-I were not simulated.** A full-archive kNN pass costs about
  180 core-hours per replicate; §2's set-level numbers are an analytic translation.
- **The shift nulls enumerate their groups exhaustively** — 5,473, 781, 364 and 798 shifts — rather
  than drawing B = 10,000 resamples. That bears on adoption under the B ≥ 10,000 rule. The 364-shift
  local null cannot resolve α/4. *(Corrected 2026-10-22: only the day and week shifts are groups
  under addition mod 5,474 days; the local and year shifts are fixed shift sets, not groups (1 + 182
  and 337 + 337 fall outside them), and were measured nominal on 8,000 stationary fields. The
  `scripts/` round, chunk 2, lens 8, L5.)*
- **Calendar details.**
  - The snapshot is the 2026-09-19 live registry, not the Phase-1 snapshot.
  - M = 443: event 493 (2014-12-28) lies past the 782-week circular archive.
  - For the 12 multi-window events, the §5.3 central window uses the first window's midpoint, which
    the protocol does not yet fix.
- **The adaptive rule's τ values were pre-declared, not tuned.** Nothing here was selected from the
  results.

## 2026-09-20 — the literature-supported Phase-4 route: it has power, and its calibration decides which window rule is usable

The 2026-09-19 entries left Phase 4 blind at the GCP's reported size and the lead weighing whether to
trim the phase. A literature search the lead commissioned found one supported unsupervised route:
**keep SigMahaKNN's label-free score, and replace the top-500 count with a combination over all event
windows** — per-window normal scores, one z per event, Stouffer over events, against a calendar-shift
null (Lemercier et al. arXiv:2511.08855; Magnani, Sesia & Solari arXiv:2308.05534). The lead asked for
its power. This is that measurement. **Nothing is gated and no protocol text moves; the choice is the
lead's.**

The headline is not the power number. It is that **the two window rules separate**: the rule with
power against effects spread over an event is the rule whose Type-I inflates under a realistic
non-stationarity, and the rule that stays calibrated is the one that only sees concentrated effects.

### Provenance

- Atlas array **1009608[]**, 16 subjobs, plan `65b10ca` and PBS `eacb50f`, both committed before the
  run. Clone `~/gcpsig-p4knn`. Submitted 2026-09-20, last subjob finished 2026-09-21 05:00 +08.
- Every subjob exited 0; no FATAL, traceback or kill in any log. Walltime 3:37–20:52 per subjob
  (24 h requested); peak RSS 2.61 GB on the power tasks, 1.16 GB on the Type-I tasks (48 GB
  requested).
- `scripts/study1_phase4_knn_aggregate.py`. Seed 2026092001 (corpus); the archives and the effect
  geometry come from the frozen generators of `study1_phase4_targeted_power.py` (`58dbf5a`) and
  `study1_phase4_seasonal_fixes.py` (`af5b343`), pinned by a guard in the PBS.
- Artifacts: `task_00..15.npz/json`, `evaluation.json`.

### The score is the production score, computed exactly

Every §5.1 feature coordinate is a polynomial of degree ≤ 5 in a sub-path's three one-second steps,
and the feature spans exactly 44 dimensions (2026-09-18 entry). Computing the kNN in that span rather
than in 1,364 coordinates takes a full-archive pass from ~180 to ~35 core-hours. *(Corrected
2026-10-21, the `scripts/` round, chunk 2, lens 2, C6: ~35 core-**minutes**, as the job's own sizing says
(`scripts/hpc/calibration/study1_phase4_knn_aggregate.pbs`); a whole Type-I replicate of this job,
archive, fit and pass, took 1.2–2.5 core-hours.)* It is the **same score**, not an approximation:

- `check` reports a worst relative gap to `KNNAnomalyScorer` of **5.56 × 10⁻¹⁵** at the production
  rank 44;
- in-task feature checks: worst **8.44 × 10⁻¹⁵** over all power tasks *(corrected 2026-10-21, C10: 1.25 × 10⁻¹⁴, task 1; 8.44 × 10⁻¹⁵ is task 0's)*;
- `reproduction_h2_gap = 0.0` in every task — the wrapped generator reproduces job 1009364's
  archives bit for bit, so these are the same synthetic archives the targeted statistics were
  measured on. *(Qualified 2026-10-22, the `scripts/` round, chunk 2, lens 7, V6: the gap compares the wrapped generator with
  the current one on the same seed, so it reads 0.0 with the seed or the law changed too; what makes
  these 1009364's archives is the driver's byte guard on the generator's code. Downstream, the 200
  power replicates of 1010189 reproduce this job's day-null p and t bit for bit, re-read 2026-10-22.)*
- Corpus 157,651 windows (the 10% variance-norm holdout), k = 50.

### 1. Power — 200 replicates, α = 0.01, day-shift null

`full` gives every window of an event's registered run its weight; `central` uses the one §5.3
central window per event. De-seasonalisation (`dsh`) changes nothing anywhere (±0.015), so only the
raw column is shown.

| Effect | Profile | Size | `full` | `central` |
|---|---|---|---|---|
| netvar | spread | 1× | 0.925 | 0.105 |
| netvar | spread | ½× | 0.370 | 0.025 |
| netvar | concentrated | 1× | 0.085 | 0.800 |
| netvar | concentrated | ½× | 0.025 | 0.200 |
| volatility | spread | 1× | 0.840 | 0.075 |
| volatility | spread | ½× | 0.235 | 0.025 |
| volatility | concentrated | 1× | 0.065 | 0.675 |
| volatility | concentrated | ½× | 0.030 | 0.155 |
| push | spread | 1× | 0.010 | 0.015 |
| push | spread | ½× | 0.005 | 0.015 |
| push | concentrated | 1× | 0.005 | 0.015 |
| push | concentrated | ½× | 0.005 | 0.015 |
| — | null archive | — | 0.000 | 0.015 |

Read along the diagonal: each profile is detected by the window rule that matches it, at **0.925**
(netvar spread, `full`) and **0.800** (netvar concentrated, `central`); volatility at 0.840 and 0.675.
The mismatched rule costs about 9×. A **push is invisible in all eight of its cells** (0.005–0.015 ≈
α) — the sign-flip parity of 2026-09-17, not a tuning failure, and no aggregation rule can repair it.
At ½× the route holds 0.155–0.370.

For comparison at the same scale: the top-500 enrichment scored **0** (2026-09-19, job 1009265), and
the targeted statistics reached ≈1.00 at 1× and 0.91 at ½× while giving up the label-free design.

### 2. Type-I under non-stationarity — 400 replicates per model

The models are 1009481's: `seasonal_0.3` (a smooth annual variance swing at 0.3× the reference
amplitude) and `newyear_0.3` (a fixed-date holiday coverage bump; 34 of 443 events recur 29 Dec –
4 Jan).

| Model | variant / choice | α = 0.01 | α = 0.05 |
|---|---|---|---|
| seasonal_0.3 | raw / full | 0.018 | 0.125 **←** |
| seasonal_0.3 | raw / central | 0.015 | 0.068 |
| seasonal_0.3 | dsh / full | 0.018 | 0.052 |
| seasonal_0.3 | dsh / central | 0.015 | 0.060 |
| newyear_0.3 | raw / full | 0.050 | 0.135 **←** |
| newyear_0.3 | raw / central | 0.005 | 0.055 |
| newyear_0.3 | dsh / full | 0.048 | 0.130 **←** |
| newyear_0.3 | dsh / central | 0.005 | 0.052 |

**The failure is a property of the window rule, not of the route.**

- **`central` is nominal in every cell of both models** — 0.005–0.015 at α = 0.01 and 0.052–0.068 at
  α = 0.05, for raw and `dsh` alike.
- **`full` inflates.** Under the New-Year bump it reaches **0.050 at a nominal 0.01** — five times the
  level — and **de-seasonalisation does not fix it** (0.048). Under the smooth seasonal swing it is
  0.018 at α = 0.01 and 0.125 at α = 0.05, where `dsh` does repair the α = 0.05 cell (0.052) but not
  the α = 0.01 one (0.018).
- **Why the rules differ.** `full` averages many windows per event, which shrinks the per-event
  sampling noise without shrinking a shared calendar-locked mean shift, so the shift grows relative to
  the null spread. `central` contributes one window per event, where noise still dominates. This
  reproduces 1009481's finding that central windows are far less exposed, now at the level of the test
  rather than the statistic.
- **`dsh` costs nothing and buys the smooth case only.** It is free (no power change) and it repairs
  smooth seasonality at α = 0.05, consistent with 1009481. It cannot see a one-week fixed-date bump,
  which is why the New-Year row is unmoved.

### 3. What the two halves say together

| Window rule | Type-I under §2's models | Power at 1× |
|---|---|---|
| `full` | **inflated** (0.050 at α = 0.01, New-Year; `dsh` no help) | 0.925 spread / 0.085 concentrated |
| `central` | **nominal** (0.005–0.015 at α = 0.01) | 0.800 concentrated / 0.105 spread |

The window rule is a pre-registered choice made before unblinding, so this is a fork, not a menu. As
measured, the **calibrated** configuration is `central`: a valid test with **0.68–0.80 power against a
GCP-scale concentrated correlational or volatility effect**, ≈0.16–0.20 at half that size, and blind
to effects spread over the registered period (0.075–0.105) and to any push. That is the first
calibrated Phase-4 configuration with non-trivial power at GCP scale.

`full` is where the power against spread effects lives, and it is not usable as it stands. Three
things could change that, each its own measurement and none run: a null that is invariant to
fixed-date structure; excluding the exposed window from the event set; or a Phase-1 measurement
showing the real archive's day-of-year structure sits below the tolerance, disclosed either way.

### What this does not establish

- **Synthetic archives.** Per-second network z is drawn from the network-level law; binomial
  discreteness at archive scale is not modelled. The archives are byte-identical to 1009364's, so this
  limit is inherited, not new.
- **The real archive's structure is unknown.** Both Type-I models are stress levels, not estimates.
  The tolerance a Phase-1 day-of-year measurement would be compared against is *below* 0.3× for a
  fixed-date bump under the `full` rule.
- **One fixed-date shape was modelled.** Other holiday clusters, and structure present in some years
  only, were not.
- **Replicate resolution.** 200 power replicates resolve about ±0.03; 400 Type-I replicates put a
  binomial 95% interval of roughly ±0.007 on 0.010 and ±0.021 on 0.050. *(Corrected 2026-10-21, the `scripts/` round, chunk 2, lens 2,
  C3: ±0.0098 on 0.010 on the same (Wald) basis as the ±0.021; exactly, −0.007 / +0.015. So the
  `full`/seasonal cell's 0.018 at α = 0.01 (7 of 400, P = 0.11 under nominal) is not distinguishable
  from nominal, and "does not repair the α = 0.01 one" above overstates it.)* The `central`/α = 0.01 cells
  (0.005) are consistent with nominal and cannot be shown to be *below* it.
- **Two nulls, not three.** Only the day-shift and naive nulls run here. 1009481 already showed the
  year-shift null fails under era drift and costs power, so it was not carried forward.
- **The shift nulls enumerate their group exhaustively** (5,473 day shifts) rather than drawing
  B = 10,000. That bears on adoption under the B ≥ 10,000 rule, as noted on 2026-09-19.
- **Nothing here measures the enrichment criterion §6.6 currently names.** This is a different
  statistic; adopting it would be an amendment, with its own §9 calibration.


## 2026-09-23 — repairing the `full` rule: the exclusion fixes the New Year completely, no repair passes the bar as written, and the one cell that fails it is unresolved

The 2026-09-20 entry found the `full` window rule — the one with power against effects spread over the
registered period — inflates to Type-I 0.050 at a nominal 0.01 under a 0.3× New-Year bump. On
2026-09-21 the project lead chose to pursue `full` regardless (`docs/preregistration_design_notes.md`
2026-09-21, which also records why a date-fixed artifact and a recurring New-Year event are the same
object to any label-free statistic). This is the pre-committed measurement of the candidate repairs.
**Nothing is gated and no protocol text moves; the decision is the lead's.**

### Provenance

- **First submission, array 1010121[], produced nothing.** All 40 subjobs died in 29 s on guard 2
  (`FATAL: a reused script changed since jobs 1009364 / 1009481 / 1009608`, exit 3). The guard was
  right and the deployment was wrong: recording the 2026-09-20 result had appended a paragraph to
  `study1_phase4_knn_aggregate.py`'s module docstring, so the reused scoring path was no longer
  byte-identical to its pre-commit. The guard was not relaxed. It was changed to assert the property
  actually wanted — the reused path's *executable code* is identical, compared as an AST with the
  module docstring stripped (`49dd610`) — and shown able to fail on a changed constant, a changed
  inner docstring and a changed clip. **Lesson kept:** a pre-committed measurement script's docstring
  is not where its result goes; this entry is cited from the new diagnostic script instead.
- **Second submission, array 1010189[]**, 40 subjobs, plan `ec6f8b4`, PBS `68b794c` → `49dd610`,
  clone `~/gcpsig-p4rescue`, 2026-09-21 13:30 to 2026-09-23. **All 40 exit 0**; every subjob printed
  `plan True; events {'all': 443, 'excl': 409, 'exclw': 401} ok True; scoring code == 1009608's True`;
  no FATAL, traceback, kill or OOM in any log. Power tasks 3:37–5:31 wall, peak RSS 2.61 GB. *(Corrected
2026-10-21, the `scripts/` round, chunk 2, lens 2, C10: that is job 1009608's range; this job's power tasks took 3:38–7:26. Its feature
check below is ≤ 1.25 × 10⁻¹⁴, not 8.4 × 10⁻¹⁵.)*
- **The built-in provenance audit is EXACT**: the `raw`/`all`/`day` cells reproduce job 1009608 in
  **112 shared cells over 14 labels, worst absolute difference 0**. `seasonal_0.3` is skipped by
  design (200 replicates here, 400 there). Every task's internal guards held: reproduction gap 0.0,
  feature check ≤ 8.4 × 10⁻¹⁵, `dsy0` removes a planted date-fixed bump 1.0000 with flat residual 0.0,
  `dsy3` 0.7567. *(Qualified 2026-10-22, the `scripts/` round, chunk 2, lens 7: EXACT compares rejection rates, so it cannot see a
  p-value change that crosses no α (V10); re-read per replicate, the 200 power replicates' day-null p
  and t equal 1009608's bit for bit, which is the stronger statement. The `dsy` check plants its bump
  in every year, so it cannot see whether the baseline leaves the own year out: without the
  leave-one-year-out terms it reads 1.0000 and 0.7567 again (V7).)*
- Artifacts `results/phase4_fullrule_rescue_2026-09-21/` (40 × npz/json, `evaluation.json`, the
  calendar). Diagnostics `scripts/study1_phase4_fullrule_diagnose.py`, seed 20260923.

### 1. The pre-committed readings, as written

A repair was to be **adequate** if Type-I ≤ 0.015 at α = 0.01 and ≤ 0.06 at α = 0.05 on the 0.3× bump
and on `era_1`, `seasonal_0.3` and `mix_1`; its **tolerance** the largest bump size at which it stays
adequate; its **cost** the mean power drop across the 12 cells.

**No repair is adequate, under either null.** Every one fails on `era_1`. The tolerance reading is
therefore empty for all twelve. The table (`full` unless marked, day null, α = 0.01 / 0.05; bold fails
the bar):

| repair (score · events · rule) | ny 0.1× | ny 0.3× | ny 1.0× | era 1× | seasonal 0.3× | mix 1× |
|---|---|---|---|---|---|---|
| `raw` · `all` · `full` | **0.022 / 0.087** | **0.050 / 0.135** | **0.320 / 0.595** | **0.020 / 0.070** | **0.010 / 0.130** | **0.050 / 0.165** |
| `raw` · `excl` · `full` | 0.007 / 0.058 | 0.005 / 0.043 | 0.000 / 0.020 | **0.035 / 0.090** | 0.000 / 0.015 | 0.000 / 0.020 |
| `raw` · `exclw` · `full` | **0.007 / 0.065** | 0.003 / 0.043 | 0.000 / 0.020 | **0.025 / 0.090** | 0.000 / 0.015 | 0.000 / 0.015 |
| `dsh` · `all` · `full` | **0.025 / 0.087** | **0.048 / 0.130** | **0.320 / 0.575** | **0.020 / 0.065** | 0.010 / 0.040 | 0.000 / 0.055 |
| `dsh` · `excl` · `full` | 0.007 / 0.055 | 0.005 / 0.048 | 0.000 / 0.025 | **0.035 / 0.085** | 0.000 / 0.030 | **0.005 / 0.065** |
| `dsy0` · `all` · `full` | **0.010 / 0.062** | 0.015 / 0.055 | 0.005 / 0.040 | **0.030 / 0.075** | 0.000 / 0.040 | 0.000 / 0.055 |
| `dsy3` · `all` · `full` | **0.010 / 0.065** | **0.010 / 0.065** | 0.010 / 0.050 | **0.015 / 0.075** | 0.005 / 0.030 | **0.005 / 0.065** |
| `dsy3` · `excl` · `full` | 0.007 / 0.058 | 0.007 / 0.060 | 0.005 / 0.045 | **0.030 / 0.090** | 0.000 / 0.035 | **0.005 / 0.070** |
| `raw` · `all` · `central` | 0.007 / 0.055 | 0.005 / 0.055 | **0.010 / 0.075** | 0.010 / 0.045 | **0.020 / 0.070** | **0.020 / 0.095** |
| `dsh` · `all` · `central` | 0.007 / 0.055 | 0.005 / 0.052 | **0.010 / 0.075** | 0.010 / 0.050 | **0.020 / 0.060** | 0.005 / 0.055 |

### 2. The exclusion does what it was designed to do

On every New-Year size, **including 1.0× where the all-events test reaches 0.320 / 0.595**, the
excluded-event set reads 0.000–0.007 at α = 0.01. Its tolerance on the bump alone spans the whole range
tested. The date-profile repairs do not compete: `dsy0` and `dsy3` cut 0.050 to 0.010–0.015 at α = 0.01
but leave 0.055–0.065 at α = 0.05, cost more power, and — against the construction argument —
`dsy0`, which removes a date-fixed bump exactly, is no better than `dsy3`, most likely because one
sample per calendar date per year is a noisy baseline. The 200–400-replicate difference between them is
not significant. The year-shift null is no better than the day null anywhere, and worse on `era_1`
(0.035–0.050). *(Corrected 2026-10-21, the `scripts/` round, chunk 2, lens 2, C7: it rejects less than the day null in 85
cells, and under the 1× New-Year bump cuts `full`'s Type-I from 0.32 to 0.13 at α = 0.01; it fails
the bar everywhere, which is what this meant.)*

### 3. It also fixes the seasonal and mix models — by coincidence of location

The generator's seasonal term is `cos(2π(doy − 355)/365.25)` (`build_structure`), **peaking on
21 December**. Excluding the New-Year events removes the events sitting at the seasonal peak, so
`seasonal_0.3` and `mix_1` go from inflated (all-events 0.010 / 0.130 and 0.050 / 0.165; KS p < 0.001)
to **conservative** (0 / 3 and 0 / 4 rejections of 200; KS p 0.043 and 0.369). This says nothing about a
seasonal peak anywhere else — 1009364's June- and March-peaked models were not run here *(1009481's:
`seasonal_fixes`' `seasonal_1_jun` and `seasonal_1_mar`; corrected 2026-10-21, C10)*. Harmonic
de-seasonalisation handles any phase at no power cost (2026-09-19, second entry), so **`dsh` · `excl`
is the combination with the right profile**: the exclusion for the fixed-date bump, `dsh` for smooth
seasonality wherever it peaks.

### 4. The `era_1` cell: fails the bar, not established as a failure

`raw` · `excl` · `full` under `era_1` reads 7 / 200 at α = 0.01 and 18 / 200 at 0.05 — against the
nominal 2 and 10, binomial tails 0.004 and 0.012. All four `excl` variants fail together because they
share the replicates. Four checks, `scripts/study1_phase4_fullrule_diagnose.py`:

- **The whole distribution is consistent with uniform** (KS p 0.170 for `excl`, 0.358 for `all`).
- **It is the same replicates, nudged.** Paired over the 200 archives, the all-events and excluded
  p-values correlate at Spearman 0.978, and the excluded set's rejections are a strict superset (4 both,
  0 only all, 3 only excluded at 0.01).
- **The era effect is real and large, and the null absorbs it.** Comparing Var(T) under `era_1` with
  the stationary null archives of the power runs: `era_1` **quadruples** the variance of the observed
  `full` statistic (4.29 against 0.90 all-events; 4.14 against 0.88 excluded; implied per-year offset
  δ ≈ 0.05 in normal-score units) and leaves `central` untouched (1.04 against 1.04). But the observed
  calendar's per-year exposure is within 0.3% of its shifts' (norm ratio 1.002 all, 1.003 excluded),
  so the shift null carries the same era variance. Simulating a pure per-year era field against every
  shift (20,000 draws, iid unit noise across shifts), **at the measured δ ≈ 0.05 the first-order model
  predicts 0.010–0.011 at α = 0.01 for both event sets**; inflation appears only at 20–100× that
  strength (0.016–0.018 at δ = 1–5).
- **The candidate mechanism is refuted.** The hypothesis was that the recurring New-Year events act as
  era ballast — near-uniform weight in every calendar year, so removing them sharpens the remaining
  set's year-to-year imbalance. They are not uniform (per-year coefficient of variation 0.333, as
  uneven as the rest), and removing them moves the calendar's imbalance only from 0.316 to 0.333.

**Verdict: unresolved, leaning Monte Carlo noise.** A first-order mechanism predicts a nominal cell;
the observation is roughly a 1-in-250 tail against it; the full distribution is uniform. A
second-order effect the linear model cannot see — the era model perturbs variance, mean and lag, and
the kNN score is nonlinear — is not ruled out. About 1,000 `era_1` replicates would settle it:
at that count the standard error at 0.01 is 0.003, so a true 0.035 would sit eight errors above
nominal.

### 5. The bar itself could not resolve what it was asked to

**Disclosed, not re-cut.** At 200 replicates a *perfectly nominal* test exceeds ≤ 0.06 at α = 0.05
with probability 0.204 and ≤ 0.015 at α = 0.01 with probability 0.142, so it passes one model with
probability 0.683 and all four adequacy models with probability **0.218**. The bar I pre-committed on
2026-09-21 would have failed a perfect repair four times in five. It was written without its own
Monte Carlo resolution in mind, and 400 replicates would only have eased it (0.151, 0.110 per model).
Under the project's rule a margin that looks wrong is diagnosed, not moved; §§2–4 are that diagnosis,
and the bar's verdict above stands as the recorded reading. The same shape as §9.1's Type-I at 0.0500
(2026-08-24): a bar sitting on the noise it is meant to read.

### 6. The `central` rule under the same models

Calibrated on the New-Year bump at every size and on `era_1`, as 1009608 found. It is exposed at
α = 0.05 to the seasonal model (0.070) and to `mix_1` (0.020 / 0.095, KS p < 0.001); `dsh` repairs
`mix_1` (0.005 / 0.055) and leaves seasonal on the α = 0.05 bar (0.060). Its power is where it always
was: 0.740 against a concentrated correlational effect, 0.075 against a spread one. *(Corrected
2026-10-21, the `scripts/` round, chunk 2, lens 2, C5: those are its powers on the excluded set, `excl`. Where it always was, on all
events, is 0.800 and 0.105; the New-Year exclusion costs `central` about six points.)*

### 7. Power cost of the repairs (200 replicates, α = 0.01, day null)

| repair (`full`) | netvar spread 1× | volatility spread 1× | netvar spread ½× | mean drop, 12 cells | mean drop, non-push spread cells |
|---|---|---|---|---|---|
| `raw` · `all` | 0.925 | 0.840 | 0.370 | +0.0000 | +0.0000 |
| `raw` · `excl` | 0.885 | 0.785 | 0.340 | +0.0071 | +0.0300 |
| `dsh` · `excl` | 0.895 | 0.775 | 0.325 | +0.0104 | +0.0350 |
| `raw` · `exclw` | 0.905 | 0.775 | 0.310 | +0.0121 | +0.0350 |
| `dsy0` · `all` | 0.915 | 0.790 | 0.295 | +0.0129 | +0.0325 |
| `dsy3` · `all` | 0.940 | 0.820 | 0.310 | +0.0071 | +0.0225 |

*(Corrected 2026-10-21, the `scripts/` round, chunk 2, lens 2, C4: the last column read +0.0287, +0.0337, +0.0362, +0.0312 and
+0.0238, each the sum of the drops over all six spread cells divided by four, neither mean. It is now
the mean over the four non-push spread cells (netvar and volatility at 1× and ½×); the six-cell means
are +0.0192, +0.0225, +0.0242, +0.0208 and +0.0158. The ranking holds but for a tie, `dsh` · `excl`
with `raw` · `exclw`. Recomputed from `results/phase4_fullrule_rescue_2026-09-21/evaluation.json`.)*

The exclusion costs what event count alone predicts (√(409/443) = 0.96 on T): about three points on
the spread cells that motivate the `full` rule.

### What this does not establish

- **Which mechanism is real in the archive.** A date-fixed artifact and a recurring New-Year event are
  the same object to any label-free statistic; the exclusion removes both together. This measures what
  the repair costs, not which of the two it removed.
- **Whether the real archive has a New-Year bump at all.** The archive has been unreachable since
  2026-05-06. The tolerance this run sets for the unrepaired headline — below 0.1×, since the all-events
  test already inflates there (0.022 / 0.087) — is what a Phase-1 day-of-year diagnostic would be
  compared against.
- **The `era_1` cell** (§4), and any seasonal phase other than December (§3).
- **The exclusion window's provenance.** `excl` uses the generator's own seven-day width, which flatters
  it; `exclw`'s fifteen days does as well on the bump and is the honest variant.
- Everything inherited from 1009608: synthetic Gaussian archives; the power cells' corpus drawn from the
  null archive, which slightly overstates power; the shift nulls enumerating their group exhaustively
  (5,473 day shifts, 798 year shifts) rather than drawing B = 10,000. *(Corrected 2026-10-22: the year
  shifts are a fixed shift set, not a group; the `scripts/` round, chunk 2, lens 8, L5.)*


## 2026-09-25 — the `era_1` cell resolved on fresh archives: ERA-NOMINAL

The 2026-09-23 entry left one cell open: under `era_1` the repaired `full` rule read 7 of 200 at
α = 0.01, while its full p-value distribution was uniform and a first-order model at the measured era
size predicted a nominal cell. On 2026-09-23 the project lead chose to settle it before deciding
Phase 4's design. The measurement, its three-way reading and what each outcome leads to were
pre-committed in `docs/preregistration_design_notes.md` 2026-09-23 and `d54bc76`, before any production
replicate. **Nothing is gated and no protocol text moves here.**

### Provenance

- Atlas array **1011217[]**, 25 subjobs, script `d54bc76`, PBS `a8a0e15`, clone `~/gcpsig-p4era`
  deployed from a tag so concurrent commits to `main` could not enter it. 2026-09-23 19:53 to
  2026-09-25. **All 25 exit 0**; every subjob printed `plan True … scoring code == 1009608's True` and
  the pinned thresholds `{0.01: (23, 15), 0.05: (81, 69)}`, reproduced from the rule on the cluster; no
  FATAL, traceback, kill or OOM.
- **The audit is EXACT.** Task 0 re-ran `era_1` replicates 0–49 at production scale; their p-values equal
  job 1010189's task 28 in every cell, worst difference 0.0. The fresh replicates therefore come from the
  code path that produced the flag.
- **The verdict reads only fresh archives:** replicates 1000–2199, which no statistic in this project had
  read — not the 200 that raised the question, and not 200–999, which jobs 1009364 and 1009481 had
  generated from the same seed family.
- Artifacts `results/phase4_era_resolution_2026-09-23/`; `scripts/study1_phase4_era_resolution.py
  evaluate --previous results/phase4_fullrule_rescue_2026-09-21`.

### The verdict: ERA-NOMINAL

| Cell | α = 0.01 | α = 0.05 | Reading | KS |
|---|---|---|---|---|
| **decision** `dsh` · `excl` · `full` · day | 9 / 1,200 = 0.0075, CI [0.0034, 0.0142] | 65 / 1,200 = 0.054, CI [0.042, 0.069] | **NOMINAL / NOMINAL** | 0.48 |
| secondary `raw` · `excl` · `full` · day | 10 / 1,200 = 0.0083, CI [0.0040, 0.0153] | 65 / 1,200 = 0.054 | NOMINAL / NOMINAL | 0.60 |

Intervals are two-sided 95% Clopper–Pearson. Both cells sit inside the NOMINAL band (≤ 15 and ≤ 69) with
room, and far from INFLATED (≥ 23 and ≥ 81). **The cell that read 7 of 200 in job 1010189 reads 10 of
1,200 on fresh archives: the original was the tail event the 2026-09-23 diagnosis suggested** — a
roughly 1-in-250 excursion against a nominal first-order prediction.

### Cells that decide nothing, and agree with earlier measurements

- **All events, `full`:** 8 / 1,200 and 64 / 1,200 — nominal. The all-events 4 / 200 of 1010189 was
  ordinary too; era drift is not what separates the event sets.
- **The year-shift null runs hot** (`dsh` · `excl`: 21 / 1,200 and 79 / 1,200), as job 1009481 found
  under era drift. The day-shift null is the right null for this route.
- **The naive N(0, 1) reference reaches 0.14** at α = 0.01 (`dsy3` · `all`). It is not a null this design
  uses: era drift quadruples Var(T) under `full` (2026-09-23 §4), and only a shift null absorbs that.
  The naive column is the measured size of what the shift null is correcting for.
- `dsy0` · `excl` sits at 72 / 1,200 at α = 0.05, just above the band; the date-profile repairs were
  already set aside on cost and incompleteness.

### What the combination has now shown, stated accurately

The pre-commitment said an ERA-NOMINAL verdict would mean `dsh` · `excl` · `full` "has passed every
Type-I model measured". **That overstates by one cell**, and is corrected here rather than repeated. Under
job 1010189's bar — which, as disclosed there, a perfectly calibrated repair would have passed only 22%
of the time — the combination missed on `mix_1` at α = 0.05 by one rejection (13 / 200 against ≤ 12).
Its significance, alongside every other model's:

| Model (1010189) | α = 0.01 | α = 0.05 | binomial tail P(≥ k) |
|---|---|---|---|
| newyear 0.1× (400) | 3 | 22 | 0.763 / 0.354 |
| newyear 0.3× (400) | 2 | 19 | 0.910 / 0.623 |
| newyear 1.0× (200) | 0 | 5 | 1.000 / 0.974 |
| seasonal 0.3× (200) | 0 | 6 | 1.000 / 0.938 |
| mix 1× (200) | 1 | 13 | 0.866 / 0.204 |
| era 1× (200) | 7 | 17 | **0.004** / 0.024 |

The only significant cell was `era_1`, and it is now resolved NOMINAL on 1,200 fresh archives. So the
accurate statement is: **`dsh` · `excl` · `full` shows no significant Type-I inflation on any model
measured.** Its power is recorded on 2026-09-23 §7: 0.895 against a spread correlational effect and
0.775 against spread volatility at GCP scale, against 0.925 and 0.840 unrepaired.

### What follows, as pre-committed

The ERA-NOMINAL branch of the 2026-09-23 design note: **the adoption amendment is put to the lead**, with
its own §9-style calibration through the production pipeline and the §6.6 cascade. Nothing is drafted
until the lead says so.

### What this does not establish

- **Anything about the real archive.** Every model here is synthetic, and the archive has been
  unreachable since 2026-05-06. Whether the real data carry a fixed-date bump — the reason for the
  exclusion — is for the Phase-1 day-of-year diagnostic, still owed.
- **Era structure other than this model's.** `era_1` draws independent offsets per calendar year; drift
  that is smooth across years, or confined to part of the archive, was not modelled here.
- **A seasonal peak other than December** (2026-09-23 §3): `dsh` is the component meant to handle it, on
  the evidence of job 1009481, not of this run.
- **The exclusion window's width.** The measured `excl` uses the generator's own seven days;
  `exclw`'s fifteen reads 12 / 1,200 and 66–68 / 1,200 here — also nominal. Which width to pre-register is
  a decision, not a result.


## 2026-09-25 (second entry) — the §6.6 aggregate built in production: it reproduces the measured construction exactly, and production's unscored windows leave it calibrated at a 2.75-point power cost

The test adopted by `docs/amendments.md` 2026-09-25 (fifth entry) is built in
`gcpsig.anomaly.enrichment` — `build_aggregate_score_field`, `aggregate_event_arms`,
`aggregate_enrichment` — inside the single sanctioned unblinding module, so the blinding boundary does
not move. **Not yet wired:** no production caller reaches it. Building it surfaced a protocol
contradiction, which the owner decided on the same day (`docs/amendments.md` 2026-09-25, seventh
entry), and two defects of the build's own.

### The contradiction, and the two decisions

`gcpsig.anomaly.scan.run_scan` never scores the 10% variance-norm holdout — chunk 3's Decision 2,
deliberate: a corpus member sits at distance zero from itself and would score low. §6.6's
"Holdout scope" sentence said those windows "remain in the ranked corpus … matching `gcpsig.anomaly`".
It dated from `650e7fa` and misread chunk 2's Decision 3, which says only that the scorer
*primitive* has no exclusion and that "the exclusion lives in the chunk-3 scan driver". The fifth
entry restated it. The measurement scripts scored the holdout windows too, self-distance bias
included, and `study1_phase4_knn_aggregate.py`'s docstring says "as in production", which is false
of production (that pre-committed script is left unedited; this record carries the correction).

The owner decided: **keep the scan and correct §6.6**, and **drop an event with no scored window at a
given position, with M counting the rest**. A shift that leaves no event a scored window has no
statistic and leaves the null.

### Verification

- **Against a brute-force transcription of §6.6** (`tests/anomaly/test_enrichment_aggregate.py`): a
  loop over every shift, event and grid window, the overlap tested literally in seconds and each lag
  correlation derived from shared seconds — no prefix sums. On a 400-day grid with 85% of windows
  scored, an outage, an event empty at its own times, one running off the end of the span and
  wrapping under shifts, and a multi-window event with a one-stride gap in its window set, the two
  agree to 1e-12 in T, every per-event z and every null value, and exactly in p.
- **The variance identity:** under windows that each sum three iid 300-s blocks, Var(Σ g) is the
  squared norm of the summed coefficient vectors, computed exactly; `event_sd`² matches it to 1e-13
  on random scored subsets, through the public entry point.
- **Mutation, 22 of 22 killed**, each applied and run with `__pycache__` cleared. Three survived the
  first pass and each was a real gap: the one-stride-gap case never arose (the fixture's "one stride
  apart" intervals produced contiguous window sets), and two guards were tested with inputs another
  guard caught first with the same exception type (`docs/testing_instructions.md` §2.6) — a window
  before the span, which `np.bincount` also rejects with ValueError, and a 06:00 start whose
  midnight-based end the whole-days guard caught. Both tests now use inputs only their guard can
  reject.
- **Conformance at production scale** (`scripts/study1_phase4_aggregate_conformance.py`): on the real
  443-event calendar and 1,576,512 windows, all scored — where the two routes must agree exactly —
  production reproduces the frozen scripts' construction: T to **2.7e-15** relative, all 5,473 null
  values within **4.8e-15**, p identical (0.65107782…). Shown able to fail: dropping the semiannual
  harmonic gives a 13% difference and DIFFERS. Production takes 4.0 s at 614 MB peak.

### Two defects the build found in itself

- **pandas 3.0.3 infers `datetime64[us, UTC]` from `datetime` objects**, and `run_scan` builds
  `window_start` exactly that way; `DatetimeIndex.asi8` returns integers in the index's own unit, so
  offsets came out in microseconds against a nanosecond start. The off-grid guard rejected every
  well-formed window, on scan-shaped input. Fixed by fixing the unit explicitly; a mutant removing
  the fix is killed.
- **Short spans make the harmonic fit ill-conditioned.** The design's condition number is 7.9e6 over
  9 days, 1.5 over 400 and 1.41 over the 5,474-day grid. On a 9-day fixture, ulp-level differences in
  how two paths summed day means were amplified into a 5e-10 relative disagreement in T. First
  guessed to be `math.cos` against `np.cos` — measured identical, 0.0 — so the guess was wrong and
  the summation was the perturbation. A property of the fixture, not of any real span; the tests run
  at 400 days and say why.

### Production's unscored windows (`scripts/study1_phase4_gapped_grid.py`)

Scores from a moving-sum field — each window the sum of three iid 300-s blocks over √3, exactly the
correlation the standardisation assumes, so Var(T) = 1 under H0 on either grid if the rule is right.
Two grids per replicate on the same scores: complete, and production's (a uniform 10% holdout drawn
without replacement, plus the two end positions the scan never emits). The real calendar's 443
events. Seed 20260925. δ = 0.022 fixed from the calendar's geometry before any power replicate, for
complete-grid power near 0.7.

| | α = 0.01 | α = 0.05 | mean T | Var(T) |
|---|---|---|---|---|
| **Type-I**, 1,000 — complete | 0.0070 [0.0028, 0.0144] | 0.045 | −0.014 | 0.958 [0.879, 1.048] |
| **Type-I**, 1,000 — production's gaps | **0.0090** [0.0041, 0.0170] | 0.040 | −0.015 | **0.969** [0.889, 1.059] |
| **Power**, 400, δ = 0.022 — complete | 0.670 [0.622, 0.716] | 0.865 | +2.777 | 1.004 |
| **Power**, 400, δ = 0.022 — production's gaps | **0.643** [0.593, 0.690] | 0.873 | +2.723 | 1.018 |

Rejection is the §6.6 decision, p < α; intervals are two-sided 95% Clopper–Pearson and χ².

- **Calibration holds on production's grid**, and Var(T)'s interval contains 1, which is the check
  that the scored-set standardisation is right when windows are missing.
- **The power cost is 2.75 points at this operating point** (paired: 18 replicates rejected on the
  complete grid only, 7 on the gapped grid only).
- **A prediction of mine was wrong.** I told the owner power would fall by about √0.9 = 0.949 per
  event. The measured mean-T ratio is **0.981**. A missing window also removes its correlated pairs,
  and a pair survives only if both windows do (0.81), so for long runs the variance falls from 3n to
  0.9n + 2(0.81)n = 2.52n, and z scales by 0.9·√(3/2.52) = **0.982**. The cost is under half what I
  predicted.

### What this does not establish

- **Structured outages.** The real archive's missing windows cluster in time; only the uniform holdout
  and the two end positions were modelled. The Phase-1 archive is what shows the outage pattern.
- **The kNN archives were not re-run under production's gaps.** The power and calibration numbers of
  2026-09-20, 2026-09-23 and 2026-09-25 were measured with every window scored and the holdout
  windows scored against a corpus that contained them. The holdout is uniform and independent of
  the non-stationarity those runs tested, and this entry bounds the gaps' effect on a synthetic
  field; it does not reproduce those runs. The §9-style calibration through the production pipeline,
  still owed, is where that happens.
- **Anything about a real effect.** Every number here is synthetic.

## 2026-09-26 — §6.8.5(a) at production scale: a full-scan replicate costs 24–58 core-hours, so the null arm is split; the scan-fidelity check's band

**Why this was opened.** Item 2 of the post-adoption work re-specifies the §6.8 item 5 control for
the aggregate test. Its arm (a) reads synthetic null RNG "pushed through the full scan → score →
aggregate path", and the eighth 2026-09-25 entry sets §6.8.5(a)'s floor at 9,900 replicates. Nobody
had priced a full-archive replicate through the real scan. These measurements did, and the project
lead split the arm on them the same day (`docs/amendments.md` 2026-09-26).

### Provenance

- Local workstation (12 cores, 7 GB), `main` at `c71ffff`. Nothing here reads real data.
- Cost: `run_scan` and `fit_holdout_scorer` on a 4-day, 60-egg `PseudoArchiveEmitter` archive, timed;
  and a batched exact kNN (GEMM candidates, exact distances recomputed on the 70 nearest) at the
  production size, 1,577,878 queries against a 157,788-point corpus in 44 dimensions.
- Fidelity band: `scripts/study1_phase4_fidelity_sizing.py`, seed 20260926, 2,000 null and 1,800
  power replicates on the production score path. Artifacts are in the session scratchpad, not
  `results/`: this sizes a check, and the band and power figures below are the whole record.

### 1. What one full-archive replicate costs

| step | current code | with a batched kNN |
|---|---|---|
| emit 5,478 days of synthetic RNG (0.8 s/day) | ~1.2 core-h | ~1.2 |
| features for 1.58 M windows, holdout + scored (50 ms/window) | ~22 core-h | ~22 |
| kNN scoring | ~35 core-h (2026-09-19, 44-dim span) *(corrected 2026-10-21, C6: that figure is ~35 core-min, so this column's total is ~24 core-h, not ~58; the third entry below measured ~560)* | **~0.9** (2.1 ms/query, 1 thread) |
| **per replicate** | **~58 core-h** | **~24 core-h** |
| **× 9,900** | **~575k core-h** | **~240k core-h** |

The feature step dominates once the kNN is batched: reading the archive, building the network
z-series and the signature, per window. Twelve BLAS threads made the kNN slower (3.2 ms/query), because
`argpartition` over 158k distances is single-threaded and bandwidth-bound. The per-window figure is
from a 4-day archive and assumes the cost is per window, not per day.

The kNN archives of 2026-09-20 to 2026-09-25 — per-second synthetic archives scored with the exact
production kNN in its 44-dimensional span — cost about **2.5 core-hours per replicate**: job
1009608's worst 100-replicate task ran 20:52 on 12 cores.

### 2. Why a score-level arm can carry the Type-I resolution

The §6.6 p-value is a permutation p over the complete group of whole-day circular shifts of the
calendar. It is valid whenever the de-seasonalised score field's joint law is invariant under those
shifts: T at the registered calendar is then exchangeable with T at every shift. Structure inside a
day — diurnal composition, the lag-1 and lag-2 overlap correlations — is carried along whole by a
whole-day shift, so it changes how each event's sum is weighted and never the p-value's validity.
What can break validity is structure *across* days that the finite, wrapped span does not preserve:
drift, fixed-date features, the wrap itself, the harmonic fit, the gaps. A stationary field with the
scan's geometry exercises every non-exact part of that list at score-level cost. The question the
real scan still has to answer is narrower: does its field carry cross-day structure a stationary
model lacks?

### 3. The scan-fidelity check: band and reach

Statistic: the Box–Pierce Q of the daily means of the de-seasonalised normal scores over day lags
1–7, summed over three real-scan replicates. It sees cross-day structure and is blind by design to
structure inside a day, which the shift null carries.

- **Null (2,000 replicates):** mean Q 6.98; single-replicate 99th percentile 18.42 against χ²₇'s 18.48;
  K–S against χ²₇, p = 0.639. **The pooled band for three replicates is 38.94** (χ²₂₁: 38.93).
- **Reach, persistent drift** (a day-level AR(1) at φ = 0.99, 200 replicates each):

  | day-level drift SD (score-SD units) | 0.005 | 0.010 | 0.020 |
  |---|---|---|---|
  | P(pooled Q > 38.94) | 0.005 | 0.115 | **1.000** |

  So the check detects a persistent drift of about 0.015–0.02 of a window score's SD. The daily-mean
  noise SD is about 0.10, which sets that reach.

### 4. A mis-sized alternative, disclosed

The power arm fixed before the run used day-level AR(1) coefficients φ ∈ {0.02, 0.04, 0.06} at a level
SD of 0.05, and returned power 0.019, 0.024 and 0.018, 400 replicates each. That was my sizing error,
and the numbers were right to refuse it: at φ ≤ 0.06 the day levels are nearly independent, and
independent day levels are exchangeable under whole-day shifts. They are no threat to the null, and a
check that fired on them would be firing on nothing (a 0.05 level at φ = 0.06 moves the lag-1
correlation of daily means by about 0.01). The persistent-drift arm above was added after seeing
this, as a stated addition. The band depends on the null alone and is untouched.

### What this does not establish

- **The real scan's field.** The band is measured on the score model; the check then reads the real
  scan. A structure confined to the inside of a day is invisible to it by design.
- **The feature cost at scale.** 50 ms/window is from 4 days of 60 eggs; a real archive's egg count
  varies, and I/O per window may not scale linearly.
- **Anything about the kNN's nonlinearity.** That is the hybrid's kNN-archive cross-check, not this
  entry.
- **Anything about a real effect.** Every number here is synthetic.

## 2026-09-26 (second entry) — the registry is reachable again: the snapshot is unchanged, and GCP's Include column rejects three main-set events

**Why this was opened.** The §6.8.5 control must read the real event calendar on the main set
(2000-01-01 to 2014-12-31, 5,479 days). The only calendar on hand was derived on 2026-09-19 on a
5,474-day grid, which left out event 493 (2014-12-28), and its raw HTML had deliberately not been
kept. The project lead asked for a fresh snapshot. Parsing it also answered the question
`docs/preregistration_design_notes.md` 2026-09-10 had left open for want of a number: how many events
GCP's Include column rejects.

### Provenance

- `global-mind.org/pred_formal.html`, fetched 2026-09-26 11:05 +08 with `curl`, 189,067 bytes, stored
  at `data/registry/pred_formal_2026-09-26.html` (gitignored, not committed: raw registry content).
- **sha256 `ee5479c1b987e26d1a62d50e45c2c20dc5461f9fda32bf9a17cc15a240817820` — identical to the
  2026-09-19 snapshot** (2026-09-19, second entry). The registry has not changed in a week.
- Parsed with `gcpsig.acquisition.registry.parse_registry_html` and the committed window-override
  table (`apply_window_overrides`, `DEFAULT_WINDOW_OVERRIDES_PATH`). An event is on the main set when
  every registered window lies inside it, the registry's inclusive end read as `end + 1 s`.

### What it says

- 508 registry events; **447 on the main set with windows**: the 443 of the 2026-09-19 calendar,
  event 493 (2014-12-28), which its 5,474-day grid cut, and the three events GCP rejects, which that
  calendar had dropped (below).
- The Include column on those 447: **434 accepted, 10 accepted with a note** (DB rank 6, Not Prespec 2,
  Confirm 7-yr Pred 2 — these are kept, as the parser's "accepted_with_note"), **3 rejected**:

  | id | date | length | note |
  |---|---|---|---|
  | 66 | 2000-12-31 | 0.5 h | Not Prespec |
  | 81 | 2001-09-11 | 20 h | Not Prespec |
  | 116 | 2002-09-11 | 24 h | Inadeq Spec |

- So GCP's curation (Arm A of the 2026-09-10 note) gives **444** main-set events and the unfiltered
  registry (Arm B) **447**. After the §6.6 New-Year exclusion, which removes event 66 either way,
  the headline sets differ by **two events: 9/11 and its first anniversary.**
- **Disclosure.** The measurement calendar every Phase-4 run since 2026-09-19 read
  (`scripts/study1_phase4_targeted_power.py`, `cmd_calendar`) dropped `is_excluded` events — Arm A —
  without the fork being decided. The numbers recorded since were therefore on the set the project
  lead then adopted (`docs/amendments.md` 2026-09-26, second entry); two headline events of about 410
  could not move any of them materially, and none is re-read.

### What this does not establish

- The Phase-1 definitive snapshot: the registry is live and could change before Phase 1 reads it.
  The sha above is what any later snapshot is compared against.
- Anything about the events' data. Nothing here reads the archive.

## 2026-09-26 (third entry) — the §6.8.5 control sized at production scale: score-level and kNN-archive replicates are cheap; a real-scan replicate costs ~560 core-hours, ten times the earlier estimate

**Why this was opened.** Item 4 of the post-adoption work runs the §6.8.5 control at production scale.
Its arrays needed costs measured on the cluster, and one of them — the real scan reading a full-year
file — could not be had from the 4-day archive the first entry of today extrapolated from.

### Provenance

- Atlas job **1012404**, node `cnode-33-43-32`, 2026-09-26 12:19–13:25 +08, exit 0.
- Clone `~/gcpsig-p4ctl` at `39de798`; guards passed. The micromamba env `~/gcpsig-mm` plus the
  uv.lock-pinned pure-Python extras in `~/p4ctl-extra` (pyyaml 6.0.3, beautifulsoup4 4.14.3,
  soupsieve 2.8.3) — Atlas's glibc 2.17 cannot `uv sync` this lock.
- `scripts/study1_phase4_control_sizing.py size`, single-threaded throughout, on the main-set grid
  (2000-01-01, 5,479 days) and the calendar of 2026-09-26 (second entry: 444 events, sha256
  `0a387eb8…`). Output `~/s1_phase4_control_sizing/sizing.json`.

### What it measured

| step | cost |
|---|---|
| score-level replicate, null arm | 2.68 s |
| score-level replicate, `all_1` (the costliest structure) | 8.54 s |
| score-level replicate, aligned-run placement | 1.85 s |
| one kNN archive (`all_1`), full grid | 2,367 s = 0.66 h, peak RSS 10.8 GB |
| emit one year, 30 eggs, diurnal composition | 502 s, 0.99 GB |
| `build_window`, one window, from a year file | 11.3 s |
| `run_scan`, per window, one day (286 windows) | 0.90 s |
| `fit_holdout_scorer`, per holdout window (201) | 0.54 s |

### What it means

- **Score-level arms:** ≈190 core-hours for (a-i), the seven (a-ii) models, all of (b) and the
  response fit.
- **(a-iii):** 7 models × 1,000 archives × 0.66 h ≈ **4,600 core-hours**, against the ≈18k (2.5 core-h
  per archive) the hybrid was chosen on. Peak memory 10.8 GB per archive sets the packing: about
  16 GB per core with headroom.
- **A real-scan replicate — (a-iv) and the recall replicate:** emit ≈2 h, fit ≈158k × 0.54 s ≈ 24 h,
  scan ≈1.42 M × 0.90 s ≈ 355 h, and the production kNN against the full 158k-window corpus, which this
  job's 201-window corpus did not exercise, ≈180 h (2026-09-19 entry: 0.415 s per query). About
  **560 core-hours**, four replicates ≈ 2,250. Serially one replicate is weeks of wall time: the scan
  must run as date-range blocks on one fitted scorer.
- **Total ≈ 7,000 core-hours**, inside the envelope the owner approved: the kNN saving outweighs the
  real-scan overrun.

### A correction to today's first entry

That entry priced a full-archive replicate at 24–58 core-hours from a 4-day archive, where the scan
read 50 ms per window. Reading a full-year file it reads 0.90 s — eighteen times slower — and the
full-corpus kNN adds more. The replicate costs about ten times the estimate, so the 9,900-replicate
route the owner declined would have cost ≈5.5 M core-hours, not 240k–575k. The decision it justified
stands and is stronger; the number was wrong, and the amendment's figure is annotated.

### What this does not establish

- **Why `build_window` reads a window in 11.3 s while `run_scan` reads one in 0.9 s.** Both read the
  same year file; the scan's access pattern evidently amortises what a single window read does not.
  It bears on the production Phase-4 run's cost (≈1.42 M windows once) but not on any result.
- **The real scan's peak memory at the full corpus.** The fit here held 201 windows.

## 2026-09-26 (fourth entry) — the §6.8.5 arrays' memory, per task kind: only the `all_1` score-level arm is heavy

**Why this was opened.** Before the production run's array was laid out, the third entry's 10.8 GB
peak was the only memory figure available. It was one process's lifetime maximum across the null arm,
`all_1`, a placement and one kNN archive, so it could not say which kind needed it. On the cluster,
memory is what gates a job's start. At 16 GB per core every one of the run's 83 twelve-core tasks
would have asked for 192 GB.

### Provenance

- Local workstation (WSL2, 7 GB RAM), HEAD `8a813c4`, single-threaded. One replicate per process;
  peak RSS from `getrusage(RUSAGE_SELF)`, against an import baseline of 0.12 GB.
- Main-set grid from 2000-01-01, truncated to the span shown, with the 2026-09-26 calendar's events
  that end inside it. The response used for the structured arms is the sizing job's placeholder
  (`variance=0.05, variance_sq=0.01, …`); the memory does not depend on its values.
- The throwaway probe scripts were not kept. What they called is exactly `phase4_type_i_block`,
  `phase4_positive_block`, `knn_archive_p` (model `all_1`, seed 987,654) and `response_statistics`
  (kind `variance`, seed 987,654), one replicate each.

### What it measured

| replicate | span | peak RSS |
|---|---|---|
| score-level `all_1` | 500 d / 1,000 d | 1.17 / 2.17 GB |
| score-level null, `era_1`, `seasonal_december_1`, `newyear_1`, `weekly_1`, `diurnal_1` | 1,000 d | 0.21 GB each |
| positive placements (aligned run, aligned central, independent run, ToD-matched) | 1,000 d | 0.21 GB each |
| one kNN archive (`all_1`) | 120 d / 365 d / 730 d | 0.41 / 0.43 / 0.47 GB |
| one designed response archive (`variance`) | 365 d / 730 d | 0.43 / 0.47 GB |

### What it means

- **`all_1` alone is heavy.** It grows linearly at ≈2 GB per 1,000 days, which gives ≈11 GB at 5,479
  days — the third entry's 10.8 GB. So that peak was this arm's, not the kNN archive's.
- **Everything else is light.** A kNN or designed archive grows by ≈0.04 GB per year, which gives
  ≈1 GB at full span. At 12 workers a task holds ≈13 GB.
- **The arrays** (`scripts/hpc/calibration/study1_phase4_control_run.pbs`): every stage-1 task and
  stage-2 indices 0–5 and 7 request 48 GB. Stage-2 index 6 (`all_1`) is submitted on its own at
  192 GB. Each record carries its own peak RSS (parent and workers), so this extrapolation is
  checked by the run itself.

### A defect the driver's tests caught before any run

`gcpsig.controls.phase4_control_run` first recognised a task record by the text before the first
underscore of its file name. Every `type_i_…` record therefore read as kind `"type"` and was dropped:
a verdict composed from a finished run would have had no type-I arm. Two tests meant to check refusals
passed for that same wrong reason. Records are now recognised by content and checked against their
names (`64b1c9f`). The refusal tests now compose successfully first, so each failure is attributable
to its one change.

### What this does not establish

- **Full-span memory directly.** Every figure above 1,000 days is a two-point linear extrapolation.
  The records' own peak-RSS fields are the measurement.
- **The real-scan replicates' memory** (fidelity and recall). Those run through a separate pipeline
  and are not sized here.

## 2026-09-26 (fifth entry) — the §6.8.5 stage-1 array's first records: costs and memory as sized; no record carries its commit, because Atlas's git predates `git -C`

**Why this was opened.** The stage-1 array's first five tasks finished. Their records are the first
production measurement of the costs and memory the third and fourth entries extrapolated. They also
show a provenance defect.

### Provenance

- Atlas array **1012468[]** (75 subjobs), submitted 2026-09-26 from clone `~/gcpsig-p4run` at
  `64b64ad`, with the PBS guard pinned to `8a813c4`. Indices 0–4 had finished when this was read, on
  nodes `cnode-33-43-36` and `cnode-33-43-25`. Each ran as a 12-worker fork pool.
- Records under `~/s1_phase4_control/records/`. The figures are the records' own `provenance` fields:
  wall time, and the peak RSS of the parent and of the largest worker.

### What it measured

| task | replicates | wall (12 workers) | peak RSS, worker |
|---|---|---|---|
| designed response archives | 12 | 4,256 s | 1.11 GB |
| null arm (a-i) | 9,900 | 2,506 s | 0.40 GB |
| aligned-run placement | 4,000 | 1,034 s | 0.40 GB |
| aligned-central placement | 4,000 | 1,077 s | 0.41 GB |
| independent-run placement | 4,000 | 1,033 s | 0.41 GB |

The parent held 0.14 GB throughout.

### What it means

- **Memory is as sized.** The fourth entry predicted ≈1 GB per worker for a full-span archive and far
  less for score-level replicates. The measured figures are 1.11 GB and 0.40 GB, well inside the
  48 GB request.
- **Score-level costs are as sized.** 9,900 null replicates in 42 min at 12 workers is 3.0 s each,
  against the third entry's 2.68 s.
- **A designed response archive costs ≈1.2 h**: 12 archives in 4,256 s with each worker holding one.
  That is about 1.8× the third entry's 0.66 h for a kNN archive. If the kNN archives cost the same,
  a 100-archive kNN task takes ≈10.6 h against its 24 h walltime, and (a-iii) totals ≈8,300
  core-hours rather than ≈4,600. The running kNN tasks will say which.

### A defect: no record carries its commit

Every record's `git_head` is `None`. Atlas runs **git 1.8.3.1**, on login and compute nodes alike,
and `git -C <dir>` arrived in 1.8.5, so the lookup failed on every node. These records' code is still
pinned twice over: the PBS guard checked `src/` and the CLI against `8a813c4` before running, and each
task's log records `git rev-parse HEAD` = `64b64ad` (run after `cd`, which old git supports).

The same call sat in the shared verdict writer, `gcpsig.controls.runners._verdict._resolve_git_commit`.
A verdict written on Atlas would have carried `GIT_COMMIT_UNAVAILABLE`, which the lock-in aggregator
refuses. The resolver now runs git in the directory (`cwd`) instead of passing `-C`, and it maps a
path that is not a directory to the sentinel. A test puts a stand-in git on `PATH` that refuses `-C`
as 1.8.3 does. Stage 1's remaining tasks run the pinned code and will also record `None`; their
logs are their provenance.

### What this does not establish

- **The kNN archives' cost.** Indices 5 onwards were still running.
- **Anything about the control's verdict.** The arms are read at composition, by the registered
  resolution rule, when every part is in.

## 2026-09-27 — the recall plant's magnitude measured: a plant at ρ_w barely stands out, because the splice itself is visible to the scan and nearly cancels it

**Why this was opened.** §6.8.5's scan-recall check (amendment 2026-09-26) plants generator (ii) at the
aligned and independent placements of one full-archive replicate. It requires the two placements'
mean planted normal scores to agree within three standard errors. The amendment names the generator
and the placements, not the magnitude. At production scale the aligned placement covers **72,205**
windows (410 headline events; median run 74 windows) and the independent one 72,684; after the 10%
holdout the tolerance is 3 SE ≈ **0.017** normal-score units at unit SD. A plant that moves scores by
less than that lets the check pass whatever the scan's recall. The magnitude is the project lead's
decision; this run measured the movement δ(ρ) for it.

### Provenance

- Atlas job **1012518**, node `cnode-33-43-23`, 2026-09-27 11:36–14:05 +08, exit 0. Clone
  `~/gcpsig-p4scan` at `6744972`, guard pinned to `d928a19`.
- `scripts/study1_phase4_recall_magnitude.py`: one 90-day archive from 2001-03-01 (30 eggs, the
  diurnal composition, the binomial null), seed 20,260,926, through the production path: emit, the
  production fit (2,592 holdout windows), the chunked scan, the §6.6 field. Plants: generator (ii),
  `InterEggCorrelationGenerator`, in disjoint one-hour runs (12 windows, 3 positions apart).
- Output `~/s1_phase4_recall_magnitude/recall_magnitude.json`.

### What it measured

Normal scores come from one ranking of every scored window, so they sum to about zero, and a strong
plant pushes every other window down. δ is therefore read against the **unplanted windows' mean,
−0.138** (12,825 windows), not against zero.

| ρ | windows scored | mean normal score | SE | δ vs unplanted |
|---|---|---|---|---|
| 0 (splice control) | 1,054 | −0.282 | 0.028 | **−0.144** |
| ρ_w = 5.43×10⁻⁴ | 6,476 | −0.116 | 0.011 | **+0.022** |
| 3 ρ_w | 1,072 | +0.182 | 0.026 | +0.320 |
| 10 ρ_w | 1,092 | +0.862 | 0.020 | +1.000 |
| 30 ρ_w | 539 | +1.858 | 0.010 | +1.996 |
| 100 ρ_w | 268 | +2.562 | 0.021 | +2.700 |

The planted windows' SD falls from 0.90 at ρ ≤ ρ_w to 0.68 at 10 ρ_w and 0.23–0.34 at 30–100 ρ_w, as
they crowd the top ranks.

### What it means

- **The splice is visible.** An uncorrelated Gaussian plant scores 0.144 ± 0.029 *below* the binomial
  windows around it, about five standard errors. Generator (ii) matches the null's mean and variance
  but draws continuous Gaussian values where the null draws integer binomial counts, and the scan
  tells the two apart. The plant is therefore two effects: the splice (−0.144) and the correlation.
- **At ρ_w the two nearly cancel.** Against the ρ = 0 plant, the correlation's own effect at ρ_w is
  +0.166 ± 0.030. Net of the splice, a ρ_w plant stands out by only +0.022, about the tolerance.
- **What recall equality could detect.** A recall deficit of fraction f in one placement moves its
  mean by about f × (the correlation's effect). With the 0.017 tolerance that is f ≳ 10% at ρ_w,
  ≳ 4% at 3 ρ_w (+0.46 against the splice) and ≳ 1.5% at 10 ρ_w (+1.14). Beyond ~30 ρ_w the planted
  windows saturate the top ranks, which compresses differences again.

### What this does not establish

- **Production's configuration.** One 90-day replicate with 45% of windows planted, mostly at ρ_w.
  The recall replicate plants ~9% of 1.58 M windows at one ρ. Planted windows that fall in the
  holdout corpus become each other's neighbours and lower each other's scores. That effect grows
  with ρ and with the planted share, and it is not measured here. It affects both placements alike.
- **Why the scan sees the splice.** Plausibly the binomial's integer values add spread to the
  sub-path signature coordinates that the Gaussian lacks, so Gaussian windows sit nearer the corpus.
  That is not established.
- **Whether other controls see it.** The §6.8 power sweep and the genuineness control also compare
  generator-(ii) windows with binomial null windows, through their own tests, not this scan. Their
  zero-magnitude points are binomial, so their Type-I checks never see a Gaussian marginal. This run
  says nothing about whether their tests detect it.
- **This job's own speed.** Its fit took 2.35 s per holdout window and its emission 4.8 s per day,
  22× and 10× the production job's figures below, on another node. Unexplained, and it does not
  touch the scores.

### The production fits (job 1012516), recorded here as the scan job's header promised

- Atlas job **1012516** (`STEP=emitfit`), node `cnode-33-43-53`, 2026-09-27 10:16–15:41, exit 0,
  guard 18425fd, HEAD 6744972. Emission of the three 5,479-day replicates: 2,449 s side by side,
  ≈19 GB each. Fits: **157,795 holdout windows each, 4.65–4.68 h (0.107 s per window**, a fifth of the
  third entry's 0.54 s), process peak 10.4 GB. The fits now carry their commit (the `_verdict` fix).
- The job's `resources_used.mem` reached **50,331,648 kB — exactly the 48 GB requested**. The three
  fits account for 31 GB; the rest is presumably page cache, which the cgroup counts. It exited 0,
  but there is no headroom for a fourth concurrent fit at this request.
- The fit pickle is **1.78 GB**, almost all of it the centred 157,795 × 1,364 corpus. The scan loads it
  once per block and forks the workers, which share it.
- Three pickles in the home directory brought it to 96.2% of its 20 GB quota. The scan outputs were
  moved to `/hpctmp/e1353371/s1_phase4_scan` (md5 of each fit and the whole tree verified), and
  `~/s1_phase4_control/scan` is now a symlink there. The scan array is **1012811[]** (15 blocks).

## 2026-09-28 — the recall plant at the replicate's own share: crowding does not shrink it, and two identical placements agree

**Why this was opened.** The 2026-09-27 ladder planted mostly faint plants, 45% of windows in all.
The recall replicate plants ~9% of windows at one strength. Planted windows that land in the
holdout corpus become each other's neighbours and could mask one another. The project lead chose
to measure that before choosing the plant's strength.

### Provenance

- Atlas job **1012823**, node `cnode-33-43-51`, 2026-09-28 01:09–02:45 +08, exit 0. Clone
  `~/gcpsig-p4meas` at `965a374`, guard pinned to `2180c38`.
- `scripts/study1_phase4_recall_magnitude.py --design crowd` at `--multiple 3` and `10`, side by side
  (6 workers each). Each is one 90-day archive (the ladder's null draws, seed 20,260,926), with 9.14%
  of windows planted at one ρ in 74-window runs (the headline set's median). The runs form two
  groups of 16, A and B, standing in for the two placements. Production fit (2,592 holdout windows).
- Output `~/s1_phase4_recall_magnitude/crowd_{3,10}x.json`.

### What it measured

| ρ | group | windows scored | mean normal score | SE | δ vs unplanted |
|---|---|---|---|---|---|
| 3 ρ_w | A | 1,052 | +0.368 | 0.031 | +0.405 |
| 3 ρ_w | B | 1,067 | +0.367 | 0.030 | +0.403 |
| 10 ρ_w | A | 1,080 | +1.080 | 0.024 | +1.191 |
| 10 ρ_w | B | 1,060 | +1.117 | 0.026 | +1.228 |

Unplanted means: −0.037 (3 ρ_w archive) and −0.111 (10 ρ_w archive). A − B: +0.002 ± 0.043 at
3 ρ_w and −0.037 ± 0.035 at 10 ρ_w, both within three standard errors.

### What it means

- **Crowding does not shrink the plant.** At the replicate's own share, δ is +0.40 at 3 ρ_w and
  +1.19–1.23 at 10 ρ_w, slightly above the ladder's +0.32 and +1.00. Planted windows in the holdout
  corpus do not mask one another at these strengths. The ladder's lower figures are consistent with
  its much larger planted share pulling its reference down, but that is not established.
- **The equality check behaves.** Two placements that differ only in which random runs they hold
  agree within 1 SE at 10 ρ_w and 0.04 SE at 3 ρ_w. At this share the check does not fail spuriously.
- **What the check could detect at production scale.** The tolerance is ≈0.017 on ~65k windows per
  placement. That makes a relative recall deficit of about 4% detectable at 3 ρ_w (0.017 / 0.40) and
  about 1.4% at 10 ρ_w (0.017 / 1.2). Both figures include the splice, which pulls every plant down
  by ~0.14 in both placements alike.

### What this does not establish

- **Production's run lengths.** Every run here is 74 windows. The headline set's runs range from 3 to
  12,230 windows, and the longest events put more of a placement's windows deep inside runs.
- **The splice's consequences elsewhere.** Whether §9's tests see generator (ii)'s Gaussian marginal
  is job 1012824, still running when this was recorded.
- **This job's fit speed.** 1,725–1,839 s for 2,592 holdout windows (0.69 s per window), between
  the ladder's 2.35 s and production's 0.107 s. Still unexplained, and it does not touch the scores.

## 2026-09-28 (second entry) — the recall plant in integer form at 10 ρ_w: +1.25 at the replicate's share, the two placements agree, and the clustered SE is 1.75× the per-window one

**Why this was opened.** The project lead chose (2026-09-28) a recall plant of 10 ρ_w in generator
(ii)'s integer form, `SharedCoinInterEggGenerator`: each egg's count is exactly Binomial(200, ½) and
every pair correlates at ρ, so the plant differs from the null only in correlation. The first
2026-09-28 entry measured the crowding with generator (ii) as drawn, Gaussian. This re-measures the
chosen plant at the replicate's own share, with the run-clustered standard error the
`scan_recall` fix introduced (`46f3b38`) reported beside the per-window one.

### Provenance

- Atlas job **1012913**, node `cnode-33-43-36`, 2026-09-28 16:54–17:10 +08, exit 0. Clone
  `~/gcpsig-p4meas2` at `793356c`, guard pinned to `3c558da`.
- `scripts/study1_phase4_recall_magnitude.py --design crowd --multiple 10 --plant integer`, 12
  workers. The null draws and the plant positions are the first 2026-09-28 entry's 10 ρ_w archive,
  exactly (same seed and position stream), so the two runs differ only in the plant's marginal.
- Output `~/s1_phase4_recall_magnitude/crowd_10x_integer.json`.

### What it measured

| group | windows scored | mean normal score | SE, per window | SE, by run (16 runs) | δ vs unplanted | Gaussian form, same draws |
|---|---|---|---|---|---|---|
| A | 1,080 | +1.133 | 0.025 | 0.044 | **+1.250** | +1.191 |
| B | 1,060 | +1.182 | 0.026 | 0.045 | **+1.298** | +1.228 |

Unplanted mean −0.117 (21,186 windows). A − B = −0.049: 1.35 per-window SEs, **0.77 run-clustered
SEs**. Planted share 9.14%.

### What it means

- **The chosen plant stands out clearly at the replicate's share:** +1.25 and +1.30. Removing the
  Gaussian marginal raises it by 0.06–0.07 on the same draws. That is less than the −0.144 the
  marginal costs an uncorrelated plant, presumably because planted windows at 10 ρ_w already sit in
  the top ranks, where normal scores are compressed.
- **The run-clustered SE is 1.74× and 1.77× the per-window one,** again matching the 1.72× the
  window overlap alone predicts for a 74-window run. So run-level effects add little on top of the
  overlap here, and the clustered SE is the right yardstick.
- **A correction to the first 2026-09-28 entry's detection figure.** That entry put the production
  tolerance at ≈0.017 and the detectable recall deficit at ≈1.4% at 10 ρ_w, on the per-window SE the
  fix replaced. With the clustered SE the tolerance is about 1.72 × 0.017 ≈ 0.03, and the detectable
  deficit about **2–2.5%** of a +1.25 plant. The figure is estimated, not measured on production's
  runs.

### What this does not establish

- **Production's clustered SE.** The headline set's runs range from 3 to 12,230 windows, and the
  longest events carry a large share of a placement's windows. If runs differ in how visible the plant
  is to the scan (by season, or by the network's composition at their hours), the largest runs
  dominate the clustered SE. The replicate itself will measure it.
- **This job's speed.** The fit ran at 0.135 s per holdout window here, against 0.69–2.35 s in the
  earlier measurement jobs on other nodes. The earlier slowness was the nodes or their I/O, not the
  code.

## 2026-10-02 — §6.8.5 (a)'s Type-I reading: "≤ 0.01" read literally fails a calibrated control, and the shift-null K–S is calibrated on the main set's lattice

**Why.** The `controls/runners/` chunk-6 commitments lens (finding K1) found that §6.8 item 5 (a) required each of its eight score-level arms "uniform on [0, 1] with Type-I ≤ nominal at 0.01". The code passed an arm at a rate within 0.01 + 3 binomial standard errors (0.0130 at 9,900 replicates), which no amendment recorded. It also reported the K–S p without gating it, on the ground that the shift p "is discrete and super-uniform, so this over-rejects on the lattice". The measurements below decided the owner's choice (amendment 2026-10-02).

**Construction.** Under an exactly exchangeable shift null on D days, an arm's p is uniform on {1/D, …, 1}, so its size at 0.01 is #{k : k/D < 0.01}/D. On the main set (D = 5,479) that is **54/5,479 = 0.009856**. Each arm reads n = 9,900 replicates (the resolution rule's floor for a rate against 0.01). The pass and fail probabilities are exact binomial sums, and the family reads eight independent arms. The K–S rates draw each replicate's p uniformly from the lattice and apply `ks_uniformity_test` at 0.05.

**Results — the pass rules at n = 9,900** (exact binomial arithmetic; reproduced in the review's verification, `v_k1.py`, and the lens's `probe_type_i_family.py`):

| rule | largest passing count | P(fail \| calibrated), one arm | family of 8 | P(pass \| 0.012) | P(pass \| 0.013) | P(pass \| 0.015) |
|---|---|---|---|---|---|---|
| literal: rate ≤ 0.01 | 99 | 0.416 | **0.987** | 0.035 | 0.004 | 0.000 |
| the code's: rate ≤ 0.01 + 3 SE | 128 | 0.0013 | 0.010 | 0.816 | 0.499 | 0.047 |
| exact binomial, one-sided at 0.05 per arm | 116 | 0.030 | 0.215 | 0.422 | 0.139 | 0.003 |
| exact binomial, one-sided at 0.05 / 8 | 125 | 0.0031 | 0.025 | 0.735 | 0.393 | 0.026 |
| **exact binomial, one-sided at 0.005 / 8 (adopted)** | **132** | **0.00036** | **0.0028** | 0.896 | 0.637 | 0.091 |

The adopted rule's boundary: P(X ≥ 133) = 6.12 × 10⁻⁴ ≤ 0.005 / 8 = 6.25 × 10⁻⁴ < P(X ≥ 132) = 8.41 × 10⁻⁴.

**Results — K–S at 0.05 on the exact shift-null lattice, n = 9,900:**

| D | rejection rate | draws |
|---|---|---|
| 30 | 1.000 | 400 (lens) |
| 120 | 0.505 / 0.577 | 400 (lens) / 300 (verification, `default_rng(1)`) |
| **5,479 (the main set)** | **0.052 / 0.057** | 400 (lens) / 300 (verification) |

Gating K–S at 0.05 on each of the eight arms would fail a calibrated control with probability 1 − 0.95⁸ = 0.337.

### What it means

- **The literal reading is unusable.** A control at exactly nominal size fails (a) 98.7% of the time, and a failed (a) demotes Outcomes 1, 4, 5 and 13. The rule had to be read some other way, and the code's way was recorded nowhere.
- **The code's reason for not gating K–S was false at production scale.** The over-rejection is real only on short grids (D = 30 and 120, the test fixtures' scale). On the main set's lattice the K–S is calibrated. So K–S is reported, not gated, for a different reason: the decision reads only the 0.01 tail, and a gated K–S would add family-wise false failure (0.337 at 0.05 per arm) for non-uniformity the decision never reads.
- **The adopted rule's family-wise size is 0.005,** the size (a-iii) already holds over its seven models. It is also slightly more permissive than the code's 3-SE rule (it passes a 1.3×-nominal arm with probability 0.64 against 0.50). That is the cost of cutting the eight arms' false-failure rate from 0.010 to 0.0028, disclosed in the amendment. *(Added 2026-10-02, review C3: with (a-iii) and (a-iv), (a) as a whole fails a calibrated control with probability about 0.017.)*

### What this does not establish

- **That the score-level replicates are exactly exchangeable.** The calibrated size assumes each replicate's p is uniform on the D-point lattice: no ties, and no shift without a statistic. The 2026-09-25 (second entry) gapped-grid run measured Type-I 0.0090 on 1,000 replicates of the production construction, consistent with it, but this entry draws from the idealised lattice.
- **The power of the adopted rule against a specific inflated construction.** The pass probabilities above are against rates, not against any structured model. Whether a real structure inflates Type-I to 1.2–1.3× and passes is what (a-iii)'s kNN cross-check exists to catch.

## 2026-10-02 (second entry) — scan recall's "three clustered SEs" reads equal placements unequal 0.53% of the time on the registered calendar; the stage-1 records carry the registered calendar

**Why.** The `controls/runners/` chunk-6 invariants lens (findings I3 and I1). §6.8 item 5 (b) calls the two scan recalls equal "when they differ by at most three standard errors clustered by run", which reads as a 3σ rule with a false-inequality rate of 0.0027. The lens measured about twice that. Separately, the owner registered Phase 4's calendar (amendment 2026-10-02, third entry), which needed a check that the records already written were read on it.

**Construction (I3).** The placements are `recall_placements(production_plan().grid, calendar)` on the pinned main-set calendar (file sha `MAIN_SET_CALENDAR_SHA256`, rebuilt read-only from the 2026-09-26 registry snapshot). Each replicate draws a stationary score field with the scan's window overlap (`null_substrate_scores`) and the production keep mask, from `default_rng([20261002, r])`. The runs are split by contiguity, as `phase4_scan_run.planted_runs` splits them. Both placements carry the same plant, so it cancels and the two recalls are equal by construction. `scan_recall` reads each replicate; the z of the difference over its clustered SE is kept and read against 3.0 and against t quantiles. 8,000 replicates (the lens ran the first 4,000; the verification extended the same stream to 8,000, `k6v3/recall_null_t.py`).

**Results (I3):**
- Placements: aligned 424 runs, 72,205 windows; independent 437 runs, 72,684 windows. The largest run is 12,230 windows, 17% of each placement. Kish effective clusters: 28.5 and 28.9.
- SD of z: 1.037 (1.000 if the SE were exact); |z| > 2 in 0.0527 (nominal 0.0455).

| reading of z | unequal | rate | Wilson 95% |
|---|---|---|---|
| **3.0 (the registered rule)** | 42 / 8,000 | **0.0053** | [0.0039, 0.0071] |
| t₂₇ at the same tail, 3.303 | 15 / 8,000 | 0.0019 | [0.0011, 0.0031] |
| t₂₈, 3.291 | 17 / 8,000 | 0.0021 | [0.0013, 0.0034] |

**What it means (I3).** The run-clustered SE is roughly right in scale but carries about 28 effective clusters, because one run dominates each placement, so its z has t-like tails. At the registered rule, equal placements read unequal about twice as often as a 3σ rule promises. A false "unequal" writes a (b) shortfall, which is a reported finding and gates nothing. **The owner kept the rule and disclosed the rate** (amendment 2026-10-02, third entry), over a t reference at effective clusters − 1 (measured above at 0.19%) and a wild cluster bootstrap (unmeasured).

**The calendar (I1).** `events_digest` of the pinned calendar's 444 accepted main-set events is `e34d7c83bf993c08def790bc25970c2d6f99867150f6fd78addd6d7e0b899a51`. All 64 stage-1 records on Atlas (`~/s1_phase4_control/records`, read 2026-10-02) carry exactly that `events_sha256`. Registering it moves no record.

### What this does not establish

- **The rate under run-level heterogeneity.** The construction is the favourable case: every run sees the plant alike. If runs differ in how visible the plant is to the scan (season, the network's composition at their hours), the real replicate's false-inequality rate could be higher; the recall replicate itself will show the spread. The lens checked one source of such heterogeneity and found it matched: the share of planted seconds with 20 active eggs is 0.4948 aligned against 0.5065 independent.
- **Power against a true recall deficit.** Only the null was run.

## 2026-10-02 (third entry) — scan recall's estimator against the small-cluster literature; Box–Pierce's null on the main set

**Why.** The `controls/runners/` chunk-6 conformance lens (findings F1–F4). The recall rule and the (a-iv) / Outcome-5 bands were checked against their methods' literature. Neither number moves; two records change (amendment 2026-10-02, fifth entry).

**Scan recall (F1, F2).** On the registered placements (aligned 424 runs, independent 437, the largest run 12,230 windows, 17% of each) under (a-i)'s overlap null, both placements carrying the same plant, the difference's z was read four ways. The lens ran 40,000 replicates (`k6r6/probes/p3b_mc.py`); the verification re-ran 10,000 of them.

| reading | lens, 40,000 | verification, 10,000 |
|---|---|---|
| CR1 (the code), \|z\| > 3.0 | 0.46% [0.39, 0.53] | 0.46% [0.35, 0.61] |
| CR1, \|z\| > 3.303 (t₂₇, round 3's comparator) | 0.15% | 0.12% [0.07, 0.21] |
| CR1, \|z\| > 3.110 (t at the difference's Satterthwaite df ≈ 70) | 0.30% | 0.26% [0.18, 0.38] |
| **CR2 (Bell–McCaffrey), \|z\| > 3.139 (t₅₆.₁)** | **0.24%** [0.20, 0.30] | **0.20%** [0.13, 0.31] |

SD of z: 1.030 under CR1 (1.032 predicted analytically: CR1 is 1.7% low in SE from the 17% run's leverage), 1.016 under CR2. The code's z equals a hand-written CR1 to 12 digits.

- **What it means.** The estimator is the standard CR1, and the disclosed 0.53% (the 8,000-replicate I3 measurement) is consistent with the 0.46% here. Round 3's record compared it with t₂₇, which applies one placement's Kish count to a z that pools two independently clustered variances and so over-corrects (0.12–0.15%). The small-cluster literature's own form, CR2 with Satterthwaite degrees of freedom, sits at the nominal 0.27% (0.20–0.24%). The rule stands by the owner's decision; the record is annotated.
- **Clusters (F3).** Clustering by event instead of by contiguous run (11 events are split, one into 11 pieces) changes the Kish count 28.48 → 28.36 and the rate not at all (0.46% both ways). Strict independence of the runs needs a gap of three positions; no two runs on either registered placement lie closer.

**Box–Pierce's null on the main set (F4).** (a-i)'s field on the main set's 5,479 days (production keep mask), through the de-seasonalisation, the daily means and `box_pierce`, 4,000 fields (`k6r6/probes/p5_boxpierce.py`; a 1,000-field verification run agrees within its Monte Carlo error):
- mean Q 6.889 (χ²₇: 7); 99th percentile 18.13 (χ²₇: 18.48); P(Q > 18.42) = 0.0090; pooled-of-three 99th 38.53 (χ²₂₁: 38.93);
- the 5 harmonic coefficients cost no degrees of freedom: against χ²₂, which Box & Pierce's m − p − q rule would give if misapplied, KS p ≈ 0;
- Ljung–Box differs from Box–Pierce by 0.11% at this D.

The registered bands, 18.42 and 38.94, were measured on `scripts/study1_phase4_fidelity_sizing.py`'s 1998-08-04, 5,478-day grid (2026-09-26, first entry). Re-measured here on the main set, they stand within the Monte Carlo error of a 2,000-field basis (pooled band SD 0.70, 95% range [37.51, 40.28]), and they agree with χ²₇'s (18.48) and χ²₂₁'s (38.93) 99th percentiles within that error: under χ² their sizes are 0.0102 and 0.0100. *(Corrected 2026-10-02, review, chunk 6, round 8, L5: this said they "equal" the percentiles.)*

### What this does not establish

- **Run-level heterogeneity.** Both recall constructions plant every run alike; the real scan's runs may differ in how visible a plant is, which would lower the effective degrees of freedom further. The recall replicate itself will show it.
- **Box–Pierce on the real archive.** Days with outages carry fewer windows and noisier means; heteroscedastic days can inflate Q through variance alone. Outcome 5's text counts clustered outages deliberately, so this was not pursued.

## 2026-10-02 (fourth entry) — the structure response's re-fit moves by one ULP between BLAS kernels; the composition's comparison reads it to 1e-12

**Why.** The `controls/runners/` chunk-6 linear lens, pass B (finding LB2). Amendment 2026-10-02 (sixth entry) has composition re-fit the structure response from stage 1's statistics and refuse a stage-2 record whose response differs. As built, it compared by exact float equality. `fit_structure_response` solves a 3×3 system per kind through `np.linalg.solve`, that is OpenBLAS's LAPACK, whose kernel follows the host CPU. `fit-response` runs on the login node; composition may run elsewhere. This entry measures the spread that sets the tolerance (amendment 2026-10-02, seventh entry).

**Measurement.**
- **Machine:** an Intel i7-9750H, with `OPENBLAS_CORETYPE` forced to Sandybridge, Haswell, Nehalem and Prescott and then left at its default. SkylakeX (AVX-512) does not run on this CPU.
- **Statistics:** 200 synthetic sets, one designed archive per kind with 280,000 windows each, true quadratic plus N(0, 0.05) noise.
- **Probe:** `k6r8b/probes/p11_refit_rate.py`, kept at `k6r8bv/`. It writes each fit's six coefficients in hex.

| pair | fits differing | max relative difference | max \|difference\| / largest coefficient |
|---|---|---|---|
| Sandybridge vs each of the other four | 169 / 200 | 1.76e-16 | 1.39e-16 |
| Haswell, Nehalem, Prescott, default (any pair) | 0 / 200 | 0 | 0 |

**End to end** (`k6r8b/probes/p10_refit_across_kernels.py`): stage-1 statistics and a stage-2 record carrying the Sandybridge fit, then composed through the real `compose`.
- Under exact equality the record composed on the Sandybridge kernel and was refused on the default one ("type_i_weekly_1_00000 was run with another response").
- At the adopted tolerance it composes on both.

**What it means.** The re-fit is deterministic per kernel, not across hosts. Two kernels differ by one ULP of a coefficient, in most fits. Exact equality therefore made the §6.8.5 verdict composable only under the fitting host's kernel, and the cure the sixth entry named (re-fit, re-run stage 2) would not help when composition ran elsewhere again.

**The tolerance.** `RESPONSE_REFIT_RTOL = 1e-12` of the re-fit's largest coefficient.
- It is about 7,000 times the measured spread.
- It is far below the smallest change the tests treat as a different response: a 2⁻²⁰ shift of a coefficient near 0.1, about 1e-5 of it, and 2¹⁴ ULPs of the largest coefficient, at least 1.8e-12 of it.
- A change to the fit's design, weighting or solver moves the coefficients by amounts the data set, not rounding. That was argued, not measured here; the measured bound is the tests' smallest refused change, above.

### What this does not establish

- **AVX-512 kernels.** SkylakeX and later kernels could not be run here, and Atlas's compute nodes do not report their CPU model. The tolerance covers them by argument only: a 3×3 solve whose relative spread is 1.8e-16 on four kernels has about four orders of headroom.
- **The real statistics' conditioning.** The probe's synthetic designed archives approximate the production ones, which have about 280k windows per level. A worse-conditioned system would widen the spread; the production fit's coefficients will be read when composition runs.
- **Other platforms' NumPy builds** (MKL, Accelerate). Only this OpenBLAS build was measured.

## 2026-10-06 — §6.8.5 stage 1, the fidelity scans and the recall replicate's fit are complete; the structure response is fitted

**Why this was opened.** Stage 2 reads the structure response fitted from stage 1's designed archives,
so the fit is a measurement that steers it. This entry also records what the rest of the production
run cost, beside the third to fifth 2026-09-26 entries' estimates.

### Provenance

- **Stage 1:** Atlas array **1012468[]**, 75 tasks, clone `~/gcpsig-p4run` at `64b64ad` (guard
  `8a813c4`), finished by 2026-10-02. All 75 records are in `~/s1_phase4_control/records/`. They
  carry `git_head: null` (git 1.8.3); their logs attest `64b64ad` (amendment 2026-10-02, fourth entry).
- **The response:** `scripts/study1_phase4_control_run.py fit-response`, run on the login node
  `atlas9-c01` from the same clone, 2026-10-06 20:08 +08. It writes `records/response.json`.
- **Fidelity scans:** array **1012811[]**, 15 blocks, clone `~/gcpsig-p4scan` at `6744972`, 2026-10-02.
- **Recall replicate, emit and fit:** job **1013278**, clone `~/gcpsig-p4recall` at `9857518` (guard
  `dc5278c`), 2026-10-03 05:33–12:34, exit 0.

### What it measured

**The structure response** (stage 2's input):

| term | variance | variance² | mean | mean² | lag | lag² |
|---|---|---|---|---|---|---|
| coefficient | 0.16394 | 0.00233 | 0.00087 | 0.00787 | 0.00070 | 0.00469 |

The kNN score answers a variance change linearly and strongly, and mean and lag shifts almost only
through their squares, as a sign-blind score should. Current main's `fit_response` re-fits these
from the same record on another machine (the laptop) to the bit: the largest difference is 0, against
`RESPONSE_REFIT_RTOL` × the largest coefficient = 1.6e-13 (2026-10-02, fourth entry).

**Costs:**

| part | measured | estimate |
|---|---|---|
| kNN tasks (70 × 100 archives) | 8.3–23.0 h each, median 12.4 h; **10,846 core-hours** | ≈10.6 h each, ≈8,300 core-hours (2026-09-26, fifth entry) |
| kNN worker memory | 1.12 GB at most | ≈1 GB |
| median kNN task by model | era 10.3, Dec. seasonal 11.1, Mar. seasonal 12.2, all 12.6, diurnal 12.6, weekly 13.6, New Year 14.5 h | — |
| fidelity scan blocks (15) | 3.1–13.9 h each, median 8.0 h; no window skipped | ≈9 h |
| recall replicate emit | 5,185 s for 5,479 days | — |
| recall replicate fit | 157,795 holdout windows; job 7.0 h, 25.3 GB | ≈4.7 h (the fidelity fits) |

The recall replicate planted 21,915,900 seconds at the aligned placement and 22,067,400 at the
independent one.

### What it means

- **Stage 2 can run, and its records will compose.** The response it reads re-fits exactly under
  current main, which is what composition checks.
- **The slowest kNN task took 23.0 h of a 24 h walltime.** Every task finished, but the margin was
  under an hour. Any re-run of stage 1 should ask for more walltime: it is near-free, and a walltime
  kill loses the whole task.
- **(a-iii) cost 30% more than estimated.** The models differ: New Year and weekly archives run
  longest.

### What this does not establish

- **Any part of the verdict.** Stage 2 (arrays 1016959[] and 1016960[]) and the recall scan
  (1016961[], blocks 15–19) were submitted 2026-10-06. The control is read at composition, when every
  part is in.
- **Why one kNN task took 23 h.** The per-model medians span 10–15 h; the tail was not examined.

## 2026-10-07 — the §6.8.5 control composed at production scale: it passes every part; the weekly arm's p-values are uniform in the 0.01 tail and not in the body

**Why this was opened.** This is the §6.8.5 verdict: the control that keeps Outcomes 1, 4, 5 and 13
reachable as confirmatory outcomes (§10's map). It is recorded with the reading of one thing the
verdict reports and does not gate: three structured arms' K–S p, which is near zero.

### Provenance

- **Stage 2:** arrays **1016959[]** (indices 0–5, 48 GB) and **1016960[]** (6–7, 192 GB), clone
  `~/gcpsig-p4run` at `64b64ad`, 2026-10-06, all exit 0. `all_1` peaked at 130 GB of 192.
- **Recall scan:** array **1016961[]**, blocks 15–19, clone `~/gcpsig-p4recall` at `9857518`, all exit
  0, no window skipped.
- **Composition:** `scripts/study1_phase4_control_run.py compose --record-logs ~/s1_phase4_control/logs
  --scan-dir ~/s1_phase4_control/scan --fidelity-commit 6744972 --recall-commit 9857518` (full shas
  in the run), from a clone `~/gcpsig-p4compose` at **`497d36e`**, on the login node `atlas9-c01`,
  2026-10-07 07:29–07:30 +08, 33 s, 0.66 GB. Every record's commit is read from its job's log, and
  the fidelity and recall commits from their blocks' provenance (15 blocks at `6744972`, 5 at
  `9857518`).
- **The verdict:** `~/s1_phase4_control/verdict/phase4_enrichment_control_verdict.json`, md5
  `597e34da0c10c511bfaf35fa79bd1388`, copied with the 84 records to
  `results/phase4_enrichment_control_2026-10-07/` (not committed; whether verdicts are committed is a
  lock-in question).
- **The lock-in gate's reading of it,** at `497d36e` on the laptop: the span, calendar, record and
  commit audits return no failure, (a) re-derives from the recorded counts as passed, and the config
  echo matches `PREREGISTERED_DEFAULTS`.
- **The weekly reading:** `scripts/study1_phase4_weekly_alignment.py --calendar C --records DIR`, on
  the laptop.

### What it measured

**The verdict: `passed = True`, `synthetic_stand_in = False`, no failure reason.**

| part | commit (from logs) |
|---|---|
| type-I arms, positive placements, kNN cross-check, response | `64b64ad` |
| fidelity, diurnality | `6744972` |
| recall | `9857518` |

**(a-i) and (a-ii)**, 9,900 replicates each; an arm fails at 133 rejections:

| arm | p < 0.01 | rate | binomial p | K–S p |
|---|---|---|---|---|
| null substrate | 89 | 0.0090 | 0.856 | 0.986 |
| era | 114 | 0.0115 | 0.074 | 0.045 |
| seasonal, December | 92 | 0.0093 | 0.774 | 0.288 |
| seasonal, March | 111 | 0.0112 | 0.124 | 0.153 |
| New Year | 48 | 0.0048 | 1.000 | 4e-88 |
| weekly | 77 | 0.0078 | 0.991 | 0 |
| diurnal | 95 | 0.0096 | 0.671 | 0.242 |
| all, with bursts | 98 | 0.0099 | 0.554 | 1e-35 |

**(a-iii)**, headline rejections in 1,000 kNN archives (fail at 22): era 18, December 12, March 13,
New Year 1, weekly 9, diurnal 11, all 10.

**(a-iv)**: Q = 10.44, 2.09, 2.36; **pooled 14.89**, against the band of 38.94. Lag-1 correlation
0.593 in each replicate (modelled 2/3), lag-2 0.265 (modelled 1/3). Headline p 0.992, 0.238, 0.658.

**(b)**, 800 replicates per placement and magnitude:

| magnitude | aligned, central window | magnitude | aligned, whole run | independent, whole run |
|---|---|---|---|---|
| 0 | 0.010 | 0 | 0.010 | 0.005 |
| 0.5 | 0.064 | 0.01 | 0.121 | 0.005 |
| 1.0 | 0.249 | 0.02 | 0.480 | 0.010 |
| 2.0 | 0.824 | 0.04 | 0.989 | 0.009 |
| 4.0 | 1.000 | 0.08 | 1.000 | 0.003 |

ToD-matched: 0.0025. **Scan recall:** aligned +1.1571 over 424 runs, independent +1.1507 over 437
runs; the difference, 0.0064, is 0.94 of the run-clustered SE (0.0069). Equal.

**(c)**, reported: ACF at 24 h 0.0013; time-of-day amplitude 0.038 normal-score units.

**Costs:** stage 2, 128.5 core-hours reserved (124.0 CPU-hours used); the recall scan, 317.1
reserved (166.5 used), blocks 3.3–8.0 h, 27 GB at most.

**The p-value shapes** from the records (the fraction of each arm's 9,900 p below each level):

| arm | 0.01 | 0.05 | 0.10 | 0.25 | 0.50 | mean p |
|---|---|---|---|---|---|---|
| null substrate | 0.0090 | 0.0509 | 0.1000 | 0.248 | 0.502 | 0.500 |
| New Year | 0.0048 | 0.0270 | 0.0586 | 0.175 | 0.401 | 0.571 |
| **weekly** | 0.0078 | **0.0599** | **0.1390** | **0.388** | **0.714** | 0.363 |
| **all, with bursts** | 0.0099 | 0.0551 | 0.1161 | 0.295 | 0.559 | 0.458 |

The other four arms are within binomial error of uniform at every level.

**Where the weekday mix goes.** The whole-day shift null keeps time of day and not day of week. For
a weekday profile in the scores, the script ranks the registered calendar's own weekday mix among
all 5,478 shifts, using a first-order proxy for the §6.6 statistic (each event's mean profile value
over its windows, weighted by √n). That rank is where the test's p goes as the profile grows. The
410 headline events begin on Mon–Sun 48, 45, 51, 58, **75**, 69, 64 times. *(Corrected 2026-10-07,
the same day: this read 45, 50, 50, 58, 82, 61, 64, which counts the weekday of each event's first
overlapping window. That window can begin up to 600 s before the event, and 86 of the 410 start at
00:00 UTC, so it put them on the day before. The script now counts the events' own starts. The
limit-p table below reads every window and is unaffected. Splitting each window that straddles
midnight across its two days by time, as the production covariate does, moves no entry by more than
0.011: Friday 0.076 → 0.085, Saturday 0.085 → 0.075, Tuesday-low unchanged at 0.012.)*

| profile | raised | lowered |
|---|---|---|
| **weekend vs weekday (the modelled shape)** | **0.269** | **0.734** |
| Monday alone | 0.684 | 0.319 |
| Tuesday alone | 0.991 | **0.012** |
| Wednesday alone | 0.598 | 0.409 |
| Thursday alone | 0.545 | 0.458 |
| Friday alone | **0.076** | 0.929 |
| Saturday alone | **0.085** | 0.917 |
| Sunday alone | 0.700 | 0.303 |

### What it means

- **The §6.8.5 control passes, on the production construction, at production scale.** No part of
  (a) fails, so Outcomes 1, 4, 5 and 13 stay reachable as confirmatory outcomes. (b) has no shortfall:
  both aligned placements reach full power at their top magnitude; the independent and ToD-matched
  placements stay at or below α; scan recall is equal.
- **Recall agrees with its measurement.** +1.157 and +1.151 against +1.133 and +1.182 at the same
  share on the same plant (2026-09-28, second entry). Production's clustered SE puts three SEs at
  0.021, tighter than the ≈ 0.03 estimated there.
- **The weekly arm's p is calibrated where the decision reads it and not elsewhere.** At 0.01 the arm
  sits at 0.0078. Above that it runs hot: 0.060 at 0.05 (4.5 binomial SEs above) and 0.139 at 0.10.
  `all_1`, which carries the same weekly structure, does the same more weakly. Phase 4 decides only
  at p < 0.01 (§6.6), and the K–S is reported, not gated (amendment 2026-10-02). So no decision moves.
  A p-value between 0.01 and 0.5 from the real archive, though, is not evidence of enrichment if the
  archive carries a weekly profile. New Year's non-uniformity runs the other way (conservative
  throughout), as its exclusion from the headline predicts.
- **The mechanism is the weekday mix, and on this calendar it protects the 0.01 tail against the
  modelled shape only.** Under a weekend-vs-weekday profile of either sign and any size, p tends to
  0.27 or 0.73, never to 0.01; `weekly_1`'s mean p of 0.363 is part of the way to 0.27. Other shapes
  rank the calendar near the edge. A Tuesday that scores low sends the proxy's p to 0.012; a raised
  Friday or Saturday, to 0.08. Such a profile, if strong enough, would inflate the 0.01 tail.
  (a-ii)'s "weekly structure" is the adoption measurement's weekend shape (`phase4_fields`:
  weekends +1.0, weekdays −0.4, in units of the amplitude), and nothing in the protocol fixes the
  shape. The 2026-10-02 statement that the K–S is calibrated on the main set's lattice still holds for
  the null substrate (0.986). A field with cross-day structure is not shift-invariant, which is
  what (a-ii) exists to probe.
- **The real scan's window overlap is weaker than the score model's.** Lag-1 is 0.593 against 2/3,
  lag-2 0.265 against 1/3, identically in all three replicates. The kNN score answers the shared
  blocks less than linearly. §6.6's per-event SD uses the modelled values. That only changes how
  events are weighted: an event's SD is overstated by 3.6% (a 3-window run) to 5.1% (long runs), and
  the shift null stays exact (2026-09-26, §2).

### What this does not establish

- **Anything about the real archive.** This is the control. The real-archive Phase 4 has not run.
- **The 0.01 rate under a weekly profile of another shape.** The table above is a first-order proxy.
  It ignores the scored-window mask, the harmonic fit, the per-event lag terms and the kNN score's
  non-linear response. It gives the direction and the limit, not the rate at any amplitude. A
  score-level arm carrying a Tuesday-low (or Friday-high) profile, at 9,900 replicates for about 20
  core-hours like `weekly_1`'s, would measure the rate.
- **Whether the real archive has a weekday profile, or of what shape.** §7.4 Outcome 13's
  pre-committed diagnostic (the week-shift null) is the protocol's answer to weekly structure behind
  a label-free enrichment. It applies to Outcome 13 only.
- **Scan recall on more than one replicate.** One replicate, by design.
- **The pseudorandom stream.** (a-iv) on GCP's pseudorandom data is read when that stream is wired.
- **Durability of the scan chunks.** The 7.3 GB of fidelity and recall chunks the verdict reads are on
  `/hpctmp`, which is purgeable. The records and the verdict are also in home and on the laptop; the
  chunks are not.

## 2026-10-07 (second entry) — weekday profiles the weekly arm does not model inflate the headline fourfold to sixfold at the modelled size; a profile that strong is glaring in Outcome 5's Q

**Why this was opened.** The first entry today found the `weekly_1` arm calibrated at 0.01 and hot above
it, and a first-order proxy put the registered calendar near the edge of its shift distribution for a
low Tuesday (limit p 0.012) and a high Friday (0.076–0.085). The project lead asked for both shapes to
be measured on the production construction. The reading rule was fixed in the script's docstring
(`123a0d8`) before the run: each shape is read at 0.01 against (a)'s own arm rule, 133 of 9,900; at
or above it, the shift null's 0.01 tail depends on the shape of weekly structure the archive may carry,
and that is a protocol question for the lead. Neither outcome changes the registered control, which
passed, or any cut.

### Provenance

- `scripts/study1_phase4_weekday_profiles.py` (`123a0d8`): `phase4_type_i_block`'s replicate for
  `weekly_1`, on `weekly_1`'s own streams (`default_rng([seed, stream(weekly_1), r])`), with the weekly
  day profile replaced. The three shapes therefore see the same null fields and gaps: a paired design.
  - `weekend`: the modelled shape (+1.0 weekends, −0.4 weekdays, in units of A_W), the control.
  - `tuesday_low`, `friday_high`: one weekday moved against the other six at the weekend shape's size —
    zero mean over the week and the same SD across days, √0.4. The moved day sits at ∓1.549, the rest
    at ±0.258.
- **The control reproduced the production record bit for bit**: 12 of 12 replicates in each Atlas job
  and 18 of 18 on the laptop (offsets 0 and 5000), largest difference 0. A 1e-15 change to the record
  stops the run (exit 4), checked locally through the PBS file.
- Atlas array **1017375[]** (PBS `fd2f983`, clone `~/gcpsig-p4wday` at `fd2f983`), nodes
  `cnode-33-43-20` and `cnode-33-43-46`, 2026-10-07 07:59–08:46 +08, both exit 0, 44–46 min at 12
  workers, 3.9 GB. The response is stage 1's (`records/response.json`), the calendar the registered one.
- Artifacts `results/phase4_weekday_profiles_2026-10-07/` (md5 `86e67d35…` Tuesday, `f55b389e…`
  Friday). `summarise … --baseline` reads them against the production `weekly_1` record.
- **Visibility:** `scripts/study1_phase4_weekday_visibility.py`, laptop, the same replicate with the
  profile scaled, through `build_aggregate_score_field` and `cross_day_structure` (Outcome 5's Q).

### What it measured

| arm, 9,900 replicates each | p < 0.01 | rate [Wilson 95%] | p < 0.05 | p < 0.10 | median p |
|---|---|---|---|---|---|
| `weekly_1` (production record, the weekend shape) | 77 | 0.0078 [0.0062, 0.0097] | 0.060 | 0.139 | — |
| **Tuesday-low** | **606** | **0.0612** [0.0567, 0.0661] | 0.229 | 0.372 | 0.160 |
| **Friday-high** | **407** | **0.0411** [0.0374, 0.0452] | 0.175 | 0.314 | 0.191 |

Both are far past (a)'s line of 133. Paired over the 9,900 replicates, every `weekly_1` rejection is
also a rejection under both other shapes (77 shared; 529 and 330 more; none the other way).

Outcome 5's Q on the same fields (three replicates per cell; band 18.42):

| size (× the modelled weekly size) | none | weekend | Tuesday-low | Friday-high |
|---|---|---|---|---|
| 0 | 3.2–8.3 | | | |
| 0.1 | | 4.9–12.2 | 3.3–11.5 | 4.2–10.6 |
| 0.3 | | 69–107 | 43–66 | 46–76 |
| 1 | | 2,318–2,688 | 1,506–1,585 | 1,580–1,746 |

### What it means

- **The pre-committed rule is triggered.** The shift null's 0.01 tail is protected against the modelled
  weekend shape and not against weekday structure in general. At the size (a-ii) already models, a low
  Tuesday multiplies the headline's Type-I by six and a high Friday by four. The proxy picked out both
  shapes; it says where p tends as the profile grows, not the rate at any one size.
- **The mechanism is the one diagnosed in the first entry.** Whole-day shifts keep time of day, not
  day of week; the registered calendar's weekday mix sits near the edge of its shifts for these shapes.
  Nothing else in the replicate differs from `weekly_1`'s.
- **A profile that strong is glaring on the real archive.** At the modelled size Outcome 5's Q runs
  1,500–2,700 against a band of 18.42, and at 0.3× still 43–107. At 0.1× it is indistinguishable from
  none. So the open question is the inflation at sizes the Q cannot see.
- **This is the lead's decision.** The registered control passed as registered, and the verdict
  stands. What changes is what §6.6's construction can claim. Candidate remedies, none measured here:
  a label-free day-of-week term in the de-seasonalisation, beside the harmonic; a week-shift null (782
  shifts, which also keeps day of week; it is already Outcome 13's diagnostic); or keeping the
  construction, measuring the inflation at 0.1× and 0.3× to set a tolerance, and pre-registering a
  real-archive weekday check against it.

### What this does not establish

- **The rate at any other size.** Only the modelled size was run. Where the inflation falls below
  (a)'s line, against the 0.1× at which Q stops seeing the profile, is unmeasured.
- **The size match.** The two shapes match the weekend shape's SD across days. Their moved day
  deviates 1.55× as far as the weekend's raised days do. Matched on the largest deviation instead, they
  would be 0.65× as large.
- **Other shapes.** One weekday moved alone, in two cases. The proxy table of the first entry ranks the
  others; a two-day or weekend-plus-Friday profile was not run.
- **Anything about the real archive's weekday structure**, which is unknown until Phase 1 reads it.
- **The Q readings' spread.** Three replicates per cell; they bound the visibility, not a rate.

## 2026-10-07 (third entry) — the `full` and `central` rules combined, read from job 1010189's stored replicates: one decision buys ~60 points against a concentrated effect for ~4 against a spread one

**Why this was opened.** The project lead asked whether Phase 4 should run under both window rules,
`full` (adopted) and `central` (weak against spread effects, strong against concentrated ones). The
answer turns on what one combined decision costs and whether two separate decisions inflate Type-I.
Job 1010189 (2026-09-23) computed both rules on the same archives and stored every replicate's p, so
this is a read-out of existing artifacts; nothing was run.

### Provenance

- `results/phase4_fullrule_rescue_2026-09-21/task_*.npz`, axis layout from
  `scripts/study1_phase4_fullrule_rescue.py` (`p[rep, cell, variant, geometry, choice, null]`; the
  Type-I tasks have no cell axis, `p[rep, variant, geometry, choice, null]`, corrected 2026-10-21, the `scripts/` round, chunk 2, lens 2,
  C10).
  Read at `dsh` · `excl` · day null, the adopted configuration, for `full` and `central`.
- Combined decision read conservatively as Bonferroni: reject when either rule's p ≤ 0.005. The exact
  single-step min-p over the shift group needs every shift's statistic, which the task files do not
  keep; it is at least as powerful.
- The central rule's weekday exposure was ranked with
  `scripts/study1_phase4_weekly_alignment.py --central` (one window per event, centred nearest the
  midpoint of its first registered window, as `phase4_enrichment_control.central_position`).

### What it read

Power, 200 replicates per cell (±0.03), α = 0.01:

| cell | `full` | `central` | combined (either ≤ 0.005) | either ≤ 0.01, uncorrected |
|---|---|---|---|---|
| no effect | 0.010 | 0.005 | 0.000 | 0.015 |
| netvar spread 1× / ½× | 0.895 / 0.325 | 0.075 / 0.030 | **0.855 / 0.225** | 0.895 / 0.340 |
| netvar concentrated 1× / ½× | 0.085 / 0.035 | 0.740 / 0.200 | **0.690 / 0.150** | 0.765 / 0.220 |
| volatility spread 1× / ½× | 0.775 / 0.235 | 0.065 / 0.025 | **0.690 / 0.160** | 0.780 / 0.255 |
| volatility concentrated 1× / ½× | 0.060 / 0.025 | 0.635 / 0.140 | **0.545 / 0.105** | 0.655 / 0.165 |
| push, every cell | 0.010 | 0.005–0.010 | 0.000 | 0.015–0.020 |

Type-I at α = 0.01 under 1010189's non-stationary models:

| model (replicates) | `full` | `central` | combined (≤ 0.005) | either ≤ 0.01 | Spearman(p_full, p_central) |
|---|---|---|---|---|---|
| New Year 0.1× (400) | 0.0075 | 0.0075 | 0.0075 | 0.0125 | 0.14 |
| New Year 0.3× (400) | 0.0050 | 0.0075 | 0.0075 | 0.0125 | 0.33 |
| New Year 1.0× (200) | 0.000 | 0.000 | 0.000 | 0.000 | 0.24 |
| era 1× (200) | 0.035 | 0.010 | 0.015 | 0.040 | 0.34 |
| seasonal 0.3× (200) | 0.000 | 0.020 | 0.010 | 0.020 | 0.29 |
| mix 1× (200) | 0.005 | 0.005 | 0.010 | 0.010 | 0.19 |

(The era row's 0.035 is the cell resolved NOMINAL on 1,200 fresh archives, 2026-09-25.)

The proxy's limit p for the central rule (full rule's in brackets; smaller is more exposed): Friday +
Saturday raised 0.027 (0.032), Friday raised 0.051 (0.076), Tuesday lowered 0.075 (0.012), Saturday
raised 0.159 (0.085), the modelled weekend shape 0.31 (0.27).

### What it means

- **One combined decision is the right form, two separate ones are not.** The rules are weakly
  correlated under the null (Spearman 0.14–0.34), so their false positives largely add. "Either at
  0.01" ran 0.010–0.040 where each rule alone ran 0.000–0.035.
- **The trade is lopsided.** Against a concentrated correlation effect at 1×, power goes from 0.085
  (`full`) to 0.690. Against a spread one it falls from 0.895 to 0.855. Volatility loses more (0.775 →
  0.690 spread). At ½× each cell keeps two-thirds to three-quarters of its better rule's power.
- **The weekday exposure differs by rule.** Friday + Saturday raised is the most exposing shape for
  `central` and the second for `full`. At the weekend shape's size it is that shape moved one day
  earlier (+1.0 Friday and Saturday, −0.4 otherwise).

### What this does not establish

- **The combined test's own calibration or power on the production construction.** These archives score
  the holdout windows and have no production gaps; the central window is the first registered window's;
  the combination is Bonferroni, not the exact min-p. The measurement plan in
  `docs/preregistration_design_notes.md` (2026-10-07) is what settles them.
- **Concentrated effects away from the event's centre.** The concentrated profile was planted in the
  central window, which flatters `central`.
- **Anything about the real archive.**

## 2026-10-08 — the combined design measured (M2, M3): every weekday remedy is calibrated on all 17 arms; R1 reads min-p · HW · D, 0.036 above the week-shift null

**Why this was opened.** This is the read-out of M2 and M3 from the measurement plan the owner approved
on 2026-10-07 (`docs/preregistration_design_notes.md`, 2026-10-07). It applies the plan's readings,
fixed before any replicate. It adopts nothing: the registered §6.8.5 verdict, the §6.6 test and every
cut are unchanged until the owner decides and an amendment is written.

### Provenance

- **M2, Type-I at score level.** Script `scripts/study1_phase4_combined_design.py` at `6f1a0da`.
  Arrays **1017622[]** (arms 0–6) and **1017623[]** (8–16) ran from PBS `0bcd8a7`. `all_1` ran as job
  **1018064** at 4 workers in 64 GB, from the PBS file of `b9c5df4` (blob `630504a`, written out of
  that commit). It replaced 1017624, which asked for 192 GB and never started. Every task ran from
  clone `~/gcpsig-p4comb` at **`0bcd8a7`**, whose `src/` and script equal the pin. Its log records
  that HEAD, not `b9c5df4`: main's `src/` had moved on, and the guard refuses a moved `src/`. Every
  task passed the M1 `check`. Arms 0–9 each reproduced their production record on the first 12
  replicates, 12 of 12 identical: arms 0–7 (`all_1` included) against `~/s1_phase4_control/records`,
  the weekday arms 8–9 against job 1017375. 9,900 replicates per arm, all exit 0.
  Local copies: `results/phase4_combined_design_2026-10-07/`, with the summary in `summary_m2.txt`.
- **M3, power.** Script `scripts/study1_phase4_combined_power.py` at `a94fd2f`, PBS `dc77168`, clone
  `~/gcpsig-p4cpow`, array **1017629[]**: 16 tasks × 25 = 400 replicates, all exit 0. Replicates
  0–199 (tasks 0–7) reproduced job 1010189's stored `full` and `central` p exactly with the gaps off,
  200 of 200; 1010189 kept no replicate above 199. Local copies:
  `results/phase4_combined_power_2026-10-07/`, with the summary in `summary_m3.txt`.
- **Cost.** 937 core-hours for M3 and `all_1`, plus 313 for M2's other 16 arms.
- **R1's paired difference** is the mean over the 400 replicates of each replicate's mean rejection
  across the eight non-push cells, taken as a difference between configurations. Its standard error is
  a bootstrap over replicates (20,000 resamples, seed 20261008). The SE is reported beside the reading;
  it is not part of the rule.

### What it measured

**M2:** rejections at 0.01 per 9,900 replicates. Bold marks a count at or above (a)'s line of 133.

| arm | `full.H.D` | `cen.H.D` | `min-p.H.D` | `full.H.W` | `cen.H.W` | `min-p.H.W` | `full.HW.D` | `cen.HW.D` | `min-p.HW.D` | `full.HW.W` | `cen.HW.W` | `min-p.HW.W` | Q > 18.42 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `null_substrate` | 89 | 102 | 86 | 86 | 92 | 71 | 90 | 102 | 84 | 86 | 91 | 71 | 0.010 |
| `era_1` | 114 | 96 | 90 | 100 | 80 | 75 | 116 | 96 | 90 | 100 | 80 | 75 | 1.000 |
| `seasonal_december_1` | 92 | 100 | 88 | 75 | 93 | 73 | 92 | 100 | 87 | 75 | 93 | 73 | 0.011 |
| `seasonal_march_1` | 111 | 111 | 113 | 95 | 97 | 97 | 108 | 111 | 115 | 95 | 96 | 97 | 0.012 |
| `newyear_1` | 48 | 80 | 58 | 50 | 75 | 43 | 47 | 80 | 58 | 50 | 75 | 43 | 0.607 |
| `weekly_1` | 77 | 129 | 93 | 92 | 78 | 74 | 101 | 94 | 96 | 90 | 84 | 79 | 1.000 |
| `diurnal_1` | 95 | 103 | 101 | 85 | 100 | 80 | 94 | 103 | 97 | 85 | 100 | 80 | 0.011 |
| `all_1` | 98 | 120 | 103 | 74 | 81 | 57 | 86 | 89 | 83 | 74 | 78 | 58 | 1.000 |
| `tuesday_low_1` | **606** | **151** | **435** | 94 | 84 | 75 | 102 | 94 | 97 | 92 | 84 | 79 | 1.000 |
| `friday_high_1` | **407** | **165** | **291** | 91 | 78 | 75 | 99 | 93 | 95 | 91 | 83 | 79 | 1.000 |
| `fri_sat_high_1` | **830** | **202** | **544** | 92 | 79 | 72 | 101 | 93 | 96 | 90 | 83 | 79 | 1.000 |
| `tuesday_low_0.1` | **137** | 95 | 120 | 91 | 83 | 79 | 101 | 94 | 96 | 91 | 83 | 79 | 0.018 |
| `tuesday_low_0.2` | **186** | 100 | **144** | 91 | 84 | 79 | 101 | 94 | 96 | 91 | 83 | 79 | 0.332 |
| `tuesday_low_0.3` | **227** | 106 | **176** | 91 | 83 | 79 | 101 | 94 | 96 | 91 | 84 | 79 | 0.995 |
| `fri_sat_high_0.1` | **152** | 97 | 127 | 92 | 83 | 79 | 101 | 93 | 96 | 91 | 83 | 79 | 0.025 |
| `fri_sat_high_0.2` | **217** | 105 | **166** | 92 | 83 | 78 | 101 | 93 | 96 | 91 | 83 | 79 | 0.611 |
| `fri_sat_high_0.3` | **298** | 111 | **214** | 92 | 83 | 78 | 101 | 93 | 96 | 91 | 83 | 79 | 1.000 |

**M3:** power at 0.01, 400 replicates per cell (about ±0.025 at these powers). The other six
configurations are in `summary_m3.txt`. Under W or HW, `full` and `central` move from their H · D
values by at most 0.020 in any cell (`central` · H · W, netvar concentrated 1×). Every push cell is
at or below 0.013 in every configuration.

| cell | `full.H.D` | `cen.H.D` | `min-p.H.D` | `min-p.H.W` | `min-p.HW.D` | `min-p.HW.W` |
|---|---|---|---|---|---|---|
| null | 0.007 | 0.010 | 0.003 | 0.000 | 0.003 | 0.000 |
| netvar spread x1 | 0.855 | 0.068 | 0.805 | 0.750 | 0.802 | 0.750 |
| netvar spread x0.5 | 0.265 | 0.022 | 0.205 | 0.180 | 0.203 | 0.180 |
| netvar concentrated x1 | 0.050 | 0.685 | 0.575 | 0.525 | 0.575 | 0.525 |
| netvar concentrated x0.5 | 0.018 | 0.172 | 0.128 | 0.113 | 0.128 | 0.115 |
| volatility spread x1 | 0.710 | 0.058 | 0.650 | 0.598 | 0.655 | 0.598 |
| volatility spread x0.5 | 0.200 | 0.015 | 0.133 | 0.113 | 0.140 | 0.115 |
| volatility concentrated x1 | 0.040 | 0.527 | 0.455 | 0.407 | 0.455 | 0.405 |
| volatility concentrated x0.5 | 0.015 | 0.140 | 0.090 | 0.077 | 0.092 | 0.077 |
| **mean of the eight** | **0.269** | **0.211** | **0.380** | **0.345** | **0.381** | **0.346** |

Bonferroni (either rule at p ≤ 0.005) is reported beside the min-p, as D1 requires. Its mean over the
eight cells is 0.379 / 0.344 / 0.381 / 0.344 under H · D / H · W / HW · D / HW · W, and it beats the
min-p in no cell.

### The readings

- **Calibrated.** Every configuration with a weekday remedy (H · W, HW · D, HW · W) stays under 133 on
  all 17 arms, for each of `full`, `central` and min-p; the highest count is 116. Under H · D, `full`
  fails all nine weekday arms, and the min-p fails seven of them, passing only the two 0.1× arms (120,
  127). So the calibrated combined configurations are min-p · H · W, min-p · HW · D and min-p · HW · W.
- **R1 → min-p · HW · D.** It has the highest mean over the eight non-push cells: 0.381, against 0.345
  for min-p · H · W and 0.346 for min-p · HW · W. The paired difference to H · W is **+0.036** (SE 0.004,
  95% interval 0.028 to 0.044), clear of the 0.02 margin. So the tie-break the owner fixed on
  2026-10-07, which prefers H · W within 0.02, does not apply.
- **R2** does not apply: combined configurations are calibrated on every arm.
- **R3 stays ruled out.** `full` · H · D fails both 0.1× weekday arms (137, 152). There, Q exceeds 18.42
  in only 1.8% and 2.5% of replicates.

### What it means

- **The weekday fix itself costs almost no power.** min-p · HW · D (0.381) and min-p · H · D (0.380)
  are the same within noise, and HW changes `full` by +0.002. HW adds six weekday terms to the same
  least-squares fit on 5,479 day means.
- **Whole-week shifts cost power, and only in the min-p.** Under W, `full` loses 0.007 and the min-p
  loses 0.035. The shift lattice explains most of it. With 783 positions, the largest attainable p
  under 0.01 is 7/783 = 0.0089; with 5,479 it is 54/5,479 = 0.0099. M2 shows the consequence: across
  the 17 arms, the W min-p rejects 0.0075 of replicates on average, against 0.0094 for min-p · HW · D.
  Taking the smaller of two p-values on a coarse lattice also produces ties that count against the
  calendar. That is a likely second cause, not measured.
- **Against the adopted test** (`full` · H · D, 0.269), min-p · HW · D gains 0.112 on the eight-cell
  mean. Concentrated 1× rises from 0.050 to 0.575 (netvar) and from 0.040 to 0.455 (volatility). Spread
  1× falls from 0.855 to 0.802 and from 0.710 to 0.655.
- **The production construction costs concentrated power** compared with the third 2026-10-07 entry's
  read of 1010189: `central` alone against netvar concentrated 1× falls from 0.740 to 0.685. Here the
  holdout is the corpus and is never scored, the production gaps apply, and each registered window's
  central 900 s is read (D2 (b)).

### What this does not establish

- **Robustness to weekday structure other than a mean profile.** HW removes weekday means only, first
  order in the day means. W is invariant by construction to every weekday-locked structure, including a
  weekday change in variance or in within-day shape. All of M2's weekday arms are mean profiles, so M2
  cannot tell the two remedies apart on anything else. The owner trades R1's 0.036 against that
  broader invariance.
- **Concentrated effects away from the event's centre.** As before, the concentrated profile was
  planted in the central window, which flatters `central` and the min-p.
- **Anything about the real archive**, including its weekday structure.
- **The corrected calendar.** Every M2 run here read `~/s1_phase4_control/calendar.json`, the calendar
  of every §6.8.5 run (event digest `e34d7c83…`). *(This read "every run"; M3 did not. Its power
  replicates read job 1010189's 2026-09-19 calendar, 409 headline events, on
  `targeted_power`'s 5,474-day grid of 782 weeks without padding: the `scripts/` round, lens 1, K3;
  amendment 2026-10-21.)* That calendar predates the amendment of 2026-10-08
  (seventh entry), so three of event #96's five windows sit five days early. That is one event of the
  410. The amendment marks the earlier Phase-4 entries **unmeasured** for this reason; this entry
  stands the same way. M2b keeps this calendar so that its arms stay comparable with these. The
  §6.8.5 re-run after adoption reads the corrected one.

## 2026-10-08 (second entry) — M2b: weekday-locked structure that is not a mean profile inflates HW · D past (a)'s line; the week-shift null holds on all 20 arms, so R1 now reads min-p · H · W

**Why this was opened.** This is the read-out of M2b, the plan of 2026-10-08
(`docs/preregistration_design_notes.md`), which the owner approved in outline before any replicate.
The first 2026-10-08 entry read **min-p · HW · D** from 17 arms. All nine of its weekday arms were
weekday-mean profiles, which HW removes by construction. This measures HW · D on weekday-locked
structure that is not a mean profile, where it is exposed. It adopts nothing.

### Provenance

- **Jobs.** Array **1018212[]** (indices 18–19, 12 workers, 48 GB) and job **1018213** (index 17, 4
  workers, 64 GB, peak 45 GB). PBS `91d953f`, script pin `501552a`, clone `~/gcpsig-p4lock` at
  `91d953f`, cloned from GitHub. 9,900 replicates per arm, all exit 0. 72 core-hours.
- **Every task passed the M1 `check`.** That includes M2b's ten new checks: the diurnal covariates equal
  production's `diurnal_1` exactly on their days, are zero elsewhere, and the two masks sum to it; the
  locked bursts start only on Fridays and Saturdays, at the modelled rate; and W is constant on a
  weekday-locked within-day pattern while D is not. Each check is paired with a variant shown to fail.
- **The clone's `src/` differs from M2's `0bcd8a7`.** Every definition that survives in the drifted
  modules M2 imports is identical in the AST, and the event digest is unchanged (`e34d7c83…`). Before
  its arm, each task reproduced `weekly_1`'s production record on its first 12 replicates, 12 of 12
  identical (`preflight/`).
- **Calendar.** The same as M2's, which predates the amendment of 2026-10-08 (seventh entry; #96),
  kept so the 20 arms are comparable. See the first 2026-10-08 entry.
- **Local copies.** `results/phase4_combined_design_2026-10-07/`, with all 20 arms summarised in
  `summary_m2_all20.txt`.

### What it measured

Rejections at 0.01 per 9,900 replicates. Bold marks a count at or above (a)'s line of 133. Across the
17 M2 arms, min-p · HW · D averaged 92.6, `full` · HW · D 96.6 and min-p · H · W 74.4.

| arm | `full.H.D` | `cen.H.D` | `min-p.H.D` | `full.H.W` | `cen.H.W` | `min-p.H.W` | `full.HW.D` | `cen.HW.D` | `min-p.HW.D` | `full.HW.W` | `cen.HW.W` | `min-p.HW.W` | Q > 18.42 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `fri_sat_bursts_1` | **219** | 110 | **183** | 108 | 87 | 103 | **143** | 95 | **139** | 108 | 88 | 102 | 0.956 |
| `fri_sat_diurnal_1` | 70 | 68 | 69 | 90 | 85 | 79 | 68 | 68 | 67 | 90 | 85 | 79 | 0.010 |
| `sun_thu_diurnal_1` | 127 | 112 | 121 | 92 | 80 | 76 | 131 | 113 | 125 | 92 | 79 | 76 | 0.010 |

The highest count each configuration reaches over all 20 arms:
- **Under H · W:** `full` 108, `central` 100, min-p 103.
- **Under HW · W:** `full` 108, `central` 100, min-p 102.
- **Under HW · D:** `full` **143**, `central` 113, min-p **139**.

Under HW · D, `full` and min-p fail on `fri_sat_bursts_1` alone, and `central` does not fail.

### The reading (fixed before any replicate)

- **min-p · HW · D is not calibrated.** It reaches 139 on `fri_sat_bursts_1`. A test whose size is
  exactly 0.01 does that in about 1 run in 13,000 (8e-5). `full` · HW · D reaches 143 (2e-5).
- **R1 over all 20 arms → min-p · H · W.** The combined configurations calibrated on every arm are
  min-p · H · W and min-p · HW · W, at 0.345 and 0.346 mean M3 power over the eight non-push cells. Their
  paired difference is +0.0003 (SE 0.0005), inside 0.02. So the one with fewer changes wins: H · W, the
  week-shift null, which the owner's tie-break of 2026-10-07 also prefers.
- R2 does not apply. R3 stays ruled out.

### What it means

- **HW protects against weekday means, and against nothing else that is locked to the weekday.**
  - What is left after the weekday means are removed leaks through whole-day shifts. That happens
    because the calendar's weekday mix is uneven, and every day shift changes it.
  - Ratios here are to the nominal 99 rejections a size-0.01 test expects.
  - Bursts on Fridays and Saturdays inflate HW · D to 1.4× (min-p 139, `full` 143): what they leave
    behind is extra spread on the days the calendar over-represents.
  - The daily cycle on Sunday to Thursday inflates it to 1.26× (min-p 125, `full` 131). That is under
    the line but above nominal: 6e-3 and 1e-3 at size 0.01.
  - The mirror arm, Friday + Saturday only, deflates it to 0.68× (67–68), as the complement predicts.
- **Week shifts are immune, as constructed.** Their highest count over the three arms is 108, at
  nominal (0.19 at size 0.01). Under the burst arm, the W min-p rises from its usual conservative 0.0075
  to 0.0104. That is at the nominal rate, not above it; why it rises was not examined.
- **Q sees the bursts and not the cycle.** Outcome 5's Q exceeds 18.42 in 95.6% of burst replicates, so
  structure of that kind would announce itself on the real archive. It exceeds 18.42 in 1.0% of the
  daily-cycle replicates, so the cycle would not.
- **The price of the week-shift null** is R1's 0.036 against min-p · HW · D, which is no longer
  calibrated. Against today's test (`full` · H · D, 0.269), min-p · H · W gains 0.076: concentrated 1×
  0.050 → 0.525 (netvar) and 0.040 → 0.407 (volatility); spread 1× 0.855 → 0.750 and 0.710 → 0.598.

### What this does not establish

- **Larger weekday-locked structure.** Not needed for H · W: the week-shift null is invariant to any
  weekday-locked structure by construction, and the measurement agrees.
- **The centre of a multi-window event.** M2, M2b and M3 use D2 (b), each registered window's centre.
  §5.3 now centres a multi-window event on its median registered second (amendment 2026-10-08, seventh
  entry). Whether Phase 4's `central` rule follows it is for the owner at adoption.
- **Anything about the real archive**, including its weekday structure. The run is also subject to the
  calendar caveat above.

## 2026-10-09 — M4: max-T gains 0.0175 over min-p under week shifts, under the 0.02 margin; the reading is min-p · H · W with §5.3's centre

**Why this was opened.** This is the read-out of M4, the plan of 2026-10-09
(`docs/preregistration_design_notes.md`), approved by the owner before any replicate. Under week
shifts the min-p had lost 0.035 of mean power to its day-shift twin, where each rule alone lost 0.007.
This measures the single-step max-T, which compares the larger of the two standardised statistics and
so does not tie. Both candidates use the `central` window the owner chose: §5.3's median-second
window, one per event. It adopts nothing.

### Provenance

- **Jobs.** Each read M2's or M3's own replicates under seven H · W configurations:
  - power array **1018565[]**, 16 tasks;
  - M2 arms **1018566** (`all_1`) and **1018567** (`fri_sat_bursts_1`), each at 4 workers in 64 GB;
  - the other 18 arms as arrays **1018568[]**, **1018569[]** and **1018570[]**.
- **Code.** Script `scripts/study1_phase4_maxt.py` at `991d39d`, PBS `cfb0953`, clone
  `~/gcpsig-p4maxt` at `cfb0953`, cloned from GitHub.
- **Outcome.** All 36 subjobs exited 0, at a cost of 1,073 core-hours.
- **Every task passed the M1 checks.**
  - max-T equals a brute-force transcription exactly at every shift; the same comparison against the
    minimum fails.
  - The §5.3 window equals production's `centred_window_start` on all 410 headline events and on a
    hand-computed case, where a first-window selection fails.
  - `central53` is always one of D2 (b)'s windows.
- **The controls hold everywhere.**
  - `full`, `central` and min-p · H · W (D2 (b)) equal M2's recorded p on all 9,900 replicates of all
    20 arms, and M3's in every cell of all 400 replicates.
  - M3's replicates 0–199 again reproduced job 1010189 exactly.
  - So no code change since M2 moved a single p-value.
- **Local copies.** `results/phase4_maxt_2026-10-09/` (md5 verified against Atlas), with the output of
  `summarise` in `summary.txt`.
- **Calendar.** The Type-I arms as M2's, so the first 2026-10-08 entry's caveat applies. The power
  cells read M3's replicates, on 1010189's 2026-09-19 calendar (409 headline events) and a 5,474-day
  grid. *(This read "As M2's" for both: the `scripts/` round, lens 1, K3; amendment 2026-10-21.)*

### What it measured

Type-I over the 20 arms: rejections at 0.01 per 9,900; the line is 133.

| | `full` | `central` (D2 b) | min-p (D2 b) | max-T (D2 b) | `central53` | **min-p53** | **max-T53** |
|---|---|---|---|---|---|---|---|
| mean over 20 arms | 88.7 | 84.4 | 76.1 | 89.0 | 83.2 | 74.1 | 86.9 |
| highest | 108 | 100 | 103 | 108 | 99 | **98** | **109** |

Power at 0.01, 400 replicates; push cells at or below 0.013 in every configuration.

| cell | `full` | min-p53 | max-T53 |
|---|---|---|---|
| netvar spread 1× / ½× | 0.850 / 0.263 | 0.748 / 0.180 | 0.748 / 0.168 |
| netvar concentrated 1× / ½× | 0.045 / 0.013 | 0.525 / 0.100 | 0.580 / 0.140 |
| volatility spread 1× / ½× | 0.700 / 0.182 | 0.598 / 0.113 | 0.595 / 0.100 |
| volatility concentrated 1× / ½× | 0.030 / 0.013 | 0.388 / 0.087 | 0.450 / 0.098 |
| **mean of the eight** | 0.262 | **0.342** | **0.360** |

### The reading (fixed before any replicate)

- **Both candidates are calibrated** on all 20 arms: min-p53 reaches at most 98, max-T53 at most 109.
- **max-T53 − min-p53 = +0.0175** as a paired mean over the eight non-push cells. The bootstrap SE over
  replicates is 0.0036, with a 95% interval of 0.011 to 0.025 (20,000 resamples, seed 20261009). That
  is short of the 0.02 margin.
- **The reading is min-p · H · W, with §5.3's centre.** The margin was fixed before any replicate. A
  gain this close to it is not grounds to move it (`CLAUDE.md`, do-not list).

### What it means

- **max-T's gain is real, and smaller than the tie argument predicted.** It recovers 0.0175 of the
  0.035, not most of it.
  - It gains on concentrated effects (+0.042 averaged over the four concentrated cells) and loses a
    little on spread ones (−0.007).
  - Under the min-p a concentrated effect needs the `central` rule's p to clear the ladder's coarse
    steps. Under max-T the larger statistic carries it directly.
- **Most of max-T's gain is that it runs closer to nominal.** It rejects 86.9 times per 9,900 against
  the min-p's 74.1, both well under the line. The min-p's ties cost it size, and the size cost it
  power.
- **§5.3's centre costs 0.002–0.003 of mean power** against D2 (b): min-p 0.345 → 0.342, max-T 0.362 →
  0.360. That is the artefact the plan named: 1010189's generators plant concentrated effects at the
  first registered window's centre, and for 9 of the 12 multi-window events §5.3 reads another window.
- **Against today's test** (`full` · H · D, 0.269 in M3), min-p · H · W with §5.3's centre gains 0.073.
  Concentrated 1× goes from 0.050 to 0.525 (netvar) and from 0.040 to 0.388 (volatility); spread 1×
  falls from 0.855 to 0.748 and from 0.710 to 0.598.

### What this does not establish

- **max-T's gain on effect shapes outside M3's twelve cells.** The 0.0175 is M3's, and it is mostly
  concentrated-cell power.
- **The adopted design on the corrected calendar, or under the full §6.8.5 control.** That is the
  §6.8.5 re-run, after the amendment.
- **Anything about the real archive.**

## 2026-10-09 (second entry) — the adopted §6.6 built in production: it reproduces the M4 measurement's p exactly on 900 replicates

**Why this was opened.** The amendment that adopts min-p · H · W with §5.3's centre builds the test
into `gcpsig.anomaly.enrichment.aggregate_enrichment`. A production build that differs from the
construction the test was measured on would leave the measurements describing a different test. This
checks the two against each other.

### Provenance

- **Script.** `scripts/study1_phase4_build_conformance.py`, on the build branch, run locally, 3
  workers. It regenerates M2's score-level replicates from their streams, runs the production
  aggregate on each, and compares its `full` and `central` p and its min-p with M4's recorded
  `full`, `central53` and `minp53` (`results/phase4_maxt_2026-10-09/m2/`).
- **Scope.** The 18 arms without bursts, replicates 0–49 each, on the registered calendar (digest
  `e34d7c83…`). `all_1` and `fri_sat_bursts_1` need about 11 GB a worker, more than the laptop has.
- **Log.** `results/phase4_build_conformance_2026-10-09/conformance.log`.

### What it measured

**900 of 900 replicates identical** in all three p-values, on every arm. Every replicate ran 782
shifts, and no shift lacked a statistic.

### What it means

- The production aggregate is the measured test: the same fields, the same event sets (the §5.3
  window, the week circle padded with two unscored days), and the same arithmetic, to the bit.
- The measurements of 2026-10-08 and 2026-10-09 therefore describe the test production computes, for
  every arm checked.

### What this does not establish

- **The burst arms.** They were not checked here. They differ from the other arms only in how the
  field is generated, which the M2 controls already matched bit for bit.
- **M3's power replicates.** They read the same engine on kNN archives. M4 matched M3's records there,
  and this build matches M4's engine on M2.
- **The rest of the §6.8.5 control under the new statistic.** That is the re-run.

## 2026-10-16 — the §6.8.5 control re-run under the adopted §6.6 test, on the re-registered calendar: it passes every part, and the weekly arm is now uniform in the body

**Why this was opened.** Amendment 2026-10-10 replaced §6.6's statistic with the min-p of the `full`
and `central` rules under whole-week shifts. Its second entry re-registered the calendar with the
2026-10-08 window repairs. Both made the 2026-10-07 verdict a verdict for a test and a calendar that
no longer exist, and the amendment owes this re-run before lock-in. It keeps each kNN archive's score
field, so that a later change to the statistic can re-read the 7,000 archives rather than regenerate
them.

### Provenance

- **Clone and commit.** `~/gcpsig-p4run2` at **`95acd4d`** (the PBS pinned to `2c84993`'s code). This
  time every record carries its own `git_head`, and every job log names the same commit.
- **Calendar.** `~/s1_phase4_control_v2/calendar.json`, file sha256 `8eda165f…`, events digest
  `11fe5e93…`: 411 headline events (410 before; #72 added, #223 and #274 reshaped, #96 re-dated).
- **Stage 1:** array **1019435[]**, 75 tasks, submitted 2026-10-10 18:47 +08, all exit 0. 10,906
  core-hours reserved (12 cores a task); the longest task took 23.1 h; no worker exceeded 1.2 GB.
  The kNN tasks kept 7,000 fields as int32 ranks, 6,311,936 bytes each: 44.2 GB, 56 GB allocated in
  `/hpctmp/e1353371/s1_phase4_knn_fields`.
- **Stage 2:** **1019608[]** (indices 0–5), **1019609** (index 7, the ToD-matched placement) and
  **1019610** (index 6, `all_1`, 4 workers in 64 GB; 46 GB peak, 11.3 GB a worker), all exit 0, 97
  core-hours. They waited in the queue from 2026-10-11 to 2026-10-15.
- **Recall replicate:** emit-and-fit **1019434** (10.5 h), scan **1019611[]** (blocks 15–19, 3.2–5.7
  h each), all exit 0, about 407 core-hours.
- **Fidelity scans:** reused, not re-run. `rep00`–`rep02` are links to the first run's chunks (jobs
  1012516 and 1012811[], `6744972`), as prepared with the re-run.
- **Composition:** `scripts/study1_phase4_control_run.py compose --record-logs ~/s1_phase4_control_v2/logs
  --scan-dir ~/s1_phase4_control_v2/scan --fidelity-commit 6744972 --recall-commit 95acd4d` (full shas in
  `~/s1_phase4_control_v2/compose_p4.sh`), from a clone `~/gcpsig-p4compose2` at **`4fbe50c`**, on the
  login node `atlas9-c01`, 2026-10-16 17:39–17:42 +08, 3 min 14 s, 0.55 GB. `src/gcpsig/controls`,
  `src/gcpsig/anomaly` and both run scripts are unchanged between `95acd4d` and `4fbe50c`.
- **The verdict:** `~/s1_phase4_control_v2/verdict/phase4_enrichment_control_verdict.json`, md5
  `417d485efe1fa829ab83b00c51f8eed0`, copied with the 84 records and the calendar to
  `results/phase4_enrichment_control_2026-10-16/` (not committed).
- **The lock-in gate's reading of it,** at `4fbe50c` on the laptop: the span, calendar, record and commit
  audits return no failure, (a) re-derives from the recorded counts as passed, and the config echo
  matches `PREREGISTERED_DEFAULTS` on all six keys.
- **The lattice reading:** `scripts/study1_phase4_week_lattice.py`, on the laptop, seed `20261016`,
  14 s; log `results/phase4_week_lattice_2026-10-16/week_lattice.log`.

### What it measured

**The verdict: `passed = True`, `synthetic_stand_in = False`, no failure reason.**

| part | commit | source |
|---|---|---|
| type-I arms, positive placements, kNN cross-check, response | `95acd4d` | record |
| recall | `95acd4d` | log |
| fidelity, diurnality | `6744972` | log |

**(a-i) and (a-ii)**, 9,900 replicates each; an arm fails at 133 rejections. The first run's counts
(the replaced test, the old calendar) are beside them.

| arm | p < 0.01 | rate | binomial p | K–S p | 2026-10-07 |
|---|---|---|---|---|---|
| null substrate | 62 | 0.0063 | 1.000 | 0.046 | 89 |
| era | 89 | 0.0090 | 0.856 | 0.075 | 114 |
| seasonal, December | 70 | 0.0071 | 0.999 | 0.917 | 92 |
| seasonal, March | 97 | 0.0098 | 0.594 | 0.174 | 111 |
| New Year | 50 | 0.0051 | 1.000 | 9e-58 | 48 |
| weekly | 87 | 0.0088 | 0.899 | 0.180 | 77 |
| diurnal | 79 | 0.0080 | 0.983 | 0.599 | 95 |
| all, with bursts | 70 | 0.0071 | 0.999 | 3e-17 | 98 |

**(a-iii)**, headline rejections in 1,000 kNN archives (fail at 22): era 18, December 11, March 8, New
Year 3, weekly 7, diurnal 15, all 8 (first run: 18, 12, 13, 1, 9, 11, 10).

**(a-iv)**: Q = 10.44, 2.09, 2.36; **pooled 14.89**, against the band of 38.94. Q, both lag
correlations and (c) are bit-identical to the first verdict's, since the chunks are the same and none
of them reads the calendar. The headline p, which does, is 0.997, 0.332 and 0.757 (first run 0.992,
0.238, 0.658).

**(b)**, 800 replicates per placement and magnitude; the first run's power in brackets:

| magnitude | aligned, central window | magnitude | aligned, whole run | independent, whole run |
|---|---|---|---|---|
| 0 | 0.006 (0.010) | 0 | 0.010 (0.010) | 0.004 (0.005) |
| 0.5 | **1.000** (0.064) | 0.01 | 0.066 (0.121) | 0.004 (0.005) |
| 1.0 | 1.000 (0.249) | 0.02 | **0.340** (0.480) | 0.009 (0.010) |
| 2.0 | 1.000 (0.824) | 0.04 | 0.964 (0.989) | 0.005 (0.009) |
| 4.0 | 1.000 (1.000) | 0.08 | 1.000 (1.000) | 0.003 (0.003) |

ToD-matched: 0.0025. **Scan recall:** aligned +1.2004 over 450 runs, independent +1.1976 over 461; the
difference, 0.0028, is 0.35 of the run-clustered SE (0.0079). Equal.

**(c)**, reported: ACF at 24 h 0.0013; time-of-day amplitude 0.038 normal-score units.

**The p-value shapes** (the fraction of each arm's 9,900 p below each level):

| arm | 0.01 | 0.05 | 0.10 | 0.25 | 0.50 | mean p | 2026-10-07: 0.05, 0.10, mean |
|---|---|---|---|---|---|---|---|
| null substrate | 0.0063 | 0.0496 | 0.0982 | 0.247 | 0.496 | 0.504 | 0.0509, 0.1000, 0.500 |
| New Year | 0.0051 | 0.0331 | 0.0676 | 0.190 | 0.422 | 0.556 | 0.0270, 0.0586, 0.571 |
| **weekly** | 0.0088 | **0.0503** | **0.0998** | **0.248** | **0.510** | **0.497** | 0.0599, 0.1390, 0.363 |
| all, with bursts | 0.0071 | 0.0403 | 0.0854 | 0.223 | 0.458 | 0.530 | 0.0551, 0.1161, 0.458 |

The other four arms are within binomial error of uniform at every level, as before.

**The lattice.** Every p is a multiple of 1/783, and almost only of its even multiples. Counts at
k/783 for k = 1, …, 7, summed over the eight arms: 2, 162, 5, 205, 17, 191, 22. A p of 1/783 needs the
calendar to top both rules at once. Otherwise the shifts that top the other rule tie the calendar's
min-p and count against it. `scripts/study1_phase4_week_lattice.py` brackets the effect between two
exchangeable models:

| model | size at 0.01 | K–S rejects at 0.05 (9,900 p, 2,000 replicates) |
|---|---|---|
| one rule (no ties) | 0.00894 = 7/783 | 0.064 (SE 0.006) |
| independent rules | 0.00769, exact | 0.072 (SE 0.006) |

The independent model's mass at k/783 per 9,900 replicates is 0.0, 25.3, 0.1, 25.1, 0.2, 25.3, 0.4,
checked by 2,000,000 Monte Carlo draws (size 0.00772 against the exact 0.00769). The test's two rules
are correlated, since `central`'s window lies inside `full`'s, so its size sits between the two.
*(Corrected 2026-10-21, the `scripts/` round's lens 6, F2: the independent row said "the most ties".
Negatively dependent rules tie more: at ρ = −0.9 exactly 6 positions reach C ≤ 7 in every
realisation, a size of 6/783 = 0.00766. The bracket holds under any dependence all the same. Each
step in m adds at most two positions to the union of the two rules' top-m sets, so 6 or 7 positions
reach C ≤ 7 in every realisation, and the size lies in [6/783, 7/783]. This was checked by
simulation at ρ = −0.9, 0, 0.5 and 0.95, with seed 777101.)*

### What it means

> **A re-read, not an independent test (2026-10-21).** The (a-i) and (a-ii) arms here drew the
> streams the §6.6 design measurements had drawn. Replicate r of each arm is the field M2 and M4
> read as their replicate r, so the arms re-read the replicates the adopted test was chosen on:
> the p-values correlate with M4's at 0.976–0.991 per arm, and 471 of the 604 rejections are among
> M4's 558 (2026-10-21, this file). Amendment 2026-10-21 re-runs the eight arms on fresh streams;
> the re-run passes (2026-10-21, second entry).
> The lock-in gate refuses this verdict, whose echo states no streams. The bullets below are left as
> written. Where they read (a), and the weekly arm's uniformity in particular, they describe a
> reproduction of M4's arms on the re-registered calendar, not a new observation. (a-iii), (a-iv),
> (b) and (c) are unaffected.

- **The §6.8.5 control passes under the adopted test, on the re-registered calendar, at production
  scale.** No part of (a) fails, so Outcomes 1, 4, 5 and 13 stay reachable as confirmatory outcomes
  (§10's map). (b) has no shortfall: both aligned placements reach full power at their top magnitude,
  the independent and ToD-matched placements stay at or below α, and scan recall is equal.
- **The adoption fixed what it was adopted for.** Under whole-day shifts the weekly arm ran hot above
  the 0.01 tail (0.060 at 0.05, 0.139 at 0.10, mean p 0.363). Under whole-week shifts it is uniform:
  0.0503, 0.0998, mean 0.497, K–S 0.180 where it was 0. `all_1`, which carries the same weekly
  structure, moved from hot to conservative. New Year stays conservative throughout, as its exclusion
  from the headline predicts.
- **The arms' rates at 0.01 are what the lattice allows.** A calibrated arm's expected count is 76 to
  89 of 9,900. Seven arms read 62–97, and the eight average 75.5, beside M4's 74.1 over its 20 arms
  for the same rule (2026-10-09). New Year reads 50, below even the lower bracket, as it did under
  the old test. The null substrate's 62 has a lower-tail probability of 0.055 at the lower bracket's
  size, unremarkable over eight arms. Its K–S p of 0.046 is unremarkable too: on this lattice the K–S
  rejects a calibrated arm 6.4–7.2% of the time at 0.05, not the 5.7% measured on the whole-day
  lattice of 5,479 positions (2026-10-02).
- **The cost is power against effects spread over a whole run.** At the curve's middle the aligned
  whole-run placement falls from 0.480 to 0.340 at magnitude 0.02, and from 0.121 to 0.066 at 0.01.
  Both versions reach 0.96–1.00 at 0.04. The fall is of the size M4 measured at score level for the
  same rule against the replaced one: spread 1× from 0.855 to 0.748 (netvar) and from 0.710 to 0.598
  (volatility), with another plant (2026-10-09). That entry traced part of it to the ties: the min-p
  runs under nominal size, and "the size cost it power". Against the central window the adopted test
  reaches 1.000 from magnitude 0.5, where the old test read 0.064. (b) decides only at the top
  magnitude, so neither change moves the verdict.
- **The structure response re-fits to the first run's exactly.** All six coefficients are equal, and
  `response.json` is identical between the two record sets.

### What this does not establish

- **Anything about the real archive.** This is the control. The real-archive Phase 4 has not run.
- **The central-window power as a power against real concentrated effects.** The central placement
  plants in the very window the `central` rule reads, which flatters `central` and the min-p (as the
  2026-10-08 entry says of M3). An effect concentrated away from the window's centre is not measured.
- **The weekday profiles of the 2026-10-07 second entry, on this calendar.** M4 read them under the
  adopted rule on the old calendar, where no arm of the 20 exceeded 98 of 9,900 (2026-10-09). They
  were not re-run here, and amendment 2026-10-10 (second entry) leaves them **unmeasured**.
- **The test's own size at 0.01.** The two models bracket it. Where it lies inside the bracket depends
  on how correlated the two rules are, which neither model represents. *(2026-10-21: the bracket
  holds under any dependence, and the 2026-10-21 records place the size at about 0.0078; see the
  correction above and the 2026-10-21 second entry.)*
- **The pseudorandom stream.** (a-iv) on GCP's pseudorandom data is read when that stream is wired.
- **Durability: settled the same day.** The records, calendar and verdict are in Atlas home and on the
  laptop. The 7,000 kept fields and the four scan replicates the verdict reads (`rep00`–`rep02` from
  the first run, this run's `rep03`; 268 files, 6.8 GB) were on purgeable `/hpctmp` only. At the
  owner's request both were copied to Vanda project storage,
  `/Project_Storage/CFP-05/CFP05-SF-180/study1_phase4/` (`knn_fields/`, and `scan/` in the layout
  `compose --scan-dir` reads), by rsync from the Vanda login node's mount of Atlas `/hpctmp`. Beside
  them are a `README.txt` and one `MD5SUMS`, the checksums computed on Atlas from the source files
  with paths relative to that directory. `md5sum -c MD5SUMS` there passes for all 7,268 files. The
  first run's own recall replicate (`s1_phase4_scan/rep03`, `9857518`) belongs to the superseded
  verdict and was not copied.

## 2026-10-21 — the §6.8.5 control's Type-I arms re-read the replicates the adopted §6.6 design was chosen on

**Why this was opened.** The `scripts/` round's lens 1 (commitments; finding K1, 2026-10-20) read
that `scripts/study1_phase4_combined_design.py` drew its null and structured arms through the
control's own stream helper, `phase4_enrichment_control._rng`, as both weekday scripts did. M4
(`study1_phase4_maxt.py`) and the build's conformance draw through `combined_design._scores`. If
so, replicate r of each design measurement and replicate r of the gate's arm are one field, and the
2026-10-16 (a) re-reads the data the adopted test was chosen on. This entry measures that from the
records. It changes no part of the control and no cut. The owner decided on it the same day
(amendment 2026-10-21).

### Provenance

- **Script.** `scripts/study1_phase4_stream_reuse.py`, its two readings `reuse` and `draws`, on the
  laptop at this entry's commit, 2026-10-21. `reuse` takes 1.5 s; `draws` takes 8 s an arm. It has no
  seed of its own: it reads records, and re-draws replicates from the streams they were drawn on.
- **Records read.**
  - The 2026-10-16 verdict's records and calendar, `results/phase4_enrichment_control_2026-10-16/`.
  - M4's per-arm records, `results/phase4_maxt_2026-10-09/m2/<arm>.json`, column `minp53` (the
    adopted test).
  - The calendar before the 2026-10-08 repairs, which the 2026-10-07 verdict and M4 read:
    `results/phase4_enrichment_control_2026-10-07/calendar.json`, events digest `e34d7c83…`.
- **The lens's reading.** Its own scratch scripts gave the same numbers; this script is their
  committed form.

### What it measured

**One field, two readings.** Replicates 0–2 of `null_substrate` and of `weekly_1` were drawn from
the design measurements' streams (`DESIGN_MEASUREMENT_STREAMS`) and read by the production aggregate:

- On the re-registered calendar, all six equal the gate's recorded p bit for bit.
- On the calendar before the repairs, all six equal M4's recorded `minp53` p bit for bit.

So both records were drawn from those streams, each read on its own calendar.

**The reuse, per arm.** 9,900 replicates each; rejections at 0.01, against a line of 133:

| arm | gate, 2026-10-16 | M4, 2026-10-09 | shared | corr(p) | equal p |
|---|---|---|---|---|---|
| null substrate | 62 | 72 | 53 | 0.9906 | 332 |
| era | 89 | 74 | 62 | 0.9762 | 246 |
| seasonal, December | 70 | 72 | 60 | 0.9906 | 268 |
| seasonal, March | 97 | 87 | 77 | 0.9905 | 287 |
| New Year | 50 | 45 | 39 | 0.9904 | 288 |
| weekly | 87 | 74 | 69 | 0.9898 | 296 |
| diurnal | 79 | 71 | 59 | 0.9901 | 300 |
| all, with bursts | 70 | 63 | 52 | 0.9812 | 246 |
| **total** | **604** | **558** | **471** | | |

The two record sets differ only in the calendar: four of 411 events, those the 2026-10-08 repairs
touched. Independent fields would correlate near 0 and share about 4.4 rejections in all, the sum
over arms of the two counts' product over 9,900.

### What it means

- **The 2026-10-16 (a-i) and (a-ii) re-read the selection data.** M2, M2b and M4 chose the adopted
  test partly on these eight arms, which are eight of their 20. The gate read the same fields again,
  at a correlation of about 0.99: 471 of its 604 rejections had already been seen by the selection.
- **The stake is the record more than the verdict.** The design was not chosen on these arms' Type-I
  alone. Every weekday remedy was calibrated on all 17 arms (2026-10-08), and the reading rule chose
  on power and invariance. A passing calibration read again is not evidence that it was tuned to
  pass. But the verdict is described as the test of the adopted design, and that description needs
  replicates the design was not chosen on.
- **The weekly arm's uniformity** (2026-10-16: "the adoption fixed what it was adopted for") is the
  field M4's weekly arm already showed, read on a calendar four events different. It is a
  reproduction, not a new observation.
- **(a-iii), (a-iv), (b) and (c) drew no stream a design measurement read.** Their streams are 30–34
  (placements and recall), 40–46 (kNN archives), 60–62 (response archives) and the real-scan
  replicates. The design measurements read the fitted response, a parameter of the score model, and
  drew none of its archives.

### What this does not establish

- **That the adopted test is miscalibrated.** Nothing here suggests it: every arm passes in both
  readings.
- **What fresh streams show.** That is the re-run amendment 2026-10-21 owes, on streams 101 and
  110–116, fixed before any replicate.
- **That no other gating control shares streams with the measurements that chose its design.** Only
  §6.8.5 was read. An AST walk of `scripts/` for underscore-prefixed names imported from
  `gcpsig.controls` finds 17 imports, four of them by scripts that seed through a control runner:
  - `scripts/study1_protocol_null_rate.py` reproduces the §9 calibration's replicate construction
    (checked equal to `_run_replicate`) on its own seed slot, 21, to measure a null rate. It chose
    no design, so the rule does not reach it. *(Corrected 2026-10-23: this said it reproduces the
    calibration's replicates, which in a stream audit reads as reusing their draws; it draws none
    of them. The `scripts/` round, chunk 4a, lens 2, C4.)*
  - `scripts/study1_xor_edge.py` seeds through `_control_id_int`, salted away from the §6.8.4
    verdict's seed by `EDGE_SALT`, for exactly this reason (its docstring).
  - `scripts/study1_subpath_signature_exploration.py` and `scripts/study1_subpath_origin_defect.py`
    draw `_run_replicate_level` at arm slots 8 and 11, which `event_set_calibration` reserves for
    scripts.
  - **Slot 7, and slots 1–6.** The 2026-07-11 per-level follow-up, a design measurement run from
    outside the repository, drew slot 7 (`docs/phase6_diagnostics.md`, "Per-level power
    follow-up"). The Outcome-8 verdict control has drawn slot 7 since 2026-07-18. Likewise the
    2026-07-10 production calibration, which rejected the whole-window construction, drew slots 1–6
    on the same 11-point grid at c = 1.0 that today's §9 pass 1 reads. A replicate's seed is keyed
    on (seed, arm, ρ, c, replicate), so the keys coincide. The draws do not: until `2eb5529`
    (amendment 2026-08-21) each group's windows were seeded per chunk (`seed_seq.spawn(n_chunks)`),
    and since then per window, which gives entirely different numbers at the same key (the
    simulator's docstring). Both July measurements ran under the per-chunk scheme, so no verdict
    computed at today's code shares their draws. The provisional Outcome-8 verdict of 2026-07-18
    ran under the same per-chunk scheme at slot 7 and may share the follow-up's null baseline
    draws, if the follow-up ran at c = 1.0, which its record does not state.
  - A design measurement that re-typed a seed formula rather than importing it would not be found
    this way.

  *(Corrected the same day, the `scripts/` round's lens 2, C2: this said the search found one
  script.)*

## 2026-10-21 (second entry) — the §6.8.5 Type-I arms re-run on fresh streams: every arm passes, the verdict passes, and the fields are independent of the ones the design was chosen on

**Why this was opened.** Amendment 2026-10-21 found that the 2026-10-16 verdict's (a-i) and (a-ii)
re-read the replicates the adopted §6.6 test was chosen on (the first entry of the day). The owner
decided on a re-run of the eight arms on streams no design measurement had read, 101 and 110–116.
They were fixed in `14e3bac` before any replicate, and the result was to be reported, whatever it
was. This is that run.

### Provenance

- **Code.** Clone `~/gcpsig-p4run3` at **`b4efe77`**, whose `src/` and control script equal `14e3bac`
  (the PBS guard `PRECOMMIT_SHA`). It was deployed by bundle, since nothing after `9314535` is on
  GitHub.
- **Jobs** (all exit 0):
  - stage-1 index 1, the null arm: **1024983**, 02:23–02:58 +08, 12 workers, 3.4 GB;
  - stage-2 indices 0–5: **1024984[]**, 02:58–04:30, 35–40 min each at 12 workers, 2.8–3.3 GB;
  - stage-2 index 6, `all_1`: **1024985**, 04:03–11:43, at 4 workers in 64 GB, 44.7 GB. This took
    7 h 40 min against the 2026-10-15 run's 4 h 11 min, on another node, with all four workers busy
    throughout (CPU time 4× wall time).
  - About 144 core-hours reserved: 52 for the seven light arms, 92 for `all_1`.
- **Records.** Every Type-I record names `b4efe77` and its arm's stream (101, 110–116). The other
  76 records (response, placements, kNN) are the 2026-10-16 run's, copied into
  `~/s1_phase4_control_v3/records` with its calendar (events digest `11fe5e93…`).
- **Scan parts.** Those of 2026-10-16 (`~/s1_phase4_control_v2/scan`). Their emission records were
  backfilled beside the fits from each replicate's own archive root, by `scan_run.py fit`
  (lenses 3 and 4). Both scan commits are read from the records: 6744972 for (a-iv) and (c),
  95acd4d for recall. The recall plant was checked against the registered calendar's on its
  generator, strength and planted-second totals. Its record predates the calendar digest, and the
  totals cannot see a window moved at its length, as #96's 2026-10-08 repair moved one; that the
  archive was planted on the registered calendar rests on its emit commit's pin (95acd4d,
  `MAIN_SET_CALENDAR_SHA256` = 8eda165f…, the calendar composed here). (This said "checked against
  the registered calendar"; the `scripts/` round, lens 8, L1.)
- **Composition.** `~/s1_phase4_control_v3/compose_p4.sh`, from clone `~/gcpsig-p4compose3` at
  **`f7a130a`**, on the login node `atlas9-c01`, 2026-10-21 11:44:29–11:45:28 +08, 59 s, 0.56 GB.
- **The verdict.** `~/s1_phase4_control_v3/verdict/phase4_enrichment_control_verdict.json`, md5
  `2340f74792ce2c6a24c2760b7f3050bc`, in Atlas home beside the records. Copied the same day, with the
  84 records, the calendar, the compose script and log, and the two readings and their logs, to
  `results/phase4_enrichment_control_2026-10-21/` (not committed). All 92 files are md5-checked
  against Atlas.
- **The readings.** `~/s1_phase4_control_v3/read_v3.py` (the verdict, the shapes and the gate) and
  `fresh_vs_v2.py` (the independence check), with their logs. No seed of their own: they read
  records.

### What it measured

**The verdict: `passed = True`, `synthetic_stand_in = False`, no failure reason.** The lock-in gate,
at `f7a130a`, raises no §6.8.5 finding and no config-audit failure. The echo's streams and each arm's
own match `TYPE_I_STREAMS`, and Outcomes 5 and 13 are reachable on it.

| part | commit | source |
|---|---|---|
| type-I arms | `b4efe77` | record |
| positive placements, kNN cross-check, response | `95acd4d` | record |
| recall | `95acd4d` | record (the scan's own records) |
| fidelity, diurnality | `6744972` | record (the scan's own records) |

**(a-i) and (a-ii)**, 9,900 replicates each; an arm fails at 133 rejections. Each arm is beside
2026-10-16's count, the re-read.

| arm | stream | p < 0.01 | rate | binomial p | K–S p | 2026-10-16 |
|---|---|---|---|---|---|---|
| null substrate | 101 | 82 | 0.0083 | 0.965 | 0.409 | 62 |
| era | 110 | 98 | 0.0099 | 0.554 | 0.199 | 89 |
| seasonal, December | 111 | 73 | 0.0074 | 0.997 | 0.519 | 70 |
| seasonal, March | 112 | 72 | 0.0073 | 0.998 | 0.114 | 97 |
| New Year | 113 | 52 | 0.0053 | 1.000 | 3e-46 | 50 |
| weekly | 114 | 78 | 0.0079 | 0.987 | 0.913 | 87 |
| diurnal | 115 | 74 | 0.0075 | 0.996 | 0.269 | 79 |
| all, with bursts | 116 | 63 | 0.0064 | 1.000 | 9e-11 | 70 |

(a-iii), (a-iv), (b) and (c) are 2026-10-16's records and read as they did.
- (a-iii): kNN rejections 18, 11, 8, 3, 7, 15 and 8 of 1,000, against 22.
- (a-iv): pooled Q 14.89, against 38.94.
- (b): ToD-matched 0.0025. Recall 1.2004 aligned and 1.1976 independent: equal.

**The p-value shapes** (the fraction of each arm's 9,900 p below each level):

| arm | 0.01 | 0.05 | 0.10 | 0.25 | 0.50 | mean p |
|---|---|---|---|---|---|---|
| null substrate | 0.0083 | 0.0501 | 0.1021 | 0.2546 | 0.5045 | 0.498 |
| era | 0.0099 | 0.0541 | 0.1060 | 0.2563 | 0.5019 | 0.497 |
| seasonal, December | 0.0074 | 0.0479 | 0.0977 | 0.2475 | 0.5024 | 0.499 |
| seasonal, March | 0.0073 | 0.0487 | 0.1012 | 0.2473 | 0.4925 | 0.504 |
| New Year | 0.0053 | 0.0363 | 0.0760 | 0.2023 | 0.4317 | 0.547 |
| **weekly** | 0.0079 | **0.0524** | **0.1024** | **0.2476** | **0.5005** | **0.501** |
| diurnal | 0.0075 | 0.0501 | 0.0997 | 0.2535 | 0.5072 | 0.495 |
| all, with bursts | 0.0064 | 0.0415 | 0.0856 | 0.2253 | 0.4717 | 0.524 |

**The fields are fresh.** Against the 2026-10-16 arms, replicate for replicate:
- the p-values correlate at −0.016 to +0.022 per arm, where the re-read correlated with M4's at
  0.976–0.991;
- 2 of the 592 rejections are shared with 2026-10-16's 604, where independent fields would share
  about 4.6.

### What it means

- **The §6.8.5 control passes on replicates the adopted design was not chosen on.** No part of (a)
  fails, so Outcomes 1, 4, 5 and 13 stay reachable as confirmatory outcomes, as far as this control
  decides them (§10's map). This verdict supersedes 2026-10-16's (a-i) and (a-ii).
- **The adoption's reading of the weekly arm holds on fresh draws.** The 2026-10-16 entry's
  uniformity was a reproduction of M4's arm. Here it is a new observation: 0.0524 at 0.05, 0.1024
  at 0.10, mean 0.501, K–S 0.913. `all_1`, which carries the same weekly structure, is conservative
  again, and New Year is conservative throughout, as its exclusion from the headline predicts.
- **The rates at 0.01, against the lattice: seven arms in or below the bracket, the era arm above
  it.**
  - The eight arms average 74.0 rejections of 9,900, beside 75.5 for the re-read and 74.1 for M4's
    20 arms. A calibrated arm's expected count on the week lattice is 76–89 (the 2026-10-16 entry's
    bracket). Seven of the eight are in or below it.
  - **The era arm's 98 is above it.** The records place the test's size at about 0.0078, from the
    share of their rejections on odd lattice steps, 30 of 592, read through a Gaussian-copula model
    of the two rules (the `scripts/` round's lens 6). At that size the era count's one-sided p is
    0.012, or 0.092 as the largest of eight.
  - **The era model also tops the kNN cross-check,** 18 of 1,000: p 0.0011 at that size, or 0.008
    over seven models.
  - **Both pass the registered rule** (98 < 133; 18 < 22). They would also pass lines computed at
    the lattice size (108 and 19).
  - **What it is.** Era drift is not invariant under the circular whole-week shift; that is the
    structure (a-ii)'s era arm exists to model. At score level it uses most of the test's built-in
    conservativeness, 0.0099 against about 0.0078. This is reported; no cut moves.
  - *(Corrected the same day, lens 6, F1: this said every arm was in or below the bracket, and
    gave era's binomial p at the nominal 0.01 only, 0.554.)*

### What this does not establish

- **Anything about the real archive.** This is the control. The real-archive Phase 4 has not run.
- **(a-iii), (a-iv), (b) and (c) on fresh streams.** No design measurement read their streams
  (amendment 2026-10-21), so they were not re-run. Their records are 2026-10-16's.
- **The weekday profiles on fresh streams.** The nine weekday-mean and three weekday-locked arms are
  design measurements, not parts of (a). They stay as M2, M2b and M4 measured them, on the
  pre-repair calendar (amendment 2026-10-10, second entry: unmeasured on the re-registered one).
- **Durability.** The verdict and the new records are in Atlas home, which is not purged, and in
  `results/` on the workstation. The scan parts are on `/hpctmp` and Vanda, as the 2026-10-16 entry
  records.
- **That replicate 0 of stream 101 was unread before the run.** It was: the arms were fixed in
  `14e3bac` and drawn first by job 1024983 (02:23 +08). The `scripts/` round's lens 2 then drew it
  once, locally, after the run, to check a docstring, and it chose nothing. Its p, 0.020434…,
  equals this record's replicate 0 bit for bit.

## 2026-10-21 (third entry) — Outcome 5's Box–Pierce Q with days that have no scored window: the old estimator shrank toward independence, the pair-normalised one holds its size

**Why.** The `scripts/` round's chunk 2, lens 3, finding I1. `box_pierce` left a day with no scored
window (`daily_means` gives it NaN) out of each lag sum but kept D, the days with a mean, as the
scale and every one of them in the denominator. Scattered missing days therefore shrank each r_l by
the share of pairs lost, and Q toward "no structure". The protocol did not say how such a day is
treated. This measures the estimator as it was (transcribed as `sized_q`) against the
pair-normalised one adopted by amendment 2026-10-21 (fourth entry): each lag's sum scaled by D − l,
the pairs a gap-free series of D days has, over the pairs present. *(Corrected 2026-10-22: each lag's
**squared** correlation is scaled, as the code and every figure below do; the sum scaled would square
the factor. The `scripts/` round, chunk 2, lens 6, F1.)*

**Run.** `scripts/study1_phase4_bp_missing_days.py`, seed 20261021 fixed in the script before any
series was drawn, on the working tree of this commit (`box_pierce` as amended), locally: 17.5 s,
0.77 GB. A second run reproduces the output byte for byte. Synthetic day series of the main set's
5,479 days: 5,000 stationary per condition; 30 drift series (AR(0.99) at 0.3 SD under unit noise)
per condition; gaps of 10% or 30% of days, scattered at random or in 30-day outages.

**Result.**

| condition | null mean Q, before → after | null 99th | rate above 18.42 | drift Q kept |
|---|---|---|---|---|
| no day missing | 6.968 (identical) | 19.26 | 0.0130 | 1 |
| 10% scattered | 6.380 → 7.087 | 17.02 → 18.89 | 0.0058 → 0.0114 | 0.747 → 0.830 |
| 30% scattered | 4.874 → 6.960 | 13.12 → 18.67 | 0.0004 → 0.0112 | 0.349 → 0.499 |
| 10% in 30-day outages | 6.875 → 6.966 | 18.26 → 18.42 | 0.0094 → 0.0100 | 0.879 → 0.891 |
| 30% in 30-day outages | 6.722 → 6.994 | 17.42 → 18.21 | 0.0066 → 0.0090 | 0.688 → 0.716 |

- **No day missing:** the two estimators agree bit for bit on all 5,020 series (5,000 stationary,
  20 AR(0.9)). Every band and every recorded Q was computed on fields with no empty day, so none
  moves. Checked on the stored fields too: the four replicates of the 2026-10-16 scan
  (`~/s1_phase4_control_v2/scan` on Atlas, read at `f7a130a`) each have 0 empty days of 5,479, and
  their Q are 10.444783, 2.090987 and 2.356149 for (a-iv) and 612.85 for the recall replicate, as
  recorded. Lens 3 found 0 empty days in 300 production-shaped main-set fields, and the (a-iv)
  generator keeps at least 20 of 30 eggs online every second.
- **Scattered gaps:** the old estimator turned conservative, halving the band's size at 10% and all
  but removing it at 30%, and it kept a drift's Q at about (1 − f)³. The scaled one keeps the null's
  mean at about 7 and its rate at the band about where the gap-free series has it, and keeps a
  drift's Q at about (1 − f)², which is the pairs the gaps actually remove.
- **Outages in runs:** both lose little, since a run removes pairs only at its two edges. *(Corrected
  2026-10-22: the outages are int(share · 5,479 / 30) windows whose starts may fall within 30 days of
  each other, so the rows labelled 10% and 30% remove 9.42% and 25.75% of days in expectation, not
  10% and 30%; part of the contrast with the 30% scattered row is that four-point difference. The
  `scripts/` round, chunk 2, lens 8, L4.)*
- **Nine valued days 600 apart:** the old estimator returned Q = 0.0, the healthiest value; the scaled
  one finds no pair at lag 1 and leaves Q unread (`cross_day_structure` returns `None`).
- **Monte Carlo error.** At 5,000 series a rate near 0.01 carries an SE of about 0.0014. The
  gap-free run's 0.0130 is 2 SE above nominal; a 5,000-series check at another seed read 0.0100
  gap-free and 0.0102 at 10% scattered (0.0042 before). *(Corrected 2026-10-22 from "(99, not
  committed) … 0.0100 at 10% scattered (0.0040 before)", which came from a variant not in the
  repository. These are the committed script's with `SEED = 99`, re-run on 2026-10-22; L4.)*

**What this does not establish.**
- **The real archive's empty days.** How many days of 2000–2014 have no reporting egg is unknown
  until Phase 1; the count is now reported beside Q.
- **Real day-level structure.** The series are synthetic; a missing day's correlation with its
  neighbours' structure (an outage that follows a drift, say) is not modelled.
- **Partly scored days.** A day with few scored windows has a noisier mean, which can raise Q
  (2026-10-02, third entry). That is unchanged.

## 2026-10-22 — kNN-Mean over squared or over metric variance-norm distances: the two rank windows alike at production geometry

**Why.** `gcpsig.anomaly.score.KNNAnomalyScorer` averages a query's k = 50 smallest *squared*
variance-norm distances; Shao et al. (2023) define the conformance distance as a squared norm
(Def. 3.2) at k = 1, and Angiulli & Pizzuti (2002), cited for kNN-Mean, sum *metric* distances.
For k > 1 the two could rank windows differently. The `study2/gdelt/anomaly/` round handed the
question to the owner, unmeasured (`docs/review_process.md`, 2026-10-15); the `scripts/` round's
chunk 2, lens 6, F2, measured it, and this records the run.

**Run.** `scripts/study1_phase4_knn_distance_form.py`, seed 202610226 fixed in the script before any
window was drawn, at `6efdc9f` (code unchanged since), locally: 81 s, 0.80 GB. It uses the Phase-4
library's exact 44-dimensional span route (`study1_phase4_knn_aggregate`: feature map, whitening,
corpus size 157,651), which equals `KNNAnomalyScorer` to 4.98e-15. Gaussian null windows: a corpus
of 157,651 and 20,000 null queries; 5,000 windows of each effect. The lens's scratch run at the same
seed printed the same figures.

**Result.**

| reading | squared mean (code) | metric mean (Angiulli & Pizzuti) | k-th (kNN-D) | k = 1 (Shao) |
|---|---|---|---|---|
| Spearman with the code, null | 1 | **1.00000** | — | 0.957 |
| AUC, variance inflation 3× | 0.6530 | 0.6530 | 0.6519 | 0.6518 |
| AUC, variance inflation 10× | 0.9092 | 0.9092 | 0.9075 | 0.9095 |
| AUC, volatility 10× | 0.8220 | 0.8220 | 0.8213 | 0.8187 |

- The top 1% of null queries by the two means share 0.995 of their members.
- The span route's distance from a corpus window to itself is at most 1.08e-19, against a median
  k = 1 score of 1.69e-4, so `score_query`'s zero branch, which the route omits, cannot matter.

**What this does not establish.** Gaussian null windows and three effect cells only; binomial and
structured windows, and Study 2's corpus, were not run. The two forms are monotone in each other
only per neighbourhood, so a corpus with very uneven neighbour spacing could separate them more.

## 2026-10-22 (second entry) — the Box–Pierce estimator as amendment 2026-10-21 (fourth entry) worded it over-rejects under gaps; the one built holds its size

**Why.** The `scripts/` round's chunk 2, lens 6, F1: the amendment, §7.4 and Appendix A said each
lag's *sum* is scaled by (D − l) over the pairs present; `box_pierce` scales each lag's *squared*
correlation. This compares the two, so the owner's choice between moving the words and moving the
code is made on numbers.

**Run.** `scripts/study1_phase4_bp_missing_days.py words`, seed 20261022 fixed in the script, at
`6efdc9f` (`box_pierce` unchanged since `3b08d6e`), locally: 3,000 stationary series of 5,479 days per
condition, days removed at random.

**Result.**

| days missing | words' estimator: mean Q, rate above 18.42 | `box_pierce`: mean Q, rate above 18.42 |
|---|---|---|
| none | 7.18, 0.0160 | 7.18, 0.0160 (identical) |
| 10% | 7.81, **0.0217** | 7.03, 0.0130 |
| 30% | 9.93, **0.0730** | 6.96, 0.0107 |

- With no day missing the two are one statistic. Under gaps the words' form inflates the null by
  about D / pairs, roughly 1/(1 − f), and its size with it; `box_pierce` keeps its size where the
  gap-free series has it. The gap-free rate of 0.0160 is this run's Monte Carlo draw at 3,000 series
  (SE about 0.0023); the 5,000-series runs of 2026-10-21 (third entry) read 0.0130 and 0.0100.
- Lens 6's independent run (its seed, 4,000 series) read 0.0220 against 0.0112 at 10% and 0.0727
  against 0.0107 at 30%, and found `box_pierce` within 0.18% of Dunsmuir & Robinson's (1981)
  standardisation, Σ n_l·r̂_l² with Parzen's pair-normalised r̂_l.

**What this does not establish.** Synthetic independent days only, as 2026-10-21 (third entry).

## 2026-10-30 — §6.8.5 (a)'s holdout: fields read at the scan's one draw and at a fresh draw cannot be told apart at 2,000 replicates

**Why.** The `controls/` round, chunk 2, lens 3, I3. `production_keep_mask` draws a fresh 10% holdout for each (a) replicate. The real scan's holdout H* is one draw from `SeedSequence(RNG_SEED)`, shared by the real run and every real-scan replicate. So (a) measures the size averaged over holdouts, and the real test is read at one. This asks whether that realisation shows up, for the owner's decision (amendment 2026-10-30, sixth entry).

**Run.** 2,000 (a-i) fields at `c67f8a6`, locally, 4,077 s on 6 workers, on the main-set grid and the registered calendar (file sha256 `8eda165f…`, 411 headline events). The seed tags are this measurement's own, fixed before any replicate, and none is a control stream: fields `[20261030, 31, r]`, fresh holdouts `[20261030, 32, r]`, and the variance comparison's fresh holdout `[20261030, 33]`. Each field is read at both masks:

```python
grid = production_plan().grid
headline = aggregate_event_arms(load_main_set_calendar(calendar)).headline
h_star = production_keep_mask(grid.n_windows, default_rng(SeedSequence(RNG_SEED)))
for r in range(2000):
    scores = null_substrate_scores(grid.n_windows, default_rng([20261030, 31, r]))
    fresh = production_keep_mask(grid.n_windows, default_rng([20261030, 32, r]))
    for keep in (h_star, fresh):
        field = build_aggregate_score_field(
            score_frame(grid, scores, keep), start_date=grid.start, end_date=grid.end
        )
        result = aggregate_enrichment(field, headline)
```

`production_keep_mask` under `SeedSequence(RNG_SEED)` is the scan's holdout: on a two-day emitted archive it equals `fit_replicate`'s, 57 of 57. A control arm's replicate-0 mask shares 3 of those 57. The script was a review probe and is not kept: as a script it would reach the anchor through `phase4_scan_run` and join the quarantine's exact list. The block above is the construction. I regenerated 59 replicates spread over the 2,000, and all 708 stored values matched exactly.

**Result.**

| reading (expected of 2,000) | at H* | fresh draw |
|---|---|---|
| headline p < 0.01 (20) | 14 of 2,000 | 16 of 2,000 |
| headline p < 0.05 (100) | 94 | 98 |
| headline p < 0.20 (400) | 417 | 421 |
| K–S against uniform, p | 0.178 | 0.308 |
| `full` p < 0.01 (20) | 19 | 16 |
| `central` p < 0.01 (20) | 18 | 14 |
| one-sided 95% upper bound on the size | 0.0109 | 0.0121 |

- **The pairing.** The two readings correlate at 0.918, and the two-sample K–S between them reads p = 0.96. (a)'s line is 133 in 9,900, or 0.0134, above both bounds.
- **The exact variance on (a-i)'s model field** (lags 2/3, 1/3). `central` is 1.00000 at every position. `full` at the calendar is 1.00687 under H*, inside the 782 shifts' 1.00618–1.00821 (rank 20 of 782), and 1.00771 at one fresh draw (rank 630 of 782). Through a normal tail at 0.01 the whole range reads 0.00996–0.01002, and the calendar at H* reads 0.00998.
- **By simulation at H*.** T's variance at the calendar sits inside the shifts' spread: rank 654 of 782 for `full`, 121 of 782 for `central`.
- **Events the holdout takes.** At H*, 37 of the 411 headline events have their `central` window in the holdout and leave T_central at the calendar, so M = 374. No event leaves T_full; the smallest has 3 windows. Over the 2,000 fresh draws M ranges from 347 to 388, median 370. This is §6.6's registered drop rule, fixed by the seed before any label is read.

**Noticed.** On (a-i)'s fields, T_full's variance over the shifts is about 0.975, where the model gives 1.0075. Four hundred replicates read 1.0033 on the raw field, 0.9766 on normal scores and 0.9754 de-seasonalised, so the fall comes at the ranking step. Normal scores sum to zero, which removes the field's mean. Weighting events as T does gives a predicted factor of 1 − (Σ√w_e)²/(M·n) = 0.970 (w_e an event's windows, n = 1,420,155 scored), against 0.972–0.973 measured from the raw field and 0.967 from the exact model. The fall is uniform across the shifts, so the null is unaffected.

**What this does not establish.**
- **The size at H* exactly.** The bound is statistical, at 2,000 replicates and one holdout.
- **The structured arms.** (a-ii) and the kNN cross-check were not read at H*. They keep the fresh-draw reading.
- **Anything beyond the variance channel analytically.** The exact computation is the variance on the model field. The rest rests on the simulation.
- **The real scan's field.** This is (a-i)'s Gaussian field, with lags 2/3 and 1/3, not the real scan's 0.593 and 0.265.

## 2026-11-09 — the Phase 4 archives on Atlas `/hpctmp` deleted; the durable copies are on Vanda project storage

At the owner's request, every Phase 4 folder under Atlas `/hpctmp/e1353371` was copied to Vanda
project storage, checked, and then deleted from Atlas. The paths earlier entries give on Atlas
`/hpctmp` no longer exist. The job scripts in `scripts/hpc/calibration/` still name them as their
output folders, so a re-run recreates them.

**Where the copies are**, under `/Project_Storage/CFP-05/CFP05-SF-180/study1_phase4/`:

- `knn_fields/` and `scan/`: the 2026-10-16 copy (7,268 files; see that entry's *Durability*).
  Before the deletion, its `MD5SUMS` was re-read against the Atlas sources of `scan/`
  (`s1_phase4_scan/rep00`–`rep02`, `s1_phase4_scan_v2/rep03`): 268 of 268 match.
- `hpctmp/`: everything else, in Atlas's layout. That is the first run's archives (`p4scan/rep00`–`rep03`,
  128 files), the re-run's recall archive (`p4scan_v2/rep03`, 32), the first run's own recall
  replicate (`s1_phase4_scan/rep03`, 67, which the 2026-10-16 copy left out), and the recall-plant
  measurements of 2026-09-27 and 2026-09-28 (`p4recall`, `p4crowd`, `p4integer`, 60). It is 287 files,
  77,920,170,123 bytes, copied by rsync from the Vanda login node's mount of Atlas `/hpctmp` on
  2026-11-08 (exit 0). `MD5SUMS` holds the originals' checksums, read on Atlas through the mount,
  and `MD5SUMS.copies` the copies'. The two lists are identical and all 287 files match.
- `hpctmp/s1_phase4_scan/rep0{0,1,2}/emitted.json` and `hpctmp/s1_phase4_scan_v2/rep03/emitted.json`:
  each scan replicate's provenance record (replicate, seed, commit, node, wall time, and the plant
  for `rep03`). They were written after the 2026-10-16 copy, so neither copy held them. They were copied on
  2026-11-09, and `MD5SUMS.emitted` checks all four.

**What was deleted.** Atlas job **1037344** on a compute node, 2026-11-09 16:38–16:40 +08, exit 0.
Every folder was confirmed absent afterwards:

| folder | files | bytes |
|---|---:|---:|
| `p4scan` | 128 | 59,549,487,842 |
| `p4scan_v2` | 32 | 14,889,284,592 |
| `p4recall` | 15 | 750,498,454 |
| `p4crowd` | 30 | 676,433,762 |
| `p4integer` | 15 | 245,287,485 |
| `s1_phase4_scan` | 271 | 7,236,755,842 |
| `s1_phase4_scan_v2` | 68 | 1,809,189,453 |
| `s1_phase4_knn_fields` | 7,000 | 44,183,819,000 |
| **total** | **7,559** | **129,340,756,430** |

The byte counts are apparent sizes (`du -sb`, the directory entries included). The job's log
is `~/p4cleanup/p4_delete.log` in Atlas home.

**What this does not cover.** The records, calendars and verdicts in Atlas home and on the laptop
were not touched. Vanda project storage tiers older files to stubs, so the first read of a copy is
slow, but its contents are unchanged.

## 2026-11-13 — §6.6's scan on windows with few complete sub-paths, stage 1: the score rises steadily as the share falls, and below a third most such windows are in the top 1%

**Why.** Lock-in reminder 27. Since amendment 2026-11-11 (fourth entry), §5.1's feature is the mean over a window's complete sub-paths, and §6.6 leaves unscored only a window with none. The design was fixed before any replicate (`docs/preregistration_design_notes.md` 2026-11-13). Stage 1 measures the mechanism alone.

**Run.**
- **Driver.** `scripts/study1_phase4_partial_windows.py` at `f80a25d`, which computes window coordinates a chunk at a time. Its output is identical to `455e84f`'s on a 30-day archive.
- **Where.** The workstation, from a clean worktree of that commit.
- **The first attempt.** Two archives at 2.4 GB each were stopped by the session's memory guard after 51 minutes, with no record written. The relaunch peaked at 1.28 GB an archive.
- **Scale.** Three null archives of the main set's geometry, seed 2026111301, about 37–68 minutes each.
- **Output.** `compose` gave `stage1.json`, md5 `fd9d720b…`, kept with the session's job files outside the repository. The records name one commit.

**Result**, pooled over the three archives. Each archive is within a few hundredths of the pooled mean in every bin.

| share of complete sub-paths | scored windows | mean normal score | in top 1% | in top 0.1% | median score / complete median |
|---|---|---|---|---|---|
| 1 | 4,189,992 | −0.008 | 0.008 | 0.000 | 1.00 |
| [0.9, 1) | 12,694 | 0.081 | 0.010 | 0.000 | 1.03 |
| [2/3, 0.9) | 8,599 | 0.545 | 0.029 | 0.001 | 1.16 |
| [0.5, 2/3) | 4,042 | 1.200 | 0.109 | 0.005 | 1.46 |
| [1/3, 0.5) | 3,518 | 1.816 | 0.296 | 0.032 | 1.88 |
| [0.1, 1/3) | 4,248 | 2.673 | 0.757 | 0.272 | 3.34 |
| (0, 0.1) | 1,584 | 3.519 | 0.999 | 0.913 | 13.9 |

- **The control.** About 10,000 complete windows per archive overlap a partial one. They read a mean normal score of −0.003 and 0.8% in the top 1%, so the inflation stays in the window that has lost sub-paths.
- **The scale law.** The median score ratio follows 1 + 0.6·(1/share − 1) closely. At the bins' midpoints that gives 1.03, 1.17, 1.43, 1.84, 3.17 and 12.4, against the measured 1.03, 1.16, 1.46, 1.88, 3.34 and 13.9. A window's own feature noise scales as 1/(300·share), and its nearest-neighbour distance follows it.
- **Prevalence under this design.** Of about 1.41 M scored windows per archive, about 11,600 are partial (0.8%) and about 11,900 are unscored for having no complete sub-path. 1.2k of the 156k corpus windows are partial.
- **How the prediction fared.**
  - "The score rises steadily as the share falls": held.
  - "Windows above 0.9 are close to the complete ones": held, at +0.08.
  - "Windows below a share of about one half sit mostly in the top 1%": half wrong. Only 30% of [1/3, 0.5) do, against 76% of [0.1, 1/3) and all of (0, 0.1).

**What this does not establish.**
- **What it does to §6.6's enrichment test or to Outcome 5's Q.** The enrichment test's whole-week shift null is exact for a score field placed independently of the event calendar. So outages that are independent of events cost only noise. Outages that coincide with events, or are denser in event-dense eras, would read as enrichment. That is stage 2's question, with candidate floors.
- **The real archive's outages,** which nobody has measured.
- **The episode design.** Log-uniform durations from 3 s to 4 h are a design for reading the mechanism, not a model of the archive.

## 2026-11-27 — §6.6's scan on windows with few complete sub-paths, stage 2: outages that coincide with events read as enrichment, and only the floor of 1 holds under every model

**Why.** Lock-in reminder 27. Stage 1 (2026-11-13 above) found that a partial window's normal score rises steadily as its share of complete sub-paths falls. Stage 2 measures what that does to §6.6's enrichment test and to Outcome 5's Q under four outage models, with six candidate floors. The design and the rule were fixed before any replicate (`docs/preregistration_design_notes.md` 2026-11-13, stage 2). They were re-pointed at the folded main set on 2026-11-15 and moved to Atlas on 2026-11-19.

**Run.**
- **Driver.** `scripts/study1_phase4_partial_windows.py` at `3179eeb`, `stage2-task`. Every record names that commit, and `stage2-compose` checks that they do.
- **Scale.** 1,000 null archives at the main set's geometry (2000-01-01 on 5,844 days), on the re-registered calendar (sha256 `6fac79fc…`). There are 250 archives for each outage model: A (independent), B (era), C0.5 and C2 (coincident). The seed is 2026111302, with `spawn_key=(m, r)`.
- **Where.** Atlas `parallel`, charged to `gcp_gdelt_probe`.
  - Three 24-core packs (`1045670[0-2]`) ran the job file unchanged, one index in three each. A helper pack (`1047201`, `study1_phase4_partial_windows_stage2_helper.sh`) took pack 1's top 77 tasks.
  - An archive took a median 10.8 h (4.6–18.1 h by node): 11,422 core-hours in recorded tasks, and about 12,000 charged.
  - 14 tasks were refused by the driver's git check on one node, as `dirty=None`, most likely its 30-second timeout. Pack 0 was killed once by a node fault and requeued, losing 24 tasks in flight. Every one of those tasks was rerun, and no record was written twice.
- **Output.** `stage2.json`, md5 `af441d0bd2673757dc801539d68f656d`, composed on 2026-11-27. It is kept with the 1,000 records outside the repository (`results/study1_partial_windows_stage2_2026-11-27/atlas/`).

**Result.** For each model and floor (a window below the floor's share is unscored and leaves the corpus), the table gives:
- the means over 250 archives of `full`'s and `central`'s standardised T, with standard errors of 0.058–0.067;
- the rate of a headline p < 0.01;
- the share of headline windows the floor drops.

| model | floor | mean T `full` | mean T `central` | p < 0.01 | headline dropped | holds |
|---|---|---|---|---|---|---|
| A | none | +0.053 | +0.010 | 0.004 | 0 | yes |
| A | 1 | +0.016 | +0.028 | 0.004 | 0.0077 | yes |
| B | none | +0.121 | +0.112 | 0.012 | 0 | yes |
| B | 0.9 | +0.028 | +0.097 | 0.008 | 0.0052 | yes |
| B | 1 | +0.024 | +0.098 | 0.008 | 0.0083 | yes |
| C0.5 | none | +0.531 | −0.004 | 0.028 | 0 | no |
| C0.5 | 2/3 | +0.345 | −0.034 | 0.016 | 0.0040 | no |
| C0.5 | 0.9 | +0.094 | −0.074 | 0.012 | 0.0100 | yes |
| C0.5 | 1 | −0.002 | −0.091 | 0.012 | 0.0235 | yes |
| C2 | none | +2.071 | +0.360 | 0.340 | 0 | no |
| C2 | 2/3 | +1.448 | +0.252 | 0.152 | 0.0069 | no |
| C2 | 0.9 | +0.467 | +0.099 | 0.008 | 0.0252 | no |
| C2 | 1 | +0.088 | +0.018 | 0.004 | 0.0697 | yes |

- **The rule's reading** (`stage2_rule`).
  - Every floor holds under A, as it should.
  - Every floor holds under B, none included, though B's `full` sits at +0.121 with no floor.
  - Under C0.5 only 0.9 and 1 hold, and under C2 only 1.
  - **The least strict floor holding under B, C0.5 and C2 is 1**: score only windows with every sub-path complete.
  - The floors 1/3 and 1/2, not in the table, fail under both C models like 2/3. Under A and B they hold.
- **What floor 1 costs.**
  - About 0.8% of scored windows under A and B (0.83% under C0.5, 1.0% under C2).
  - Of headline windows, 0.77% under A and 0.83% under B. Under the coincident models it drops 2.35% (C0.5) and 6.97% (C2), which is the share of headline windows those models' outages touched (0.0233 and 0.0692).
- **Reported beside the cells, deciding nothing:**
  - Where a cell holds, the rate of p < 0.01 is 0.004–0.012, with Wilson upper limits of 0.022–0.035. Under C2 with no floor it is 0.340 (0.284–0.401): a coincident outage on 2% of headline windows makes one archive in three reject at 0.01.
  - Q above 18.42 runs 0.004–0.028 in every cell, with no pattern by model or floor.
  - Negative shifts appear in `central` under C0.5, −0.07 at floor 0.9 and −0.09 at floor 1, about 1.1–1.4 standard errors. If real, they would cost a little power.
- **One observation, deciding nothing.** Under B, `central`'s mean stays near +0.10 at every floor, including floor 1, which scores no partial window. `full`'s falls from +0.121 to +0.024. So B's `central` shift is not carried by partial windows. At 1.7 standard errors it reads as noise.

**What this does not establish.**
- **The real archive's outages,** whose alignment with events is unknown until it is read. The models bracket independence, an era alignment and two strengths of exact coincidence.
- **Power under an effect.** The windows each floor drops stand in for it.
- **Outage shapes beyond these episodes,** such as scattered single seconds, which leave shares near 1.

**Decision.** The owner adopted the rule's recommendation, floor 1, on 2026-11-27: amendment 2026-11-27 (second entry), with the scan's code in the same commit. §6.6 now scores only windows whose every sub-path is complete.

**Still current against the protocol at `4d55ecb` (checked 2026-11-27).** The run's commit, `3179eeb` (2026-11-15), predates twenty-one amendment entries, 2026-11-18 to 2026-11-27.
- **Unchanged text.** `pre_registration.md` §5.1, §6.6 and §4.2 are byte-identical to `3179eeb`'s. §4.5 changed only in a disclosure clause about Phase 3's matching. No entry names §6.6, §5.1's feature or Outcome 5's Q among its sections affected.
- **Unchanged code.** The production code the driver imports changed only in two docstrings, three comment lines and a leave-one-egg-out method that Phase 4 does not call. The pinned calendar (`6fac79fc…`) is the one the run read.
- **What those entries do change is what a floor would cascade into.** §8's out-of-bound and error-list arms re-run Phase 4's test as the headline reads it (amendment 2026-11-26, second entry), so a floor would carry into both arms. The Phase-4 control re-run owed since the fold (amendment 2026-11-15) would run under it.

**A slip in the design note.** The design note's 2026-11-15 paragraph lists "the seed (2026111301)" among what did not change. Stage 2's seed is 2026111302, as its measurement section and the driver's `SEED2` fix it; 2026111301 is stage 1's. The records were drawn from 2026111302. The note carries a dated correction.

## 2026-12-15 — the §6.8.5 control's owed re-run started before R, on Atlas and Vanda, with the files it imports frozen

**Why now.** The re-run owed since 2015 was folded into the main set (amendment 2026-11-15) is the longest of the runs before lock-in. The owner had it started on 2026-12-15, before the registration commit R, under Atlas's `gcp_gdelt_probe`. It reads no archive file. The Lock-in clause ties a verdict to R by the git blobs of the modules it imported and of its driver, from a clean tree, not by date.

**What that requires.** The 31 `gcpsig` modules the two drivers import, and the drivers, stay byte for byte as they were at the run's commit until R. `tests/audit/test_phase4_control_freeze.py` checks it. If one of them has to change, the control runs again, which is the owner's decision. The verdict itself is composed at R, from these records.

**Two changes made first, in the run's commit.**
- The repository address sent with downloads was in `acquisition/_gcp_format.py`, which the control imports. It moved to `acquisition/download.py`, which the control does not, so it can still be set before R.
- A task's end check (`_verdict.unmoved`) asks git again, up to three times over about four minutes, when git gives no answer. One late answer had discarded six finished tasks of another run on 2026-12-07. An answer that the code moved is still final, and so is no answer at the last try. No computed value depends on it.

**Run.**
- **Code.** Commit `4eab5aa5`, clone `~/gcpsig-p4r`. The three job files are copies with only `PRECOMMIT_SHA` filled in, in `~/s1_phase4_control_r/jobs/`. The committed ones still wait for R, for a run that must be made again. No full test suite has run on `4eab5aa5`. The last full pass is `46bbc4ef`, and of the frozen files only `_gcp_format.py` and `_verdict.py` changed after it, as above.
- **Environment.** Python 3.11.16 (micromamba `~/gcpsig-mm`), NumPy 2.4.6, SciPy 1.17.1, scikit-learn 1.8.0, pandas 3.0.3.
- **Check before submitting.** Two kNN archives and four null replicates on a 20-day grid gave the same p-values and the same field files, byte for byte, on the Atlas login node and the laptop.
- **Calendar.** Built from the pinned registry snapshot: 465 events, sha256 `6fac79fc…`, the pinned file.

**Split over two clusters the same evening.** Submitted whole to Atlas at 20 cores and 48 GB a task, nothing started: at most one 12-core, 18 GB slot was free there. The 2026-10-10 run's 75 stage-1 tasks had used 12.9 GB at the median and 13.5 GB at most of their 48. Two changes, neither touching a computed value (every replicate draws from its own stream, whatever the worker count):
- Atlas's tasks ask for 12 cores and 18 GB. One started within 20 seconds.
- The rest went to Vanda's free queue, which charges no project and runs 32 one-core jobs a user at once. The owner had chosen that queue for this run on 2026-12-10. The Atlas jobs they replace (tasks 0–4 and 43–74 of `1059486[]`, and `1059487` to `1059492`) were deleted. Task 0 had run for under an hour and written no record.

Vanda's clone is `~/gcpsig-p4r` at `4eab5aa5`, in its own environment built from the lock (Python 3.11.15, the same NumPy, SciPy, scikit-learn and pandas). The small check above gave the same bytes there. Its job files are `146b39b6`'s, with the pin filled in and Atlas's project and queue lines removed. Records are in `~/s1_phase4_control_r/` on both clusters, and the fields, archives and scans on Vanda's `/scratch/e1353371/`. The records are brought together before the verdict is composed.

| step | where | job | size |
|---|---|---|---|
| stage 1, kNN tasks 5–42 | Atlas | `1059486[]` | 12 cores, 18 GB |
| stage 1, kNN tasks 43–74 | Vanda | `1761014[]` | 1 core, 4 GB |
| stage 1, tasks 1–4 | Vanda | `1761013[]` | 1 core, 4 GB |
| stage 1, task 0 (the designed response) | Vanda | `1761049` | 12 cores, 18 GB |
| fit the response | Vanda | `1761050`, after `1761049` | 2 cores |
| stage 2, tasks 0–5 and 7 | Vanda | `1761051[]` and `1761052`, after the fit | 12 cores, 18 GB |
| stage 2, task 6 (`all_1`) | Vanda | `1761053`, after the fit | 4 cores, 56 GB |
| emit and fit fidelity replicates 0–2 | Vanda | `1761011[]` | 1 core, 18 GB each |
| emit and fit the recall replicate | Vanda | `1761012` | 1 core, 18 GB |
| scan blocks 0–17, and 18–23 | Vanda | `1761015[]`, `1761016[]`, after their fits | 12 cores, 18 GB |

**Expected cost.** Scaled from the 2026-10-16 run to 5,844 days, 13,200–15,200 core-hours in all. Only Atlas's share, a little over half the kNN tasks, is charged (`gcp_gdelt_probe`). No record has been written yet, and there is no result to read.

## 2026-12-21 — §6.8.5 at lock-in: the Phase-4 enrichment control passes on the 465-event calendar; every Type-I arm is under its 133 cut, the kNN cross-check under 22, the fidelity Q 15.35 against 38.94, and both aligned placements reach power 1.0

**Status of analysis at time of measurement:** the records were computed from 2026-12-15, before R, at `4eab5aa5` (`ca8947db` in this repository); the verdict was composed on 2026-12-21 at `2acecc6a`, after R′ (`b38e5a44`) and the header commit recording it, before R″ and before K. No main-set file has been requested. Synthetic data only: null score fields, kNN archives and synthetic scan replicates at the main set's geometry. No archive file is read.

**Why.** The control's re-run, owed since 2015 was folded into the main set (amendment 2026-11-15), is read by the lock-in gate at K (§6.8 item 5, §10). The 2026-12-15 entry recorded its start. This entry records its result.

**What ran.**
- **Code for the records.** Commit `4eab5aa5` (pre-split hash; `docs/commit_map.tsv` maps it to `ca8947db`, kept), clone `~/gcpsig-p4r` on each cluster. Every Atlas and Vanda log names HEAD `4eab5aa5`. The 33 frozen files have the same blobs there as at R and R′. The job files are the copies in `~/s1_phase4_control_r/jobs/`, with `PRECOMMIT_SHA` set to `4eab5aa5…` (2026-12-15).
- **Records.**

  | step | where | job | size | wall | core-hours |
  |---|---|---|---|---|---|
  | stage 1, kNN tasks 5–32 | Atlas | `1059486[5–32]`, 28 tasks | 12 cores, 18 GB | 9 h 43 min to 24 h 17 min; 13.5–14.3 GiB used | 5,345, `gcp_gdelt_probe` |
  | stage 1, kNN tasks 33–42 | Vanda | `1790744[33–42]`, 10 tasks | 50 workers | about 2 h each, 2026-12-20 09:48–13:52 | 1,006, `CFP05-SF-180` |
  | stage 1, kNN tasks 43–74 | Vanda | `1761014[43–74]`, 32 tasks | 1 worker | up to 107 h, 2026-12-15 20:16 to 2026-12-20 07:31 | 2,747, free |
  | stage 1, tasks 1–4 | Vanda | `1761013[1–4]` | 1 worker | 17.5 h in all | 17, free |
  | stage 1, task 0 (designed response) | Vanda | `1761049` | 12 workers | 42 min | 8, free |
  | fit the response | Vanda | `1761050` | 2 cores | 5 s | under 1, free |
  | stage 2, tasks 0–5 and 7 | Vanda | `1761051[0–5]`, `1761052` | 12 workers | 3.5 h in all | 42, free |
  | stage 2, task 6 (`all_1`) | Vanda | `1761053` | 4 workers | 6.0 h | 24, free |
  | fidelity replicates 0–2, emit and fit | Vanda | `1761011[0–2]` | 1 core | 21.9 h in all | 22, free |
  | recall replicate, emit and fit | Vanda | `1761012` | 1 core | 7.1 h | 7, free |
  | scan blocks 0–17 | Vanda | `1761015[0–17]` | 12 cores | 39.9 h in all | 478, free |
  | scan blocks 18–23 (recall) | Vanda | `1761016[18–23]` | 12 cores | 13.7 h in all | 164, free |

  - Atlas: every task 5–32 exit 0, 12 cores used of 12. Task 0 ran 6 min 20 s and was deleted (exit 271) with no record, as the 2026-12-15 entry says. No Atlas log exists for tasks 33–42; the run's working notes (not in the repository) say they were deleted while queued on 2026-12-20 and run on Vanda as `1790744[]`, on the owner's word. `1790744[]`'s request (50 cores, 340 GB, 9 h, `-q auto -P CFP05-SF-180`) is from the same notes, since PBS's job history has expired; its logs show 50 workers, on the charged nodes CN-076 to CN-147.
  - `1790744[]` read its fields from `/scratch/e1353371/s1_phase4_knn_fields_r`.
  - `1761014[]` and the other free-queue jobs ran on IN-* nodes and CN-159 and CN-161.
  - The cores of the scan, recall and fidelity jobs are the 2026-12-15 table's. Their logs record no worker count.
- **Merging.** The 28 Atlas kNN records were copied to Vanda `~/s1_phase4_control_r/atlas_records/` and into `records/`. All 28 have the same md5 on Atlas, in `atlas_records/` and in `records/` (checked 2026-12-23). `records/` holds 84 files: 70 kNN records (seven models, blocks 00000–00900), 8 Type-I records, 4 positive-placement records, the designed-response record and `response.json`.
- **Compose.** `1796471`, from `~/s1_lockin_inputs/p4compose.pbs` (not in the repository): 4 cores, 64 GB, 12 h, no queue or project line; the working notes say it ran on the free `cpu_parallel` queue. It checks that the clone `~/gcpsig-reading` is at `2acecc6a` and clean in `src/`, `configs/` and the driver, and runs `scripts/study1_phase4_control_run.py compose` with the calendar, the records, the scan directory `/scratch/e1353371/s1_phase4_scan_r` and `--record-logs ~/s1_phase4_control_r/compose_logs`. IN-017, 2026-12-21 09:53:05–09:53:50. The log reads "passed=True stand_in=False".
- **Cost.** About 9,860 core-hours in all: 6,352 charged (5,345 on Atlas's `gcp_gdelt_probe`, 1,006 on Vanda's `CFP05-SF-180`) and 3,510 on Vanda's free queue. The 2026-12-15 entry expected 13,200–15,200.
- **Output.** `~/s1_phase4_control_r/verdicts/phase4_enrichment_control.json`, sha256 `7526ec6d73b74e5c4c2878c85f7734baa27a9629e1bc5602713768b8ee5ce641`, at `2acecc6a`, import manifest clean (32 files), timestamp 2026-12-21 01:53:50 UTC. Nothing is copied into a repository path.

**Result.**
- **The verdict: `passed` true, `synthetic_stand_in` false, no failure reason.** Every part names `4eab5aa5…` as its computing commit, from its record: Type-I, kNN, positive, response, fidelity, diurnality and recall.
- **Configuration echo.** Calendar sha256 `7710f01b…` (the events digest, equal to the registered `PHASE4_CALENDAR_SHA256`; the calendar file's own sha256 is `6fac79fc…`, 2026-12-15), 429 headline events, grid 5,844 days from 2000-01-01, α = 0.01, 9,900 replicates an arm, family size 0.005 over 8 arms, kNN cut 22, fidelity band 38.94, seed 20260506, 800 replicates for the positive placements.
- **(a-i) and (a-ii).** 9,900 replicates an arm; an arm fails at 133 rejections (one-sided exact binomial at 0.005/8 = 0.000625). The last column is the 2026-10-21 (second entry) count on the same streams, on the 445-event calendar and 5,479 days.

  | arm | stream | p < 0.01 | rate | binomial p | K–S p | | 2026-10-21 |
  |---|---|---|---|---|---|---|---|
  | null substrate | 101 | 102 | 0.0103 | 0.394 | 0.784 | passes | 82 |
  | era | 110 | 105 | 0.0106 | 0.285 | 0.058 | passes | 98 |
  | seasonal, December | 111 | 72 | 0.0073 | 0.998 | 0.588 | passes | 73 |
  | seasonal, March | 112 | 89 | 0.0090 | 0.856 | 0.415 | passes | 72 |
  | New Year | 113 | 56 | 0.0057 | 1.000 | 6×10⁻⁴⁷ | passes | 52 |
  | weekly | 114 | 89 | 0.0090 | 0.856 | 0.693 | passes | 78 |
  | diurnal | 115 | 97 | 0.0098 | 0.594 | 0.010 | passes | 74 |
  | all, with bursts | 116 | 74 | 0.0075 | 0.996 | 2×10⁻¹⁸ | passes | 63 |

  The K–S p is reported and does not gate.
- **(a-iii) kNN cross-check.** Rejections of 1,000, against 22: era 12, December 14, March 6, New Year 10, weekly 7, diurnal 5, all 10. Every model passes.
- **(a-iv) Scan fidelity.** Box–Pierce Q over day lags 1–7 on the three replicates: 9.217, 2.710 and 3.422; pooled 15.35, against 38.94. Passes. Lag-1 correlations 0.593, 0.592, 0.593 and lag-2 0.265, 0.265, 0.266, against the modelled 2/3 and 1/3. No replicate has a day with no scored window. Each replicate's §6.6 p: 1.0, 0.205, 0.795.
- **(b) Positive control.** 800 replicates, α = 0.01.

  | placement | magnitudes | power |
  |---|---|---|
  | aligned, central window | 0, 0.5, 1, 2, 4 | 0.015, 1.0, 1.0, 1.0, 1.0 |
  | aligned, across the run | 0, 0.01, 0.02, 0.04, 0.08 | 0.00875, 0.08625, 0.37125, 0.98, 1.0 |
  | independent, across the run | 0, 0.01, 0.02, 0.04, 0.08 | 0.0075, 0.01, 0.0075, 0.00375, 0.0075 |

  - Both aligned placements reach 1.0 at their top magnitude, against 0.80. The independent placement stays at or below 0.01, and the ToD-matched arm reads 0.00625. Both are within α + 3 SE (0.0206 at 800 replicates, computed here). The verdict records `discrimination_passed` true.
  - Scan recall on one replicate through the real scan: aligned 1.2066 over 467 runs, independent 1.2036 over 479 runs, SE 0.0081. Equal within 3 SE. Reported.
- **(c) Diurnality.** Autocorrelation at the diurnal period 0.00119, 0.00112 and 0.0000057; time-of-day amplitude 0.0342, 0.0346 and 0.0359, on the three fidelity replicates. Reported; not gating.

**Limits.**
- **Synthetic data only.** This is the control. The real-archive Phase 4 has not run, and the main-set clone of (a-iv) runs after K.
- **The records predate R.** They were computed at `4eab5aa5` before R, with the files they import frozen (2026-12-15). Their tie to R is that those 33 files' blobs equal R's, and that the compose's own manifest equals R's. The verdict was composed before R″; its manifest equals R″'s too.
- **A pre-split commit in the verdict.** Each part names `4eab5aa5…`, a hash of the repository before the split of 2026-12-15. It is not an object in `gcp-signature-study`; `docs/commit_map.tsv` maps it to `ca8947db`. The gate's part-commit check (`commit_failures`) reads the hash's form and source, not whether git resolves it.
- **Two clusters, two Python builds.** Atlas ran Python 3.11.16 and Vanda 3.11.15, with the same NumPy, SciPy, scikit-learn and pandas (2026-12-15). Each kNN record, one block of 100 archives, was computed whole on one cluster; the seasonal-March model has blocks on both.
- **Vanda's exit statuses are not recorded in its logs,** and PBS's job history has expired. Every Vanda log reaches its `finished:` line and names the record it wrote.

**Decides.** §6.8 item 5: "A failure of any part of (a) demotes the dependent outcomes per §10, as for §6.8.2." No part of (a) fails, and the verdict exists. §10's row "§6.8.5(a), Type-I, or the §6.8.5 verdict missing | demotes 1, 4, 5, 13" is therefore not met. "§6.8.5(b), positive control | a reported finding": (b) shows no shortfall. Outcomes 5 and 13 stay reachable as far as this control decides them. Outcomes 1 and 4 are already demoted by §6.8.2's Phase-5 arm (amendment 2026-12-18, second entry).
