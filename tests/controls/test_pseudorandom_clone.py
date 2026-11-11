"""Tests for ``gcpsig.controls.pseudorandom_clone`` — §6.8.1's substrate.

Oracle: ``docs/pre_registration.md`` §6.8 item 1 as amended 2026-11-10 (fifth entry), quoted in the
tests that turn on a clause. The law of a draw is checked against Binomial(200, ½) itself, and its
construction against the bit count of the generator's bytes taken here with ``int.bit_count``.

The one real daily file the repository holds, ``tests/fixtures/basketdata-1998-08-21.csv``, is the
file-level tests' source: it is the only evidence here of what an archive file looks like
(``docs/freeze_provenance.md`` §3). Where a case needs a shape the fixture does not have (a
gzipped file, a leap second, a blank field, ``\\r\\n`` endings), the file is written here in the
fixture's format, which shows the generator handles that shape and not that the archive has it.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import shutil
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pyarrow.parquet as pq
import pytest
from scipy import stats

from gcpsig.acquisition import clean_archive, load_raw_day
from gcpsig.acquisition.parse import RawDayData
from gcpsig.config import RNG_SEED, TUNING_SET
from gcpsig.controls import pseudorandom_clone
from gcpsig.controls.pseudorandom_clone import (
    BYTES_PER_TRIAL,
    CLONE_MARKER_NAME,
    CLONE_STREAM,
    CloneReport,
    CloneVerificationError,
    clone_archive,
    clone_draws,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "basketdata-1998-08-21.csv"
FIXTURE_DAY = date(1998, 8, 21)
DAY = date(1999, 3, 4)


# ---------------------------------------------------------------------------
# The draws
# ---------------------------------------------------------------------------


def _gof_p_value(draws: npt.NDArray[np.integer]) -> float:
    """Pearson χ² p of ``draws`` against the Binomial(200, ½) pmf, thin tails pooled."""
    counts = np.bincount(draws.ravel(), minlength=201).astype(float)
    expected = draws.size * stats.binom.pmf(np.arange(201), 200, 0.5)
    body = expected >= 5.0
    lo, hi = int(np.argmax(body)), int(201 - np.argmax(body[::-1]))
    observed = np.concatenate([[counts[:lo].sum()], counts[lo:hi], [counts[hi:].sum()]])
    model = np.concatenate([[expected[:lo].sum()], expected[lo:hi], [expected[hi:].sum()]])
    statistic = float(((observed - model) ** 2 / model).sum())
    return float(stats.chi2.sf(statistic, observed.size - 1))


class TestTheDraws:
    """§6.8 item 1: "an independent Binomial(200, ½) draw, the sum of 200 pseudorandom bits,
    from the project's seeded generator"."""

    def test_each_draw_is_the_bit_count_of_25_bytes_of_the_seeded_stream(self) -> None:
        """The construction, rebuilt here: the seed sequence typed out, the bytes cut in 25s and
        their bits counted by ``int.bit_count``. A change of stream fails this too, which is
        meant: a clone must be re-derivable."""
        sequence = np.random.SeedSequence(
            [RNG_SEED, *(ord(c) for c in "pseudorandom_clone"), 3, DAY.toordinal()]
        )
        stream = np.random.Generator(np.random.PCG64(sequence)).bytes(7 * 4 * 25)
        expected = [
            int.from_bytes(stream[k : k + 25], "little").bit_count()
            for k in range(0, len(stream), 25)
        ]
        draws = clone_draws(7, 4, day=DAY, replicate=3)
        assert draws.tolist() == np.array(expected).reshape(7, 4).tolist()
        assert BYTES_PER_TRIAL * 8 == 200
        assert CLONE_STREAM == tuple(ord(c) for c in "pseudorandom_clone")

    def test_the_draws_have_the_binomial_law(self) -> None:
        draws = clone_draws(40_000, 50, day=DAY, replicate=0)
        n = draws.size
        assert abs(draws.mean() - 100.0) < 5 * math.sqrt(50.0 / n)
        # Var(s²) for Binomial(200, ½) is 50² (2 - 0.01) / n.
        assert abs(draws.var() - 50.0) < 5 * 50.0 * math.sqrt(1.99 / n)
        assert _gof_p_value(draws) > 1e-3

    @pytest.mark.parametrize(("size", "p"), [(200, 0.505), (199, 0.5), (201, 0.5)])
    def test_the_law_check_above_rejects_a_nearby_law(self, size: int, p: float) -> None:
        """Control: on as many draws from a law one bit or half a percent off, the same statistic
        is far below the bar the clone's draws clear."""
        wrong = np.random.default_rng(1).binomial(size, p, size=2_000_000)
        assert _gof_p_value(wrong) < 1e-12

    def test_a_draw_is_returned_for_every_field_as_one_byte(self) -> None:
        draws = clone_draws(11, 6, day=DAY, replicate=0)
        assert draws.shape == (11, 6) and draws.dtype == np.uint8
        assert int(draws.min()) >= 0 and int(draws.max()) <= 200

    @pytest.mark.parametrize(("n_records", "n_fields"), [(0, 4), (5, 0), (0, 0)])
    def test_a_file_with_no_field_has_no_draw(self, n_records: int, n_fields: int) -> None:
        assert clone_draws(n_records, n_fields, day=DAY, replicate=0).shape == (n_records, n_fields)

    def test_the_same_file_day_and_replicate_draw_the_same_values(self) -> None:
        first = clone_draws(50, 5, day=DAY, replicate=2)
        assert np.array_equal(first, clone_draws(50, 5, day=DAY, replicate=2))

    def test_each_replicate_draws_a_clone_of_its_own(self) -> None:
        """§6.8 item 1: "Each replicate draws a clone of its own". Two replicates' values for one
        file are uncorrelated, as independent draws are."""
        a = clone_draws(2_000, 50, day=DAY, replicate=0).astype(float).ravel()
        b = clone_draws(2_000, 50, day=DAY, replicate=1).astype(float).ravel()
        assert not np.array_equal(a, b)
        assert abs(float(np.corrcoef(a, b)[0, 1])) < 5 / math.sqrt(a.size)

    def test_each_day_draws_values_of_its_own(self) -> None:
        a = clone_draws(2_000, 50, day=DAY, replicate=0).astype(float).ravel()
        b = clone_draws(2_000, 50, day=DAY + timedelta(days=1), replicate=0).astype(float).ravel()
        assert abs(float(np.corrcoef(a, b)[0, 1])) < 5 / math.sqrt(a.size)

    def test_the_seed_is_the_projects_unless_one_is_given(self) -> None:
        """§11: the control's randomness is drawn from ``RNG_SEED``."""
        default = clone_draws(20, 3, day=DAY, replicate=0)
        assert np.array_equal(default, clone_draws(20, 3, day=DAY, replicate=0, seed=RNG_SEED))
        assert not np.array_equal(default, clone_draws(20, 3, day=DAY, replicate=0, seed=1))

    @pytest.mark.parametrize(
        "kwargs",
        [{"replicate": True}, {"replicate": 1.0}, {"replicate": "1"}, {"seed": 2.5}],
    )
    def test_a_replicate_or_seed_that_is_not_an_int_is_refused(
        self, kwargs: dict[str, object]
    ) -> None:
        call: dict[str, object] = {"day": DAY, "replicate": 0} | kwargs
        with pytest.raises(TypeError):
            clone_draws(2, 2, **call)  # type: ignore[arg-type]

    @pytest.mark.parametrize("kwargs", [{"replicate": -1}, {"seed": -5}])
    def test_a_negative_replicate_or_seed_is_refused(self, kwargs: dict[str, int]) -> None:
        call: dict[str, object] = {"day": DAY, "replicate": 0} | kwargs
        with pytest.raises(ValueError):
            clone_draws(2, 2, **call)  # type: ignore[arg-type]

    def test_a_negative_count_is_refused(self) -> None:
        with pytest.raises(ValueError):
            clone_draws(-1, 2, day=DAY, replicate=0)


