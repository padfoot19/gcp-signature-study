"""Phase 1 acquisition module — raw GCP archive parsing, cleaning, and validation.

The format-level parser and the cleaning pipeline are implemented at this
stage; ``registry``, ``download``, and ``validate`` will follow in later
commits per ``docs/phase1_acquisition_spec.md`` §3.
"""

from gcpsig.acquisition.clean import (
    CleanReport,
    RottenEggPeriod,
    YearSummary,
    clean_archive,
)
from gcpsig.acquisition.parse import RawDayData, load_raw_day

__all__ = [
    "CleanReport",
    "RawDayData",
    "RottenEggPeriod",
    "YearSummary",
    "clean_archive",
    "load_raw_day",
]
