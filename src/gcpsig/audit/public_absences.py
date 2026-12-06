"""The documents a citation gate may find absent: a closed list, for the public Study 1 tree.

The repository split (the owner's decision of 2026-12-06, option (a)) publishes Study 1 as a
repository of its own, filtered from this one by ``docs/repo_split_manifest.yaml``'s private
rules. ``docs/amendments.md`` is binding and keeps its Study 2 entries, and those entries cite
dated entries of eleven Study 2 diagnostics records the filter removes. On the simulated public
tree (2026-12-06) the measurement-cascade gate (:mod:`gcpsig.audit.measurement_cascade`) reported
112 citations, from 25 entries, as naming a file that does not exist, and the cited-figures gate
(:mod:`gcpsig.audit.cited_figures`) reported the 13 tallies quoted beside them as unrecorded.

The owner's decision of 2026-12-06, option (b): in the public tree, both gates accept a cited
document that is absent **only if it is on this closed, written list**, which is exactly those
eleven records. Everything else stays fully checked. An absent document not on the list fails as
it always has, and a listed document that is present is read in full; this repository keeps all
eleven, so here the list changes nothing.

What keeps the list closed, each a test. In ``tests/audit/test_public_absences.py``, which runs in
both trees: every listed document is read by a gate from the amendments log, so none is dead, and
no Study 1 entry has a gate read one, so a Study 1 citation is never excused. In
``tests/audit/test_repo_split_public_tree.py``, which only this repository holds: every listed
path is private by the manifest and present here; the list is every private document a kept file
has a gate read; and both gates pass on the simulated public tree, and fail there once one more
cited document, not on the list, is taken away.

References
----------
- The owner's decisions of 2026-12-06, options (a) and (b); ``docs/repo_split_manifest.yaml``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

__all__ = ["ABSENT_IN_PUBLIC_TREE", "excused_absence"]

#: The documents the public tree cites and does not hold, repository-relative. Closed: a path is
#: added only by a decision of the owner, recorded here with its date.
ABSENT_IN_PUBLIC_TREE: Final[frozenset[str]] = frozenset(
    {
        "docs/study2_acquisition_diagnostics.md",
        "docs/study2_binning_diagnostics.md",
        "docs/study2_clustering_diagnostics.md",
        "docs/study2_families_diagnostics.md",
        "docs/study2_l2_diagnostics.md",
        "docs/study2_market_arm_diagnostics.md",
        "docs/study2_projection_diagnostics.md",
        "docs/study2_streaming_diagnostics.md",
        "docs/study2_sweep_diagnostics.md",
        "docs/study2_translation_a_diagnostics.md",
        "docs/study2_translation_b_measure_diagnostics.md",
    }
)


def excused_absence(docs_dir: Path, name: str) -> bool:
    """Return whether a gate may accept a citation of ``docs/<name>`` that it cannot read.

    True only when the document is absent from ``docs_dir`` **and** on
    :data:`ABSENT_IN_PUBLIC_TREE`. A listed document that is present is not excused: the gate
    reads it in full.
    """
    return f"docs/{name}" in ABSENT_IN_PUBLIC_TREE and not (docs_dir / name).is_file()