# ---------------------------------------------------------------------------
# The clone of the one real file
# ---------------------------------------------------------------------------


def _clone_fixture(source: Path, out: Path, *, replicate: int = 0) -> CloneReport:
    raw = out.parent / f"{out.name}-raw"
    raw.mkdir()
    shutil.copy(source, raw / FIXTURE.name)
    return clone_archive(
        raw, out, first_day=TUNING_SET[0], last_day=TUNING_SET[1], replicate=replicate
    )


@pytest.fixture(scope="module")
def fixture_clone(tmp_path_factory: pytest.TempPathFactory) -> CloneReport:
    """The fixture cloned once, replicate 0, over the tuning-set range."""
    return _clone_fixture(FIXTURE, tmp_path_factory.mktemp("fixture") / "clone")


def _text(path: Path) -> str:
    """A file's text with its line endings as stored."""
    with path.open(newline="", encoding="utf-8") as handle:
        return handle.read()


def _trial_fields(line: str) -> list[str]:
    return line.rstrip("\r\n").split(",")[3:]


def _is_trial(line: str) -> bool:
    return line.startswith("13,")


class TestTheCloneOfTheRealFile:
    """§6.8 item 1: "every daily file as the archive holds it, each egg, second and missing
    sample in place, and each trial value replaced"."""

    def test_the_fixture_is_in_the_tuning_range_and_has_missing_samples(self) -> None:
        """What the tests below rest on: a real day of the span the control reads, with samples
        both present and missing."""
        raw = load_raw_day(FIXTURE)
        assert TUNING_SET[0] <= raw.day <= TUNING_SET[1]
        assert 0 < raw.null_count < raw.trial_sums.size

    def test_nothing_but_the_trial_values_differs(self, fixture_clone: CloneReport) -> None:
        source = _text(FIXTURE).splitlines(keepends=True)
        clone = _text(fixture_clone.directory / FIXTURE.name).splitlines(keepends=True)
        assert len(clone) == len(source)
        changed = 0
        for before, after in zip(source, clone, strict=True):
            if not _is_trial(before):
                assert after == before
                continue
            assert after.split(",")[:3] == before.split(",")[:3]
            assert after[len(after.rstrip("\r\n")) :] == before[len(before.rstrip("\r\n")) :]
            old, new = _trial_fields(before), _trial_fields(after)
            assert len(new) == len(old)
            # A missing sample stays missing, exactly as it was written.
            assert [n for o, n in zip(old, new, strict=True) if not o.strip()] == [
                o for o in old if not o.strip()
            ]
            changed += before != after
        # Most records differ; a few draws repeat the source's values by chance.
        assert changed > 0.9 * sum(_is_trial(line) for line in source)

    def test_the_clone_has_the_sources_structure(self, fixture_clone: CloneReport) -> None:
        source = load_raw_day(FIXTURE)
        clone = load_raw_day(fixture_clone.directory / FIXTURE.name)
        assert (clone.day, clone.start_unix, clone.end_unix) == (
            source.day,
            source.start_unix,
            source.end_unix,
        )
        assert clone.seconds_of_data == source.seconds_of_data
        assert clone.egg_ids == source.egg_ids
        assert np.array_equal(clone.timestamps, source.timestamps)
        assert np.array_equal(np.isnan(clone.trial_sums), np.isnan(source.trial_sums))
        assert clone.null_count == source.null_count

    def test_each_present_value_is_its_draw(self, fixture_clone: CloneReport) -> None:
        clone = load_raw_day(fixture_clone.directory / FIXTURE.name)
        draws = clone_draws(*clone.trial_sums.shape, day=FIXTURE_DAY, replicate=0)
        present = ~np.isnan(clone.trial_sums)
        assert np.array_equal(clone.trial_sums[present], draws[present].astype(np.float32))
        # And the values are new: the source's are not the draws.
        source = load_raw_day(FIXTURE)
        assert float(np.mean(source.trial_sums[present] == draws[present])) < 0.1

    def test_the_report_gives_the_clones_mean_and_chi2(self, fixture_clone: CloneReport) -> None:
        """§6.8 item 1: "the mean and the χ² against Binomial(200, ½) of each replicate's clone
        are reported". Recomputed here from the clone file as the parser reads it."""
        clone = load_raw_day(fixture_clone.directory / FIXTURE.name)
        values = clone.trial_sums[~np.isnan(clone.trial_sums)].astype(np.float64)
        assert fixture_clone.n_values == values.size
        assert fixture_clone.mean == pytest.approx(values.mean(), rel=1e-12)
        assert fixture_clone.chi2 == pytest.approx(((values - 100.0) ** 2 / 50.0).sum(), rel=1e-12)
        (entry,) = fixture_clone.files
        assert (entry.mean, entry.chi2, entry.n_values) == (
            fixture_clone.mean,
            fixture_clone.chi2,
            fixture_clone.n_values,
        )
        assert (entry.n_records, entry.n_fields) == (86_400, 4)
        assert entry.source_sha256 == hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
        # A null clone's mean and χ² sit where Binomial(200, ½) puts them.
        n = values.size
        assert abs(fixture_clone.mean - 100.0) < 5 * math.sqrt(50.0 / n)
        assert abs(fixture_clone.chi2 - n) < 5 * math.sqrt(1.99 * n)

    def test_the_directory_is_labelled_and_carries_the_report(
        self, fixture_clone: CloneReport
    ) -> None:
        label = json.loads((fixture_clone.directory / CLONE_MARKER_NAME).read_text())
        assert label["complete"] is True
        assert "not GCP data" in label["what"]
        assert (label["seed"], label["replicate"], label["stream"]) == (
            RNG_SEED,
            0,
            "pseudorandom_clone",
        )
        assert (label["first_day"], label["last_day"]) == ("1998-08-01", "1999-12-31")
        assert label["n_files"] == 1 and label["n_values"] == fixture_clone.n_values
        assert label["mean"] == fixture_clone.mean and label["chi2"] == fixture_clone.chi2
        (entry,) = label["files"]
        assert entry["name"] == FIXTURE.name and entry["day"] == "1998-08-21"
        assert entry["value_sum"] == fixture_clone.files[0].value_sum
        assert entry["squared_deviation_sum"] == fixture_clone.files[0].squared_deviation_sum
        assert sorted(p.name for p in fixture_clone.directory.iterdir()) == [
            CLONE_MARKER_NAME,
            FIXTURE.name,
        ]

    def test_the_values_do_not_depend_on_the_sources_values(
        self, fixture_clone: CloneReport, tmp_path: Path
    ) -> None:
        """§6.8 item 1: "it is tested to depend on its input's structure alone, the same samples
        present whatever their values". Every present value of the fixture is changed, no sample
        added or removed, and the clone is the same file, byte for byte."""
        lines = _text(FIXTURE).splitlines(keepends=True)
        mutated: list[str] = []
        for line in lines:
            if not _is_trial(line):
                mutated.append(line)
                continue
            head = line.rstrip("\r\n").split(",")
            fields = [str((int(f) + 1) % 201) if f.strip() else f for f in head[3:]]
            mutated.append(",".join([*head[:3], *fields]) + line[len(line.rstrip("\r\n")) :])
        other = tmp_path / FIXTURE.name
        other.write_text("".join(mutated), newline="")
        assert other.read_bytes() != FIXTURE.read_bytes()
        before, after = load_raw_day(FIXTURE), load_raw_day(other)
        assert np.array_equal(np.isnan(before.trial_sums), np.isnan(after.trial_sums))
        present = ~np.isnan(before.trial_sums)
        assert not np.any(before.trial_sums[present] == after.trial_sums[present])

        report = _clone_fixture(other, tmp_path / "clone")
        assert (report.directory / FIXTURE.name).read_bytes() == (
            fixture_clone.directory / FIXTURE.name
        ).read_bytes()
        # The report differs in the one field that names the source's bytes.
        assert replace(report.files[0], source_sha256="") == replace(
            fixture_clone.files[0], source_sha256=""
        )
        assert report.files[0].source_sha256 != fixture_clone.files[0].source_sha256

    def test_a_sample_gone_missing_moves_no_other_value(
        self, fixture_clone: CloneReport, tmp_path: Path
    ) -> None:
        """A draw is made for every field, so the clone of a file with one sample fewer differs
        in that one field."""
        lines = _text(FIXTURE).splitlines(keepends=True)
        target = next(
            i for i, line in enumerate(lines) if _is_trial(line) and all(_trial_fields(line))
        )
        head = lines[target].rstrip("\r\n").split(",")
        head[4] = ""
        lines[target] = ",".join(head) + "\n"
        other = tmp_path / FIXTURE.name
        other.write_text("".join(lines), newline="")

        report = _clone_fixture(other, tmp_path / "clone")
        base = _text(fixture_clone.directory / FIXTURE.name).splitlines()
        new = _text(report.directory / FIXTURE.name).splitlines()
        differing = [i for i, (a, b) in enumerate(zip(base, new, strict=True)) if a != b]
        assert differing == [target]
        expected = base[target].split(",")
        expected[4] = ""
        assert new[target].split(",") == expected
        assert report.n_values == fixture_clone.n_values - 1

    def test_another_replicate_is_another_clone_and_the_same_one_is_the_same_bytes(
        self, fixture_clone: CloneReport, tmp_path: Path
    ) -> None:
        again = _clone_fixture(FIXTURE, tmp_path / "again", replicate=0)
        other = _clone_fixture(FIXTURE, tmp_path / "other", replicate=1)
        base = (fixture_clone.directory / FIXTURE.name).read_bytes()
        assert (again.directory / FIXTURE.name).read_bytes() == base
        assert (other.directory / FIXTURE.name).read_bytes() != base
        assert other.replicate == 1 and other.mean != fixture_clone.mean

    def test_the_clone_goes_through_the_cleaning_as_the_archive_does(
        self, fixture_clone: CloneReport, tmp_path: Path
    ) -> None:
        """§6.8 item 1: "The clone passes through the same §4.2 cleaning and §5.1 construction as
        the archive". The cleaner reads the clone directory as it stands, label and all."""
        raw = tmp_path / "raw"
        raw.mkdir()
        shutil.copy(FIXTURE, raw / FIXTURE.name)
        of_source = clean_archive(raw, tmp_path / "source")
        of_clone = clean_archive(fixture_clone.directory, tmp_path / "clone")
        for name in ("days_processed", "total_seconds", "total_egg_seconds", "null_trials"):
            assert getattr(of_clone, name) == getattr(of_source, name)
        assert of_clone.days_processed == 1
        source = pq.read_table(tmp_path / "source" / "1998.parquet").to_pandas()
        clone = pq.read_table(tmp_path / "clone" / "1998.parquet").to_pandas()
        assert clone["timestamp"].equals(source["timestamp"])
        assert clone["egg_id"].equals(source["egg_id"])
        assert clone["trial_sum"].isna().equals(source["trial_sum"].isna())
        assert not clone["trial_sum"].equals(source["trial_sum"])


