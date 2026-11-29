"""Phase 3 reads K's ``configs/registered.yaml``: the config's constructor, and the driver's entry.

Oracles:

- **The constructor** (:meth:`Phase3Config.from_registered`): the file. Every value in it is
  distinct from every other a field could take, so a field read from the wrong key fails; the
  fixed values are Appendix A's (B = 10,000, 10,000 bootstrap resamples) and the seed is
  ``RNG_SEED`` (§11).
- **The driver** (``scripts/study1_phase3_run.py``): its ``test-c-plan`` step, which reads the
  config and prints the block count, ⌈B / 100⌉ = 100 at B = 10,000, through ``main``; and a file
  that is not a valid registered.yaml (an off-grid c, the retired JSON of the config's fields, no
  file) is refused before any step runs.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

from gcpsig.audit.post_lock_freeze import registration_commit
from gcpsig.config import RNG_SEED
from gcpsig.registered import DEFAULT_REGISTERED_PATH, load_registered
from gcpsig.supervised.phase3.run import Phase3Config
from tests.test_registered import _document, _set, _written

_ROOT = Path(__file__).resolve().parents[3]
_SCRIPT = _ROOT / "scripts" / "study1_phase3_run.py"

#: A registered document whose every Phase-3 value differs from every other.
_DISTINCT = {
    "c_phi": 1.5,
    "effect_threshold": 3.1e-4,
    "floors.test_c_auc": 0.551,
    "floors.period_keep": 4.528e-6,
    "floors.period_flip": 7.403e-6,
    "floors.period_test_c_auc": 0.5241,
    "test_b_family_wise": "bonferroni",
}


def _distinct_file(directory: Path) -> Path:
    document = _document()
    for key, value in _DISTINCT.items():
        document = _set(document, key, value)
    return _written(document, directory)


class TestFromRegistered:
    def test_every_field_is_the_file_s(self, tmp_path: Path) -> None:
        config = Phase3Config.from_registered(load_registered(_distinct_file(tmp_path)))
        assert (
            config.c_phi,
            config.effect_threshold,
            config.auc_floor,
            config.period_floor_keep,
            config.period_floor_flip,
            config.period_auc_floor,
            config.test_b_family_wise,
        ) == tuple(_DISTINCT.values())
        assert (config.B, config.bootstrap_resamples) == (10_000, 10_000)
        assert config.root_seed == config.test_c_seed == RNG_SEED
        assert config.exploratory_reason is None
        assert (config.period_floor("keep"), config.period_floor("flip")) == (4.528e-6, 7.403e-6)

    def test_the_provisional_values_build_a_valid_config(self, tmp_path: Path) -> None:
        """A dry run before K: the pre-registration's provisional values, in a file of K's form."""
        config = Phase3Config.from_registered(load_registered(_written(_document(), tmp_path)))
        assert (config.c_phi, config.test_b_family_wise) == (0.5, "max_statistic")


def _driver() -> ModuleType:
    sys.modules.pop("study1_phase3_run", None)
    spec = importlib.util.spec_from_file_location("study1_phase3_run", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["study1_phase3_run"] = module
    spec.loader.exec_module(module)
    return module


driver = _driver()


class TestTheDriverReadsRegisteredYaml:
    def test_a_registered_file_is_read(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = _distinct_file(tmp_path)
        assert driver.main(["test-c-plan", "--registered", str(path)]) == 0
        assert capsys.readouterr().out.split()[0] == "100"

    @pytest.mark.parametrize("case", ["off-grid c", "the retired JSON", "no file"])
    def test_a_file_that_is_not_registered_yaml_is_refused(self, tmp_path: Path, case: str) -> None:
        if case == "off-grid c":
            path = _written(_set(_document(), "c_phi", 0.75), tmp_path)
        elif case == "the retired JSON":
            path = tmp_path / "phase3.json"
            fields = {
                "c_phi": 0.5,
                "effect_threshold": 2.59e-4,
                "auc_floor": 0.534,
                "period_floor_keep": 4.528e-6,
                "period_floor_flip": 7.403e-6,
                "period_auc_floor": 0.5241,
            }
            path.write_text(json.dumps(fields), encoding="utf-8")
        else:
            path = tmp_path / "absent.yaml"
        with pytest.raises(SystemExit) as refused:
            driver.main(["test-c-plan", "--registered", str(path)])
        assert refused.value.code not in (0, None)

    def test_by_default_it_reads_the_repository_s_file(self) -> None:
        """Pre-lock the repository holds none (CLAUDE.md), so the default refuses."""
        if registration_commit((_ROOT / "docs" / "pre_registration.md").read_text("utf-8")):
            pytest.skip("registered: the repository's file may exist")
        assert not DEFAULT_REGISTERED_PATH.exists()
        with pytest.raises(SystemExit) as refused:
            driver.main(["test-c-plan"])
        assert refused.value.code not in (0, None)
