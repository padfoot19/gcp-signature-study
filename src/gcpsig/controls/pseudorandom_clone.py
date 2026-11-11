"""§6.8.1's substrate: a pseudorandom clone of the archive's daily files.

§6.8 item 1 runs Test A "on a pseudorandom clone of the archive over the tuning-set date range:
every daily file as the archive holds it, each egg, second and missing sample in place, and each
trial value replaced by an independent Binomial(200, ½) draw, the sum of 200 pseudorandom bits,
from the project's seeded generator" (amendment 2026-11-10, fifth entry). GCP documents the same
construction for its own clone of the database, which can no longer be had
(``docs/phase1_diagnostics.md`` 2026-11-10, second entry). This module is that generator.

What it does
------------
:func:`clone_archive` copies each daily file of a date range into a new directory, under the same
name and in the same compression, changing one thing: every trial field that holds a value is
rewritten with a draw. Header records, epochs, timestamps, empty fields and line endings are
written back as read. The clone is then a directory of GCP-format files, and the §4.2 cleaning
and §5.1 construction run on it through the entry points they run on the archive through
(:func:`gcpsig.acquisition.clean_archive`), with no hook in either.

The three conditions §6.8 item 1 sets
-------------------------------------
1. *Committed before any archive file but the format fixture is read.* The module was written
   against ``tests/fixtures/basketdata-1998-08-21.csv`` alone (``docs/freeze_provenance.md`` §3).
2. *It depends on its input's structure alone: the same samples present, whatever their values.*
   The draws for a file are a function of the seed, the replicate, the file's day, and the shape
   of its trial records (:func:`clone_draws`). A draw is made for every field, present or not, so
   a missing sample moves no other sample's value. The source's values are read for one purpose,
   the parser's own check that the file is well formed.
3. *Each clone is reported with its mean and its χ² against Binomial(200, ½).*
   :class:`CloneReport` carries them, for each file and for the clone, computed from the clone as
   the parser reads it back, and :func:`clone_archive` writes them to the clone directory.

Each draw is literally the sum of 200 bits: 25 bytes from the generator, their set bits counted.
That is Binomial(200, ½) with no sampler in between, and it is what GCP's note describes ("the
result of 200 calls on the high quality pseudorandom generator").

Each replicate draws a clone of its own (§6.8 item 1), so the replicate is part of the seed. So is
the day, and nothing else about the run: a day's clone is the same whether it is cloned alone or
with the rest of the span.

Guards
------
A clone file has the name and the header of the real file it was made from, by design. So the
clone is never written into the directory it reads, nor into a directory that already holds
anything, and the directory is labelled by :data:`CLONE_MARKER_NAME` before the first file lands.
Every file is read back through :func:`gcpsig.acquisition.parse.load_raw_day` and compared with
its source and with the draws before it is put in place: the format was learned from one day of
1998, and a file this module misreads fails here and is not written.

What is not here
----------------
The replicate driver of §6.8.1 (the tuning set's registered event windows, their §4.5 baselines
for each replicate, Test A and the Phase-5 arm) needs the tuning span's real files and is not
built (registry ``s1-pseudorandom-archive-substrate``). Until it is, every §6.8.1 verdict is the
i.i.d. stand-in of :mod:`gcpsig.controls.runners.uniformity`, which the lock-in gate refuses.

References
----------
- ``docs/pre_registration.md`` §6.8 item 1, §3.3, §11 (the seed), Appendix A ("§6.8.1
  substrate").
- ``docs/amendments.md`` 2026-11-10 (fifth entry).
- ``docs/phase1_diagnostics.md`` 2026-11-10 (second entry): GCP's construction, from
  ``global-mind.org/pseudoeggs.html``.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt

from gcpsig.acquisition._gcp_format import (
    DAILY_FILENAME_RE,
    GZIP_MAGIC,
    RECORD_TRIAL,
    TRIAL_SIZE,
    TRIAL_THEORETICAL_MEAN,
    TRIAL_THEORETICAL_VARIANCE,
)
from gcpsig.acquisition.parse import RawDayData, load_raw_day
from gcpsig.config import RNG_SEED

#: Bytes drawn for one trial value: 200 bits, the trial size, in whole bytes.
BYTES_PER_TRIAL: Final[int] = TRIAL_SIZE // 8
if BYTES_PER_TRIAL * 8 != TRIAL_SIZE:  # pragma: no cover - TRIAL_SIZE is 200
    raise ValueError(f"TRIAL_SIZE = {TRIAL_SIZE} is not a whole number of bytes")

#: The clone's place in the project's one seed: these integers follow ``RNG_SEED`` in every
#: clone's seed sequence, before the replicate and the day. A run of 18 small integers that no
#: other stream's key holds, so no control or calibration draws the clone's values.
CLONE_STREAM: Final[tuple[int, ...]] = tuple(ord(c) for c in "pseudorandom_clone")

#: The file that labels a clone directory, written before any clone file and holding the report.
CLONE_MARKER_NAME: Final[str] = "PSEUDORANDOM_CLONE.json"

#: Name of the directory, inside the clone directory, a file is verified in before it is moved
#: into place. :func:`gcpsig.acquisition.clean_archive` does not search subdirectories.
_STAGING_NAME: Final[str] = ".partial"

#: Compression level of a gzipped clone file. The archive's own level is not known and does not
#: matter: the cleaning reads the decompressed text.
_GZIP_LEVEL: Final[int] = 6

#: The decimal text of every value a draw can take, so no value is formatted twice.
_DECIMAL: Final[tuple[str, ...]] = tuple(str(value) for value in range(TRIAL_SIZE + 1))


class CloneVerificationError(RuntimeError):
    """A clone file, read back, is not its source's structure with the draws in it."""


