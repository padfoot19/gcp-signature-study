# Phase 1: Data Acquisition Module Specification

**Status:** Specification — implementation not yet started
**Version:** 0.2 (file format and cleaning rules now grounded in actual GCP documentation and a sample data file)
**Phase:** 1 of 6 (per `docs/proposal_v2.pdf` §5.1)
**Milestone gate:** Reproduce GCP's published Stouffer Z = 7.31 on cleaned data
**Module location:** `src/gcpsig/acquisition/`

---

## 1. Purpose

Phase 1 builds the foundation for everything downstream: a clean, parquet-backed copy of the GCP archive together with a parsed event registry, plus a validation step that confirms the data and pipeline are correct by reproducing the GCP's own headline number.

Until the validation step passes, no other phase may begin. This is non-negotiable per the pre-registration's gating rule.

## 2. Milestone gate (the success criterion)

The Phase 1 deliverable is considered complete **only** when the function

```python
gcpsig.acquisition.validate.reproduce_stouffer_z()
```

returns a value within rounding tolerance of the published Z = 7.31 when run on the cleaned archive against the formal event registry as specified by GCP.

Tolerance: `|Z_reproduced − 7.31| < 0.05`.

If the function does not return the expected value, the implementer must:
1. Diagnose where the discrepancy arises (data cleaning? event parsing? Stouffer combination? variance-bias correction?).
2. Document the diagnosis in `docs/phase1_diagnostics.md`.
3. Fix the root cause without changing the pre-registered downstream protocol.
4. Re-run validation.

Phase 2 begins only after this returns success.

### 2.1 Intermediate sanity checks

Two intermediate values are useful waypoints during debugging, both from `https://global-mind.org/gcpdata.html`:

- Through Sept 8, 2004: **Z ≈ 4.02** across 170 accepted events out of 183 total.
- Through Dec 31, 2015: **Z ≈ 7.31** (the headline figure).

If the 2004 number reproduces but the 2015 number does not, the issue lies in events added after 2004 — likely registry parsing for newer event categories rather than data cleaning.

## 3. Module structure

```
src/gcpsig/acquisition/
├── __init__.py            # public API re-exports
├── download.py            # fetching raw archive from Princeton
├── parse.py               # raw CSV → structured DataFrame
├── clean.py               # GCP cleaning rules (out-of-bound, rotten eggs, bad days)
├── registry.py            # Hypothesis Registry parsing
├── validate.py            # Stouffer Z reproduction
└── _gcp_format.py         # private constants describing the GCP file format
```

Tests mirror this layout under `tests/acquisition/`.

## 4. The GCP raw file format (now concrete)

Reference: `https://global-mind.org/gcpdata.html` and `https://global-mind.org/basket_CSV_v2.html`. Confirmed against sample file `basketdata-1998-08-21.csv`.

### 4.1 Filename

Daily files are named `basketdata-YYYY-MM-DD.csv`. One file per UTC day.

### 4.2 Record types

Each line begins with a record-type code:

| Code | Meaning | Notes |
|------|---------|-------|
| `10` | Format metadata | One line per metadata field; fields 1–4 below |
| `11` | Day metadata | One line per metadata field; fields 1–4 below |
| `12` | Egg ID header | A single line listing the IDs of eggs reporting on this day |
| `13` | Trial sum data | One line per second of the day |

