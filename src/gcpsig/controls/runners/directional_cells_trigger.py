r"""§7.6's directional cells, re-run at lock-in for §10's Test B trigger: the runner, the verdict.

Why this exists
---------------
§10's Test B row, as amendment 2026-11-14 (third entry) reads it, takes its trigger on each §9
injection: "Generator (ii)'s bracket curve at the selected c is read at its first grid point
reaching the target Test-A power ... Each directional cell of §7.6's verification is read as a
whole", and "if any injection fires, K registers Bonferroni as Test B's family-wise control". The
curve is in the event-set verdict. The cells were recorded only by the verification itself
(:mod:`gcpsig.controls.runners.level_locus_verification`), a dated measurement under its own seed,
2026091703, so no lock-in verdict carried them and K's writer refused ``test_b_family_wise``.
§11 (amendment 2026-10-08) has every control whose result the lock-in gate reads draw its randomness
from :data:`gcpsig.config.RNG_SEED`, and a dated measurement carry its own; amendment 2026-10-21 has
a control that gates a design chosen on a measurement draw streams that measurement did not read.
The owner decided on 2026-11-29 that the cells' lock-in re-run writes a verdict the lock-in gate
recognises and audits, and that the writer reads it (``s1-registered-values``, decision 2). This
module is that re-run, its verdict, and the audit the gate and the writer share. Three readings the
build put to the owner were confirmed the same day: each cell's level n is read at c = 0.5, the
cells' own; all six directional cells count; and the replicates whose level total is not positive
stay out of a cell's reading, disclosed by count (``non_positive_totals``), not harmonised with the
bracket curve's zero-share rule.

The construction
----------------
The verification's, unchanged but for the root of each replicate's seed:

- **The cells**: its directional cells (:class:`~gcpsig.controls.runners.level_locus_verification.
  Role` ``DIRECTIONAL``): generator (i)'s consistent push at the mean-z-matched and netvar-matched
  GCP scales and at 0.1, 0.3, 0.5 and 1.0σ per egg (:func:`trigger_cells`). The verification gates
  five of them and reports the first; §10 reads "each directional cell", and the verification's
  records carried Test B's p-values for all six.
- **The geometry**: 30 eggs, 900-s windows, 467 event and 4,670 baseline windows, τ_s = 3, L = 5,
  and c = 0.5, §7.6's c "whatever c §9.1 locks for Test A"; :data:`~gcpsig.controls.runners.
  level_locus_verification.N_SIM` = 200 replicates a cell. The event count is §6.8.7's M = 467
  (the owner's decision of 2026-12-08, item 20 (a); 465 from amendment 2026-11-30, third entry),
  read through the verification's ``N_EVENT`` from ``event_set_calibration.DEFAULT_M_EVENTS``, so
  the cells read at §9 beside the calibration's curve are drawn at its M: the owner's decision of
  2026-12-03. The dated verification's recorded run drew 450 and 4,500, and stays as recorded; the
  gate refuses a cells verdict at 450 or 465.
- **Each replicate's seed tree**: three children, the event windows, the baselines and Test B's own
  draw (:func:`~gcpsig.controls.runners.level_locus_verification.replicate_features`), and a fourth
  that seeds the level permutation at B = 10,000 (:func:`~gcpsig.controls.runners.
  level_locus_verification.directional_level_test`, the function the verification's records call).
  The third child is spawned and not read here, so the fourth is the fourth.
- **The root** is ``[RNG_SEED, STREAM, the label's word, the replicate]``
  (:func:`trigger_seed_sequence`), where the verification's is ``[2026091703, the label's word, the
  replicate]``: no stream drawn here was drawn by the dated verification, and :data:`STREAM` is used
  by no other module.

What a replicate records
------------------------
What the trigger reads (:func:`~gcpsig.controls.runners.test_b_fallback.read_cell_trigger`), and
what checks it: the per-level MMD² at c = 0.5 and their total, the level shares at c = 0.5 and at
c = 1, Test A's p, Test B's per-level unadjusted and standardised-maxT p-values, the geometry, and
the seed's entropy. The shares are read off the statistic the p-values are computed on, as the
bracket reads its own (``event_set_calibration``'s replicate, ``level_res.level_observed * w``);
the verification read them off production Test B at B = 100, whose permutations nothing here
reads, so no permutation test below B = 10,000 runs. The two agree on the same draws (tested). The
rule's own readings, the locus, the odd share and the retired region, are not recomputed: the
trigger reads none of them.

The verdict and its two readers
-------------------------------
:func:`compose_directional_cells` checks that every cell is complete and reads each cell's trigger;
:func:`write_directional_cells_verdict` writes the result under :data:`CONTROL_ID` in the shared
envelope. :func:`directional_cells_verdict_failures` is everything wrong with a verdict other than
its registered constants: its shape, every record against its cell, its replicate and its own
numbers, the echo against the records, and each cell's reading and ``any_fired`` re-derived from
the records. The lock-in gate (:mod:`gcpsig.controls.runners.aggregator`) audits the echo against
:data:`REGISTERED_ECHO`, ties the verdict to R by its import manifest as it ties every verdict, and
blocks lock-in on a missing verdict or any failure here; §10 names no demotion for it. K's writer
(:mod:`gcpsig.controls.runners.registered_writer`) composes ``test_b_family_wise`` from the curve's
reading and the readings :func:`read_directional_cells_verdict` returns.

What this does not establish
----------------------------
It is a synthetic-injection calibration and reads no archive file. Each cell's level *n* is read
at the cells' c, 0.5, and the curve's at the selected c, each injection in its own replicates as
the amendment reads it ("in that point's replicates"); Test B's two p-vectors do not depend on c
(the maximum is over standardised levels, amendment 2026-11-13), so c moves only which level is
read. Nothing here has run at its geometry: the job (``scripts/hpc/lockin/
study1_directional_cells_trigger.pbs``) is pinned at R and refuses until its pin is set.

References
----------
- ``docs/pre_registration.md`` §10 (the Test B row, amended 2026-09-01 and read by amendment
  2026-11-14, third entry), §7.6, §6.2 (the max-statistic, amendment 2026-11-13), §11 (the seed).
- ``docs/amendments.md`` 2026-11-14 (third entry), 2026-10-08, 2026-10-21.
- ``docs/phase6_diagnostics.md`` 2026-09-18: the verification's recorded run (Atlas 1008732[]).
- McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions
  or percentages. *Psychometrika* 12(2), 153–157.
- Westfall, P. H. and Young, S. S. (1993). *Resampling-Based Multiple Testing*. Wiley.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np

from gcpsig.config import RNG_SEED
from gcpsig.controls.runners._verdict import VerdictPayload, write_verdict
from gcpsig.controls.runners.level_locus_verification import (
    N_BASELINE,
    N_EGGS,
    N_EVENT,
    N_SIM,
    T_SECONDS,
    Cell,
    Role,
    directional_level_test,
    label_word,
    replicate_features,
    verification_plan,
)
from gcpsig.controls.runners.power_sweep import DEFAULT_ALPHA_REJECTION
from gcpsig.controls.runners.test_b_fallback import (
    MCNEMAR_LEVEL,
    TriggerReading,
    read_cell_trigger,
)
from gcpsig.mmd.permutation import B_PREREG, require_prereg_permutations
from gcpsig.paths.features import SUBPATH_TAU_HEADLINE
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_POLYNOMIAL,
    feature_form_echo,
    require_feature_form,
)
from gcpsig.supervised.level_locus import LEVEL_LOCUS_C, LEVEL_LOCUS_DEPTH

#: The verdict's control id: its own, so no other verdict reads as it.
CONTROL_ID: Final[str] = "§7.6 directional cells (§10 Test B trigger)"
#: The verdict's file name in the verdict directory.
VERDICT_FILE: Final[str] = "directional_cells_trigger.json"
#: The stream tag beside ``RNG_SEED``. No other module uses it, and the dated verification drew
#: from its own seed (2026091703), so no stream of this run was read by a dated measurement.
STREAM: Final[int] = 7_601
#: The α of Test B's two rejections, ``L·p_n < α`` and ``p_n^FWER < α``: the α the bracket curve's
#: paired counts are read at (``event_set_calibration``'s default), so both injections read one α.
ALPHA: Final[float] = float(DEFAULT_ALPHA_REJECTION)

#: The record's keys.
RECORD_KEYS: Final[frozenset[str]] = frozenset(
    {
        "cell",
        "replicate",
        "entropy",
        "n_event",
        "n_baseline",
        "total",
        "level_mmd_squared",
        "level_share",
        "level_share_unscaled",
        "test_a_p",
        "test_b_p_unadjusted",
        "test_b_p_fwer",
        # The form the replicate's §5.1 features were computed in and the map's digest (amendment
        # 2026-12-10, sixth entry).
        "feature_form",
        "feature_digest",
    }
)

#: The form this harness computes the §5.1 feature in (amendment 2026-12-10, sixth entry): the
#: exact polynomial form, since its trials are drawn in memory. A harness whose check against
#: iisignature fails computes it through iisignature, and this is where that is set.
DEFAULT_FEATURE_FORM: Final[str] = FEATURE_FORM_POLYNOMIAL


def trigger_cells() -> tuple[Cell, ...]:
    """Return the verification's directional cells, in its run order: the cells §10 reads."""
    return tuple(cell for cell in verification_plan() if cell.role is Role.DIRECTIONAL)


