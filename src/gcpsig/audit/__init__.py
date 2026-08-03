"""Audit tooling — checks on the project itself rather than on the data.

- :mod:`.commitments` — the commitment registry gate: does the code we promised exist,
  is it exercised, and is it actually composed into a production path?
- :mod:`.byte_identity` — pin a computed structure before a performance rework and verify
  it after, by per-field digest rather than by storing an artifact.
"""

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

__all__ = [
    "MISSING",
    "Commitment",
    "RegistryReport",
    "assert_same_digests",
    "check_registry",
    "compare_digests",
    "digest_array",
    "digest_fields",
    "digest_sequence",
    "load_registry",
]
