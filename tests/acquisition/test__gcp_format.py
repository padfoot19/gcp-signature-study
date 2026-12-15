"""Direct tests for the frozen GCP format constants.

`_gcp_format.py` had **no mirrored test file** until 2026-09-09 (review finding K7,
chunk 2). Its live constants turn out to be adequately pinned indirectly — mutating the
§4.2 bounds `145 → 146` / `55 → 54` is killed by `test_clean.py` in about two seconds —
so "exercised only indirectly" was true and, for those, sufficient.

What was missing is different: two constants transcribe **published GCP facts** and are
read by nothing, so the transcription is unchecked in either direction. This file makes
them cross-checks instead of dead weight, which is what the finding recommended over
deleting them: a transcribed published fact is worth more as a check than as a removal.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path
from typing import Final

import pytest

from gcpsig.acquisition import _gcp_format as gcp_format
from gcpsig.acquisition._gcp_format import (
    ARCHIVE_END,
    ARCHIVE_START,
    BAD_DAYS_REMOVED,
    BAD_DAYS_SHORT,
    DAILY_FILENAME_RE,
    DAILY_FILENAME_TEMPLATE,
    HEADER_LINE_COUNT,
    OUT_OF_BOUND_HIGH,
    OUT_OF_BOUND_LOW,
    RECORD_TRIAL,
    SECONDS_PER_DAY,
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
)
from gcpsig.acquisition.download import PROJECT_URL

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "basketdata-1998-08-21.csv"


class TestConstantsAgainstTheRealFile:
    """The one job real bytes do here (`CLAUDE.md`, "The one real-data fixture")."""

    def test_header_line_count_matches_the_real_archive_file(self) -> None:
        """`HEADER_LINE_COUNT` is read by nothing; this makes it a claim about the format.

        It is *correct* — measured, the fixture's record-type histogram is
        {10: 4, 11: 4, 12: 1, 13: 86400} and the first type-13 line is line 10, so nine
        header lines precede it. But nothing checked that, so a format change would have
        left the constant silently wrong.
        """
        with FIXTURE.open(newline="") as fh:
            for line_no, row in enumerate(csv.reader(fh), start=1):
                if row and row[0].strip() == str(RECORD_TRIAL):
                    assert line_no - 1 == HEADER_LINE_COUNT
                    return
        raise AssertionError("no type-13 record found in the real fixture")

    def test_the_fixture_day_is_a_complete_utc_day(self) -> None:
        with FIXTURE.open(newline="") as fh:
            n_trials = sum(
                1 for row in csv.reader(fh) if row and row[0].strip() == str(RECORD_TRIAL)
            )
        assert n_trials == SECONDS_PER_DAY


class TestPublishedListsAreDisjointAndInSpan:
    """`BAD_DAYS_SHORT` is transcribed from GCP and read by NOTHING.

    Its own docstring points at an override channel that is inert: `clean.py` states that
    the `"short"` key "is accepted but unused — short-day detection is data-driven
    (`seconds_of_data < 86400`)". So the published list is transcribed, never read, and
    never cross-checked against the detector that replaced it. These are the checks that
    can be made without the archive; the data-driven confirmation is archive-gated.
    """

    def test_the_two_published_lists_are_disjoint(self) -> None:
        """A day cannot be both removed entirely and retained-but-short."""
        assert not (BAD_DAYS_REMOVED & BAD_DAYS_SHORT)

    def test_both_lists_lie_inside_the_pre_registered_span(self) -> None:
        for day in BAD_DAYS_REMOVED | BAD_DAYS_SHORT:
            assert ARCHIVE_START <= day <= ARCHIVE_END, day

    def test_the_removed_list_is_the_four_published_1998_days(self) -> None:
        assert BAD_DAYS_REMOVED == {
            date(1998, 8, 5),
            date(1998, 8, 6),
            date(1998, 8, 7),
            date(1998, 8, 8),
        }

    def test_the_real_fixture_is_in_neither_list(self) -> None:
        """The fixture is a clean day, so the parser tests are not reading an excluded one."""
        assert date(1998, 8, 21) not in BAD_DAYS_REMOVED | BAD_DAYS_SHORT


class TestTrialMomentsAreTheBinomialFold:
    """The chain from the archive's own bytes to the z-score denominator, at this end.

    `tests/acquisition/test_validate.py` anchors these against `TRIAL_SIZE`; this file is
    where they live, so the check belongs here too and costs nothing.
    """

    def test_moments_follow_from_trial_size(self) -> None:
        assert TRIAL_THEORETICAL_MEAN == TRIAL_SIZE * 0.5
        assert TRIAL_THEORETICAL_VARIANCE == TRIAL_SIZE * 0.5 * 0.5

    def test_out_of_bound_bounds_are_symmetric_about_the_mean(self) -> None:
        """§4.2: "deviating from the theoretical mean of 100 by 45 or more"."""
        assert OUT_OF_BOUND_HIGH - TRIAL_THEORETICAL_MEAN == 45
        assert TRIAL_THEORETICAL_MEAN - OUT_OF_BOUND_LOW == 45


class TestTheFilenameGrammarHasOneHomeForBothDirections:
    """R1 — the readers had a home; the WRITER had an unlinked f-string.

    Chunk 1's consolidation gave `parse` and `clean` a single `DAILY_FILENAME_RE`, and the
    home's own comment says it exists "so both CONSUMERS can reach it". The producer was
    never in that enumeration. Measured before the fix: renaming the grammar here — one
    line — left all 52 `test_download.py` tests green while `download_archive` kept writing
    `basketdata-*` files the pattern rejects, after which `clean_archive` globbed nothing,
    wrote no parquet and reported `days_processed=0` with no exception, no warning and no
    counter. The twelve test sites that assert the produced name all re-type the literal.
    """

    def test_the_template_round_trips_through_the_pattern(self) -> None:
        produced = DAILY_FILENAME_TEMPLATE.format(day="2010-01-01")
        match = DAILY_FILENAME_RE.match(produced)
        assert match is not None, f"the writer emits {produced!r}, which the reader rejects"
        assert match.groups() == ("2010", "01", "01")

    def test_renaming_the_grammar_would_break_the_round_trip(self) -> None:
        """The oracle: this pair must be capable of disagreeing, or it pins nothing."""
        import re

        renamed = re.compile(r"^eggsummary-(\d{4})-(\d{2})-(\d{2})\.csv(?:\.gz)?$")
        assert renamed.match(DAILY_FILENAME_TEMPLATE.format(day="2010-01-01")) is None

    def test_the_download_url_template_uses_the_same_stem(self) -> None:
        """The third statement of the grammar — the URL — must agree with the other two."""
        from gcpsig.acquisition.download import DAILY_URL_TEMPLATE

        url = DAILY_URL_TEMPLATE.format(year=2010, month=1, day=1)
        assert url.endswith(DAILY_FILENAME_TEMPLATE.format(day="2010-01-01"))


class TestTheProjectUrlIsTheRemote:
    """R3 — the repo URL was typed three ways and the three disagreed.

    `git remote -v` says `padfoot19`; `study2/gdelt/acquisition/fetch.py` says `padfoot19`;
    `download.py` said `gcpsig`; `pyproject.toml` still said `<TBD>`. Study 2 corrected the
    org and the correction never travelled back. This is the only contact route the project
    offers a host it is under a documented politeness obligation to, and an org that is not
    the remote is not a contact route.
    """

    def test_the_user_agent_carries_the_project_url(self) -> None:
        from gcpsig.acquisition.download import DEFAULT_USER_AGENT

        assert PROJECT_URL in DEFAULT_USER_AGENT

    def test_the_url_matches_pyproject(self) -> None:
        """Pins the two remaining statements of it to each other."""
        pyproject = (Path(__file__).resolve().parents[2] / "pyproject.toml").read_text()
        assert PROJECT_URL in pyproject
        assert "github.com/<TBD>" not in pyproject, "the repository placeholder was never filled"
        # NOT a blanket `"<TBD>" not in pyproject`: the OSF pre-registration URL is still
        # `https://osf.io/<TBD>` and that is HONEST — `pre_registration.md` is DRAFT and has
        # no OSF id until §9 lock-in. My first version of this assertion forbade it, which
        # would have made an accurate placeholder fail a test about a wrong one.
        assert "osf.io/<TBD>" in pyproject, "the OSF id is genuinely unknown pre-lock"

    def test_the_property_test_that_missed_this_now_checks_the_org(self) -> None:
        """`"http" in ua` was satisfied by a URL resolving nowhere.

        `TestUserAgentIsIdentifiable` (chunk 1, round 7) asserts the UA "carries a contact
        route" via `"http" in ua.lower()`. That passed on `github.com/gcpsig/...`, an org
        that is not the remote — the message claimed more than the predicate checked. The
        literal stays unpinned (GCP fixes the requirement to be identifiable, not our
        string); what is pinned is that the route is the one the project actually lives at.
        """
        from gcpsig.acquisition.download import DEFAULT_USER_AGENT

        assert "padfoot19" in DEFAULT_USER_AGENT
        assert "gcpsig/gcp-signature-reanalysis" not in DEFAULT_USER_AGENT


def _undocumented_constants(source: str, shared_with_sibling: frozenset[str]) -> list[str]:
    """Module-level annotated constants with no `#:` block immediately above them.

    ONE implementation, called by both the check and its oracle (review finding V4,
    2026-09-09). The oracle used to carry a private copy of this walk — its own
    `ast.parse`, its own `startswith("#:")`, its own allowlist — so it validated a
    duplicate rather than the thing under test, and any weakening of the real check was
    invisible to it. Measured: relaxing the real check's prefix from `"#:"` to `"#"` —
    which re-opens incident #3's exact shape, a constant under a `# ---` section banner —
    left the oracle green.
    """
    import ast

    lines = source.splitlines()
    out: list[str] = []
    for node in ast.parse(source).body:
        if not (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)):
            continue
        name = node.target.id
        if name in shared_with_sibling:
            continue
        i = node.lineno - 2
        if i < 0 or not lines[i].startswith("#:"):
            out.append(name)
    return out


def _acquisition_module_names() -> list[str]:
    """Every module in `gcpsig.acquisition`, discovered rather than listed.

    The parametrize list was maintained by hand and widened twice, each time AFTER an
    incident in a module it did not open: chunk 2's V7 added `validate` and `download`
    (incidents 1-3), and chunk 3's C1 then detached two blocks in `registry` — still the
    module not on the list. A roster extended once per incident is a record of the last
    failure, not a guard against the next one. Discovery covers a module the day it lands.
    """
    import gcpsig.acquisition

    assert gcpsig.acquisition.__file__ is not None
    pkg_dir = Path(gcpsig.acquisition.__file__).parent
    names = sorted(f.stem for f in pkg_dir.glob("*.py") if f.stem != "__init__")
    assert names, "package walk found no modules — the glob is wrong, not the package empty"
    return names


class TestEveryConstantCarriesItsOwnJustification:
    """Insertions keep detaching `#:` blocks from the constants they justify.

    PEP-224 / Sphinx bind a `#:` run to the name immediately below it, so inserting a new
    constant between an existing block and its target silently reassigns the documentation.
    Four times now, by the same hand: chunk 1's L7 (`PHASE1_TARGET_Z` inheriting the
    tolerance's block), the FIX for L7 (`LOG_P_FLOOR` landing between
    `COMPOSITE_DF_PER_EVENT`'s comment and its declaration), chunk 2's F2 (`GZIP_MAGIC`
    inheriting `DAILY_FILENAME_RE`'s grammar block), and the leniency this class shipped
    with.

    **This check opened ONE file until 2026-09-09, and two of the three incidents it cited
    happened in another** (review finding V7). The tell was in its own allowlist:
    `THEORETICAL_STD` is declared in `validate.py` and appears nowhere in `_gcp_format.py`,
    so that entry could never match anything the walk produced. Measured: re-committing
    incident 2 verbatim in `validate.py` left all 364 tests green. It now walks the modules
    the incidents actually happened in.
    """

    #: Per module, the constants deliberately documented jointly with the sibling above.
    SHARED: Final[dict[str, frozenset[str]]] = {
        "_gcp_format": frozenset({"ARCHIVE_END"}),
        "validate": frozenset({"THEORETICAL_STD", "SPEC_CUTOFF_WAYPOINT_TOLERANCE"}),
        "download": frozenset({"RETRYABLE_STATUS_CEILING"}),
    }

    #: Private constants with no `#:` block, allowed one at a time with a reason.
    #:
    #: *Justification corrected 2026-09-09 (review finding L8).* This claimed all four were
    #: "lookup tables whose meaning is the section banner above them". That is true of
    #: `validate._EXACT_RECIPE_ROUTE` only. `_PATTERN_RECIPE_ROUTE` sits under a closing
    #: brace, and `download`'s two sit directly under `DEFAULT_USER_AGENT` with no banner
    #: anywhere near — so the escape hatch for a check built to catch banner detachment was
    #: itself argued on a fact false of three of its four entries. They are private
    #: implementation details rather than documented constants, which is a weaker reason and
    #: the true one; the check's own blindness to banner SCOPE (it inspects only the line
    #: immediately above) is recorded in the class docstring rather than papered over.
    #: 2026-12-06: ``_REGISTRY_MAX_BYTES`` left with the registry fetcher it capped (the
    #: owner's decision, unused-code census).
    BANNER_DOCUMENTED: Final[dict[str, frozenset[str]]] = {
        "validate": frozenset({"_EXACT_RECIPE_ROUTE", "_PATTERN_RECIPE_ROUTE"}),
        "download": frozenset({"_DAILY_FILENAME_RE"}),
        # `registry`'s private cell grammars and its include-value set: implementation
        # details of the two parsers, not documented constants. Its PUBLIC constants are
        # not exempt, and that is the half finding C1 broke.
        "registry": frozenset(
            {
                "_INCLUDE_VALUES",
                "_NUM_CELL_RE",
                "_TRAILING_ASTERISK_RE",
                "_DATETIME_RE",
                "_DATE_ONLY_RE",
                "_TIME_OF_DAY_RE",
                "_INCLUDE_RE",
            }
        ),
    }

    @pytest.mark.parametrize("module_name", _acquisition_module_names())
    def test_no_module_level_constant_is_left_without_a_doc_comment(self, module_name: str) -> None:
        import importlib

        module = importlib.import_module(f"gcpsig.acquisition.{module_name}")
        allow = self.SHARED.get(module_name, frozenset()) | self.BANNER_DOCUMENTED.get(
            module_name, frozenset()
        )
        assert module.__file__ is not None
        undocumented = _undocumented_constants(Path(module.__file__).read_text(), allow)
        assert not undocumented, (
            f"{module_name}: {undocumented} have no `#:` block — most likely an insertion "
            f"detached one and reassigned it to the constant above"
        )

    def test_the_check_can_actually_fail(self) -> None:
        """The oracle: an inserted constant must be detected as undocumented.

        It now calls the same `_undocumented_constants` the check does, so weakening that
        function fails both.
        """
        mutated = (
            Path(gcp_format.__file__)
            .read_text()
            .replace(
                "DAILY_FILENAME_RE: Final[re.Pattern[str]] = re.compile(",
                "INSERTED: Final[int] = 1\nDAILY_FILENAME_RE: Final[re.Pattern[str]] = re.compile(",
                1,
            )
        )
        found = _undocumented_constants(mutated, frozenset({"ARCHIVE_END"}))
        assert "DAILY_FILENAME_RE" in found, "the inserted constant stole the block"

    def test_a_plain_comment_is_not_documentation(self) -> None:
        """The prefix itself must discriminate `#:` from `#`.

        Added after the first version of this oracle failed to catch a weakening of
        `startswith("#:")` to `startswith("#")` — the inserted-constant scenario above is
        insensitive to it, because the stealing line is a constant, not a comment. This is
        incident #3's exact shape: a constant under a `# ---` section banner, which reads
        as documented to the relaxed predicate and is an orphan to the correct one.
        """
        source = "\n".join(
            ["# ---------------------------------", "# Section banner", "X: Final[int] = 1", ""]
        )
        assert _undocumented_constants(source, frozenset()) == ["X"]

        documented = "\n".join(["#: A real doc-comment.", "Y: Final[int] = 2", ""])
        assert _undocumented_constants(documented, frozenset()) == []

    def test_the_incident_that_this_check_missed_is_now_covered(self) -> None:
        """Incident 2, re-committed verbatim in the file it actually happened in."""
        from gcpsig.acquisition import validate

        mutated = (
            Path(validate.__file__)
            .read_text()
            .replace(
                "COMPOSITE_DF_PER_EVENT: Final[int] = 600",
                "COMPOSITE_DF_PER_EVENT: Final[int] = 600\n\nINSERTED: Final[int] = 1",
                1,
            )
        )
        # LOG_P_FLOOR's block now sits above INSERTED, so LOG_P_FLOOR is the orphan.
        found = _undocumented_constants(
            mutated, self.SHARED["validate"] | self.BANNER_DOCUMENTED["validate"]
        )
        assert "LOG_P_FLOOR" in found or "INSERTED" in found, found


def test_trial_size_is_corroborated_by_the_real_archive_bytes() -> None:
    """`TRIAL_SIZE = 200`, checked against the data rather than the declaration.

    Every other check of this constant is against the file's own `10,4,200,"Trial size"`
    line or against the algebraic identity `MEAN == SIZE * 0.5`. The identity holds if the
    declaration is wrong; the header check does NOT — it raises first, which is why this
    test reads the type-13 cells directly instead of through `load_raw_day`. The conformance round (F-round cut list, 2026-09-09) noted the
    independent check was cheap and absent, so here it is: pooled over the real fixture's
    non-null trials, the sample moments separate Binomial(200, 1/2) from its neighbours by
    hundreds of standard errors.

    This is the one job real bytes do here (`CLAUDE.md`, "The one real-data fixture"): a
    synthetic file would be generated from our own reading of the format and could only
    confirm the parser agrees with its writer.
    """
    import csv

    import numpy as np

    # Read the type-13 cells DIRECTLY rather than through `load_raw_day` (review finding
    # V6, 2026-09-09). The docstring below claimed every other check "holds if the
    # declaration is wrong" — false of this one, because `parse._check_format_meta` raises
    # `type-10 trial size is 200, expected 199` three frames up, so the moment assertions
    # never executed. Measured: setting TRIAL_SIZE = 199 failed this test with a
    # ValueError, not an AssertionError, making it a slower duplicate of
    # `test_parse_unexpected_trial_size_raises`. Bypassing the loader is what makes the
    # data the witness.
    cells: list[float] = []
    with FIXTURE.open(newline="") as fh:
        for row in csv.reader(fh):
            if row and row[0].strip() == str(RECORD_TRIAL):
                cells.extend(float(c) for c in row[3:] if c.strip())
    values = np.asarray(cells, dtype=np.float64)
    assert values.size > 300_000, "the fixture should carry ~317k non-null trials"
    assert np.isfinite(values).all()

    mean = float(values.mean())
    variance = float(values.var(ddof=1))
    # Binomial(200, 1/2) predicts 100 / 50. Binomial(100, 1/2) predicts 50 / 25 and
    # Binomial(400, 1/2) predicts 200 / 100 — both excluded by orders of magnitude.
    assert mean == pytest.approx(TRIAL_SIZE * 0.5, rel=1e-3)
    assert variance == pytest.approx(TRIAL_SIZE * 0.25, rel=5e-3)