def _cells_echo(cells: Sequence[Cell]) -> dict[str, dict[str, Any]]:
    return {cell.label: {"generator": cell.generator, "delta": float(cell.delta)} for cell in cells}


#: The echo of a lock-in run at the registered construction; the gate audits a verdict's echo
#: against it (``aggregator.PREREGISTERED_DEFAULTS``).
REGISTERED_ECHO: Final[dict[str, Any]] = {
    "seed": int(RNG_SEED),
    "stream": STREAM,
    "n_sim": int(N_SIM),
    "n_event": int(N_EVENT),
    "n_baseline": int(N_BASELINE),
    "n_eggs": int(N_EGGS),
    "T_seconds": int(T_SECONDS),
    "depth": int(LEVEL_LOCUS_DEPTH),
    "sub_window_tau": int(SUBPATH_TAU_HEADLINE),
    "c_phi": float(LEVEL_LOCUS_C),
    "B": int(B_PREREG),
    "alpha": ALPHA,
    "mcnemar_level": float(MCNEMAR_LEVEL),
    "cells": _cells_echo(trigger_cells()),
    # The form every record's features were computed in and the map's digest (amendment
    # 2026-12-10, sixth entry), as the records state them: the gate refuses a verdict without them
    # or at another digest.
    **feature_form_echo(DEFAULT_FEATURE_FORM, tau=SUBPATH_TAU_HEADLINE),
}


