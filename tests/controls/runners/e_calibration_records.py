"""Planted §9.5 verdicts, for K's writer's, the lock-in gate's and the K step's tests.

A verdict is what ``scripts/study1_e_calibration.py``'s ``compose`` writes for a real run, typed
here by hand rather than composed, with the E it selects worked out from the rule's text:

- **the checks**: G = 2 placement sets and 2 redraws a set, 4 checks an E and archive. The counts
  are the owner's (the design note's Q1 and Q7); the reader holds them to no value, only to the
  checks' numbering them. At E = 3 and at E = 7 every planted check adopts and no clean one does,
  a difference P(adopt | planted) − P(adopt | clean) of 1; at every other E two of the four planted
  checks adopt and one of the four clean, 1/4. The maximum is 1, tied at 3 and 7, and §9.5's rule
  ("the maximum, a tie to the smaller E"; the owner's fork (d), design notes 2026-12-06, fourth
  entry) selects **3** (:data:`SELECTED`). Each rate is the harness's ``rate`` on these counts:
  its interval is not this module's oracle.
- **the sizing**: the bracket the owner decided (Q6), a_max = 4 and 8 reads, 400 replicates a read,
  a read reaching the target at 40 or more rejections (Type-I ≥ 0.10). The path, by bisection on
  [0, 4]: 4 (400, reached), 2 (10, not), 3 (200, reached), 2.5 (90, reached), 2.25 (30, not),
  2.375 (50, reached), 2.3125 (39, not), 2.34375 (40, reached at exactly 0.10). Sized at the last
  bracket top reached, **2.34375** (:data:`SIZED`).
- **out of reach** (``reachable=False``): one read, at a_max = 4, with 39 of 400 below 0.10. The
  bisection stops there, no planted archive is read, no check runs and nothing is selected.
- **the lock states**: R recorded and readable, the step's commit containing it, ``src/`` and the
  driver R's, no K (``tests.acquisition.phase1_days.AFTER_R``'s fields).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from gcpsig.acquisition.phase1_run import REGISTRY_SNAPSHOT_SHA256
from gcpsig.config import MAIN_SET, RNG_SEED
from gcpsig.controls.runners import e_calibration as ec
from gcpsig.controls.runners._verdict import VERDICT_SCHEMA_VERSION

#: The commit the verdict and its plan were written at.
COMMIT = "e" * 40
#: The registration commit R the lock states name.
R = "a" * 40
#: §9.1's selected c in the gate's all-pass fixture (``test_aggregator._SELECTED_C``).
C_PHI = 0.5
SETS, REDRAWS = 2, 2
SELECTED = 3
SIZED = 2.34375
FILE = "e_calibration.json"

#: Each E's adopting checks of four, (planted, clean), typed from the module docstring.
ADOPTING: dict[int, tuple[int, int]] = {n: (4, 0) if n in (3, 7) else (2, 1) for n in range(1, 11)}
#: The sizing's reads, typed from the module docstring: [a, rejections, replicates].
PATH: list[list[float | int]] = [
    [4.0, 400, 400],
    [2.0, 10, 400],
    [3.0, 200, 400],
    [2.5, 90, 400],
    [2.25, 30, 400],
    [2.375, 50, 400],
    [2.3125, 39, 400],
    [2.34375, 40, 400],
]
PATH_OUT_OF_REACH: list[list[float | int]] = [[4.0, 39, 400]]


def lock_state() -> dict[str, Any]:
    """After R, before K."""
    return {
        "head": COMMIT,
        "registration_commit": R,
        "registration_unreadable": False,
        "head_contains_r": True,
        "code_at_r": True,
        "calibration_commit": None,
        "k_descends_from_r": False,
    }


def _checks() -> list[dict[str, Any]]:
    checks = []
    for n, (planted, clean) in ADOPTING.items():
        for i in range(SETS * REDRAWS):
            g, d = divmod(i, REDRAWS)
            checks.append(
                {
                    "E": n,
                    "set": g,
                    "redraw": d,
                    "merged_epochs": n,
                    "adopt": {"clean": i < clean, "planted": i < planted},
                }
            )
    return checks


def result(*, reachable: bool = True) -> dict[str, Any]:
    """A real run's composed result, as ``compose`` records it."""
    echo = {
        "kind": ec.REAL_KIND,
        "seed": RNG_SEED,
        "first": MAIN_SET[0].isoformat(),
        "last": MAIN_SET[1].isoformat(),
        "registry_sha256": REGISTRY_SNAPSHOT_SHA256,
        "events": 465,
        "egghosts": {"egghosts_sha256": "0" * 64},
        "central_plan_sha256": "1" * 64,
        "thinning": {"seed": 7, "network_size": 65},
        "rosters_sha256": "2" * 64,
        "replicates": 200,
        "n_permutations": 10_000,
        "epochs": list(range(1, 11)),
        "sets": SETS,
        "redraws": REDRAWS,
        "sizing_replicates": 400,
        "sizing_steps": 8,
        "a_max": 4.0,
        "magnitude": None,
        "c_phi": C_PHI,
        "sizing_engine": "sum",
        "exploratory_reason": None,
        "lock_state": lock_state(),
        "plan_commit": COMMIT,
        "plan_sha256": "3" * 64,
    }
    sizing = {
        "engine": "sum",
        "path": copy.deepcopy(PATH if reachable else PATH_OUT_OF_REACH),
        "sized": SIZED if reachable else None,
        "reachable": reachable,
        "open": False,
    }
    checks = _checks() if reachable else []
    rates: dict[str, Any] = {}
    selection: dict[str, Any] | None = None
    if reachable:
        rates = {
            str(n): {"clean": ec.rate(clean, 4), "planted": ec.rate(planted, 4)}
            for n, (planted, clean) in ADOPTING.items()
        }
        selection = {
            "selected": SELECTED,
            "tied": [3, 7],
            "differences": {str(n): "1" if n in (3, 7) else "1/4" for n in range(1, 11)},
        }
    return {
        "kind": ec.REAL_KIND,
        "config_echo": echo,
        "lock_state": lock_state(),
        "seed": RNG_SEED,
        "c_phi": C_PHI,
        "magnitude": SIZED if reachable else None,
        "sizing": sizing,
        "rates": json.loads(json.dumps(rates)),
        "selection": selection,
        "checks": checks,
        "merged_epoch_counts": (
            {f"E{n:02d}/g{g:02d}": n for n in range(1, 11) for g in range(SETS)}
            if reachable
            else {}
        ),
        "cost": {},
        "features_s_per_window": {},
    }


def envelope(*, reachable: bool = True) -> dict[str, Any]:
    """The verdict ``compose`` writes, without an import manifest (a test adds the one it needs)."""
    return {
        "schema_version": VERDICT_SCHEMA_VERSION,
        "control_id": ec.E_CALIBRATION_ID,
        "timestamp": "2026-12-07T12:00:00+00:00",
        "git_commit": COMMIT,
        "notes": "a planted §9.5 verdict",
        "result": result(reachable=reachable),
    }


def write(directory: Path, doc: dict[str, Any] | None = None) -> Path:
    """Write ``doc`` (the passing verdict by default) into ``directory`` as ``compose`` names it."""
    path = directory / FILE
    path.write_text(json.dumps(envelope() if doc is None else doc, indent=1) + "\n")
    return path