# ---------------------------------------------------------------------------
# Shapes the fixture does not have, written in its format
# ---------------------------------------------------------------------------


def _write_day(
    directory: Path,
    day: date,
    rows: list[list[str]],
    *,
    eggs: tuple[int, ...] = (1, 28, 37),
    newline: str = "\n",
    gzipped: bool = False,
    suffix: str = ".csv",
) -> Path:
    """Write ``rows`` (trial fields as text, one row a second from midnight) as a daily file."""
    start = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
    lines = [
        '10,1,10,"Samples per record"',
        '10,2,10,"Seconds per record"',
        '10,3,6,"Records per packet"',
        '10,4,200,"Trial size"',
        f'11,1,{len(eggs)},"Eggs reporting"',
        f'11,2,{start},"Start time"',
        f'11,3,{start + len(rows) - 1},"End time"',
        f'11,4,{len(rows)},"Seconds of data"',
        '12,"gmtime",,' + ",".join(str(egg) for egg in eggs),
        *[f"13,{start + k},," + ",".join(row) for k, row in enumerate(rows)],
    ]
    content = (newline.join(lines) + newline).encode("utf-8")
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"basketdata-{day.isoformat()}{suffix}"
    path.write_bytes(gzip.compress(content) if gzipped else content)
    return path