def trigger_seed_sequence(cell: Cell, replicate: int) -> np.random.SeedSequence:
    """Return one replicate's root: ``RNG_SEED``, :data:`STREAM`, the label's word, the index."""
    return np.random.SeedSequence([int(RNG_SEED), STREAM, label_word(cell), int(replicate)])


def _shares(level: Sequence[float], total: float) -> list[float]:
    """Each level's share of ``total``; all zero when the total is not positive (Test B's rule)."""
    return [float(m / total) for m in level] if total > 0.0 else [0.0] * len(level)


def _unscaled(level: Sequence[float]) -> list[float]:
    """Return the per-level MMD² at c = 1: level n's divided by c^{2n} (linear kernel, exact)."""
    return [float(m / LEVEL_LOCUS_C ** (2 * (n + 1))) for n, m in enumerate(level)]


def measure_trigger_replicate(
    cell: Cell,
    replicate: int,
    *,
    n_event: int = N_EVENT,
    n_baseline: int = N_BASELINE,
    seed_sequence: np.random.SeedSequence | None = None,
    feature_form: str = DEFAULT_FEATURE_FORM,
) -> dict[str, Any]:
    """Draw one replicate of a directional cell and return what §10's trigger reads of it.

    The draw is the verification's (:func:`~gcpsig.controls.runners.level_locus_verification.
    measure_replicate`) on the root :func:`trigger_seed_sequence`, or ``seed_sequence`` when given
    (a test passes the verification's own, to compare the two). ``n_event`` and ``n_baseline`` are
    the verification's unless a test sets them; the record names them. The features are computed
    in ``feature_form`` (amendment 2026-12-10, sixth entry), which the record states with the map's
    digest; the form moves no draw.

    Raises
    ------
    ValueError
        If ``cell`` is not a directional cell, ``replicate`` is not a non-negative int, or the
        feature form is not one of the two.
    """
    require_feature_form(feature_form)
    # The verdict layer: §6.1's floor, B = 10,000, held here as at every lock-in verdict's entry
    # (tests/audit/test_permutation_floor_wiring.py); the level test draws B_PREREG permutations.
    require_prereg_permutations(
        B_PREREG, context="§10's Test B trigger on §7.6's directional cells"
    )
    if cell.role is not Role.DIRECTIONAL:
        raise ValueError(f"{cell.label} is not a directional cell; §10 reads only those")
    if type(replicate) is not int or replicate < 0:
        raise ValueError(f"replicate must be a non-negative int; got {replicate!r}")
    seq = trigger_seed_sequence(cell, replicate) if seed_sequence is None else seed_sequence
    ev, bl, _test_b_child = replicate_features(
        cell, seq, n_event=n_event, n_baseline=n_baseline, feature_form=feature_form
    )
    observed, p_values = directional_level_test(ev, bl, seq)
    level = [float(v) for v in observed]
    total = math.fsum(level)
    unscaled = _unscaled(level)
    raw = seq.entropy
    entropy = [int(e) for e in raw] if isinstance(raw, Sequence) else [int(raw or 0)]
    return {
        "cell": cell.label,
        "replicate": replicate,
        "entropy": entropy,
        "n_event": int(n_event),
        "n_baseline": int(n_baseline),
        "total": total,
        "level_mmd_squared": level,
        "level_share": _shares(level, total),
        "level_share_unscaled": _shares(unscaled, math.fsum(unscaled)),
        "test_a_p": float(p_values["test_a_p"]),
        "test_b_p_unadjusted": [float(p) for p in p_values["test_b_p_unadjusted"]],
        "test_b_p_fwer": [float(p) for p in p_values["test_b_p_fwer"]],
        **feature_form_echo(feature_form, tau=SUBPATH_TAU_HEADLINE),
    }