def _require_count(name: str, value: object) -> int:
    """Return ``value`` as a non-negative ``int``, refusing a ``bool`` and anything else."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an int; got {value!r}")
    if value < 0:
        raise ValueError(f"{name} must not be negative; got {value!r}")
    return int(value)


def clone_draws(
    n_records: int,
    n_fields: int,
    *,
    day: date,
    replicate: int,
    seed: int | None = None,
) -> npt.NDArray[np.uint8]:
    """Draw the clone's values for one daily file: one Binomial(200, ½) per trial field.

    Each value is the number of set bits in 25 bytes from the generator, the sum of 200
    pseudorandom bits. The generator is PCG64 seeded by
    ``SeedSequence([seed, *CLONE_STREAM, replicate, day.toordinal()])``, and the bytes are taken
    in one call, in row-major order.

    Parameters
    ----------
    n_records
        The file's trial records, type-13 lines, as written (a leap second's record included).
    n_fields
        Trial fields in each record, one per egg the file lists.
    day
        The UTC day the file is named for.
    replicate
        Which clone this is. §6.8 item 1: "Each replicate draws a clone of its own."
    seed
        The master seed; ``None`` is :data:`gcpsig.config.RNG_SEED`.

    Returns
    -------
    numpy.ndarray
        ``uint8``, shape ``(n_records, n_fields)``, values in 0 to 200. A draw is returned for
        every field: the caller writes those whose field holds a sample.

    Raises
    ------
    TypeError
        If a count, ``replicate`` or ``seed`` is not an ``int``.
    ValueError
        If one of them is negative.
    """
    records = _require_count("n_records", n_records)
    fields = _require_count("n_fields", n_fields)
    master = _require_count("seed", RNG_SEED if seed is None else seed)
    sequence = np.random.SeedSequence(
        [master, *CLONE_STREAM, _require_count("replicate", replicate), day.toordinal()]
    )
    generator = np.random.Generator(np.random.PCG64(sequence))
    drawn = np.frombuffer(generator.bytes(records * fields * BYTES_PER_TRIAL), dtype=np.uint8)
    bits = np.bitwise_count(drawn.reshape(records, fields, BYTES_PER_TRIAL))
    return np.asarray(bits.sum(axis=2, dtype=np.uint8), dtype=np.uint8)


@dataclass(frozen=True)
class CloneFileReport:
    """One clone file: what it was made from and the statistics of its values."""

    #: The file's name, the source's.
    name: str
    #: The UTC day the file is named for.
    day: date
    #: sha256 of the source file's bytes. The one field here that reads the source's values.
    source_sha256: str
    #: Trial records in the file as written, and trial fields in each.
    n_records: int
    n_fields: int
    #: Samples present in the clone as the parser reads it: the values the pipeline will see.
    n_values: int
    #: Their sum, and the sum of their squared deviations from 100. Integers, so a clone's
    #: statistics are the exact sums of its files'.
    value_sum: int
    squared_deviation_sum: int

    @property
    def mean(self) -> float:
        """The mean of the file's values; ``NaN`` if it has none."""
        return self.value_sum / self.n_values if self.n_values else float("nan")

    @property
    def chi2(self) -> float:
        """Σ (x − 100)² / 50 over the file's values: χ² on ``n_values`` df under the null."""
        return self.squared_deviation_sum / TRIAL_THEORETICAL_VARIANCE