def _rows(n: int, seed: int = 0) -> list[list[str]]:
    values = np.random.default_rng(seed).binomial(200, 0.5, size=(n, 3))
    return [[str(v) for v in row] for row in values.tolist()]


def _clone(
    raw: Path,
    out: Path,
    *,
    replicate: int = 0,
    first_day: date = TUNING_SET[0],
    last_day: date = TUNING_SET[1],
) -> CloneReport:
    return clone_archive(raw, out, first_day=first_day, last_day=last_day, replicate=replicate)


class TestOtherShapes:
    def test_a_gzipped_file_is_cloned_gzipped_under_its_own_name(self, tmp_path: Path) -> None:
        rows = _rows(30)
        _write_day(tmp_path / "gz", DAY, rows, gzipped=True, suffix=".csv.gz")
        _write_day(tmp_path / "plain", DAY, rows)
        gz = _clone(tmp_path / "gz", tmp_path / "gz-clone")
        plain = _clone(tmp_path / "plain", tmp_path / "plain-clone")
        clone = gz.directory / f"basketdata-{DAY.isoformat()}.csv.gz"
        assert clone.read_bytes()[:2] == b"\x1f\x8b"
        assert (
            gzip.decompress(clone.read_bytes())
            == (plain.directory / f"basketdata-{DAY.isoformat()}.csv").read_bytes()
        )

    def test_a_gzipped_clone_is_the_same_bytes_each_time(self, tmp_path: Path) -> None:
        """The gzip header's timestamp is zeroed, so a clone can be compared by its bytes."""
        _write_day(tmp_path / "gz", DAY, _rows(30), gzipped=True, suffix=".csv.gz")
        name = f"basketdata-{DAY.isoformat()}.csv.gz"
        first = _clone(tmp_path / "gz", tmp_path / "a").directory / name
        second = _clone(tmp_path / "gz", tmp_path / "b").directory / name
        assert first.read_bytes() == second.read_bytes()
        # Two runs in one second would agree with the clock in the header too, so the field
        # itself is read: bytes 4 to 8 of a gzip stream are its modification time.
        assert first.read_bytes()[4:8] == b"\x00\x00\x00\x00"

    def test_gzip_is_told_by_content_as_the_parser_tells_it(self, tmp_path: Path) -> None:
        """A gzipped file named ``.csv`` is read by the parser, so it is cloned, and gzipped."""
        path = _write_day(tmp_path / "raw", DAY, _rows(10), gzipped=True)
        clone = _clone(tmp_path / "raw", tmp_path / "clone").directory / path.name
        assert clone.read_bytes()[:2] == b"\x1f\x8b"
        assert load_raw_day(clone).seconds_of_data == 10

    def test_line_endings_are_written_back_as_read(self, tmp_path: Path) -> None:
        path = _write_day(tmp_path / "raw", DAY, _rows(10), newline="\r\n")
        clone = (_clone(tmp_path / "raw", tmp_path / "clone").directory / path.name).read_bytes()
        assert clone.count(b"\r\n") == path.read_bytes().count(b"\r\n") == 19
        assert clone.count(b"\n") == 19

    def test_a_blank_field_stays_missing_and_a_padded_value_is_a_sample(
        self, tmp_path: Path
    ) -> None:
        """The parser strips a field before reading it: blanks are a missing sample, and a value
        with spaces round it is a value."""
        path = _write_day(tmp_path / "raw", DAY, [["100", "  ", " 97 "], ["", "101", "99"]])
        report = _clone(tmp_path / "raw", tmp_path / "clone")
        lines = (report.directory / path.name).read_text().splitlines()[-2:]
        draws = clone_draws(2, 3, day=DAY, replicate=0).tolist()
        assert lines[0].split(",")[3:] == [str(draws[0][0]), "  ", str(draws[0][2])]
        assert lines[1].split(",")[3:] == ["", str(draws[1][1]), str(draws[1][2])]
        assert report.n_values == 4

    @pytest.mark.parametrize("form", ["labelled", "repeated"])
    def test_a_leap_seconds_record_is_cloned_and_still_dropped_on_reading(
        self, tmp_path: Path, form: str
    ) -> None:
        """1998-12-31 is in the tuning set and ends in a leap second (§4.1). The record is
        rewritten like any other and the parser drops it from the clone as from the source."""
        day = date(1998, 12, 31)
        end = int(datetime(1998, 12, 31, 23, 59, 59, tzinfo=timezone.utc).timestamp())
        records = [
            (end - 2, "1998-12-31 23:59:57", "100,99"),
            (end - 1, "1998-12-31 23:59:58", "101,"),
            (end, "1998-12-31 23:59:59", "102,98"),
            (end + 1, "1998-12-31 23:59:60", "103,97")
            if form == "labelled"
            else (end, "1998-12-31 23:59:59", "103,97"),
        ]
        lines = [
            '10,4,200,"Trial size"',
            '11,1,2,"Eggs reporting"',
            f'11,2,{records[0][0]},"Start time"',
            f'11,3,{records[-1][0]},"End time"',
            f'11,4,{len(records)},"Seconds of data"',
            '12,"gmtime",,1,28',
            *[f'13,{epoch},"{human}",{values}' for epoch, human, values in records],
        ]
        raw = tmp_path / "raw"
        raw.mkdir()
        path = raw / f"basketdata-{day.isoformat()}.csv"
        path.write_text("\n".join(lines) + "\n")
        assert load_raw_day(path).leap_seconds_dropped == 1

        report = _clone(raw, tmp_path / "clone")
        clone_path = report.directory / path.name
        written = [line for line in clone_path.read_text().splitlines() if line.startswith("13,")]
        draws = clone_draws(4, 2, day=day, replicate=0).tolist()
        # All four records are written, the leap second's with its own draws.
        assert [line.split(",")[3:] for line in written] == [
            [str(draws[0][0]), str(draws[0][1])],
            [str(draws[1][0]), ""],
            [str(draws[2][0]), str(draws[2][1])],
            [str(draws[3][0]), str(draws[3][1])],
        ]
        clone = load_raw_day(clone_path)
        assert (clone.leap_seconds_dropped, clone.seconds_of_data) == (1, 3)
        # The statistics are of what is read back: five samples, not seven.
        assert report.n_values == 5 and report.files[0].n_records == 4
        assert report.files[0].value_sum == sum(
            [draws[0][0], draws[0][1], draws[1][0], draws[2][0], draws[2][1]]
        )

    def test_a_record_dropped_from_the_middle_is_matched_to_its_draws(self, tmp_path: Path) -> None:
        """A leap second's record followed by one more: the parser drops the third of four, and
        the read-back check must line the other three up with their own draws."""
        day = date(1998, 12, 31)
        end = int(datetime(1998, 12, 31, 23, 59, 59, tzinfo=timezone.utc).timestamp())
        records = [
            (end - 1, "1998-12-31 23:59:58", "101,96"),
            (end, "1998-12-31 23:59:59", "102,98"),
            (end + 1, "1998-12-31 23:59:60", "103,97"),
            (end + 2, "1999-01-01 00:00:01", "104,95"),
        ]
        lines = [
            '10,4,200,"Trial size"',
            '11,1,2,"Eggs reporting"',
            f'11,2,{records[0][0]},"Start time"',
            f'11,3,{records[-1][0]},"End time"',
            '11,4,4,"Seconds of data"',
            '12,"gmtime",,1,28',
            *[f'13,{epoch},"{human}",{values}' for epoch, human, values in records],
        ]
        raw = tmp_path / "raw"
        raw.mkdir()
        path = raw / f"basketdata-{day.isoformat()}.csv"
        path.write_text("\n".join(lines) + "\n")
        source = load_raw_day(path)
        assert source.leap_seconds_dropped == 1 and source.timestamps.tolist() == [
            end - 1,
            end,
            end + 2,
        ]
        report = _clone(raw, tmp_path / "clone")
        draws = clone_draws(4, 2, day=day, replicate=0)
        clone = load_raw_day(report.directory / path.name)
        assert clone.trial_sums.tolist() == draws[[0, 1, 3]].astype(float).tolist()