# ----------------------------------------------------------------------------------- the audit


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_p(value: object) -> bool:
    return _is_number(value) and 0.0 < float(value) <= 1.0  # type: ignore[arg-type]


def _numbers(value: object, length: int) -> bool:
    return (
        isinstance(value, list)
        and len(value) == length
        and all(_is_number(v) and math.isfinite(float(v)) for v in value)
    )


def _record_failures(cell: Cell, record: object, replicate: int) -> list[str]:
    """Each way ``record`` is not this cell's ``replicate``-th, computed from its own numbers."""
    where = f"{cell.label} replicate {replicate}"
    if not isinstance(record, Mapping):
        return [f"{where}: not an object"]
    missing = sorted(RECORD_KEYS - set(record))
    if missing:
        return [f"{where}: no {missing}"]
    failures = []
    if record["cell"] != cell.label:
        failures.append(f"{where}: it is a record of {record['cell']!r}")
    depth = LEVEL_LOCUS_DEPTH
    entropy = record["entropy"]
    if (
        not isinstance(entropy, list)
        or len(entropy) != 4
        or not all(type(e) is int for e in entropy)
        or entropy[2:] != [label_word(cell), replicate]
    ):
        failures.append(f"{where}: its seed {entropy!r} is not this cell's replicate's")
    for key in ("n_event", "n_baseline"):
        if type(record[key]) is not int or record[key] < 2:
            failures.append(f"{where}: {key} {record[key]!r} is not a window count")
    level = record["level_mmd_squared"]
    if not _numbers(level, depth):
        return [*failures, f"{where}: its level MMD² is not {depth} finite numbers"]
    level = [float(v) for v in level]
    total = math.fsum(level)
    unscaled = _unscaled(level)
    if record["total"] != total:
        failures.append(f"{where}: its total is not the sum of its levels")
    if record["level_share"] != _shares(level, total):
        failures.append(f"{where}: its c = 0.5 shares are not its levels' shares")
    if record["level_share_unscaled"] != _shares(unscaled, math.fsum(unscaled)):
        failures.append(f"{where}: its c = 1 shares are not its levels' shares")
    if not _is_p(record["test_a_p"]):
        failures.append(f"{where}: Test A's p {record['test_a_p']!r} is not a p-value")
    for key in ("test_b_p_unadjusted", "test_b_p_fwer"):
        ps = record[key]
        if not isinstance(ps, list) or len(ps) != depth or not all(_is_p(p) for p in ps):
            failures.append(f"{where}: {key} is not {depth} p-values")
    return failures


