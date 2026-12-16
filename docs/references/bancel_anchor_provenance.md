# Bancel–Nelson anchor sources — provenance and load-bearing extracts

**Status:** evidence record (descriptive, not protocol). This document exists so that the
GCP-scale effect-size anchor used by the calibration protocol (§6.8.3 / §9.1 / §9.2 of
`docs/pre_registration.md`) can be traced, hash-anchored and checked against its primary
sources in seconds, without redistributing the source files. The amendment that corrects
the anchor cites this document; this document changes nothing by itself.

**Why the PDFs are not committed.** The 2008 source is marked
*"preprint (JSE), Do not distribute"* in the header of every page. Committing it to a
repository that plausibly becomes public at publication would redistribute a
marked-do-not-distribute file. The in-hand files therefore live under `data/references/`
(covered by the blanket `data/` rule in `.gitignore`), hash-pinned below — the same
out-of-tree, hash-pinned pattern used for the GPW population raster (pre-registration §11).
The verbatim passages reproduced here are short scholarly quotations with citation, which
raises no distribution issue.

---

## 1. In-hand files (gitignored, hash-pinned)

| File (under `data/references/`) | SHA-256 | Pages | Identification |
|---|---|---|---|
| `The_GCP_Event_Experiment_Design_Analytical_Methods.pdf` | `ea0df31ab1ce2c991b6af677ffa3c248fb10ba26bc32bc54115d8a6ca475577c` | 25 | Bancel & Nelson preprint; every page headed "**GCP Event Experiment**, Bancel and Nelson, 3/14/2008, preprint (JSE), Do not distribute" |
| `BancelGCP2014.pdf` | `a348550231fed634762924499315e6408df37267350a15a26477f6937a55daf1` | 20 | Author draft; title page "AN ANALYSIS OF THE GLOBAL CONSCIOUSNESS PROJECT / Peter A. Bancel / Institut Métapsychique International / Paris, France"; running head "An analysis of the GCP" |

Recorded 2026-07-09 from user-supplied copies. Page numbers throughout this document are
**in-hand-file page numbers** (printed folios for the 2008 preprint; PDF page order for the
2014 draft, whose pages are unnumbered).

## 2. Formal citations (published versions)

- Bancel, P., & Nelson, R. (2008). The GCP Event Experiment: Design, Analytical Methods,
  Results. *Journal of Scientific Exploration*, 22(3), 309–333. *(Corrected 2026-12-16 from
  "22(4), 481–500", against the first page of the publisher's PDF.)*
  — In-hand version: the 3/14/2008 preprint above. **Equation and page numbering used here
  was verified against the in-hand preprint** and may differ from the published pagination.
- Bancel, P. A. (2015). An Analysis of the Global Consciousness Project. In D. Broderick &
  B. Goertzel (Eds.), *Evidence for Psi: Thirteen Empirical Research Reports*. McFarland.
  — In-hand version: the author draft above (internally dated by its data horizon,
  "As of mid-2013"; file name `BancelGCP2014.pdf`).

**Extraction method.** Text extracted per page with `pypdf`; the equation pages
(2008 pp. 9, 10, 16; 2014 draft pp. 7–8) were additionally rasterized at 200 DPI
(`pypdfium2`) and the equations transcribed from the page images, since plain-text
extraction mangles the mathematics. Every passage below was verified against the rendered
page image or clean extracted text.

---

## 3. Verbatim extracts — Bancel & Nelson 2008 (preprint)

### 3.1 The blocked Stouffer statistic (p. 9, §4)

Context sentence (p. 9):

> "The experiment currently comprises 236 formal events spanning a period of over nine
> years from December, 1998 through January, 2008§. Event durations vary and are typically
> a day or less with the median length being four hours."

Eq. 4.1 and its definitional sentence (p. 9):

```text
Z_B = (1/√N) · Σ_{t,r}^{T,R} z_{t,r;B}                                (4.1)
```

> "where *R* and *T* are blockings over RNGs and time, respectively, *N* is the number of
> terms in the sum, and *B* is a block index."

Eq. 4.2 and the degrees-of-freedom sentence (p. 9):

```text
χ² = Σ_B Z_B²                                                          (4.2)
```

> "which is approximately chi-squared with *B* degrees of freedom (the standard formulation
> of variance would divide the chi-squared quantity by *B*)."

