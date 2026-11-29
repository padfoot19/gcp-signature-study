"""A substituted GCP server and lock states, for the Phase-1 run's tests.

No test of the Phase-1 run reaches the network. The fetcher the run calls,
``gcpsig.acquisition.phase1_run.download_archive``, is replaced by :class:`FakeServer`, which
serves synthetic daily files written in GCP's format (``tests/controls/gcp_days.py``) and gzipped
as the archive serves them, answers 404 for the days it is told are absent, and fails the days it
is told fail. Its report has the shape :func:`gcpsig.acquisition.download.download_archive`
returns for one day.
"""

from __future__ import annotations

import gzip
import hashlib
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np

from gcpsig.acquisition.download import DownloadReport
from gcpsig.acquisition.phase1_run import LockState
from tests.controls.gcp_days import write_gcp_day

HEAD = "c0ffee" * 6 + "abcd"
R = "a" * 40
K = "b" * 40
EGGS = (1, 2, 3)

#: The pre-registration is a draft: no R.
DRAFT = LockState(
    head=HEAD,
    registration_commit=None,
    registration_unreadable=False,
    head_contains_r=False,
    code_at_r=False,
    calibration_commit=None,
    k_descends_from_r=False,
)
#: R recorded, this commit contains it, the code is R's; no K.
AFTER_R = LockState(
    head=HEAD,
    registration_commit=R,
    registration_unreadable=False,
    head_contains_r=True,
    code_at_r=True,
    calibration_commit=None,
    k_descends_from_r=False,
)
#: And K, descending from R.
AFTER_K = LockState(
    head=HEAD,
    registration_commit=R,
    registration_unreadable=False,
    head_contains_r=True,
    code_at_r=True,
    calibration_commit=K,
    k_descends_from_r=True,
)


class ReachedError(Exception):
    """Raised by a stub standing where a refused step must not reach."""


def day_bytes(day: date, seconds: Sequence[int], *, seed: int, eggs: Sequence[int] = EGGS) -> bytes:
    """Return a synthetic daily file's gzipped bytes: a record at each of ``seconds``."""
    rng = np.random.default_rng([seed, day.toordinal()])
    values = rng.binomial(200, 0.5, size=(len(seconds), len(eggs))).astype(np.float64)
    with tempfile.TemporaryDirectory() as scratch:
        csv = write_gcp_day(Path(scratch), day, seconds, values, eggs)
        return gzip.compress(csv.read_bytes(), mtime=0)


@dataclass
class FakeServer:
    """GCP's daily-file route, substituted: the day's bytes, a 404, or a failure."""

    served: dict[date, bytes] = field(default_factory=dict)
    absent: set[date] = field(default_factory=set)
    failing: set[date] = field(default_factory=set)
    calls: list[date] = field(default_factory=list)

    def serve(self, days: Iterable[date], seconds: Sequence[int], *, seed: int = 1) -> None:
        for day in days:
            self.served[day] = day_bytes(day, seconds, seed=seed)

    def sha256(self, day: date) -> str:
        return hashlib.sha256(self.served[day]).hexdigest()

    def __call__(
        self,
        start_date: date,
        end_date: date,
        output_dir: Path | str,
        *,
        resume: bool,
        rate_limit_bps: int,
    ) -> DownloadReport:
        assert start_date == end_date and resume is False
        day = start_date
        self.calls.append(day)
        downloaded = absent = failed = 0
        if day in self.failing:
            failed = 1
        elif day in self.served:
            (Path(output_dir) / f"basketdata-{day.isoformat()}.csv.gz").write_bytes(
                self.served[day]
            )
            downloaded = 1
        else:
            absent = 1
        return DownloadReport(
            start_date=day,
            end_date=day,
            n_requested=1,
            n_downloaded=downloaded,
            n_skipped=0,
            n_failed=failed,
            failed_dates=(day,) if failed else (),
            n_absent=absent,
            absent_dates=(day,) if absent else (),
            total_bytes=len(self.served.get(day, b"")) if downloaded else 0,
            elapsed_seconds=0.0,
        )
