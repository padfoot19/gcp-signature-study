"""Phase 1 acquisition module — raw GCP archive parsing, cleaning, and validation.

The format-level parser, the cleaning pipeline, the registry parser, ``validate``
(Stouffer Z reproduction) and the archive-side ``download_archive`` entry point are
all implemented and exported below, matching the module structure in
``docs/phase1_acquisition_spec.md`` §3.

*Corrected 2026-09-09 (review finding C6).* This said the last two "will follow in
later commits". Both had shipped, both appear in this file's own ``__all__``, and
both have since been through a full review round — the sentence was never re-read
after the scaffold it described stopped being true, and the §3 it cites lists
``validate.py`` as part of the structure, not as future work.
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # Preserved verbatim so mypy and IDEs resolve these exactly as before; at runtime the
    # names come from ``__getattr__`` below, which imports the submodule on first access.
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

#: Re-export name -> (submodule, attribute in that submodule). The whole point of the lazy
#: package: importing ``pkg.leaf`` must not drag in every sibling of ``leaf``.
_EXPORTS: dict[str, tuple[str, str]] = {
    "CleanReport": ("clean", "CleanReport"),
    "DownloadReport": ("download", "DownloadReport"),
    "EventRecord": ("registry", "EventRecord"),
    "EventRegistry": ("registry", "EventRegistry"),
    "IncludeStatus": ("registry", "IncludeStatus"),
    "ParseError": ("registry", "ParseError"),
    "RawDayData": ("parse", "RawDayData"),
    "RecipeKind": ("validate", "RecipeKind"),
    "RottenEggPeriod": ("clean", "RottenEggPeriod"),
    "StoufferReport": ("validate", "StoufferReport"),
    "WindowOverride": ("registry", "WindowOverride"),
    "YearSummary": ("clean", "YearSummary"),
    "apply_window_overrides": ("registry", "apply_window_overrides"),
    "chi2_to_equivalent_chi2_600": ("validate", "chi2_to_equivalent_chi2_600"),
    "clean_archive": ("clean", "clean_archive"),
    "composite_z": ("validate", "composite_z"),
    "download_archive": ("download", "download_archive"),
    "download_event_registry": ("download", "download_event_registry"),
    "evaluate_event": ("validate", "evaluate_event"),
    "load_event_registry": ("registry", "load_event_registry"),
    "load_raw_day": ("parse", "load_raw_day"),
    "load_window_overrides": ("registry", "load_window_overrides"),
    "parse_registry_html": ("registry", "parse_registry_html"),
    "parse_registry_text": ("registry", "parse_registry_text"),
    "registry_to_json": ("registry", "registry_to_json"),
    "reproduce_stouffer_z": ("validate", "reproduce_stouffer_z"),
    "route_recipe": ("validate", "route_recipe"),
}


def __getattr__(name: str) -> Any:
    """Resolve a re-export on first access, then cache it in the module globals (PEP 562)."""
    try:
        module, attribute = _EXPORTS[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    value = getattr(importlib.import_module(f".{module}", __name__), attribute)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    """Keep tab-completion and ``dir()`` working despite the lazy resolution."""
    return sorted(__all__)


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