Trial-vacancy sentence (p. 9):

> "The normalization of Z_B by *N* in Eq. 4.1 removes complications from trial vacancies
> (nulls) when summing over a block. From re-sampling analysis, we find that for *N* > 10,
> these blocked variance statistics are nearly indistinguishable from a theoretical
> chi-squared distribution on the time scale of the events."

Registry footnote § (p. 9), for the provenance of the mean event z-score:

> "Of 257 events in the prediction registry, twenty-one are excluded from the formal
> experiment for technical or methodological reasons. […] The value decreases from 0.33,
> the mean over all 257 registered events, to 0.30 for the 236 accepted events of the
> formal experiment."

### 3.2 Recipes and the event/aggregate z-scores (p. 10)

> "Using the blocking formulation, the principal statistics of the formal experiment are
> the *network variance* (for which each block includes all RNGs) and the *device variance*
> (for which each block contains one RNG only). […] Special cases obtain for the minimal
> time blocking of one second, which eliminates all temporal correlations. The network
> variance correlations become purely spatial."

Table 1 (p. 10), "Event Analysis Recipes", transcribed:

| Recipe | Time blocking (secs) | Number of events |
|---|---|---|
| Network Variance (205) | 1 | 186 |
|  | 60 | 4 |
| (epoch) | 1 | 15 |
| Device Variance (22) | 120 | 1 |
|  | 600 | 1 |
|  | 900 | 19 |
|  | 3600 | 1 |
| New Year's Variance (9) | 1 | 9 |

> "Table 1. The distribution of statistical variance recipes for 236 events. […]"

The event z-score and the formal aggregate (p. 10):

> "The formal experimental result is defined as the *aggregate* of event z-scores. The
> event z-scores are derived from the signed, one-tailed probability values of the
> chi-squared variance statistics and are combined as"

```text
Z_Tot = (1/√N_E) · Σ_E Z_E                                             (4.3)
```

> "which yields a total z-score *with equal weighting for events*. We find Z_Tot = 4.55
> (p-value 3 x 10⁻⁶, one-tailed). This is the main result of the experiment. […] The event
> effect size (the mean of the event z-scores) is 0.296 […]"

### 3.3 Decomposition of the network variance into pair correlations (p. 16)

> "The chi-squared variance, in terms of the RNG trial z-scores, z_{r,t}, is the sum of the
> trial variance, Var[z], and a summation of trial pair-products."

```text
χ² = Σ_t ( (1/√N) Σ_r z_{r,t} )²                                       (4.7)
   = (1/N) Σ_t Σ_{i,j} z_{i,t} z_{j,t}                                 (4.8)
   = (1/N) Σ_{i≠j} ( Σ_t z_{i,t} z_{j,t} )  +  T₀ · Var[z]             (4.9)
```

> "Here, the (*i*,*j*) label RNGs and *T₀* is the length of the event, in seconds. Then,"

```text
χ² ≈ (N−1) · T₀ · ⟨ mean_t[z_i z_j] ⟩  +  T₀ · Var[z]                  (4.10)
```

> "where the overstrike is an average over all seconds, *T₀*, and the brackets indicate an
> average over unique pairs of RNGs, which yields"

```text
χ² ≈ N · T₀ · ⟨ r_{i,j} ⟩  +  Var[z]                                   (4.11)
```

> "where we identify the time average of pair-products with the Pearson correlation,
> r_{i,j} for RNGs *i* and *j*, and ⟨r_{i,j}⟩ with the average of the RNG-RNG correlations
> over all RNG pairs."

