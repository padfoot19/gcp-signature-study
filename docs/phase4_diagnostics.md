# Phase 4 Diagnostics

Running notes on under-specified points, decisions, and open questions
encountered while implementing `src/gcpsig/anomaly/`. Items here are
*implementation-time* clarifications; pre-registered protocol decisions
live in `docs/amendments.md` if and only if they alter §6.6, §3.2, §7.4
Outcome 6, or Appendix A of the pre-registration.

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
