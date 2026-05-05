# Phase 1 Diagnostics

Running notes on under-specified points, decisions, and open questions
encountered while implementing `src/gcpsig/acquisition/`. Items here are
*implementation-time* clarifications; pre-registered protocol decisions live
in `docs/amendments.md` if and only if they alter §6 cleaning rules or §9 of
the Stouffer reproduction algorithm.

## 2026-05-04 — Parser implementation (`parse.py`, `_gcp_format.py`)

### Decisions made on under-specified points

1. **Where the `"removed"` `day_type` classification lives.** Phase 1 spec §5
   has `load_raw_day` return `day_type ∈ {"full", "short", "removed"}`, but
   §6.4 makes "removed" a cleaning policy ("the cleaning module skips removed
   days entirely"). The parser was implemented to *classify but not refuse*:
   it parses the file's content normally and tags `day_type = "removed"` if
   the date is in `_gcp_format.BAD_DAYS_REMOVED`. The cleaning module is then
   responsible for dropping such days. Rationale: keeps the parser purely
   format-level, lets `clean.py` apply the policy, and keeps a `bad_days_spec`
   override path open for testing. If a future caller wants to reject removed
   days at parse time, that is a one-line check on the returned `RawDayData`.

2. **Type-10 `Trial size` is now validated. ✅ Resolved 2026-05-05.**
   Originally the parser skipped all type-10 records, leaving a silent path
   for downstream normalisation to misbehave if a file ever declared a
   non-default `Trial size`. `parse._check_format_meta` now asserts that
   type-10 field 4 equals `_gcp_format.TRIAL_SIZE` (200), naming the file
   and the actual value on mismatch. Other type-10 fields remain
   accepted-and-ignored (their values are not load-bearing). Covered by
   `test_parse_unexpected_trial_size_raises`.

3. **Type-13 column 3 is now cross-checked when present. ✅ Resolved
   2026-05-05.** The parser still reads the Unix epoch from column 2 as the
   authoritative timestamp, but if column 3 is non-empty it is parsed as a
   UTC `YYYY-MM-DD HH:MM:SS` string and required to agree with the epoch
   within one second. Older files (e.g. the 1998-08-21 fixture) leave
   column 3 empty and skip the check unchanged. Newer-format coverage is
   provided by `test_parse_human_readable_timestamp_matches_epoch`,
   `test_parse_human_readable_timestamp_mismatch_raises`, and
   `test_parse_human_readable_timestamp_malformed_raises`.

4. **Type-11 column 5 (human-readable timestamp) is ignored.** For lines like
   `11,2,903657600,"Start time",1998-08-21 00:00:00`, only the epoch in
   column 3 is read. The human-readable timestamp is not cross-validated
   against the epoch. Documented as a deliberate non-check; spec did not
   require it.

5. **Trial-sum cells are parsed via `int(...)` before casting to `float`.**
   This rejects accidental decimals (e.g. `"99.5"`) instead of silently
   accepting them. The cast to `float32` happens after the integer round
   trip. Cost: one extra exception path; benefit: catches malformed files
   loudly. (Spec §13 anti-patterns flag silent acceptance as a hazard.)

6. **Trailing empty fields on a type-13 line are padded with NaN.** Some
   late-day rows in the 1998-08-21 fixture omit the final field entirely
   when egg 1003 has gone offline (e.g. `13,903743999,,104,101,101,`). The
   parser pads to `n_eggs` with `NaN`, treating "field absent" as equivalent
   to "field empty". Consistent with the spec's empty-equals-null rule, but
   worth flagging because some CSV writers truncate empties whereas others
   emit `,,`.

7. **Unknown record-type codes raise `ValueError`.** The format spec lists
   only codes 10–13. Anything else is treated as a hard format violation.
   If GCP ever introduces a new code (e.g. for errata annotations), this
   will need to relax to a warn-and-skip policy.

### Items still owed by other modules (carried from spec §11)

These are unchanged from the Phase 1 spec and remain open:

- Definitive event-registry snapshot (registry.py, validate.py).
- Canonical rotten-egg list (clean.py).
- Per-egg empirical-variance calibration period (validate.py, paths/).
- Analysis-recipe vocabulary enumeration (registry.py, validate.py).
- Time-zone verification of registry events via the September 11, 2001
  per-event Z (validate.py).

None of the parser decisions above bear on these.

## 2026-05-05 — Cleaning module (`clean.py`)

### Decisions made on under-specified points

1. **Canonical rotten-egg list is still unresolved (spec §11 #2).** `clean.py`
   reads `configs/rotten_eggs.json` if a path is supplied, but
   `clean_archive(rotten_egg_spec=None)` is the supported default and produces
   no rotten masking — every row's `rotten` flag is `False`. The pipeline must
   work correctly with an empty list, and the integration test against the
   1998-08-21 fixture confirms `rotten_egg_seconds == 0` end-to-end. Locating
   the canonical list (Roger Nelson's records, eggshell tooling, or shared GCP
   code) remains a downstream task; it must be obtained and pinned before any
   real-archive Stouffer-Z reproduction is attempted.

2. **Out-of-bound + rotten conflict resolution.** A trial that is both
   out-of-bound (raw value ≤55 or ≥145) and inside a rotten window has
   `trial_sum = NaN` and `rotten = True`, but `out_of_bound = True` is still
   set from the *original raw value* before masking. Spec §6.1 requires the
   raw out-of-bound value be retained in `trial_sum` while §6.2 requires
   rotten trials be set to NaN; these conflict directly when both apply.
   Rationale for letting rotten win on `trial_sum`: rotten masking exists
   precisely to remove untrustworthy hardware periods, and downstream code
   already treats NaN as missing. Rationale for keeping `out_of_bound = True`:
   the flag is diagnostic — losing it under masking would silently understate
   out-of-bound counts in the sidecar.

3. **NaN trials are not flagged out-of-bound.** Per spec §6.1, the comparison
   uses non-strict inequalities (`≥145 or ≤55`). NumPy returns `False` for
   NaN comparisons, but to make this an enforced invariant rather than a NaN
   side-effect, `_build_day_table` explicitly restricts the OOB comparison to
   finite values via a mask. This is the intent expressed in spec §6.3 (nulls
   are missing, not zero, and not values to be tested).

4. **Bad-days override scope.** `bad_days_spec` accepts both `"removed"` and
   `"short"` keys but only `"removed"` is behavioural — short-day detection is
   data-driven from `seconds_of_data < 86400`. The `"short"` list is parsed
   for forward compatibility (so a future spec extension can be honoured
   without schema churn) but currently has no effect on cleaning output.

5. **Year with all days removed produces no parquet.** If every file for a
   given year is in the removed-days set (default or override), no
   `{YYYY}.parquet` and no `{YYYY}.metadata.json` are written. The
   `CleanReport`, however, still aggregates the `days_removed` count for that
   year — so the report is consistent with what was *seen* on disk, even when
   nothing was *written*.

6. **Egg-id ordering inside the parquet is numeric, not type-12 column
   order.** The raw type-12 line preserves recording order (e.g. egg 1003
   before egg 1 in the 1998-08-21 fixture). The cleaning module sorts eggs
   ascending so that the flattened `(timestamp, egg_id)` rows are naturally
   sorted within each day, which together with calendar-ordered day
   processing yields a parquet that is sorted on `(timestamp, egg_id)`
   without an explicit final-sort pass. This satisfies the spec §7
   "Indexed (sorted) on (timestamp, egg_id)" requirement at write time.

### Items still owed (no change after this commit)

The Phase 1 spec §11 list above is unchanged. Specifically, item #2
(rotten-egg specification) is now wired through the cleaning code, but the
*content* of that specification — the actual list of rotten egg-periods —
remains an open downstream task.