(In Eq. 4.10, "mean_t[z_i z_j]" transcribes the paper's overstruck z_i z_j — the time
average over the T₀ seconds. Two transcription notes: (i) between 4.10 and 4.11 the paper
replaces N−1 by N — its own large-N shorthand; (ii) Eq. 4.11 as printed carries "+ Var[z]"
where consistency with Eqs. 4.9, 4.10 and 4.12 requires "+ T₀·Var[z]" — an evident typo in
the preprint, immaterial here.)

Fluctuation scale (pp. 16, Eqs. 4.12–4.14): the paper shows the null fluctuation of χ² is

```text
δχ² ≈ N·T₀·δ⟨r̄⟩ + T₀·δVar[z] ≈ √2·T₀^{1/2} · (1 + O(N^{−1/2}))        (4.12–4.14)
```

i.e. sd(χ²) ≈ √(2T₀), so the χ²-excess in units of its null sd is
(χ² − T₀)/√(2T₀) ≈ (N−1)·⟨r̄⟩·√(T₀/2).

> "The value of Z_Tot for the network variance recipe on the 212 event subset is Z = 4.10."

### 3.4 Interpretation and set-level power (p. 17)

> "We conclude from the blocking analysis that the aggregate formal result, Z_Tot, is
> driven by inter-RNG correlations on a 1-second time scale."

> "The small event effect size of 0.3 sigma has several consequences. Most notably, the
> effect is too weak to meaningfully interpret individual events. Single events are
> dominated by random noise and analytical tests require sets of 50 events or more to
> achieve a reasonable statistical power."

---

## 4. Verbatim extracts — Bancel 2014 draft

### 4.1 The formal result and the data (draft p. 1)

> "Once per second, at each local node, 200 consecutive bits are collected, summed and
> time-stamped. The trial sums, which nominally follow a binomial distribution with N=200
> and p=½, are uploaded at regular intervals to a data archive […]"

> "As of mid-2013, the formal result stood at 0.334, on 439 events, which exceeds the null
> expectation of zero by 7 standard deviations."

### 4.2 Event durations (draft pp. 5–6, Figure 1)

> "Figure 1 shows that the event durations have an asymmetric, bi-modal distribution, with
> most events lasting 1 to 12 hours, and a sizable fraction having a duration of 24 hours."

Figure 1 caption:

> "Numbers of events sorted by duration, and collected into bins 1-hour in width. Most
> events have designated durations of 12 hours or less, and these time-periods are
> considered to correspond fairly well to the actual unfolding of population engagement.
> Extended, diffuse events, for which it is difficult to estimate a time-period, are
> assigned a duration of 24 hours. The 81 events with 24-hour durations comprise over 50%
> of the event data. Six events with durations much greater than 1 day are not shown in
> the figure."

### 4.3 The correlation statistic ξ (draft pp. 6–7)

> "Using all the data collected from each RNG, the trials from each RNG are individually
> standardized to a mean of zero and variance of 1. The normalized data trials are written
> B → z(i,t), where *i* labels the RNG and *t* labels the time, in seconds. The correlation
> statistic is then, **ξ(i, j, t) = z(i,t) z(j,t)**, where the t's on the right-hand side
> are taken for synchronous trials (identical seconds)."

> "[…] 84% of the events are calculated with the same statistic, which is a measure of the
> network variance and is referred to as the 'standard analysis'. A little algebra shows
> that the standard analysis can be re-written, to first order, as the average of RNG
> Pearson correlations. To within statistical error, the correlations account for all of
> the effect found in the formal result."

> "The correlation statistic has several useful properties, the most notable being that its
> variance is 1, so that the standard deviation of the correlation average approaches 1/√N,
> when N, the number of correlation products in the average is large enough to invoke the
> central limit theorem. […] Lastly, note that in a single second of data with *k* online
> RNGs, there will be k(k-1)/2 distinct correlation products."

### 4.4 Table 1 (draft p. 7), transcribed — both rows

