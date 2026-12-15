"""The files §6.8.5's control ran on stay as they are until the registration commit R.

The owner had the Phase-4 control's owed re-run start on 2026-12-15, before R
(``scripts/hpc/calibration/study1_phase4_control_run.pbs``), at 13,000 to 15,000 core-hours. The
Lock-in clause ties a verdict to R by the git blobs of the modules it imported and of its driver, so
the run counts only if those files are R's byte for byte. A comment changed in one of them would
cost the whole run, and nothing would say so before the lock-in gate.

Oracles: the blobs of the commit the run was pinned to, written here by ``git hash-object``; and the
modules the two drivers import, read from a fresh interpreter, which is how the verdict's own
manifest lists them (``_verdict.import_manifest``).

**A failure here** means one of two things. An edit nobody needed is undone. An edit that is needed
means the control runs again: that is the owner's decision, and the blobs below are then the new
run's.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from gcpsig.controls.runners._verdict import git_blob_sha

_ROOT = Path(__file__).resolve().parents[2]
_DRIVERS = ("scripts/study1_phase4_control_run.py", "scripts/study1_phase4_scan_run.py")

#: Path to git blob, at the commit the run of 2026-12-15 is pinned to (docs/phase4_diagnostics.md).
FROZEN: dict[str, str] = {
    "scripts/study1_phase4_control_run.py": "c81cc41a6d8dccd485269cad2d95933fcb57ebbb",
    "scripts/study1_phase4_scan_run.py": "003bfd6cd358b1802e1c75ae3322fe4646bc3f12",
    "src/gcpsig/__init__.py": "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",
    "src/gcpsig/acquisition/__init__.py": "587f1c8dbda26a4adaa5f171ead1be17829aa4be",
    "src/gcpsig/acquisition/_gcp_format.py": "a597872365b7789c638119cb2b8cef6fdfb4c46a",
    "src/gcpsig/acquisition/clean.py": "54409e31bde53d2dc033d4a385f3e5e16b251bcc",
    "src/gcpsig/acquisition/parse.py": "0adb50e8a74825241040f6f5ac04fbc1e810b783",
    "src/gcpsig/acquisition/registry.py": "912d94f470fcf81cbd1d1592521863e607d6bb88",
    "src/gcpsig/anomaly/__init__.py": "0dbd876f67eb727706297b5431416a6bbabe1557",
    "src/gcpsig/anomaly/_holdout_cache.py": "8ac36fc358ba67db7c278e501b3ee5d369f6d055",
    "src/gcpsig/anomaly/enrichment.py": "440cc4386c70bbb0c19c0548789fdefd002aa475",
    "src/gcpsig/anomaly/rank.py": "c9a103e1e5609059fd7a212d6f6cf6998dc0b06d",
    "src/gcpsig/anomaly/scan.py": "9ff7126f6a0e6018728da4879a5153ab55ac9522",
    "src/gcpsig/anomaly/score.py": "3233f856819559bc454792a7443acb14b46a11aa",
    "src/gcpsig/anomaly/variance_norm.py": "726bf9d67e1c4bab27de4cc0b7e813c5ea2a6676",
    "src/gcpsig/config.py": "ef7e99bea618f45a01e42bdef52980d35f2d7af8",
    "src/gcpsig/controls/__init__.py": "205839a75b558e10d04114f3c2e371f8bb90c2b6",
    "src/gcpsig/controls/anchor.py": "a0f2dba6c180205c8685ab7578055518a38f06d5",
    "src/gcpsig/controls/calibration_utils.py": "42739417b77243f1c869fdf71fdba14e541e23e0",
    "src/gcpsig/controls/phase4_control_run.py": "8ab1c0b97dad28c8a5b4cc570e4f2191023d8b99",
    "src/gcpsig/controls/phase4_fields.py": "4ef984159463575c55f491da17d063c322cf5805",
    "src/gcpsig/controls/phase4_knn_archives.py": "d675a21a8c390d1fb11a81a0bc37832289ab13aa",
    "src/gcpsig/controls/phase4_scan_run.py": "1266acd0fd904f6bf1945483f02b94c31315fe62",
    "src/gcpsig/controls/runners/__init__.py": "9372d665e6c0dff01b82dedab4d5cf2eab265f0d",
    "src/gcpsig/controls/runners/_verdict.py": "09db402a547b965c5d86cd3687ebf0d00801f01a",
    "src/gcpsig/controls/runners/phase4_enrichment_control.py": "bf6bb13580e4f4898669a5702c4328dcaaae4d51",
    "src/gcpsig/controls/synthetic.py": "15538f2d89b35a4e805a2837b39d7106aaa53038",
    "src/gcpsig/paths/__init__.py": "9b9b61f0e31cdd791ef4897bb418a253738c5ad0",
    "src/gcpsig/paths/features.py": "89b248c9ab9b5caa653d8819a79557a0f8355379",
    "src/gcpsig/paths/polynomial_feature.py": "fafb4b448f9f639d606b23f4cce496505ca85fd0",
    "src/gcpsig/paths/signature.py": "378b3a9788cc0839957409504e31d9e9844d0882",
    "src/gcpsig/paths/transforms.py": "2370936fb678a4fe37ce25b0b36b664839cef80d",
    "src/gcpsig/paths/window.py": "29754d03c99d6526946aea38c5469b473cc9c7ca",
}


def _moved(root: Path, frozen: dict[str, str]) -> list[str]:
    """The frozen files whose bytes under ``root`` are not the run's."""
    return sorted(
        rel
        for rel, blob in frozen.items()
        if not (root / rel).is_file() or git_blob_sha((root / rel).read_bytes()) != blob
    )


def test_no_file_the_control_ran_on_has_changed() -> None:
    moved = _moved(_ROOT, FROZEN)
    assert moved == [], (
        f"{moved} changed since the Phase-4 control's run of 2026-12-15 was pinned; the lock-in "
        "gate would refuse its verdict, and the run would have to be made again"
    )


def test_an_edited_or_missing_file_is_named(tmp_path: Path) -> None:
    """The check above can fail: one comment added to one file, and one file gone."""
    edited, gone, *_ = sorted(FROZEN)
    for rel in FROZEN:
        if rel != gone:
            (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / rel).write_bytes((_ROOT / rel).read_bytes())
    (tmp_path / edited).write_bytes((_ROOT / edited).read_bytes() + b"# a comment\n")
    assert _moved(tmp_path, FROZEN) == [edited, gone]


@pytest.mark.parametrize("driver", _DRIVERS)
def test_the_frozen_files_are_the_ones_the_run_imports(driver: str) -> None:
    """A module the drivers came to import would be in the verdict's manifest and not held here."""
    code = (
        "import pathlib, sys\n"
        f"sys.path[:0] = [{str(_ROOT / 'src')!r}, {str(_ROOT / 'scripts')!r}]\n"
        f"__import__({Path(driver).stem!r})\n"
        f"root = pathlib.Path({str(_ROOT)!r})\n"
        "for name, module in sorted(sys.modules.items()):\n"
        "    if name.split('.')[0] == 'gcpsig':\n"
        "        print(pathlib.Path(module.__file__).resolve().relative_to(root).as_posix())\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, timeout=120
    )
    assert set(done.stdout.split()) | set(_DRIVERS) == set(FROZEN)
