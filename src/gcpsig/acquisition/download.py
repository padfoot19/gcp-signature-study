"""Network fetchers for the GCP raw archive and Hypothesis Registry.

Only :func:`download_event_registry` is implemented at this stage. The
``download_archive`` entry point in Phase 1 spec §5 is deferred to a later
commit, since it needs a resume strategy and a separate pseudorandom-control
URL plan that has not yet been pinned.

References
----------
- ``docs/phase1_acquisition_spec.md`` §5 (public API).
- ``https://global-mind.org/pred_formal.html`` — primary source: live HTML.
- ``https://global-mind.org/cgi-bin/pred_HTML_to_text-CGI.pl`` — secondary
  pipe-delimited dump endpoint; HTTP 404 as of 2026-05-05, kept reachable
  in the codebase via :func:`gcpsig.acquisition.parse_registry_text`.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

from gcpsig.acquisition.registry import (
    REGISTRY_HTML_URL,
    EventRegistry,
    parse_registry_html,
    registry_to_json,
)

#: Maximum bytes accepted from the registry endpoint. The full HTML page is
#: ~190 KB; this cap is an early sanity check, not a security boundary.
_MAX_REGISTRY_BYTES = 50 * 1024 * 1024


def download_event_registry(
    output_path: Path | str = Path("data/raw/registry.json"),
    *,
    url: str = REGISTRY_HTML_URL,
    timeout: float = 30.0,
) -> Path:
    """Fetch the live Hypothesis Registry HTML page and persist both forms.

    The primary source is the HTML table at
    ``https://global-mind.org/pred_formal.html`` — the legacy pipe-delimited
    CGI endpoint has been HTTP 404 since at least 2026-05-05 (see
    ``docs/phase1_diagnostics.md``). The raw HTML is archived at
    ``output_path.with_suffix('.html')``; the parsed structured
    representation (per :func:`registry_to_json`) is written to
    ``output_path`` itself.

    Parameters
    ----------
    output_path
        Destination for the parsed JSON sidecar. Defaults to
        ``data/raw/registry.json`` per Phase 1 spec §5.
    url
        Override the source URL (useful for capturing a snapshot from a
        local mirror).
    timeout
        Network timeout in seconds.

    Returns
    -------
    Path
        The ``output_path`` (JSON sidecar) that was written.

    Raises
    ------
    RuntimeError
        If the HTTP request fails or returns a non-200 status, or if the
        response body exceeds ``_MAX_REGISTRY_BYTES``.
    ValueError
        If the parsed HTML lacks the expected ``<table id='registry'>``.
        Per-row failures are captured non-fatally on
        ``EventRegistry.parse_errors``.

    Notes
    -----
    The network test is gated by the ``network`` pytest marker and skipped
    by default; CI does not run it.
    """
    json_path = Path(output_path)
    archive_path = json_path.with_suffix(".html")
    json_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                raise RuntimeError(f"GET {url} returned HTTP {status}")
            raw_bytes = response.read(_MAX_REGISTRY_BYTES + 1)
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GET {url} failed: {exc}") from exc

    if len(raw_bytes) > _MAX_REGISTRY_BYTES:
        raise RuntimeError(f"GET {url} response exceeded {_MAX_REGISTRY_BYTES} bytes")

    html = raw_bytes.decode("utf-8")
    archive_path.write_text(html)

    registry = parse_registry_html(html)
    _write_json_sidecar(registry, json_path)
    return json_path


def _write_json_sidecar(registry: EventRegistry, path: Path) -> None:
    path.write_text(json.dumps(registry_to_json(registry), indent=2) + "\n")