# ---------------------------------------------------------------------------
# The range, the directory, and what is refused
# ---------------------------------------------------------------------------


class TestTheRangeAndTheDirectory:
    def test_only_the_days_of_the_range_are_cloned(self, tmp_path: Path) -> None:
        raw = tmp_path / "raw"
        for offset in range(5):
            _write_day(raw, DAY + timedelta(days=offset), _rows(8, seed=offset))
        report = _clone(
            raw,
            tmp_path / "clone",
            first_day=DAY + timedelta(days=1),
            last_day=DAY + timedelta(days=3),
        )
        assert [entry.day for entry in report.files] == [DAY + timedelta(days=k) for k in (1, 2, 3)]
        names = sorted(p.name for p in report.directory.iterdir() if p.name != CLONE_MARKER_NAME)
        assert names == [f"basketdata-{DAY + timedelta(days=k)}.csv" for k in (1, 2, 3)]
        assert report.n_values == sum(entry.n_values for entry in report.files) == 3 * 8 * 3

    def test_a_days_clone_is_the_same_alone_or_with_the_rest_of_the_span(
        self, tmp_path: Path
    ) -> None:
        """The day is in the seed and the run is not, so a driver may clone only the days its
        windows touch and read the values a whole-span clone would hold."""
        raw = tmp_path / "raw"
        for offset in range(3):
            _write_day(raw, DAY + timedelta(days=offset), _rows(8, seed=offset))
        middle = DAY + timedelta(days=1)
        whole = _clone(raw, tmp_path / "whole")
        alone = _clone(raw, tmp_path / "alone", first_day=middle, last_day=middle)
        name = f"basketdata-{middle}.csv"
        assert (whole.directory / name).read_bytes() == (alone.directory / name).read_bytes()
        assert whole.files[1] == alone.files[0]

    def test_files_that_are_not_daily_files_are_left_alone(self, tmp_path: Path) -> None:
        raw = tmp_path / "raw"
        _write_day(raw, DAY, _rows(5))
        (raw / "registry.json").write_text("{}")
        (raw / "basketdata-notes.txt").write_text("x")
        report = _clone(raw, tmp_path / "clone")
        assert len(report.files) == 1

    def test_the_clone_is_never_written_into_the_directory_it_reads(self, tmp_path: Path) -> None:
        raw = tmp_path / "raw"
        path = _write_day(raw, DAY, _rows(5))
        before = path.read_bytes()
        with pytest.raises(ValueError):
            _clone(raw, raw)
        with pytest.raises(ValueError):
            _clone(raw, raw / ".." / "raw")
        assert path.read_bytes() == before
        assert sorted(p.name for p in raw.iterdir()) == [path.name]

    def test_the_clone_is_never_written_over_anything(self, tmp_path: Path) -> None:
        """A clone file carries a real file's name. A directory holding another copy of the
        archive, or an earlier clone, is refused whole."""
        raw = tmp_path / "raw"
        path = _write_day(raw, DAY, _rows(5))
        backup = tmp_path / "backup"
        shutil.copytree(raw, backup)
        with pytest.raises(ValueError):
            _clone(raw, backup)
        assert (backup / path.name).read_bytes() == path.read_bytes()
        _clone(raw, tmp_path / "clone")
        with pytest.raises(ValueError):
            _clone(raw, tmp_path / "clone")

    def test_an_empty_directory_that_exists_is_accepted(self, tmp_path: Path) -> None:
        raw = tmp_path / "raw"
        _write_day(raw, DAY, _rows(5))
        (tmp_path / "clone").mkdir()
        assert len(_clone(raw, tmp_path / "clone").files) == 1

    def test_a_range_with_no_file_or_no_day_is_refused(self, tmp_path: Path) -> None:
        raw = tmp_path / "raw"
        _write_day(raw, DAY, _rows(5))
        later = DAY + timedelta(days=10)
        with pytest.raises(ValueError):
            _clone(raw, tmp_path / "a", first_day=later, last_day=later)
        with pytest.raises(ValueError):
            _clone(raw, tmp_path / "b", first_day=DAY, last_day=DAY - timedelta(days=1))
        assert not (tmp_path / "a").exists() and not (tmp_path / "b").exists()

    def test_two_files_for_one_day_are_refused(self, tmp_path: Path) -> None:
        """The cleaning prefers the gzipped one; which the clone should copy is not guessed."""
        raw = tmp_path / "raw"
        _write_day(raw, DAY, _rows(5))
        _write_day(raw, DAY, _rows(5), gzipped=True, suffix=".csv.gz")
        with pytest.raises(ValueError):
            _clone(raw, tmp_path / "clone")

    @pytest.mark.parametrize("replicate", [True, 1.0, None])
    def test_a_replicate_that_is_not_an_int_is_refused(
        self, tmp_path: Path, replicate: object
    ) -> None:
        raw = tmp_path / "raw"
        _write_day(raw, DAY, _rows(5))
        with pytest.raises(TypeError):
            clone_archive(
                raw,
                tmp_path / "clone",
                first_day=DAY,
                last_day=DAY,
                replicate=replicate,  # type: ignore[arg-type]
            )
        assert not (tmp_path / "clone").exists()

    @pytest.mark.parametrize("kwargs", [{"replicate": -1}, {"replicate": 0, "seed": -3}])
    def test_a_negative_replicate_or_seed_is_refused_before_anything_is_written(
        self, tmp_path: Path, kwargs: dict[str, int]
    ) -> None:
        """NumPy refuses a negative seed entry too, but only once the directory and its label
        exist."""
        raw = tmp_path / "raw"
        _write_day(raw, DAY, _rows(5))
        with pytest.raises(ValueError):
            clone_archive(raw, tmp_path / "clone", first_day=DAY, last_day=DAY, **kwargs)
        assert not (tmp_path / "clone").exists()

    def test_the_seed_given_is_the_seed_used_and_recorded(self, tmp_path: Path) -> None:
        raw = tmp_path / "raw"
        path = _write_day(raw, DAY, _rows(6))
        report = clone_archive(
            raw, tmp_path / "clone", first_day=DAY, last_day=DAY, replicate=4, seed=99
        )
        assert (report.seed, report.replicate) == (99, 4)
        clone = load_raw_day(report.directory / path.name)
        draws = clone_draws(6, 3, day=DAY, replicate=4, seed=99)
        assert clone.trial_sums.tolist() == draws.astype(float).tolist()
        label = json.loads((report.directory / CLONE_MARKER_NAME).read_text())
        assert (label["seed"], label["replicate"]) == (99, 4)