|  | ε | Z_Total | σ | N |
|---|---|---|---|---|
| Z_Event | 0.34 | 6.38 | 0.058 | 356 |
| ξ | 0.000042 | 6.09 | 0.000007 | 2.1 × 10¹⁰ |

> "Table 1 Effect sizes and total Z-scores for the standard analysis events only, using two
> statistical formulations. The differences in Z_Total are due to the different weightings
> used. The standard analysis gives equal weight to each event Z-score when calculating
> Z_Total with Stouffer's method. The trial-level, correlation product method weights the
> correlations equally, averaging them over all events."

### 4.5 Field and selection models (draft pp. 7–8)

> "[…] begin by considering linear models for the field and selection effects, M_F and M_S,
> such that the event Z-scores and correlations are given as M_S·Z = { Z_i } = { Z₁, Z₂,
> ..., Z_n }, for events 1 through n, and similarly for the field model, M_F·ξ = { ξ_i } =
> { ξ₁, ξ₂, ..., ξ_n }."

> "M_S·Z = Z₀ + O²[Z] + ..., where Z₀ is the mean selection model effect size. Similarly,
> the field model becomes M_F·ξ = ξ₀ + O²[ξ] + ... , where ξ₀ is the mean correlation.
> Keeping only the first order, the models are M_S = Z₀ + η, M_F = ξ₀ + η, where η is a
> noise term representing statistical fluctuations. Finally, both models are cast in terms
> of the pair correlations to give event Z-scores,"

```text
M_S :  Z₀ = ξ · N^(1/2)
M_F :  Z  = ξ₀ · N^(1/2)
```

> "where N is the number of unique correlations, **N = T k(k-1)/2**, with *k* the number of
> RNGs in the network, T the number of seconds in an event (and the noise term is
> implicit). Because the models are phenomenological, the values of Z₀ and ξ₀ need to be
> determined empirically from experiment. For the event data, **Z₀ = 0.334, and
> ξ₀ = 0.000043**. The first order models developed here stipulate constant selection and
> field effect sizes […]"

### 4.6 Empirical parameter values and the signal-to-noise test (draft p. 11)

> "The reduced event set contains 381 events. The effect sizes for the formal and the reduced
> event sets over this period are 0.342 and 0.330, respectively […]"

> "The selection and field models require empirical values of the event and correlation
> effect sizes. The values of these parameters are **Z₀ = 0.33 and ξ₀ = 4.26 x 10⁻⁵**,
> respectively."

