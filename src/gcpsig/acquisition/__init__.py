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
from gcpsig.acquisition.validate import (
    RecipeKind,
    StoufferReport,
    chi2_to_equivalent_chi2_600,
    composite_z,
    evaluate_event,
    reproduce_stouffer_z,
    route_recipe,
)

__all__ = [
    "CleanReport",
    "DownloadReport",
    "EventRecord",
    "EventRegistry",
    "IncludeStatus",
    "ParseError",
    "RawDayData",
    "RecipeKind",
    "RottenEggPeriod",
    "StoufferReport",
    "WindowOverride",
    "YearSummary",
    "apply_window_overrides",
    "chi2_to_equivalent_chi2_600",
    "clean_archive",
    "composite_z",
    "download_archive",
    "download_event_registry",
    "evaluate_event",
    "load_event_registry",
    "load_raw_day",
    "load_window_overrides",
    "parse_registry_html",
    "parse_registry_text",
    "registry_to_json",
    "reproduce_stouffer_z",
    "route_recipe",
]
