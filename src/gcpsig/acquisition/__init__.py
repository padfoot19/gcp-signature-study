"""Phase 1 acquisition module — raw GCP archive parsing, cleaning, and validation.

The format-level parser, the cleaning pipeline, and the registry parser are
implemented at this stage; ``validate`` (Stouffer Z reproduction) and the
archive-side ``download_archive`` entry point will follow in later commits per
``docs/phase1_acquisition_spec.md`` §3.
"""

from gcpsig.acquisition.clean import (
    CleanReport,
    RottenEggPeriod,
    YearSummary,
    clean_archive,
)
from gcpsig.acquisition.download import (
    DownloadReport,
    download_archive,
    download_event_registry,
)
from gcpsig.acquisition.parse import RawDayData, load_raw_day
from gcpsig.acquisition.registry import (
    EventRecord,
    EventRegistry,
    IncludeStatus,
    ParseError,
    WindowOverride,
    apply_window_overrides,
    load_event_registry,
    load_window_overrides,
    parse_registry_html,
    parse_registry_text,
    registry_to_json,
)

__all__ = [
    "CleanReport",
    "DownloadReport",
    "EventRecord",
    "EventRegistry",
    "IncludeStatus",
    "ParseError",
    "RawDayData",
    "RottenEggPeriod",
    "WindowOverride",
    "YearSummary",
    "apply_window_overrides",
    "clean_archive",
    "download_archive",
    "download_event_registry",
    "load_event_registry",
    "load_raw_day",
    "load_window_overrides",
    "parse_registry_html",
    "parse_registry_text",
    "registry_to_json",
]
