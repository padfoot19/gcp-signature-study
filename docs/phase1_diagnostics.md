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

## 2026-05-05 — Registry module (`registry.py`, `download.py`)

### Decisions made on under-specified points

1. **CGI endpoint returned HTTP 404 at implementation time. ⚠️ Open.** The
   canonical text-dump endpoint advertised on
   `https://global-mind.org/pred_formal.html` is
   `https://global-mind.org/cgi-bin/pred_HTML_to_text-CGI.pl`. Direct GETs
   returned 404 (with and without `Referer`/`User-Agent` headers) on
   2026-05-05. The parser is implemented to the *documented* contract —
   pipe-delimited, eight columns — and the live response will need to be
   verified once the endpoint is restored. The network-dependent end-to-end
   download test is the single point where this assumption gets validated;
   it is gated by the `network` pytest marker and skipped by default.

2. **Asterisk-suffix location.** The user-facing spec says asterisks are
   suffixed on the `Num` column ("`2*`", "`10*`"). The HTML rendering
   instead places trailing asterisks on the `Description` column ("Omagh*",
   "11th Hour Iraq*"). Without the live CGI, we cannot tell which form the
   text dump uses. The parser strips trailing asterisks from *either*
   column and OR-s the resulting flag into `EventRecord.asterisk`, so it is
   robust to whichever convention the CGI emits. The semantic of the
   asterisk (commonly read as "post-hoc / informally specified" in GCP
   literature) is deliberately not interpreted at parse time.

3. **Within-cell sub-token separator.** Pipe is the field separator; the
   spec did not pin a within-cell separator for multi-window events.
   `parse_registry_text` defaults to `";"` and exposes
   `within_cell_separator` as a keyword argument so the right value can be
   plugged in without code changes once the live CGI is reachable. The
   committed fixture `tests/fixtures/registry_sample.txt` uses `;`.

4. **`+HH:MM:SS` sub-tokens are wall-clock times-of-day, not durations.**
   The HTML for event #48 (World Earth Healing Day) renders three windows
   as `2000-05-04 04:00:00 / +12:00:00 / +19:00:00` (begin) and
   `2000-05-04 04:19:59 / +12:19:59 / +19:19:59` (end). The recipe
   metadata explicitly says "3 20-min Epochs", so the three windows must be
   length-1199-second windows at 04:00, 12:00, and 19:00 UTC respectively.
   The only consistent reading is that `+HH:MM:SS` is a *wall-clock time*
   on the anchor's date, with `+` acting as a visual continuation marker
   ("the next sub-token is later than the anchor on the same date") rather
   than a duration. The parser implements that reading and rejects hours
   ≥ 24.

5. **Date-only sub-tokens inherit the anchor's time component.** Event #340
   (Pakistani Flooding) lists four discrete UTC dates with the time
   component supplied only on the first sub-token. Symmetrically the End
   cell carries `23:59:59` once and three subsequent date-only tokens.
   The parser resolves these by re-using the anchor's time fields, which
   yields four full-day windows.