*(The first extract added 2026-10-30, the `controls/` round's conformance lens, F3: the values on
p. 11 are the reduced 381-event set's, which this section did not say.)*

> "Test 1: Signal-to-noise. The field model prediction for event Z-scores is Z = ξ₀ N^½,
> whereas the selection model predicts Z = Z₀."

> "The data split gives 286 events with durations ≤ 12 hours and 95 with >12 hours."

> "[…] for each event, values of ξ are determined by Z₀ N^-½ […]"

### 4.7 Test 3: the autocorrelation of the correlations (draft pp. 12–14, Figure 2)

*(Added 2026-10-30, the `controls/` round's conformance lens, F1. Nothing in the repository had
quoted it.)*

> "Test 3: Autocorrelation. Next is a test of the autocorrelation of the correlations for the RNG
> pairs, ξij(t)ξij(t+L), where L is a lag time in seconds. Under the selection model,
> autocorrelations will be within null expectation. A positive autocorrelation is not strictly
> required by the field model, but it is consistent and plausible […] Nevertheless, the
> probabilistic field model allows for local fluctuations in the RNG output even if the field
> average is constant and these fluctuations can reduce the autocorrelation." (p. 12)

> "The autocorrelation calculated over the entire database at a lag time of 1 second yields an
> insignificant value of ξDbaseAutocorr = 1.8x10-7 with a corresponding Z-score of
> ZAutocorr = 0.14." (p. 12)

> "Test 3: Autocorrelation The autocorrelation of correlations at lag 1 second is
> ξAuto = 2.1 x 10-5. This yields a fairly high Z-score of Z=3.02. However, an analysis performed
> in early 2006 in another context identified the preferred lag of one second which was used for
> this test. Consequently, the test should only be considered for data after that date. The
> autocorrelation at lag 1 for the subsequent data yields a Z=2.22 and this is the score retained
> here." (p. 13)

> "It indicates that the effect is persistent out to times of roughly 10 minutes." (p. 14) Figure 2's
> caption: "A positive, persistent autocorrelation is maintained for ~ 8 to 10 minutes." (p. 14)

---

## 5. Verification — does the source support the anchor-correction chain?

Checked 2026-07-09, extract by extract, against the chain the anchor amendment rests on.

1. **Per-second block z is a Stouffer sum over active RNGs.** Supported: Eq. 4.1 with
   1-second time blocking and all-RNG blocks (§3.2's network-variance definition); N =
   "number of terms in the sum" handles trial vacancies (§3.1).
2. **χ²_E = Σ_t Z_t² with ν equal to the event duration in seconds.** Supported *for the
   standard analysis* (1-second network variance): Eq. 4.2 is chi-squared with
   "B degrees of freedom" = the number of blocks, and at 1-second blocking the number of
   blocks is T₀, "the length of the event, in seconds" (p. 16). Scope note: this recipe
   covers 186 of 236 events in 2008 (Table 1, §3.2) and "84% of the events" in the 2014
   draft; the 2014 Table 1 numbers are computed on exactly that standard-analysis subset
   (356 events). The anchor chain should be (and is, in the amendment) stated for the
   standard-analysis recipe.
3. **Z_E is the normal score of the χ² tail; Z_E ≈ (χ²−T₀)/√(2T₀).** Supported in
   substance by p. 10 prose ("derived from the signed, one-tailed probability values of the
   chi-squared variance statistics") plus the paper's own fluctuation scale
   sd(χ²) ≈ √(2T₀) (Eqs. 4.12–4.14). **Citation-numbering note:** Eq. 4.3 itself is the
   *across-events* Stouffer Z_Tot = (1/√N_E)ΣZ_E — the per-event Φ⁻¹ map is prose, not a
   numbered equation, and the (χ²−T₀)/√(2T₀) form is the standard chi-squared normal
   approximation, not printed as an equation. Any citation of "Eq. 4.3" for the per-event
   z-score is wrong; cite "Eqs. 4.1–4.2 + §4 prose (p. 10)" for Z_E and "Eq. 4.3" for the
   set-level aggregation.
4. **χ² − T₀ ≈ (N−1)·T₀·r̄ with r̄ the mean pairwise Pearson correlation over unique
   pairs.** Supported **exactly**: Eq. 4.10 (with Var[z] ≈ 1; the paper's Table 2 measures
   event-weighted Var[z] = 1.00045), unique-pairs bracket sentence, and the Pearson
   identification sentence. Eq. 4.11's N is the paper's own large-N shorthand for N−1.
   Combining items 3–4: **Z_E ≈ (N−1) · r̄ · √(T₀/2)** — the time-aggregation factor
   √(T₀/2) is intrinsic to the event z-score.
5. **ξ(i,j,t) = z_i z_j; Var[ξ] = 1; k(k−1)/2 products per second.** Supported verbatim
   (§4.3).
6. **Table 1 (2014): ξ̄ = 4.2×10⁻⁵ ± 0.7×10⁻⁵ over 2.1×10¹⁰ products, Z = 6.09; Z_Event
   ε = 0.34 over 356 events, Z_Total = 6.38.** Supported verbatim (§4.4). Arithmetic:
   0.000042 × √(2.1×10¹⁰) = 6.09 (exact to rounding), i.e. Z = ξ̄·√N as claimed; and
   0.34 × √356 = 6.41 ≈ 6.38.
7. **Z₀ = 0.334 and ξ₀ = 0.000043 = 4.26×10⁻⁵ as the two empirical anchor values.**
   Supported verbatim, twice each (§4.5, §4.6; formal result 0.334 on 439 events, §4.1;
   0.334 × √439 = 7.00 ≈ the quoted "7 standard deviations"). *(2026-10-30, F3: verbatim, but
   from three event sets. 0.334 is the formal result on 439 events (pp. 1, 8); 4.26×10⁻⁵ is the
   reduced 381-event set's (p. 11), paired there with Z₀ = 0.33; p. 8's 0.000043 is "for the
   event data"; Table 1's 0.000042 is the 356 standard-analysis events', whose mean event Z is
   0.34. The registered values stay; `docs/amendments.md` 2026-10-30, second entry.)*
8. **The selection-vs-field relations.** Supported verbatim: M_S: Z₀ = ξ·N^½ (constant
   per-event Z; implied per-second correlation ξ = Z₀·N^−½ shrinking with duration and
   network size) vs M_F: Z = ξ₀·N^½ (constant correlation; Z growing with √N), with
   N = T·k(k−1)/2 (§4.5, §4.6). This is the model dependence the amendment's disclosure
   paragraph cites: the same formal result is compatible with either a sustained
   correlation of order ξ₀ over the registered period or an equivalent per-event quantum
   Z₀ concentrated wherever the analysis looks.
9. **Cross-anchor consistency (k-free check).** Products per event in Table 1:
   2.1×10¹⁰ / 356 = 5.90×10⁷, so the field model's mean per-event Z is
   ξ₀·√(5.90×10⁷) = 0.000043 × 7681 ≈ 0.330 ≈ Z₀ = 0.334. The two anchors are mutually
   consistent by the paper's own Table 1, independent of assumptions about k or T̄
   separately. *(2026-10-30, F3: 0.330 is p. 8's 0.000043; the registered 4.26×10⁻⁵ gives
   0.327.)* (Equivalently, at k ≈ 50 online RNGs this corresponds to a mean analyzed
   duration T̄ = 5.90×10⁷/(k(k−1)/2) ≈ 13.4 h — consistent with the Figure-1 distribution,
   whose mean is pulled up by the 81 events at 24 h; the paper does not print k̄, so this
   form of the check is k-conditional.)
10. **Durations are hours-scale, not window-scale.** Supported: median 4 h (2008, §3.1);
    bimodal 1–12 h with 81 events at 24 h comprising over 50% of the event data (2014,
    §4.2). No standard-analysis event duration is remotely near 900 s; the 900-second
    figure in 2008's recipe table is a *device-variance blocking length* (19 events), not
    an event duration.
11. **Set-level, not per-event, power is the operative notion at GCP scale.** Supported:
    "analytical tests require sets of 50 events or more to achieve a reasonable
    statistical power" (2008, §3.4).
12. **The field reading's time structure** *(added 2026-10-30, F1)*. §6.8.7 had read M_F as a
    correlation "sustained and uniform" over the registered period. Not supported as stated:
    the first-order models' effect sizes are constant (§4.5), but the field model "allows for
    local fluctuations" about a constant average, and Test 3 measures them (§4.7): 2.1×10⁻⁵ at
    lag 1 s, Z = 2.22 on the data Bancel retains, persisting about 10 minutes. For a
    correlation uniform in time with independent seconds the statistic is ρ², 1.8×10⁻⁹ at ξ₀,
    so the source's value is about 11,600× it; the database-wide value, 1.8×10⁻⁷ (Z = 0.14),
    shows no residual structure in the network. The anchor values are unaffected; the shape of
    the injections the power is measured on is not, and §6.8.7 now discloses it
    (`docs/amendments.md` 2026-10-30, second entry).

**Verdict:** the anchor-correction chain is fully supported by the in-hand sources. No
substantive discrepancy found. Two citation-level corrections are recorded in items 2
and 3 (scope the ν = T₀ statement to the standard-analysis recipe; do not cite "Eq. 4.3"
for the per-event z-score) and must be reflected in the amendment's citations.
