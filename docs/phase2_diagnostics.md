# Phase 2 Diagnostics

Running notes on under-specified points and design decisions encountered
while implementing `src/gcpsig/paths/`. Items here are *implementation-time*
clarifications; pre-registered protocol decisions live in
`docs/amendments.md` if and only if they alter §5.1 of the
pre-registration.

A separate file from `phase1_diagnostics.md` and `phase6_diagnostics.md`
because Phase 2 is a distinct module with its own design questions. All
three files use the same date-tagged entry convention.

## 2026-05-07 — First chunk: path-construction primitives

### Scope of this commit

Build the deterministic transforms (z-score, cumulative sum, time
augmentation, lead-lag, network average) and the `Window` glue that
turns a cleaned-parquet directory into the inputs of signature
computation. Signature computation itself is the next chunk.

Files added:

- `src/gcpsig/paths/transforms.py` — five vectorised primitives.
- `src/gcpsig/paths/window.py` — `Window` dataclass and `build_window`.
- `tests/paths/test_transforms.py`, `tests/paths/test_window.py`.

### Decisions made on under-specified points

1. **Null-trial handling inside a window: impute `z = 0` after z-scoring.**
   `docs/pre_registration.md` §5.1 specifies the path-construction
   pipeline and §4.2 specifies the gross window-level null policy
   (>30% null → exclude), but the per-second behaviour for the
   surviving (≤30%-null) windows is not pinned. Adopted the
   imputation `z_i(t) = 0` for any `(egg, second)` whose
   `trial_sum` is `NaN` — applied at the z-score level, not the
   trial-sum level. Reasoning:

   - **Uniform sampling is required downstream.** Time augmentation
     (`τ = k / T`) and the Morrill et al. 2021 lead-lag both assume
     a uniform per-second grid; dropping null seconds breaks that
     grid for every consumer.
   - **`z = 0` is the maximum-likelihood value under H₀.** The null
     model is `Binomial(200, 0.5)` with mean 100; subtracting that
     mean gives 0. Imputing 0 is therefore the value that adds no
     evidence in either direction.
   - **The choice is conservative w.r.t. signal.** A genuine
     non-null signal driving a non-zero `z` is *attenuated* by the
     imputation, never amplified. The pre-registered tests can
     therefore only under-detect under this policy, not over-detect.
   - **It matches Recipe #2 in `gcpsig.acquisition.validate`.** That
     module already uses `np.nan_to_num(z_block, nan=0.0)` for the
     15-minute Recipe #2 chi² (`validate.py:274`). Phase 2 inherits
     the same convention so the path layer and the validation layer
     do not disagree on the meaning of a null trial.

   The pre-registration's >30% null-window-exclusion threshold
   handles gross outage cases; this imputation governs the
   surviving ≤30%-null windows only.

2. **Network normalisation uses the *pre-imputation* count `N(t)`.**
   The network average is `Z_net(t) = (1/√N(t)) Σᵢ zᵢ(t)` where
   `N(t)` is the number of eggs whose `trial_sum` was non-null at
   second `t` *before* the NaN→0 imputation. If we used the post-
   imputation count we would dilute real measurements with
   imputed zeros wherever an egg dropped out, biasing `Z_net`
   towards zero in proportion to the dropout rate.
   `network_average` therefore takes a separate `valid_mask`
   argument so the count is faithful to the actual measurement
   record. Seconds with zero valid eggs (`N(t) = 0`) emit `0.0` —
   consistent with the imputation convention.

3. **Active-egg policy: ≥ 1 non-null second in the window.**
   `Window.egg_ids` is the sorted tuple of eggs whose `trial_sum`
   is non-null somewhere in the window. Eggs that are entirely
   null in the window are excluded from `egg_ids` and from
   `per_egg_paths()`. This matches the spirit of `pre_registration.md`
   §4.5 ("active-egg count" used for baseline matching) and
   avoids producing all-zero signature paths that would otherwise
   pollute Phase 5's pairwise kernel matrix.

4. **Time coordinate: `τ(k) = k / T` for `k ∈ {0, …, n−1}`.**
   With one sample per second over a window of duration `T`
   seconds the final time value is `(T−1)/T`, just under 1.
   Including `k = T` would alias onto the next window's first
   sample; excluding it keeps the path within the half-open
   interval `[0, 1)`. The convention is symmetric with the
   half-open `[t_start, t_start + T)` window definition used by
   `build_window`.

5. **Lead-lag formulation (Morrill et al. 2021 §3.2).**
   Of the several lead-lag variants in the literature, used the
   "twice-sampled" form: for a 1-D series `x = (x₀, …, x_{n−1})`,
   output a path of length `2n − 1` whose values at index
   `j ∈ {0, …, 2n−2}` are

   - `j = 2k` (even, `k = 0, …, n−1`): `(x_k, x_k)`
   - `j = 2k + 1` (odd, `k = 0, …, n−2`): `(x_{k+1}, x_k)`

   This is the form Morrill et al. recommend for finite-data
   feature extraction (their §3.2; they call it "lead-lag with
   matching endpoints"). It guarantees the first and last sample
   points coincide on the diagonal — `(x₀, x₀)` and `(x_{n−1},
   x_{n−1})` — so the lead-lag transform is endpoint-preserving,
   and the lifted path's signature picks up the quadratic
   variation of the original series at level 2. For a 2-D input
   of shape `(n, d)` (e.g. the time-augmented path) the transform
   is applied per channel and the columns are interleaved as
   `(lead₀, lag₀, lead₁, lag₁, …, lead_{d−1}, lag_{d−1})`.

   The other common form (length `2n`, Lyons-Yam-Ni "Markov
   lead-lag") was not adopted: its endpoint structure makes the
   first-sample equality test in `tests/paths/test_transforms.py`
   harder to express, and the proposal does not require any
   property unique to it.

6. **Pipeline ordering for the network path: average → cumsum.**
   `pre_registration.md` §5.1 describes the network path as
   "`Z_net(t) = (1/√N) Σᵢ zᵢ(t)` and its cumulative integral
   constructed as a single 2D path per window." Implemented as
   z-score → network-average → cumulative sum → time-augment →
   lead-lag, mirroring the per-egg pipeline with the network
   average substituted for the per-egg series. The time-augment
   and lead-lag steps are not explicitly demanded for the network
   path in §5.1 but are applied for parity with the per-egg
   pipeline; signature methods downstream consume the same path
   shape `(2n − 1, 4)` either way.