6. **`Resolution` and `Recipe` stay verbatim. ⚠️ Both deferred.**
   - The `Resolution` field appears in nine distinct surface forms in the
     live HTML (`1-sec`, `15-min`, `1-min`, `10-min`, `1-hour`,
     `1-sec\n4-min knn smooth`, `1-sec (orig 1-min?)`,
     `1-sec\nEurope/US`, `1-sec, concatenate`). Mapping these to a single
     "resolution-in-seconds" integer requires a conventions document that
     does not yet exist; it belongs in the validation phase, where the
     resolution drives Stouffer-Z windowing. Until then, downstream code
     must treat the field as an opaque label.
   - The `Recipe` field has 27 distinct surface strings in the live HTML
     but collapses to roughly **12 recipe families** (counts from the
     2026-05-05 HTML scrape):
     1. **Stouffer Z Meanshift** — 388 events; the modal recipe.
     2. **Sum Variance** *(also "Sum block Z²")* — 34.
     3. **Stouffer Z** *(plain)* — 33.
     4. **Stouffer Z Sig Avg N M-min Epochs** — 19, with N ∈ {3, 6, 24, 37}
        and M ∈ {10, 15, 20}.
     5. **Variance Sig Avg M-min epochs** *(also "Like New Year, UTC
        centric")* — 16, all with M = 10.
     6. **Sig Avg Stouffer Z Meanshift** — 3.
     7. **Stouffer Z Meanshift concatenation** *(includes "Serial
        Concatenation Stouffer Z", "Concatenate 11 Hrs Stouffer Z",
        "Concatenate 3x3hrs Stouffer Z", "Concat 2-min Z(s) 31 days")*
        — 5.
     8. **Diff of Sum Variance / Diff of Sig Avg of Var / Stf Z Diff
        Meanshift** *(difference family)* — 3.
     9. **Cum Dev Var from Mean Var** — 2.
     10. **Composite of N Stouffer Z Chisquares** — 2 (N ∈ {3, 5}).
     11. **Devar-Netvar 13 Epochs Cumdev / Covar 13 Epoch 4-Min Smooth
         Dev*Prox** *(13-epoch family)* — 2.
     12. **Negative Stouffer Z** — 1.
     The remaining "Sum Var 1st 2hrs / Sum -1*Var 2nd 2hrs",
     `12:30-13:30, 22:30-23:30 on 7 Saturdays`, and `15:45-16:25 on 7 days`
     entries are bespoke per-event recipes and not part of any reusable
     family. Recipe-to-computation mapping is the validation phase's
     responsibility (Phase 1 spec §11 #4); each of the families above will
     need its own implementation, and the bespoke entries will need
     case-by-case handling.

7. **`Statistic` field is essentially a single value with rare variants.**
   Of the 512 events scraped from the HTML, 493 use `Chisquare 600 df
   weight`, 15 use `Permute 1 hr 10000 Dev x Prox (V*T) Chi 600 df`, 2 use
   `Max in 10000 permutations Chi 600 df`, 1 uses
   `+1,0,-5,6,7,8 Chisquare 600 df weight`, and 1 uses `Chisquare Two-tail
   prediction`. The dominant chi-square form is what the validation phase
   will implement first; the permutation variants are flagged for the
   permutation-test path.

8. **Include-cell parser tolerates several real surface forms.** The
   `_INCLUDE_RE` regex accepts `Yes`, `Yes?`, and `No` as the leading
   verdict and consumes any combination of whitespace, commas, semicolons,
   colons, or periods before the trailing note. This handles the
   non-comma forms observed in the live HTML such as `Yes Confirm 7-yr
   Pred` and `Yes? Post Facto Analysis`, both of which become
   `accepted_with_note` records. The `is_excluded` boolean is exactly
   `include_status == "rejected"`, deliberately *not* a separate predicate
   on the note text.

### Items still owed (carried forward)

These were already on the spec §11 list and are unchanged:

- Definitive event-registry snapshot (registry.py): once the CGI is
  reachable, pin to a specific snapshot date via a hash of the raw text.
- Per-egg empirical-variance calibration period (validate.py, paths/).
- Analysis-recipe vocabulary enumeration with computation mapping
  (validate.py): the surface enumeration above is the parser-side input
  for that work.
- Time-zone verification of registry events via the September 11, 2001
  per-event Z (validate.py).

## 2026-05-05 — Registry source switched to live HTML (primary), CGI demoted

### Confirmed: pipe-delimited CGI endpoint is genuinely down

`https://global-mind.org/cgi-bin/pred_HTML_to_text-CGI.pl` returns **HTTP
404** as of 2026-05-05 (re-verified twice during this session, with and
without standard `User-Agent` / `Referer` headers; the file system error
"Not Found" is served by Apache 2.4.52 on `global-mind.org` Port 443). The
HTML page that linked to it (`pred_formal.html`) is fully reachable and
serves 189 067 bytes containing the full registry table. The CGI link in
the HTML page still claims to produce a text dump but the endpoint itself
no longer exists; this looks like a server-side regression rather than a
deliberate retirement (the link copy was not updated). Treating it as
permanently down for our purposes.

### Decisions

1. **Primary source is now `pred_formal.html`. ✅** `parse_registry_html`
   is the new entry point; `download_event_registry` fetches HTML and
   archives it as `registry.html` alongside the parsed `registry.json`
   sidecar. The previously-resolved "within-cell separator unverified"
   item is now closed: in the HTML, the separator between multi-window
   sub-tokens is the literal `<br/>` tag, with surrounding indentation
   whitespace that the parser strips. The pipe-delimited fallback now
   consumes ``;`` only because that is what fixtures used; if the CGI ever
   returns, the actual within-cell separator should be re-verified
   against a live response.

2. **Library choice: `beautifulsoup4` (≥ 4.12).** Two options were on the
   table — `pandas.read_html` and `beautifulsoup4`. Selected bs4 because:
   - The Begin/End cells encode multi-window structure inside `<br/>`
     tags, and `pandas.read_html` collapses every cell to a single string
     (joining with newlines but losing cell-level structural fidelity in
     practice — and crucially, nesting bs4 anyway under the hood). Going
     direct cuts a layer.
   - Per-cell handling differs by cell role: Description / Recipe /
     Statistic / Resolution / Include get whitespace-collapsed flattening
     (so `Sum Variance<br/>(Sum block Z²)` becomes
     `Sum Variance (Sum block Z²)`); Begin / End preserve `<br/>` as a
     sub-token boundary. Expressing that cleanly in pandas would require
     post-hoc string surgery.
   - bs4 is a small, pure-Python dependency with no native build step and
     a stable API; it adds no GPU/HPC risk to the locked compute model.

3. **Live-HTML validation: 507 / 512 events parse cleanly.** The five
   rows that fall through to `EventRegistry.parse_errors` (lenient mode)
   all carry bespoke free-text Begin/End annotations the parser does not
   try to understand. Enumerated for traceability:

   | Row # | Begin sub-token that fails | Why |
   |-------|-----------------------------|-----|
   | 19 | `to 23:00:59` | Free-text "to <time>" form, single occurrence. Event is rejected ("No, Redundant") so it never enters the analysis. |
   | 20 | `10-min begins` | Descriptive prose inline with sub-tokens. Event is rejected ("No, Redundant"). |
   | 25 | (begin/end count mismatch) | Trailing `(DST)` annotation in one column but not the other. Event is accepted; needs a separate handling rule before validation. |
   | 72 | `02, 04, 08, 13` | Comma-separated date-list shorthand. Event is rejected. |
   | 351 | `through 2010-11-22` | Free-text "through <date>" form. Event is accepted; needs handling. |

   Of those, **two are accepted events** (#25, #351) and will need
   either bespoke handling or per-event window overrides at validation
   time. The other three are rejected events whose windows we never
   compute Stouffer Z over, so the parse failure is harmless to the
   reproduction target. None of the five top-tier multi-window events the
   spec called out (#48 World Earth Healing Day, #340 Pakistani Flooding,
   plus #51, #76, #82, #110, #113, #149, #150, #241, #263, #340, #365)
   trigger this path.

4. **Single-digit hour relaxation.** Event #398 (Turkey Quake 7.2) has
   `2011-10-24 9:59:59` (no leading zero) in its End column. The
   `_DATETIME_RE` regex now accepts `\d{1,2}` for the hour to handle this;
   the day, month, minute and second still require two digits because no
   single-digit variants are observed in the live data. This change
   recovered one event for a total of 507 successful parses.

5. **Bare `HH:MM:SS` time-of-day (no `+`).** `_TIME_OF_DAY_RE` now
   accepts an optional leading `+`, so a sub-token like `04:19:59`
   resolves the same way as `+04:19:59` — a wall-clock time on the
   anchor's date. This is needed for the (#76, #82, #113, #150, #241,
   #263) class of events whose Begin cells use plain `HH:MM:SS` tokens
   without the `+` continuation marker.

6. **`asterisk` lives on Description in real HTML.** The user-facing
   spec said the asterisk would appear on the `Num` column, but the live
   HTML places it on `Description` (e.g. "Omagh*", "11th Hour Iraq*",
   "New Year 1999 Times Sq*"). The parser strips trailing asterisks from
   either column and OR-s them into `EventRecord.asterisk`, so it is
   robust to both — the pipe-delimited fallback path still tolerates
   `2*` on Num for fixtures that synthesise the Num form.

7. **`EventRegistry.parse_errors` field.** A new field of type
   `tuple[ParseError, ...]` captures rows that fail in lenient mode.
   The JSON schema bumped to `schema_version: 2` and serialises errors
   alongside events. The download function uses lenient mode by default;
   the strict-mode parameter is available for tests that need exact-error
   semantics.

### Resolved diagnostics items

The following previously-flagged item is now closed:

- ✅ "Within-cell separator unverified" (2026-05-05 entry in this file).
  Resolved: in the HTML the separator is the literal `<br/>` tag.
- ✅ "CGI endpoint returned HTTP 404" (2026-05-05 entry). Resolved by
  switching to HTML as the primary source; the CGI is no longer on the
  critical path.

### Items still owed (unchanged)

The Phase 1 spec §11 list above is unchanged. Specifically, item #2
(rotten-egg specification) is still pending an authoritative list, and
item #4 (analysis-recipe vocabulary enumeration with computation
mapping) still belongs to the validation phase.

## 2026-05-06 — Per-event window overrides for accepted-but-unparseable events

### Resolved: #25 and #351

The two accepted events whose Begin/End cells used bespoke free-text
annotations the parser could not resolve from the registry alone are now
handled via a manual override file at
``configs/event_window_overrides.json``.
``load_event_registry`` consults that path by default; missing file is a
no-op, ``overrides_path=None`` opts out, and an explicit path lets tests
swap in synthetic overrides.

#### Override decisions

**Event #25 — "Pray for Peace"** (resolved with documented residual ambiguity).
- HTML cells: Begin = ``1999-04-03 20:00:00 || 1999-04-04 19:00:00 || (DST)``
  (three sub-tokens), End = ``1999-05-03 19:01:59`` (single sub-token),
  Recipe = ``Concat 2-min Z(s) 31 days``.
- **Override** = single 31-day continuous window
  ``[1999-04-03T20:00:00+00:00, 1999-05-03T19:01:59+00:00]``.
- **Rationale**: matches the recipe ("31 days") and the End column
  timestamp exactly. The Begin cell's three sub-tokens are structurally
  inconsistent with the End cell's one (any multi-window reading would
  require equal counts on both sides), so the most defensible
  interpretation is that the intermediate ``1999-04-04 19:00:00`` and
  the trailing ``(DST)`` are analytical annotations marking that the
  analysis spans the European DST transition (1999-04-04 was the EU
  spring-forward date) rather than window boundaries.
- **Residual ambiguity** (logged in the override file's ``ambiguity``
  field, surfaced here for visibility): plausible alternatives include
  a multi-window split at the DST transition with the missing hour
  skipped, or sub-daily windows of varying length spanning DST. Without
  Roger Nelson's original analysis script we cannot fully disambiguate;
  the single-window outermost-extent reading is the conservative choice
  and reproduces the registry's End timestamp unchanged.

**Event #351 — "New Reality, 11 days"** (resolved unambiguously).
- HTML cells: Begin = ``2010-11-12 04:00:00 || through 2010-11-22``,
  End = ``2010-11-12 04:59:59 || through 2010-11-22``,
  Description = ``New Reality, 11 days``,
  Recipe = ``Concatenate 11 Hrs Stouffer Z``.
- **Override** = eleven daily 1-hour windows at 04:00:00–04:59:59 UTC,
  one per day from 2010-11-12 through 2010-11-22 inclusive.
- **Rationale**: Description ("11 days") + Recipe ("Concatenate 11 Hrs
  Stouffer Z") + literal start/end times in the cell + ``through
  2010-11-22`` end-date marker all corroborate the same reading. No
  residual ambiguity.

#### Live-HTML count after overrides

The full ``pred_formal.html`` page now resolves to **509 cleanly parsed
accepted events** plus **3 documented rejected-event parse_errors**
(#19 "to <time>" form, #20 "10-min begins" prose, #72 comma-separated
date-list). All three remaining failures are rejected events whose
windows the validation pass would never compute Stouffer Z over, so
they are harmless to the §9 reproduction target.

#### Override mechanism

- Schema: ``configs/event_window_overrides.json`` is a JSON object with
  a ``schema_version`` and an ``overrides`` array. Each entry requires
  ``id`` and ``windows``; every other ``EventRecord`` field is optional
  (defaults to "keep the parsed value" for events the parser produced;
  required when injecting an event the parser failed on entirely).
- Apply rules: window-only override for an existing parsed event keeps
  every other field untouched; full-record override for an unparsed
  event injects a new ``EventRecord``; in either case the matching
  ``ParseError`` (raw_num matches the override id) is filtered out of
  ``EventRegistry.parse_errors``.
- Public API: ``load_window_overrides`` and ``apply_window_overrides``
  in ``gcpsig.acquisition.registry``, both re-exported from
  ``gcpsig.acquisition``.
- Default consumed by ``load_event_registry(..., overrides_path=
  Path("configs/event_window_overrides.json"))``. Pass ``None`` to opt
  out entirely.

### Items still owed (unchanged from previous entry)

- Definitive event-registry snapshot (registry.py).
- Per-egg empirical-variance calibration period (validate.py, paths/).
- Recipe-to-computation mapping (validate.py).
- Time-zone verification of registry events via the September 11, 2001
  per-event Z (validate.py).

## 2026-05-06 — Bulk archive download (`download_archive`)

### Source-of-truth: GCP's wget protocol

`https://global-mind.org/wget.html` documents the bulk-download protocol.
The library implements to its conventions verbatim:

- **Daily file URL** —
  `https://global-mind.org/data/eggsummary/{YYYY}/basketdata-{YYYY}-{MM}-{DD}.csv.gz`.
  Confirmed against the page's worked example
  `…/basketdata-2010-01-01.csv.gz`.
- **Year manifest URL** —
  `https://global-mind.org/data/eggsummary/wget/wget{YYYY}.html`. The
  example on the page (`wget2010.html`) is the iteration target the
  user spec named.
- **Polite rate** — 125 KB/s, the literal `--limit-rate=125k` value in
  GCP's published wget command. Implemented as a per-call
  `rate_limit_bps` parameter defaulting to `125 * 1024 = 128 000 B/s`.
- **Identifying client** — descriptive User-Agent
  (`gcpsig-reanalysis/0.1 (research; <repo URL>)`) sent on every
  request, per GCP's documented expectation that bulk users be
  identifiable.

### Archive currently under repair (status: 2026-05-06)

Both endpoint families return HTTP 404 today (re-verified twice during
this session against ``…/basketdata-2010-01-01.csv.gz`` and
``…/wget/wget2010.html``):

```
HTTP/1.1 404 Not Found
Server: Apache/2.4.52 (Ubuntu)
```

The library is implemented to the documented protocol; one
network-dependent integration test is committed under
``@pytest.mark.network`` and ``@pytest.mark.xfail`` and will switch
from xfail to xpass once the archive is restored. The ``xfail`` marker
is to be removed in a separate commit at that point.

### Decisions

1. **Storage policy: keep files gzipped.** Daily ``.csv.gz`` files are
   ~10–12 MB compressed and ~20–25 MB uncompressed; the project
   archive is ~64 GB compressed across 1998-08-01 → 2015-12-31.
   Decompressing on disk would roughly double the storage budget for
   no benefit — the parser reads the file once per cleaning run, and
   decompression is much cheaper than re-fetching. ``parse.py``'s new
   ``_open_basket_file`` helper accepts both ``.csv`` and ``.csv.gz``
   transparently via ``gzip.open(..., mode="rt", encoding="utf-8")``.
   ``clean.py``'s glob now matches both extensions and prefers the
   compressed form when both exist for the same day. The committed
   1998-08-21 fixture stays plain ``.csv`` (small, easier to review in
   diffs); a synthetic gzipped-input round-trip test covers the
   compressed path.

2. **Iteration: manifest-driven, not date-iteration.** For every year
   in the requested range we fetch the year manifest and union its
   daily-file links (resolved via ``urllib.parse.urljoin`` against the
   manifest URL), then filter to ``[start_date, end_date]``. A missing
   year manifest is logged as a warning and skipped — the run
   continues for other years rather than aborting. This mirrors
   wget's recursive crawl of the year manifest while staying robust
   to gaps in the archive.

3. **Resume: simpler than wget's `-N`.** GCP's published wget command
   uses `-N` (timestamp-based; re-fetch only when the server's
   ``Last-Modified`` is newer than the local mtime). We use
   "exists and size ≥ 1 KB" instead — a single ``HEAD`` request per
   day to check the timestamp would consume a third of every run's
   bandwidth, and our archive is append-only history (no real risk of
   server-side updates of historical files). The 1 KB floor excludes
   only truncated/aborted leftovers; the smallest legitimate
   ``basketdata-*.csv.gz`` files in the archive are several MB.

4. **Rate limiting: cumulative-budget pacing.** Per ``iter_content``
   chunk we compute the elapsed time the cumulative byte count *should
   have* taken at the target rate and ``time.sleep`` the difference.
   This corrects per-chunk jitter rather than letting it accumulate.
   Default chunk size 8 KB — at 125 KB/s that's 64 ms of expected
   wall time per chunk, small enough to keep memory bounded and large
   enough that per-chunk-sleep overhead doesn't dominate.

5. **Retry: exponential backoff on 5xx, fail-fast on 404.** Up to 3
   attempts (configurable) with a 1.0 s initial backoff doubling each
   try, on either a transient ``HTTP 5xx`` or a network-layer
   ``RequestException`` (timeout, connection error, etc.). HTTP 404 is
   treated as a permanent miss for that day: log a warning, count it
   in ``DownloadReport.n_failed`` with the date in
   ``failed_dates``, continue. Manifest 404s are also non-fatal — the
   year is logged-and-skipped.

6. **Pseudorandom dataset: stubbed with `NotImplementedError`.** The
   ``pseudorandom`` keyword raises with a message pointing at this
   diagnostics file. Probed eight plausible URL paths against
   ``global-mind.org`` (``pseudo.html``, ``pseudorandom.html``,
   ``control.html``, ``eggsim.html``, ``eggcrabsim.html``,
   ``data/eggsim/``, ``data/eggcrabsim/``, ``data/pseudo/``); all
   return HTTP 404. The published ``wget.html`` only describes the
   live archive. The user spec was explicit: do not fabricate a URL.
   Once the archive is restored we can ask GCP directly or follow up
   with Roger Nelson; until then the code path is honestly unwired.

### Test coverage

- 13 new unit tests in ``tests/acquisition/test_download.py`` — URL
  pattern construction, manifest parsing (including relative-link
  resolution and dedup), full mocked end-to-end download, resume,
  redownload-on-truncated-file, retry on 5xx (eventual success), retry
  exhaustion, 404 skip-and-warn for both daily files and year
  manifests, rate-limit timing floor, polite-User-Agent header, range
  filtering across a manifest with extra dates, ``DownloadReport``
  immutability, and the ``pseudorandom`` ``NotImplementedError``
  guard.
- 1 ``@pytest.mark.network`` ``@pytest.mark.xfail`` integration test
  fetching the live ``2010-01-01`` daily file and asserting it is a
  valid gzip stream beginning with the GCP record-type ``10,…`` /
  ``11,…`` headers. Currently xfails (archive is down); removes the
  xfail marker once restored.
- 1 new test in ``test_parse.py`` for the synthetic ``.csv.gz`` input
  path, exercising ``gzip.open``-via-``_open_basket_file``.

### Resolved diagnostics items

- ✅ "Iteration target for download_archive" — manifest-driven via
  ``wget{YYYY}.html``.
- ✅ "Rate limit value" — 125 KB/s, GCP-documented.
- ✅ "Storage decision (compressed vs decompressed)" — keep compressed
  on disk, decompress at parse time.
- ✅ "Pseudorandom URL" — not findable on the public site; stubbed
  with ``NotImplementedError`` per spec.

### Items still owed

- The pseudorandom-archive URL question. To be revisited once the
  live archive is restored, by either (a) inspecting any new wget
  documentation, or (b) emailing Roger Nelson directly.
- The ``-N`` timestamp-based resume semantics, if a use case for it
  emerges (currently we have no need: the archive is append-only).
- A live download report once the archive is restored — confirming
  end-to-end behaviour against multiple consecutive days at the
  documented rate.