@dataclass(frozen=True)
class CloneReport:
    """One clone of a date range: where it is, how it was seeded, and its statistics.

    §6.8 item 1 has "the mean and the χ² against Binomial(200, ½) of each replicate's clone"
    reported. Under the null the mean is 100 and the χ² has ``n_values`` degrees of freedom.
    """

    #: The clone directory.
    directory: Path
    #: The directory the source files were read from.
    source_directory: Path
    #: The master seed and the replicate the clone was drawn with.
    seed: int
    replicate: int
    #: The range asked for, both days included.
    first_day: date
    last_day: date
    #: One report per file, in day order.
    files: tuple[CloneFileReport, ...]

    @property
    def n_values(self) -> int:
        """Samples present in the clone: the degrees of freedom of :attr:`chi2`."""
        return sum(report.n_values for report in self.files)

    @property
    def mean(self) -> float:
        """The mean of the clone's values; ``NaN`` if it has none."""
        total = sum(report.value_sum for report in self.files)
        return total / self.n_values if self.n_values else float("nan")

    @property
    def chi2(self) -> float:
        """Σ (x − 100)² / 50 over the clone's values."""
        total = sum(report.squared_deviation_sum for report in self.files)
        return total / TRIAL_THEORETICAL_VARIANCE


@dataclass(frozen=True)
class _TrialLine:
    """A type-13 line, cut where it is rewritten: before its trial fields, and after them."""

    prefix: str
    trials: list[str]
    terminator: str


def _read_text(source: Path) -> tuple[str, bool, str]:
    """Return a daily file's text, whether it is gzipped, and the sha256 of its bytes.

    Gzip is told by content, as the parser tells it.
    """
    content = source.read_bytes()
    gzipped = content[: len(GZIP_MAGIC)] == GZIP_MAGIC
    text = (gzip.decompress(content) if gzipped else content).decode("utf-8")
    return text, gzipped, hashlib.sha256(content).hexdigest()


def _split_lines(text: str, source: Path) -> list[str | _TrialLine]:
    r"""Cut a daily file's text into lines, and each trial record at its trial fields.

    Lines end where the parser's reader ends them, at ``\n``, ``\r`` or ``\r\n``, and each
    keeps its ending. A line is a trial record when its first field is the integer 13, the
    parser's own test. Its trial fields are everything after the third field, read by the same
    ``csv`` rules, and they must stand in the line exactly as ``csv`` returns them, unquoted and
    comma-free, or the line could not be rewritten without changing something else.

    The caller has already read the file with the parser, so every trial record here has its
    three leading fields and one trial field per egg.

    Raises
    ------
    ValueError
        If a trial field is quoted or holds a comma.
    """
    out: list[str | _TrialLine] = []
    for number, line in enumerate(io.StringIO(text, newline=""), start=1):
        body = line.rstrip("\r\n")
        row = next(csv.reader([body]), [])
        try:
            is_trial = bool(row) and int(row[0]) == RECORD_TRIAL
        except ValueError:
            is_trial = False
        if not is_trial:
            out.append(line)
            continue
        parts = body.rsplit(",", len(row) - 3)
        if parts[1:] != row[3:]:
            raise ValueError(
                f"{source}:{number}: a trial field is quoted or holds a comma, so the record "
                "cannot be rewritten field by field"
            )
        out.append(_TrialLine(prefix=parts[0], trials=parts[1:], terminator=line[len(body) :]))
    return out