Record-type 10 fields, in order: `Samples per record`, `Seconds per record`, `Records per packet`, `Trial size` (always 200 — the number of bits XOR'd into each trial sum).

Record-type 11 fields, in order: `Eggs reporting` (count), `Start time` (Unix epoch + UTC string), `End time` (Unix epoch + UTC string), `Seconds of data`.

Record-type 12: the line lists the egg IDs in the same column order they appear in record-13 lines. Format:

```
12,"gmtime",,1,28,37,1003
```

The `"gmtime"` token in column 2 is a literal placeholder; columns 4 onward are the egg IDs (here: 1, 28, 37, 1003 — four eggs).

Record-type 13: trial sums per second.

```
13,903657600,,100,95,102,94
```

Fields:
- Column 1: `13` (record type).
- Column 2: Unix epoch seconds (UTC).
- Column 3: human-readable date/time (older files leave this empty; newer files include `YYYY-MM-DD HH:MM:SS`).
- Columns 4 onward: trial sums for each egg, in the order specified by the preceding type-12 line. **Empty fields denote null trials.**

### 4.3 Day length and missing data

A complete day has 86,400 type-13 lines (one per second) plus 9 header lines = 86,409 lines total. The sample file conforms to this exactly.

Empty trial-sum fields are common — in the 1998-08-21 sample, 25,860 of 86,400 seconds (≈30%) had at least one null among the four eggs. Early-network days routinely have high null rates as eggs come online and offline; this is normal and is not in itself a quality problem.

## 5. Public API

The module surface — these are the only functions other phases may call:

```python
# Download
def download_archive(
    start_date: date,
    end_date: date,
    output_dir: Path = Path("data/raw"),
    *,
    resume: bool = True,
    pseudorandom: bool = False,
) -> DownloadReport:
    """Download GCP raw daily files for the given date range.

    Resumes interrupted downloads when `resume=True` (default).
    Set `pseudorandom=True` to fetch the algorithmic control dataset
    instead of the real archive.
    """

# REMOVED 2026-12-06: no longer part of the API (see the note below this block).
def download_event_registry(
    output_path: Path = Path("data/raw/registry.json"),
) -> Path:
    """Download and persist the GCP Hypothesis Registry as JSON."""


# Parse
def load_raw_day(path: Path) -> RawDayData:
    """Parse one daily GCP CSV into a structured representation.

    Returns a RawDayData object with per-second trial sums per egg,
    plus metadata (active eggs, missing-trial count, day type — full /
    short / removed). Empty trial fields become NaN; the type-12 line
    determines column-to-egg-id mapping.
    """


# Clean
def clean_archive(
    raw_dir: Path = Path("data/raw"),
    out_dir: Path = Path("data/processed"),
    *,
    rotten_egg_spec: Path | None = None,
    bad_days_spec: Path | None = None,
) -> CleanReport:
    """Apply the GCP cleaning pipeline to the raw archive.

    Writes one parquet file per year to `out_dir`. The output schema
    is documented in §7.
    """


# Registry
def load_event_registry(
    path: Path = Path("data/raw/registry.json"),
) -> EventRegistry:
    """Parse the Hypothesis Registry into a structured EventRegistry.

    Each event carries: id, start_utc, end_utc, description,
    analysis_recipe, attributor, category, accepted (bool).
    """


# Validate
def reproduce_stouffer_z(
    processed_dir: Path = Path("data/processed"),
    registry: EventRegistry | None = None,
    *,
    through_date: date | None = None,
) -> StoufferReport:
    """Reproduce GCP's cumulative Stouffer Z on the cleaned data.

    Defaults to the full archive (through 2015-12-31, target Z ≈ 7.31).
    Pass `through_date=date(2004, 9, 8)` to compute the 2004-cutoff
    intermediate (target Z ≈ 4.02).

    Returns a StoufferReport with:
      - z_value: float
      - n_events: int
      - per_event_z: dict[event_id, float]
      - tolerance_passed: bool
    """
```

> **REMOVED 2026-12-06 (the owner's decision, unused-code census; `2cd19a26`, merged in
> `d3e529d9`).** `download_event_registry` is no longer part of the API, and with it
> `download.py`'s `_write_registry_json_sidecar` and `_REGISTRY_MAX_BYTES` and `registry.py`'s
> `REGISTRY_HTML_URL` and `REGISTRY_CGI_URL`. Nothing in `src/` or `scripts/` called it, and the
> analysis does not fetch the registry: it reads the pinned snapshot, `pred_formal.html` as saved
> on 2026-09-26, held by its sha256 (`gcpsig.acquisition.phase1_run.REGISTRY_SNAPSHOT_SHA256`),
> through `load_event_registry`, which reads a `.json`, `.html` or `.txt` registry file.
> `download.py`'s one public entry point is now `download_archive`. Superseded text left in place
> above, as this document's convention is.

All four reports (`DownloadReport`, `CleanReport`, `EventRegistry`, `StoufferReport`) are dataclasses defined in their respective modules and re-exported from `__init__.py`.

## 6. Cleaning rules (locked, derived from GCP procedure)

The cleaning pipeline implements three rules from the GCP's published procedures, plus explicit handling of documented bad days. **These are pre-registered**: per `docs/pre_registration.md` §4.2, deviations require an amendment.

### 6.1 Out-of-bound trial removal

Per the GCP documentation: trial sums that **deviate by 45 or more from the theoretical mean of 100** are removed and replaced by null in the GCP's own pipeline. Equivalently:

```
out_of_bound  ⟺  trial_sum ≥ 145  or  trial_sum ≤ 55
```

Note the non-strict inequality. This slightly tightens the strict-inequality boundary (`> 145 or < 55`) used loosely in the proposal text; the present spec uses the GCP procedure's exact rule. This narrowing is logged in `docs/amendments.md` if and only if the pre-registration is amended to match.

In the parquet output, both:
- The `trial_sum` column retains the original out-of-bound value.
- A boolean `out_of_bound` column flags it.

The Stouffer Z reproduction (§9) sets out-of-bound trials to null when computing Z, matching the GCP procedure. Other downstream analyses choose via configuration.

The dual-storage approach lets us reproduce the GCP exactly *and* run sensitivity analyses with out-of-bound retained, both from the same parquet.

### 6.2 Rotten-egg masking

Egg-period combinations identified as rotten by the GCP are masked: their trial sums are set to NaN and a `rotten` boolean column is set to True.

The list of rotten egg-periods is supplied as a JSON file at `configs/rotten_eggs.json`, with format:

```json
[
  { "egg_id": 100, "start_utc": "2003-04-12T00:00:00", "end_utc": "2003-05-15T00:00:00",
    "reason": "instability documented in GCP notes" },
  ...
]
```

The exact rotten-egg list is one of the open questions in §11. The GCP source (Roger Nelson's records or shared GCP code) is the canonical reference; the implementer must obtain and document it.

> **RESOLVED 2026-11-05 (§11 #2).** The list is published, at `global-mind.org/rotteneggs/`. `configs/rotten_eggs_source.txt` holds its bytes, and `gcpsig.acquisition.rotten_list` generates `configs/rotten_eggs.json` from them; that spec is `clean_archive`'s default. `docs/phase1_diagnostics.md` 2026-11-05 and `docs/amendments.md` 2026-11-05 have the record.

### 6.3 Null-trial handling

Null trials (empty CSV fields) become NaN in the parquet output. They are distinct from zero. Downstream code must consistently handle NaN as missing, not zero.

### 6.4 Bad days (documented)

Per `https://global-mind.org/gcpdata.html`:

- **Removed entirely** (mostly nulls): 1998-08-05, 1998-08-06, 1998-08-07, 1998-08-08.
- **Retained but short** (less than 86400 seconds of data): 1998-08-11, 1998-08-25, 1998-08-31, 1998-09-06.

The cleaning module skips removed days entirely (no parquet rows). Short days are retained with their actual length; downstream analyses must handle days shorter than 86400 seconds.

The bad-days list is hard-coded in `_gcp_format.py` constants but exposed via `bad_days_spec` for override during testing. Errata published later by the GCP may extend this list; check `https://global-mind.org/errors.html` at implementation time.

### 6.5 What the cleaning does NOT do

The cleaning module **does not** Z-score the data. Z-score normalisation is a Phase 2 concern (path construction). The cleaning produces *raw cleaned trial sums* in the parquet; Z-scoring uses these as input.

This separation matters because GCP analyses use **empirical per-egg variance** (estimated on long quiet stretches) for Z-scoring, not the theoretical variance of 50.
> **CASCADE CORRECTION (2026-09-08, `acquisition/` review round chunk 1).** The
> 2026-05-06 diagnostics entry *Resolved: theoretical variance σ² = 50 is the locked choice*
> settled this against `global-mind.org/recipe.html` step 3 — *"Convert the N reg data sets to
> z-scores using mean = 100 and var = 50"* — and retired the empirical-per-egg-variance
> procedure as extrapolated from a different GCP page about a different concern. **That entry
> retired only §11 #3.** §6.5, §9 step 3 and §13 continued to specify the superseded
> procedure, inside a §6 block headed *"(locked, derived from GCP procedure) … These are
> pre-registered."* The implementation has used `THEORETICAL_MEAN = 100.0` and
> `THEORETICAL_STD = √50` throughout, and `pre_registration.md` §5.1 step 1 independently
> fixes `z = (x − 100)/√50`. **The code is right; these sentences were stale.** Superseded
> text left in place below, as this document's convention is.
 The empirical variance corrects a small (~1 in 10⁴) device-variance bias documented by GCP. Phase 2 must implement empirical-variance Z-scoring; the Phase 1 reproduction in §9 also uses it.

## 7. Output schema

`data/processed/{YYYY}.parquet` has one row per (timestamp, egg_id) pair:

| Column | Type | Description |
|--------|------|-------------|
| `timestamp` | datetime64[ns, UTC] | Second-resolution UTC timestamp |
| `egg_id` | int32 | GCP egg identifier from the type-12 header |
| `trial_sum` | float32 | Sum of 200 XOR-processed bits, NaN if missing or rotten |
| `out_of_bound` | bool | True iff trial_sum ≥ 145 or ≤ 55 (raw value retained) |
| `rotten` | bool | True iff (egg_id, timestamp) is in the rotten-egg mask |

Indexed (sorted) on `(timestamp, egg_id)` for fast event-window slicing.

**One run, one folder** (amendment 2026-12-23). A cleaned archive is the output of a single cleaning run into a new, empty folder. The Phase-1 driver (`gcpsig.acquisition.phase1_run.clean_span`) refuses a folder that holds anything, and its record lists every parquet file it wrote with its SHA-256. The steps that read the archive refuse one whose files are not the ones its record lists. `clean_archive`, the function underneath, writes one year at a time and leaves alone the years it was not given, so a folder filled by calling it more than once is not a cleaned archive in this sense.

The cleaning module records summary metadata per year in a sidecar file `data/processed/{YYYY}.metadata.json`:

```json
{
  "year": 1998,
  "days_processed": 152,
  "days_removed": 4,
  "days_short": 4,
  "total_seconds": 13046400,
  "total_egg_seconds": 47823600,
  "null_trials": 1234567,
  "out_of_bound_trials": 89,
  "out_of_bound_retained_trials": 89,
  "out_of_support": [],
  "leap_seconds_dropped": 1,
  "rotten_egg_seconds": 0,
  "rotten_egg_spec": "rotten_eggs.json:sha256=45df8b2bd84b5405",
  "bad_days_spec": null,
  "unsynchronised_egg_seconds": 0,
  "active_eggs": [1, 28, 37, 100, 101, 1003]
}
```

> **`rotten_egg_spec`** (added 2026-09-08): `"<filename>:sha256=<16 hex>"` when a §4.2
> rotten-egg spec was applied, `null` when the rule did not run. Without it
> `rotten_egg_seconds: 0` is ambiguous between *"the pre-registered exclusion was not applied"*
> and *"it was applied and matched nothing"* — measured on the same raw day, those two runs
> produced byte-identical parquet **and** an identical sidecar. The cleaned archive is the §11
> gate's input, so its only provenance record has to separate them. This schema block was left
> at ten keys by that change and corrected 2026-09-09.

> **`bad_days_spec`** (added 2026-09-09, review finding S7): the same field for the day-removal
> list. A `bad_days_spec` override *replaces* the §4.2 `BAD_DAYS_REMOVED` set wholesale, so two
> runs over one raw directory can retain **disjoint** sets of days — measured — and before this
> key their sidecars were byte-identical. `null` means the pre-registered default was used.
>
> **This block went stale a second time on the same day, in the commit that added that field**
> (`77808d8`, which touched no `docs/`). The code copy has a gate — `tests/controls/
> test_synthetic.py` derives its key set from `YearSummary` — and it caught the divergence
> immediately; this copy had none, so it did not. It is now gated too, by
> `tests/acquisition/test_clean.py::TestSidecarSpecMatchesTheDataclass`, which parses **this
> block** (§2.8: exercise a document-scanning pattern against that document). A third
> divergence fails a test.
>
> **`out_of_support`** and **`leap_seconds_dropped`** (added 2026-10-08, amendment 2026-10-08
> sixth entry). `out_of_support` lists `[day, egg_id, count]` for each egg-day whose trial sums
> left 0-200, which no Binomial(200, ½) draw produces: those values are nulled, as corrupt bytes,
> and the out-of-bound retention applies to in-range values only. `leap_seconds_dropped` counts
> the UTC leap-second records the parser dropped; 1998 contains one, on 1998-12-31.
>
> **`out_of_bound_retained_trials`** (added 2026-12-10, amendment 2026-12-08 second entry). §4.1
> reports two counts of out-of-bound trials: `out_of_bound_trials`, those in the stream as served
> (every in-support value `>= 145` or `<= 55`, on any egg), and `out_of_bound_retained_trials`,
> those the cleaned archive retains, which leaves out the trials §4.2's error list removes (a
> `rotten` trial keeps its `out_of_bound` flag and loses its value). If the first is zero the
> stream may have been cleaned upstream; if the second is zero the retention rule and §8's
> out-of-bound arm had nothing to act on. In the example both are 89, as on any year no listed
> period touches.

## 8. Configuration (read from `configs/registered.yaml`)

```yaml
data:
  raw_dir: "data/raw"
  processed_dir: "data/processed"
  rotten_egg_spec: "configs/rotten_eggs.json"
  bad_days_spec: "configs/bad_days.json"
  exclude_out_of_bound: false       # §4.2: flagged but RETAINED. The EXCLUSION is the §8 sensitivity arm.

archive:
  start_date: "1998-08-01"
  end_date: "2015-12-31"
  pseudorandom: false               # set true to use algorithmic control

validation:
  stouffer_z_target: 7.31
  stouffer_z_tolerance: 0.05
  intermediate_2004_target: 4.02    # sanity check waypoint
  intermediate_2004_tolerance: 0.10
```

> **Corrected 2026-09-09 (review finding K6).** This block, and the note that followed it,
> read `exclude_out_of_bound: true` — *"now the default to match GCP's pipeline; the
> pre-registration sensitivity analysis runs with `false`"*. That is §4.2 **inverted**.
> §4.2 says out-of-bound trials "are flagged but **retained**", and names the retention as
> this project's deliberate departure from GCP's rule *"so that the exclusion is a reported
> sensitivity analysis (§8)".*
>
> The phrase "to match GCP's pipeline" is the one the 2026-08-21 amendment explicitly
> retired: *"The old wording claimed GCP's authority for both the bound and the handling; it
> was entitled to neither as written."* That amendment's **Sections affected** field names
> `proposal_v2.tex` §4 and this document's §6.1 — **it never reached §8**, so the cascade
> stopped one section short in the block an implementer actually transcribes.
>
> It was live rather than cosmetic: `configs/registered.yaml` is written at §9 lock-in from
> this schema, and §11 records that file as "correctly absent" pre-lock — so the error has
> not yet had anything to corrupt. Chunk 1 fixed the *docstring that cites this block*
> (`validate.py`) and named the hazard precisely — "left uncorrected it would license
> writing an archive-wide `exclude_out_of_bound: true` into `registered.yaml` at lock,
> contradicting §4.2" — while leaving the block itself. `s1-out-of-bound-sensitivity` in the
> commitment registry has been right throughout ("Retention remains the pre-registered
> DEFAULT"); the registry and this document disagreed, and only the registry is gated.

## 9. The Stouffer Z reproduction (§9 algorithm)

> **CASCADE CORRECTION (2026-09-09).** **Steps 3 and 4 below are SUPERSEDED and are not what
> the code implements.** The 2026-05-06 diagnostics entry settled the z-denominator against
> `global-mind.org/recipe.html` step 3 — *"Convert the N reg data sets to z-scores using mean =
> 100 and var = 50"* — and the composite is chi²-on-600-df per `recipe.html` step 6, not
> `ΣZ_event/√n_events`. The two are **different statistics on the same data**: on two events of
> equal and opposite network shift, step 4's ΣZ/√n cancels them while the implemented route
> adds them, which is the sign-blindness the XOR-cancellation critique turns on.
>
> This banner was added a day after the §6.5 and §13 ones, and the gap is the finding: on
> 2026-09-08 `validate.py`'s `References` block was edited to say "the spec's stale sentences
> were annotated" while naming **§9** as the section still authoritative. §9 had no annotation,
> and step 3 still told the implementer to use an empirical per-egg σ with √50 as a *fallback*,
> under a line warning that doing otherwise is "the main place where naïve implementations
> diverge from GCP". A cascade recorded as discharged, pointing at the one section still
> carrying the superseded procedure — the failure `CLAUDE.md` names by incident.
>
> Superseded text retained below, as this document's convention is.

> **Recipe #2 under missing data (amendment 2026-12-04, second entry).** `recipe.html` step 5
> defines Recipe #2's block statistic, `W = Sum[z]/Sqrt[900]` per egg and 15-minute block, for
> complete data only. §11's check 2 computes it two ways: the recipe's `Σz/√900` with an
> unmeasured second counted as z = 0, and `Σz/√k` over the block's k measured seconds. The two
> agree on a complete block. Blocks are consecutive 900-second intervals of each window's clock
> time (`validate._load_recipe_2_array`); until this amendment they were cut from the rows the
> archive held, so a gap joined the seconds on either side of it into one block. For all
> Recipe #2 events, check 2 uses the formula whose per-event Z lie closer to GCP's published
> values by the smaller sum of absolute differences, and the recipe's where the sums differ by
> less than 0.0005 for each event on which the formulas disagree
> (`reproduction.choose_recipe_2_formula`). Both formulas are reported. Every registered
> Recipe #2 event lies on the tuning set, 1998–1999.
>
> *Amended 2026-12-08 (fourth entry; code 2026-12-10).* Each formula's χ² takes its own source's
> degrees of freedom (`validate._recipe_2_chi2_both`). The recipe's has `df = blocks × regs`, the
> regs being the eggs that measured at least one second in the event's windows, so a block in
> which such an egg measured nothing is a cell with W = 0 and one degree of freedom; a window no
> egg measured keeps its blocks in that count. The second formula is Bancel and Nelson's
> (2008, p. 9, Eq. 4.1, `Z_B = Σz/√N` over a block's N terms), on their B degrees of freedom
> (Eq. 4.2), one for each block of one egg holding a measured second. Until this amendment both
> took the second df. The tie now goes to Eq. 4.1's formula, not the recipe's; its enum value
> stays `"corrected"`, so records read alike. An event whose windows hold a measured second only
> in the part-block cut from a window's end, where the recipe would read χ² = 0 on one df and
> Eq. 4.1 has no `Z_B`, gives no usable statistic, check 2's reason (iii).


For each event in the registry where `accepted == True` and `start_utc / end_utc / analysis_recipe` are present:

1. Slice the cleaned archive to the event's time window.
2. Apply the event's `analysis_recipe`. Most events use the standard recipe ("network variance" / Stouffer Z²), but some use chi-square or other variants. The recipe field must drive computation, not be ignored.
3. For the standard recipe:
   - For each second in the window, for each active egg with a non-null trial:
     - Compute z_i(t) = (trial_sum − 100) / σ_i, where σ_i is the **empirical per-egg standard deviation** (computed on a holdout calibration period, e.g. all quiet non-event time in the year of that event). Use σ_i = √50 only as a fallback for eggs without sufficient calibration data.
   - Network Z(t) = (1/√N(t)) Σ_i z_i(t), where N(t) is the number of non-null active eggs at second t.
   - Per-event statistic: Stouffer Z_event = (Σ_t Z(t)) / √(seconds_in_window).
4. Cumulate across all events: Z_cumulative = (Σ_event Z_event) / √n_events.
5. Compare Z_cumulative to the target.

The empirical-variance step is the main place where naïve implementations diverge from GCP and produce Z values that are close but not equal to 7.31. Get it right or expect to debug.

## 10. Testing strategy

### 10.1 Unit tests

Per `pyproject.toml`'s pytest markers:

- `test_download.py` — small-scale tests against a recorded HTTP fixture. Marker: none (fast).
- `test_parse.py` — tests on captured sample CSV strings. Includes the sample `basketdata-1998-08-21.csv` as a fixture. Marker: none (fast).
- `test_clean.py` — tests on synthetic raw-day data with known violations of each cleaning rule. Marker: none (fast).
- `test_registry.py` — tests on a captured sample registry JSON. Marker: none (fast).

### 10.2 Integration tests

- `test_acquisition_pipeline.py` — full pipeline on one captured day of data (the 1998-08-21 sample is committed under `tests/fixtures/basketdata-1998-08-21.csv`). Marker: `integration`.

### 10.3 The validation tests

- `test_reproduce_stouffer_z_2004.py` — runs `reproduce_stouffer_z(through_date=date(2004,9,8))` against the cleaned archive. Target Z ≈ 4.02. Markers: `integration`, `slow`.
- `test_reproduce_stouffer_z_full.py` — runs the full reproduction. Target Z ≈ 7.31. Markers: `integration`, `slow`.

These tests are **expected to fail** until the implementation passes the milestone gate. They serve as the executable definition of "Phase 1 done."

### 10.4 Network-dependent tests

Any test requiring `global-mind.org` (formerly `noosphere.princeton.edu`) is marked `@pytest.mark.network` and skipped by default; run explicitly with `pytest -m network`. CI does not run network tests.

## 11. Open questions remaining (substantially reduced)

These items still require discovery during implementation and must be documented in `docs/phase1_diagnostics.md`:

1. **Definitive event registry.** The 2004-cutoff has 170 accepted events out of 183. The 2015-cutoff is "500+" but the exact count and the event-by-event breakdown require the latest published registry. The implementer must locate the canonical registry (likely the Hypothesis Registry as it stood at GCP's formal closure of analysis in 2015) and pin to a specific snapshot.
2. **Rotten-egg specification.** *RESOLVED 2026-11-05: see §6.2's note.* The list is referenced throughout the GCP literature but the canonical machine-readable form must be located or constructed from primary sources (Roger Nelson's records, eggshell tooling at `https://www.fourmilab.ch/eggtools/eggshell/`, or directly from the GCP code base).
3. **Per-egg empirical variance.** The σ_i values used for Z-scoring need a defined calibration period and methodology. The simplest defensible choice is "all non-event seconds in the same calendar year, after rotten-egg masking and out-of-bound removal." Document the chosen procedure.
4. **Analysis-recipe vocabulary.** The registry's `analysis_recipe` field has a finite set of values (e.g., `Z_squared_network_variance`, `chi_square_devvar`, `directional_Z`, etc.); enumerate them and implement each.
5. **Time-zone of registry events.** Almost certainly UTC (matches the data files), but verify with at least one well-documented event (September 11, 2001 — start time is well-known) by reproducing its per-event Z.

## 12. Reference material the implementer should consult

- **`https://global-mind.org/gcpdata.html`** — primary documentation of the data, cleaning, normalisation, and known issues.
- **`https://global-mind.org/basket_CSV_v2.html`** — detailed format specification (referenced from gcpdata.html).
- **`https://global-mind.org/errors.html`** — published errata and known data issues; check at implementation time for any updates.
- **Bancel & Nelson (2008)** — primary methodological reference for the Stouffer combination procedure and the network-variance statistic.
- **Nelson (2015)** — September 11 event analysis; useful as a single-event sanity check.

## 13. Anti-patterns (do not do)

- **Do not** modify the cleaning rules to make Stouffer Z come out closer to 7.31. The cleaning is pre-registered; if reproduction fails, the diagnosis goes elsewhere (event parsing, time-zone handling, recipe application, empirical-variance estimation).
- **Do not** silently drop events that fail to reproduce their per-event Z. Report all events; failures are diagnostic.
- **Do not** use the theoretical variance σ² = 50 in Z-scoring without first verifying that empirical-variance Z-scoring doesn't change the answer. The GCP documentation is explicit that variance bias correction matters.

  > **RETIRED 2026-09-08** — this anti-pattern is inverted for the headline reproduction. `recipe.html` step 3 *specifies* mean = 100 / var = 50; using it is the correct act, not the one to guard against. See the §6.5 cascade note above.
- **Do not** introduce caching or memoisation in the validation function. Every run should be a clean computation from parquet to Z.
- **Do not** parallelise the validation. It runs once per Phase 1 attempt; correctness matters more than speed.
- **Do not** use `print()` for diagnostic output. Use `logging` (configured in `gcpsig.config`).
- **Do not** treat empty CSV fields as zero. They are nulls; zero is a valid trial value (a trial sum of 0 means all 200 bits were 0 after XOR — possible, just rare).

## 14. Phase 1 deliverables checklist

Phase 1 is complete when **all** of the following are true:

- [ ] `data/raw/` contains the full archive (or pseudorandom equivalent) for 1998-08-01 through 2015-12-31.
- [ ] `data/processed/` contains one parquet file per year, schema-conformant per §7.
- [ ] `data/raw/registry.json` is the parsed event registry, pinned to a documented snapshot date.
- [ ] `configs/rotten_eggs.json` and `configs/bad_days.json` are committed.
- [ ] All unit tests in `tests/acquisition/` pass.
- [ ] All integration tests pass.
- [ ] `reproduce_stouffer_z(through_date=date(2004,9,8))` returns a value within 0.10 of 4.02.
- [ ] `reproduce_stouffer_z()` (full archive) returns a value within 0.05 of 7.31.
- [ ] `docs/phase1_diagnostics.md` documents resolved open questions from §11.
- [ ] Coverage on `src/gcpsig/acquisition/` is ≥ 80% per `pyproject.toml`.
- [ ] `mypy --strict` passes on `src/gcpsig/acquisition/`.
- [ ] `ruff check` and `ruff format --check` pass.

When all items are checked, the Phase 2 (path construction) work may begin.