def _cell_failures(cell: Cell, records: object, n_sim: int) -> list[str]:
    """Each way ``records`` is not exactly the cell's replicates ``0 .. n_sim - 1``, each valid."""
    if not isinstance(records, list):
        return [f"{cell.label}: its records are not a list"]
    indices = [r.get("replicate") if isinstance(r, Mapping) else None for r in records]
    if indices != list(range(n_sim)):
        return [
            f"{cell.label}: its replicates are not exactly 0 to {n_sim - 1} in order "
            f"({len(records)} records)"
        ]
    failures: list[str] = []
    for replicate, record in enumerate(records):
        failures.extend(_record_failures(cell, record, replicate))
    return failures


def _non_positive_totals(records: Sequence[Mapping[str, Any]]) -> int:
    """Count the replicates whose level total is not positive: the cell's reading leaves them out."""
    return sum(1 for r in records if not r["total"] > 0.0)


def _reading_of(cell: Cell, records: Sequence[Mapping[str, Any]]) -> TriggerReading:
    """§10's trigger on the cell, read as a whole at :data:`ALPHA`."""
    return read_cell_trigger(records, injection=cell.label, alpha=ALPHA)


def _jsonable(reading: TriggerReading) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(json.dumps(asdict(reading)))
    return loaded


# --------------------------------------------------------------------------------- the verdict


@dataclass(frozen=True)
class DirectionalCellsResult:
    """The lock-in re-run of §7.6's directional cells, as its verdict records it."""

    #: The construction the records were drawn at, derived from them where they record it.
    config_echo: dict[str, Any]
    #: One per cell, in run order: ``{"label", "records", "reading", "non_positive_totals"}``, the
    #: reading :func:`~gcpsig.controls.runners.test_b_fallback.read_cell_trigger`'s, as a dict.
    #: ``non_positive_totals`` counts the cell's replicates whose level total is not positive: the
    #: cell's reading takes its level from the others, while the bracket curve's median shares count
    #: such a replicate as zero shares. Disclosed, not harmonised (the owner's decision of
    #: 2026-11-29 on the build's third question; the verification recorded 0 of 200 in every cell).
    cells: tuple[dict[str, Any], ...]
    #: Whether any cell's reading fired. A report: K's control also reads the curve.
    any_fired: bool