def _verify(
    source: RawDayData, clone: RawDayData, expected: npt.NDArray[np.float32], where: Path
) -> None:
    """Check a clone file, read back, against its source's structure and against the draws.

    The structure compared is the eggs, the epochs and the missing samples. The parser ties the
    rest to these itself: the header's start, end and count to the epochs, and the day to the
    file's name.

    Raises
    ------
    CloneVerificationError
        If the clone's eggs, epochs or missing samples are not the source's, or its values are
        not the draws, record for record, less the one record the parser drops on a leap-second
        day.
    """
    same_structure = (
        clone.egg_ids == source.egg_ids
        and np.array_equal(clone.timestamps, source.timestamps)
        and np.array_equal(np.isnan(clone.trial_sums), np.isnan(source.trial_sums))
    )
    if not same_structure:
        raise CloneVerificationError(f"{where}: the clone's structure is not its source's")
    values = clone.trial_sums
    if clone.leap_seconds_dropped:
        # The parser dropped the leap second's record. It is the first one the read-back rows
        # stop matching at; the last, if they match throughout.
        matches = [
            bool(np.array_equal(expected[i], values[i], equal_nan=True))
            for i in range(values.shape[0])
        ]
        gone = matches.index(False) if False in matches else values.shape[0]
        expected = np.delete(expected, gone, axis=0)
    if not np.array_equal(expected, values, equal_nan=True):
        raise CloneVerificationError(f"{where}: the clone's values are not the draws")


def _clone_daily_file(
    source: Path, destination: Path, staging: Path, *, replicate: int, seed: int
) -> CloneFileReport:
    """Clone one daily file to ``destination``, verified in ``staging`` first."""
    match = DAILY_FILENAME_RE.match(source.name)
    if match is None:
        raise ValueError(f"{source}: not a GCP daily file name")
    day = date(*(int(group) for group in match.groups()))
    # The parser's strict read comes first: a source it refuses is never cloned.
    parsed_source = load_raw_day(source)
    text, gzipped, digest = _read_text(source)
    lines = _split_lines(text, source)
    n_records = sum(isinstance(line, _TrialLine) for line in lines)
    n_fields = len(parsed_source.egg_ids)
    draws = clone_draws(n_records, n_fields, day=day, replicate=replicate, seed=seed)

    # A field holds a sample unless it is empty or blank, the parser's rule; `_verify` checks
    # that the two agree, on the missing samples of the file read back.
    expected = np.full(draws.shape, np.nan, dtype=np.float32)
    written: list[str] = []
    row = 0
    for line in lines:
        if not isinstance(line, _TrialLine):
            written.append(line)
            continue
        fields = list(line.trials)
        for column, value in enumerate(draws[row].tolist()):
            if fields[column].strip():
                fields[column] = _DECIMAL[value]
                expected[row, column] = value
        written.append(",".join([line.prefix, *fields]) + line.terminator)
        row += 1
    payload = "".join(written).encode("utf-8")
    if gzipped:
        # mtime = 0, so the same source, seed and replicate give the same bytes.
        payload = gzip.compress(payload, compresslevel=_GZIP_LEVEL, mtime=0)

    # A file that fails here stays in the staging directory, which `clone_archive` removes.
    staged = staging / source.name
    staged.write_bytes(payload)
    parsed_clone = load_raw_day(staged)
    _verify(parsed_source, parsed_clone, expected, source)
    staged.replace(destination)

    present = parsed_clone.trial_sums[~np.isnan(parsed_clone.trial_sums)].astype(np.int64)
    deviations = present - TRIAL_THEORETICAL_MEAN
    return CloneFileReport(
        name=source.name,
        day=day,
        source_sha256=digest,
        n_records=n_records,
        n_fields=n_fields,
        n_values=int(present.size),
        value_sum=int(present.sum()),
        squared_deviation_sum=int((deviations * deviations).sum()),
    )


def _source_files(raw_dir: Path, first_day: date, last_day: date) -> list[tuple[date, Path]]:
    """Return the daily files of ``raw_dir`` in the range, in day order, one per day.

    Raises
    ------
    ValueError
        If a day has both a ``.csv`` and a ``.csv.gz``. The cleaning prefers one of them, and a
        clone of the other would have another file's structure.
    """
    by_day: dict[date, Path] = {}
    for path in sorted(raw_dir.iterdir()):
        match = DAILY_FILENAME_RE.match(path.name)
        if match is None or not path.is_file():
            continue
        day = date(*(int(group) for group in match.groups()))
        if not first_day <= day <= last_day:
            continue
        if day in by_day:
            raise ValueError(
                f"{raw_dir} holds two files for {day.isoformat()}: {by_day[day].name} and "
                f"{path.name}"
            )
        by_day[day] = path
    return sorted(by_day.items())