class TestWhatIsRefusedMidRun:
    def test_a_source_the_parser_refuses_is_not_cloned(self, tmp_path: Path) -> None:
        """The second day's records carry one field too few. The first day's clone stands, the
        label says the clone is not complete, and nothing is left half-written."""
        raw = tmp_path / "raw"
        good = _write_day(raw, DAY, _rows(5))
        bad = _write_day(raw, DAY + timedelta(days=1), [["100", "101"]] * 3)
        with pytest.raises(ValueError):
            _clone(raw, tmp_path / "clone")
        left = sorted(p.name for p in (tmp_path / "clone").iterdir())
        assert left == [CLONE_MARKER_NAME, good.name]
        assert bad.name not in left
        assert json.loads((tmp_path / "clone" / CLONE_MARKER_NAME).read_text())["complete"] is False

    def test_a_quoted_trial_field_is_refused(self, tmp_path: Path) -> None:
        """The parser reads ``"100"`` as 100. Rewriting the field would drop its quotes, which is
        a change to something other than a value, so the file is refused."""
        raw = tmp_path / "raw"
        path = _write_day(raw, DAY, [['"100"', "101", "99"]])
        assert load_raw_day(path).trial_sums.tolist() == [[100.0, 101.0, 99.0]]
        with pytest.raises(ValueError):
            _clone(raw, tmp_path / "clone")

    @pytest.mark.parametrize(
        "tamper", ["a value", "a missing sample", "an epoch", "an egg", "the source's missing"]
    )
    def test_a_clone_file_that_reads_back_wrong_is_not_put_in_place(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tamper: str
    ) -> None:
        """The read-back check, through the entry point: the parser's reading of the staged file
        is altered, as a format the generator misread would alter it."""
        raw = tmp_path / "raw"
        path = _write_day(raw, DAY, [["100", "", "99"], ["101", "98", "97"]])
        real = load_raw_day

        def read(target: Path | str) -> RawDayData:
            parsed = real(target)
            sums = parsed.trial_sums.copy()
            if Path(target).parent.name != ".partial":
                # The parser calls a sample missing that the generator's own rule calls present,
                # the disagreement the check exists for: the clone's values are all its draws,
                # and only the comparison with the source's missing samples can see it.
                if tamper == "the source's missing":
                    sums[1, 1] = np.nan
                    return replace(parsed, trial_sums=sums)
                return parsed
            if tamper == "the source's missing":
                return parsed
            if tamper == "a value":
                sums[1, 1] += 1
                return replace(parsed, trial_sums=sums)
            if tamper == "a missing sample":
                sums[0, 1] = 100.0
                return replace(parsed, trial_sums=sums)
            if tamper == "an epoch":
                return replace(parsed, timestamps=parsed.timestamps + 1)
            return replace(parsed, egg_ids=(1, 28, 38))

        monkeypatch.setattr(pseudorandom_clone, "load_raw_day", read)
        with pytest.raises(CloneVerificationError):
            _clone(raw, tmp_path / "clone")
        assert sorted(p.name for p in (tmp_path / "clone").iterdir()) == [CLONE_MARKER_NAME]
        assert not (tmp_path / "clone" / path.name).exists()

    def test_the_read_back_passes_untampered(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Control for the test above: the same wrapper, altering nothing, lets the clone land."""
        raw = tmp_path / "raw"
        path = _write_day(raw, DAY, [["100", "", "99"], ["101", "98", "97"]])
        real = load_raw_day
        seen: list[str] = []

        def read(target: Path | str) -> RawDayData:
            seen.append(Path(target).parent.name)
            return real(target)

        monkeypatch.setattr(pseudorandom_clone, "load_raw_day", read)
        _clone(raw, tmp_path / "clone")
        assert (tmp_path / "clone" / path.name).exists()
        # The source is read first and the staged clone second.
        assert seen == ["raw", ".partial"]
