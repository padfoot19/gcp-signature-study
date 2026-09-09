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
    PROJECT_URL,
    RECORD_TRIAL,
    SECONDS_PER_DAY,
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
)
from gcpsig.acquisition.parse import load_raw_day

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


class TestEveryConstantCarriesItsOwnJustification:
    """F2 — insertions keep detaching `#:` blocks from the constants they justify.

    PEP-224 / Sphinx bind a `#:` run to the name immediately below it, so inserting a new
    constant between an existing block and its target silently reassigns the
    documentation. This has now happened THREE times by the same hand:

    * chunk 1, L7 — `PHASE1_TARGET_Z` inherited the tolerance's 28-line block opening
      "§11 fixes no number", about the one constant §11 fixes verbatim;
    * the fix for L7 — `LOG_P_FLOOR` landed between `COMPOSITE_DF_PER_EVENT`'s comment
      and its declaration, reintroducing the defect while repairing it;
    * chunk 2, R5/F2 — `GZIP_MAGIC` inherited `DAILY_FILENAME_RE`'s 40-line grammar block,
      leaving the pattern that block exists *solely to justify* with none at all, under a
      section banner citing `gcpdata.html`, which fixes neither.

    Three manual corrections is enough; this is the mechanical one. A missing block is the
    detectable half — the constant that *gained* the text still has a block, so only the
    orphan is visible — and that is exactly the half that failed each time.
    """

    #: Constants deliberately documented jointly with the sibling above them.
    SHARED_WITH_SIBLING = frozenset({"ARCHIVE_END", "THEORETICAL_STD"})

    def test_no_module_level_constant_is_left_without_a_doc_comment(self) -> None:
        import ast

        source = Path(gcp_format.__file__).read_text()
        lines = source.splitlines()
        undocumented = []
        for node in ast.parse(source).body:
            if not (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)):
                continue
            name = node.target.id
            if name in self.SHARED_WITH_SIBLING:
                continue
            i = node.lineno - 2
            if i < 0 or not lines[i].startswith("#:"):
                undocumented.append(name)
        assert not undocumented, (
            f"{undocumented} have no `#:` block — most likely an insertion detached one "
            f"and reassigned it to the constant above"
        )

    def test_the_check_can_actually_fail(self) -> None:
        """The oracle: an inserted constant must be detected as undocumented."""
        import ast

        mutated = (
            Path(gcp_format.__file__)
            .read_text()
            .replace(
                "DAILY_FILENAME_RE: Final[re.Pattern[str]] = re.compile(",
                "INSERTED_CONSTANT: Final[int] = 1\nDAILY_FILENAME_RE: Final[re.Pattern[str]] = re.compile(",
                1,
            )
        )
        lines = mutated.splitlines()
        undocumented = [
            n.target.id
            for n in ast.parse(mutated).body
            if isinstance(n, ast.AnnAssign)
            and isinstance(n.target, ast.Name)
            and n.target.id not in self.SHARED_WITH_SIBLING
            and not lines[n.lineno - 2].startswith("#:")
        ]
        assert "DAILY_FILENAME_RE" in undocumented, "the inserted constant stole the block"


def test_trial_size_is_corroborated_by_the_real_archive_bytes() -> None:
    """`TRIAL_SIZE = 200`, checked against the data rather than the declaration.

    Every other check of this constant is against the file's own `10,4,200,"Trial size"`
    line or against the algebraic identity `MEAN == SIZE * 0.5` — both of which hold if the
    declaration is wrong. The conformance round (F-round cut list, 2026-09-09) noted the
    independent check was cheap and absent, so here it is: pooled over the real fixture's
    non-null trials, the sample moments separate Binomial(200, 1/2) from its neighbours by
    hundreds of standard errors.

    This is the one job real bytes do here (`CLAUDE.md`, "The one real-data fixture"): a
    synthetic file would be generated from our own reading of the format and could only
    confirm the parser agrees with its writer.
    """
    import numpy as np

    raw = load_raw_day(FIXTURE)
    values = raw.trial_sums[np.isfinite(raw.trial_sums)]
    assert values.size > 300_000, "the fixture should carry ~317k non-null trials"

    mean = float(values.mean())
    variance = float(values.var(ddof=1))
    # Binomial(200, 1/2) predicts 100 / 50. Binomial(100, 1/2) predicts 50 / 25 and
    # Binomial(400, 1/2) predicts 200 / 100 — both excluded by orders of magnitude.
    assert mean == pytest.approx(TRIAL_SIZE * 0.5, rel=1e-3)
    assert variance == pytest.approx(TRIAL_SIZE * 0.25, rel=5e-3)
