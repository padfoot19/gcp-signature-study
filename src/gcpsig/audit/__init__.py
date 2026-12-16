"""Audit tooling — checks on the project itself rather than on the data.

- :mod:`.commitments` — the commitment registry gate: does the code we promised exist,
  is it exercised, and is it actually composed into a production path?
- :mod:`.amendments` — the **document** half of the amendment cascade: does each entry
  disclose whether the binding proposal changed, do its section numbers exist, and does the
  text it quotes actually live in the section it names?
- :mod:`.measurement_cascade` — the **measurement** half: does each entry name the dated
  diagnostics results it disturbs, and give each one a verdict?
- :mod:`.byte_identity` — pin a computed structure before a performance rework and verify
  it after, by per-field digest rather than by storing an artifact.
- :mod:`.cited_figures` — does a tally quoted beside a dated diagnostics entry match the
  entry (the ``study2/gdelt/anomaly/`` round's gate, 2026-10-15)?
- :mod:`.public_absences` — the closed list of cited documents the public Study 1 tree does not
  hold, which the two gates above accept unread there and nowhere else (2026-12-06).
- :mod:`.scripts_gate` — does every script under ``scripts/`` import, guard its work under
  ``__main__``, and type-check no worse than recorded (the ``scripts/`` round's gate, 2026-10-21)?
- :mod:`.binding_quotes` — is every quotation of the pre-registration, in the registry and in the
  code's docstrings, still in it (2026-10-22; lost in the repository split and restored
  2026-12-16)?

*This list named only two of the four submodules until 2026-09-08, and the two it omitted are
the CI gates — so a docstring that reads as a contents page for the package left out its main
product, and `_EXPORTS` omitted them too, making `from gcpsig.audit import check_all` raise
`AttributeError`.*
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    # Preserved verbatim so mypy and IDEs resolve these exactly as before; at runtime the
    # names come from ``__getattr__`` below, which imports the submodule on first access.
    from gcpsig.audit.byte_identity import (
        MISSING,
        assert_same_digests,
        compare_digests,
        digest_array,
        digest_fields,
        digest_sequence,
    )
    from gcpsig.audit.commitments import (
        Commitment,
        RegistryReport,
        check_registry,
        load_registry,
    )

#: Re-export name -> (submodule, attribute in that submodule). The whole point of the lazy
#: package: importing ``pkg.leaf`` must not drag in every sibling of ``leaf``.
_EXPORTS: dict[str, tuple[str, str]] = {
    "Commitment": ("commitments", "Commitment"),
    "MISSING": ("byte_identity", "MISSING"),
    "RegistryReport": ("commitments", "RegistryReport"),
    "assert_same_digests": ("byte_identity", "assert_same_digests"),
    "check_all_amendments": ("amendments", "check_all"),
    "check_all_measurements": ("measurement_cascade", "check_all"),
    "check_registry": ("commitments", "check_registry"),
    "compare_digests": ("byte_identity", "compare_digests"),
    "digest_array": ("byte_identity", "digest_array"),
    "digest_fields": ("byte_identity", "digest_fields"),
    "digest_sequence": ("byte_identity", "digest_sequence"),
    "load_registry": ("commitments", "load_registry"),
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


#: Must list exactly the keys of :data:`_EXPORTS`, and
#: ``test_the_two_export_rosters_agree`` asserts it.
#:
#: Round 1 added the two CI gates to `_EXPORTS` and left this list at ten names, so `dir()` and
#: `import *` still did not see the package's main product — an incomplete enumeration in an
#: executable record, which is the shape round 1 was fixing. Found by the seams lens 2026-09-08.
#:
#: Written out rather than computed as ``sorted(_EXPORTS)``: ruff and mypy read `__all__`
#: statically to decide whether the ``TYPE_CHECKING`` block above is a re-export, and a computed
#: value makes all ten of those imports F401. So the drift is closed by a test, not by
#: construction — the one place in this package where that is the weaker tool and still right.
__all__ = [
    "MISSING",
    "Commitment",
    "RegistryReport",
    "assert_same_digests",
    "check_all_amendments",
    "check_all_measurements",
    "check_registry",
    "compare_digests",
    "digest_array",
    "digest_fields",
    "digest_sequence",
    "load_registry",
]