def compose_directional_cells(
    records_by_label: Mapping[str, Sequence[Mapping[str, Any]]], *, n_sim: int = N_SIM
) -> DirectionalCellsResult:
    """Check every directional cell is complete and read §10's trigger on each.

    ``records_by_label`` maps each cell's label to its :func:`measure_trigger_replicate` records, in
    any order. ``n_sim`` is the verification's 200 unless a test sets it; the echo says which, and
    the lock-in gate refuses any other.

    Raises
    ------
    ValueError
        If a cell is missing or not a directional cell; a cell's replicates are not exactly
        ``0 .. n_sim - 1``; a record fails its checks (:func:`directional_cells_verdict_failures`);
        the records were drawn at more than one root seed or geometry; or a cell's trigger cannot
        be read (no positive total, :func:`~gcpsig.controls.runners.test_b_fallback.
        read_cell_trigger`).
    """
    cells = trigger_cells()
    labels = {cell.label for cell in cells}
    unknown, absent = sorted(set(records_by_label) - labels), sorted(labels - set(records_by_label))
    if unknown or absent:
        raise ValueError(
            f"the directional cells are {sorted(labels)}: extra {unknown}, missing {absent}"
        )
    composed: list[dict[str, Any]] = []
    roots: set[tuple[int, int]] = set()
    geometry: set[tuple[int, int]] = set()
    forms: set[tuple[Any, Any]] = set()
    failures: list[str] = []
    for cell in cells:
        records = sorted(
            (dict(r) for r in records_by_label[cell.label]),
            key=lambda r: r.get("replicate", -1) if type(r.get("replicate")) is int else -1,
        )
        cell_failures = _cell_failures(cell, records, n_sim)
        failures.extend(cell_failures)
        if cell_failures:
            continue
        roots |= {(r["entropy"][0], r["entropy"][1]) for r in records}
        geometry |= {(r["n_event"], r["n_baseline"]) for r in records}
        forms |= {(r["feature_form"], r["feature_digest"]) for r in records}
        composed.append(
            {
                "label": cell.label,
                "records": records,
                "reading": None,
                "non_positive_totals": _non_positive_totals(records),
            }
        )
    if failures:
        raise ValueError("the directional cells do not compose: " + "; ".join(failures[:10]))
    if len(roots) != 1 or len(geometry) != 1 or len(forms) != 1:
        raise ValueError(
            f"the cells were drawn at roots {sorted(roots)}, geometries {sorted(geometry)} and "
            f"feature forms {sorted(map(str, forms))}"
        )
    ((seed, stream),) = roots
    ((n_event, n_baseline),) = geometry
    ((form, digest),) = forms
    for cell, entry in zip(cells, composed, strict=True):
        entry["reading"] = asdict(_reading_of(cell, entry["records"]))
    echo = {
        **REGISTERED_ECHO,
        "seed": seed,
        "stream": stream,
        "n_sim": int(n_sim),
        "n_event": n_event,
        "n_baseline": n_baseline,
        "feature_form": form,
        "feature_digest": digest,
    }
    return DirectionalCellsResult(
        config_echo=echo,
        cells=tuple(composed),
        any_fired=any(entry["reading"]["fired"] for entry in composed),
    )


def write_directional_cells_verdict(
    result: DirectionalCellsResult, path: Path, *, git_commit: str, notes: str = ""
) -> VerdictPayload:
    """Write ``result`` as the verdict at ``path``, once, under :data:`CONTROL_ID`.

    The envelope is the shared one (:func:`~gcpsig.controls.runners._verdict.write_verdict`).

    Raises
    ------
    FileExistsError
        If ``path`` exists: a verdict is written once.
    """
    return write_verdict(
        result, Path(path), control_id=CONTROL_ID, notes=notes, git_commit=git_commit
    )


