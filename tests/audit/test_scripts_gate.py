"""The scripts gate (``gcpsig.audit.scripts_gate``): imports, main guards, and a mypy ratchet.

The live checks read the real ``scripts/`` tree. The power cases build a scratch tree whose scripts
fail in exactly the ways the gate exists for: a script importing a name ``src`` no longer has, and
one that does its work at import.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gcpsig.audit.scripts_gate import (
    import_failures,
    load_baseline,
    mypy_error_counts,
    ratchet_failures,
    script_files,
    unguarded,
    works_at_import,
)


def test_every_script_guards_its_work() -> None:
    assert unguarded() == []
    assert works_at_import() == []


@pytest.mark.slow
def test_every_script_imports() -> None:
    failures = import_failures()
    assert not failures, "\n".join(failures)


@pytest.mark.slow
def test_no_script_type_checks_worse_than_recorded() -> None:
    failures = ratchet_failures(load_baseline(), mypy_error_counts())
    assert not failures, "\n".join(failures)


def test_the_gate_covers_the_scripts_and_leaves_out_the_mutation_harness() -> None:
    """The diagnostics example was ``float_reproducibility_probe.py`` until 2026-12-06, when the
    repository split (step 1) left it, a Study 2 diagnostic, out of the public repository."""
    covered = {str(p) for p in script_files()}
    assert "scripts/study1_phase4_control_run.py" in covered
    assert "scripts/diagnostics/d2_pairwise_flatness.py" in covered
    assert not any(p.startswith("scripts/mutation/") for p in covered)


def _tree(tmp_path: Path, scripts: dict[str, str]) -> Path:
    (tmp_path / "scripts").mkdir()
    for name, text in scripts.items():
        (tmp_path / "scripts" / name).write_text(text)
    return tmp_path


def test_catches_a_script_whose_src_import_is_gone(tmp_path: Path) -> None:
    root = _tree(
        tmp_path,
        {
            "good.py": 'from gcpsig.config import RNG_SEED\n\nif __name__ == "__main__":\n    print(RNG_SEED)\n',
            "renamed.py": 'from gcpsig.config import NO_SUCH_NAME\n\nif __name__ == "__main__":\n    pass\n',
        },
    )
    failures = import_failures(root)
    assert len(failures) == 1 and failures[0].startswith("scripts/renamed.py")


def test_catches_a_script_that_works_at_import(tmp_path: Path) -> None:
    root = _tree(
        tmp_path,
        {
            "guarded.py": 'def main() -> None:\n    pass\n\n\nif __name__ == "__main__":\n    main()\n',
            "bare.py": "import sys\nscale = float(sys.argv[1])\n",
        },
    )
    assert unguarded(root) == ["scripts/bare.py"]
    assert len(import_failures(root)) == 1  # the bare script reads its own path as a float


def test_catches_work_beside_a_guard(tmp_path: Path) -> None:
    """Lens 7, V7: a guard line existing does not keep module-level work from running on import."""
    root = _tree(
        tmp_path,
        {
            "setup_only.py": (
                '"""Doc."""\nimport os\nimport sys\nfrom pathlib import Path\n\n'
                'os.environ.setdefault("OMP_NUM_THREADS", "1")\n'
                "sys.path.insert(0, str(Path(__file__).resolve().parent))\nN = 3\n\n\n"
                'def main() -> None:\n    pass\n\n\nif __name__ == "__main__":\n    main()\n'
            ),
            "works_beside_guard.py": (
                "from pathlib import Path\n\n"
                'Path(__file__).with_suffix(".ran").write_text("x")\n\n\n'
                'if __name__ == "__main__":\n    pass\n'
            ),
        },
    )
    assert unguarded(root) == []  # both have the guard line
    assert works_at_import(root) == ["scripts/works_beside_guard.py:3"]


def test_the_ratchet_refuses_a_rise_and_a_fall_left_unrecorded() -> None:
    baseline = {"scripts/a.py": 3, "scripts/b.py": 1}
    assert ratchet_failures(baseline, {"scripts/a.py": 3, "scripts/b.py": 1}) == []
    rise = ratchet_failures(baseline, {"scripts/a.py": 4, "scripts/b.py": 1})
    assert len(rise) == 1 and "a.py" in rise[0]
    fall = ratchet_failures(baseline, {"scripts/a.py": 3})
    assert len(fall) == 1 and "b.py" in fall[0]
    new = ratchet_failures(baseline, {"scripts/a.py": 3, "scripts/b.py": 1, "scripts/c.py": 1})
    assert len(new) == 1 and "c.py" in new[0]


def _baseline(directory: Path, name: str, rows: dict[str, int]) -> Path:
    path = directory / name
    path.write_text(json.dumps({"_note": "test", "errors": rows}), encoding="utf-8")
    return path


def test_the_baseline_is_its_file_and_the_files_beside_it(tmp_path: Path) -> None:
    """Since 2026-12-06 a script's row may sit in a ``<stem>_*.json`` beside the baseline, which
    the public repository leaves out with the scripts it counts; here they read as one."""
    main = _baseline(tmp_path, "base.json", {"scripts/a.py": 3})
    _baseline(tmp_path, "base_private.json", {"scripts/b.py": 1})
    _baseline(tmp_path, "other.json", {"scripts/c.py": 7})  # not a sibling of `base`
    assert load_baseline(main) == {"scripts/a.py": 3, "scripts/b.py": 1}


def test_a_script_counted_in_two_baseline_files_is_refused(tmp_path: Path) -> None:
    main = _baseline(tmp_path, "base.json", {"scripts/a.py": 3})
    _baseline(tmp_path, "base_private.json", {"scripts/a.py": 2})
    with pytest.raises(ValueError):
        load_baseline(main)


def test_the_real_baseline_counts_every_script_once_and_names_only_scripts_that_exist() -> None:
    """The real files: the union reads, and none of its rows is a stale name."""
    rows = load_baseline()
    assert rows, "the baseline must hold rows, or the ratchet checks nothing"
    covered = {str(p) for p in script_files()}
    assert set(rows) <= covered, sorted(set(rows) - covered)