def _manifest(report: CloneReport, *, complete: bool) -> str:
    """Return the clone directory's label and report, as JSON text."""
    document = {
        "what": (
            "A pseudorandom clone of GCP daily files (pre-registration §6.8.1). Each trial "
            "value is a draw from a seeded generator. This is not GCP data."
        ),
        "complete": complete,
        "seed": report.seed,
        "stream": "".join(chr(code) for code in CLONE_STREAM),
        "replicate": report.replicate,
        "source_directory": str(report.source_directory),
        "first_day": report.first_day.isoformat(),
        "last_day": report.last_day.isoformat(),
        "n_files": len(report.files),
        "n_values": report.n_values,
        "mean": report.mean if report.n_values else None,
        "chi2": report.chi2,
        "files": [
            {
                "name": entry.name,
                "day": entry.day.isoformat(),
                "source_sha256": entry.source_sha256,
                "n_records": entry.n_records,
                "n_fields": entry.n_fields,
                "n_values": entry.n_values,
                "value_sum": entry.value_sum,
                "squared_deviation_sum": entry.squared_deviation_sum,
            }
            for entry in report.files
        ],
    }
    return json.dumps(document, indent=2) + "\n"


def clone_archive(
    raw_dir: Path | str,
    out_dir: Path | str,
    *,
    first_day: date,
    last_day: date,
    replicate: int,
    seed: int | None = None,
) -> CloneReport:
    """Write a pseudorandom clone of the daily files of a date range.

    Implements §6.8 item 1's substrate (amendment 2026-11-10, fifth entry): every daily file of
    the range as the archive holds it, each egg, second and missing sample in place, each trial
    value an independent Binomial(200, ½) draw from the project's seeded generator. For the
    control the range is the tuning set, :data:`gcpsig.config.TUNING_SET`, and the clone
    directory is then cleaned and read as the archive is.

    Parameters
    ----------
    raw_dir
        Directory of ``basketdata-YYYY-MM-DD.csv[.gz]`` files. Subdirectories are not searched.
    out_dir
        The clone directory. It must not exist, or must be empty: a clone file carries a real
        file's name, and is never written over anything.
    first_day, last_day
        The range, both days included.
    replicate
        Which clone this is; part of the seed.
    seed
        The master seed; ``None`` is :data:`gcpsig.config.RNG_SEED`.

    Returns
    -------
    CloneReport
        The clone's files and statistics, also written to :data:`CLONE_MARKER_NAME` in
        ``out_dir``.

    Raises
    ------
    TypeError
        If ``replicate`` or ``seed`` is not an ``int``.
    ValueError
        If the range holds no file, ``out_dir`` holds anything (``raw_dir`` does), a day has two
        files, ``replicate`` or ``seed`` is negative, a source file is not well formed
        (:func:`gcpsig.acquisition.parse.load_raw_day`), or one cannot be rewritten field by
        field.
    CloneVerificationError
        If a clone file, read back, is not its source's structure with the draws in it. The file
        is not put in place.

    Notes
    -----
    An interrupted run leaves a directory whose label says ``"complete": false``.
    """
    source_dir, clone_dir = Path(raw_dir), Path(out_dir)
    replicate = _require_count("replicate", replicate)
    master = _require_count("seed", RNG_SEED if seed is None else seed)
    # One rule covers the directory the clone reads, a copy of the archive and an earlier clone:
    # each holds files.
    if clone_dir.exists() and any(clone_dir.iterdir()):
        raise ValueError(f"{clone_dir}: holds files already; a clone is written to a new directory")
    sources = _source_files(source_dir, first_day, last_day)
    if not sources:
        raise ValueError(f"{source_dir}: no daily file from {first_day} to {last_day}")

    def report(files: list[CloneFileReport]) -> CloneReport:
        return CloneReport(
            directory=clone_dir,
            source_directory=source_dir,
            seed=master,
            replicate=replicate,
            first_day=first_day,
            last_day=last_day,
            files=tuple(files),
        )

    clone_dir.mkdir(parents=True, exist_ok=True)
    marker = clone_dir / CLONE_MARKER_NAME
    # The label lands before the first file, so a directory with clone files in it always says so.
    marker.write_text(_manifest(report([]), complete=False))
    staging = clone_dir / _STAGING_NAME
    staging.mkdir()
    files: list[CloneFileReport] = []
    try:
        for _, source in sources:
            files.append(
                _clone_daily_file(
                    source, clone_dir / source.name, staging, replicate=replicate, seed=master
                )
            )
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    result = report(files)
    marker.write_text(_manifest(result, complete=True))
    return result