def directional_cells_verdict_failures(envelope: Mapping[str, Any]) -> list[str]:
    """Return every way ``envelope`` is not a verdict :func:`compose_directional_cells` wrote.

    Its control id is :data:`CONTROL_ID`; its result holds an echo, ``any_fired`` and one entry per
    directional cell, in run order; each cell holds exactly the replicates the echo's ``n_sim``
    names, each a valid record of its cell and index (its seed's last two words, its total and
    shares recomputed from its own levels, its p-values in (0, 1]); every record's root seed and
    geometry are the echo's; and each cell's reading, and ``any_fired``, are what the records give.
    The echo's agreement with the registered construction is the gate's config audit, not this.
    Empty if none.
    """
    if envelope.get("control_id") != CONTROL_ID:
        return [f"its control id is {envelope.get('control_id')!r}, not {CONTROL_ID!r}"]
    result = envelope.get("result")
    if not isinstance(result, Mapping):
        return ["it has no result"]
    echo, entries, fired = result.get("config_echo"), result.get("cells"), result.get("any_fired")
    if not isinstance(echo, Mapping) or not isinstance(entries, list) or type(fired) is not bool:
        return ["its result lacks the echo, the cells or any_fired"]
    n_sim = echo.get("n_sim")
    if type(n_sim) is not int or n_sim < 1:
        return [f"its echo's n_sim {n_sim!r} is not a replicate count"]
    cells = trigger_cells()
    labels = [e.get("label") if isinstance(e, Mapping) else None for e in entries]
    if labels != [cell.label for cell in cells]:
        return [f"its cells are {labels}, not the directional cells in run order"]
    failures: list[str] = []
    readings: list[TriggerReading] = []
    for cell, entry in zip(cells, entries, strict=True):
        records = entry.get("records")
        cell_failures = _cell_failures(cell, records, n_sim)
        if cell_failures:
            failures.extend(cell_failures)
            continue
        assert isinstance(records, list)
        for record in records:
            if record["entropy"][:2] != [echo.get("seed"), echo.get("stream")]:
                failures.append(f"{cell.label}: a record's root is not the echo's seed and stream")
                break
        for record in records:
            if (record["n_event"], record["n_baseline"]) != (
                echo.get("n_event"),
                echo.get("n_baseline"),
            ):
                failures.append(f"{cell.label}: a record's geometry is not the echo's")
                break
        for record in records:
            if (record["feature_form"], record["feature_digest"]) != (
                echo.get("feature_form"),
                echo.get("feature_digest"),
            ):
                failures.append(f"{cell.label}: a record's feature form is not the echo's")
                break
        try:
            reading = _reading_of(cell, records)
        except ValueError as unreadable:
            failures.append(f"{cell.label}: its trigger cannot be read ({unreadable})")
            continue
        readings.append(reading)
        if entry.get("reading") != _jsonable(reading):
            failures.append(f"{cell.label}: its reading is not what its records give")
        count = entry.get("non_positive_totals")
        if type(count) is not int or count != _non_positive_totals(records):
            failures.append(
                f"{cell.label}: its count of non-positive totals {count!r} is not what its "
                "records give"
            )
    if not failures and fired is not any(r.fired for r in readings):
        failures.append(f"it reads any_fired={fired} where its cells give the opposite")
    return failures


def read_directional_cells_verdict(envelope: Mapping[str, Any]) -> tuple[TriggerReading, ...]:
    """Return each directional cell's trigger reading, re-derived from the verdict's records.

    Raises
    ------
    ValueError
        Listing every failure :func:`directional_cells_verdict_failures` finds.
    """
    failures = directional_cells_verdict_failures(envelope)
    if failures:
        raise ValueError("not a directional-cells verdict: " + "; ".join(failures[:10]))
    entries = envelope["result"]["cells"]
    return tuple(
        _reading_of(cell, entry["records"])
        for cell, entry in zip(trigger_cells(), entries, strict=True)
    )


__all__ = [
    "ALPHA",
    "CONTROL_ID",
    "RECORD_KEYS",
    "REGISTERED_ECHO",
    "STREAM",
    "VERDICT_FILE",
    "DirectionalCellsResult",
    "compose_directional_cells",
    "directional_cells_verdict_failures",
    "measure_trigger_replicate",
    "read_directional_cells_verdict",
    "trigger_cells",
    "trigger_seed_sequence",
    "write_directional_cells_verdict",
]
