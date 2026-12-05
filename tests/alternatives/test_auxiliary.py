"""Tests for §11's frozen auxiliary hashes and §10's readers-only demotion.

Oracles: §11's table and the owner's decision of 2026-12-05 for which datasets are frozen; the
pre-registration's own "Auxiliary data" paragraphs for which test reads which dataset (§6.9.1 and
§6.9.9 read the egg-host file's families, §6.9.2 its sites and the raster, §6.9.3 the coding);
``hashlib`` for each SHA-256.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

import gcpsig.alternatives.auxiliary as aux
import gcpsig.alternatives.population_density as pd_

PREREG = Path(__file__).resolve().parents[2] / "docs" / "pre_registration.md"


def _manifest(path: Path, **values: object) -> Path:
    path.write_text(yaml.safe_dump({**dict.fromkeys(aux.DATASETS), **values}), encoding="utf-8")
    return path


class TestTheManifest:
    def test_the_repository_s_manifest_reads_and_holds_the_raster_s_frozen_hash(self) -> None:
        manifest = aux.read_manifest(aux.DEFAULT_MANIFEST_PATH)
        assert set(manifest) == set(aux.DATASETS)
        # One frozen hash in two places: the manifest's must be the one verify_gpw_raster checks.
        assert manifest["raster"] == pd_.GPW_SHA256

    def test_it_is_where_the_repository_keeps_it(self) -> None:
        assert aux.DEFAULT_MANIFEST_PATH.is_file()
        assert aux.DEFAULT_MANIFEST_PATH.parent.parent / "pyproject.toml" == (
            Path(__file__).resolve().parents[2] / "pyproject.toml"
        )

    def test_a_missing_or_foreign_dataset_is_refused(self, tmp_path: Path) -> None:
        missing = tmp_path / "missing.yaml"
        missing.write_text(yaml.safe_dump({"raster": None}), encoding="utf-8")
        with pytest.raises(ValueError):
            aux.read_manifest(missing)
        with pytest.raises(ValueError):
            aux.read_manifest(_manifest(tmp_path / "extra.yaml", other="0" * 64))
        listed = tmp_path / "list.yaml"
        listed.write_text("- raster\n", encoding="utf-8")
        with pytest.raises(ValueError):
            aux.read_manifest(listed)

    @pytest.mark.parametrize("digest", ["0" * 63, "A" * 64, "g" * 64, 12, ""])
    def test_a_value_that_is_not_a_sha256_is_refused(self, tmp_path: Path, digest: object) -> None:
        with pytest.raises(ValueError):
            aux.read_manifest(_manifest(tmp_path / "m.yaml", raster=digest))

    def test_null_and_a_hash_both_read(self, tmp_path: Path) -> None:
        got = aux.read_manifest(_manifest(tmp_path / "m.yaml", egghosts="ab" * 32))
        assert got["egghosts"] == "ab" * 32 and got["raster"] is None


class TestTheCheck:
    def test_the_frozen_bytes_pass(self, tmp_path: Path) -> None:
        f = tmp_path / "d.csv"
        f.write_bytes(b"frozen")
        digest = hashlib.sha256(b"frozen").hexdigest()
        got = aux.check(f, digest)
        assert got == aux.Checked(str(f.resolve()), digest, digest, None)

    def test_other_bytes_fail_and_say_what_they_were(self, tmp_path: Path) -> None:
        f = tmp_path / "d.csv"
        f.write_bytes(b"moved")
        got = aux.check(f, hashlib.sha256(b"frozen").hexdigest())
        assert got.failure is not None and got.sha256 == hashlib.sha256(b"moved").hexdigest()

    def test_a_file_with_nothing_frozen_fails(self, tmp_path: Path) -> None:
        f = tmp_path / "d.csv"
        f.write_bytes(b"anything")
        got = aux.check(f, None)
        assert got.failure is not None and got.frozen is None and got.sha256 is not None

    def test_a_file_that_cannot_be_read_fails(self, tmp_path: Path) -> None:
        got = aux.check(tmp_path / "absent.csv", "0" * 64)
        assert got.failure is not None and got.sha256 is None


class TestReadersOnly:
    def test_every_dataset_has_its_readers_and_no_stranger(self) -> None:
        assert set(aux.READERS) == set(aux.DATASETS)

    def test_the_readers_are_the_ones_the_protocol_names(self) -> None:
        text = PREREG.read_text(encoding="utf-8")
        # §6.9.2 reads egg coordinates from the egg-host file; §6.9.9 reads families over it.
        assert "Egg coordinates from `egghosts_locked.csv` (§6.9.1)" in text
        assert "Per-egg device family from `configs/device_family_mapping.yaml` over" in text
        assert aux.READERS["egghosts"] == ("§6.9.1", "§6.9.2", "§6.9.9")
        assert aux.READERS["raster"] == ("§6.9.2",)
        for coding in ("event_category", "event_category_first", "event_category_second"):
            assert aux.READERS[coding] == ("§6.9.3",)

    def test_a_failure_demotes_its_readers_and_no_other(self) -> None:
        for name, readers in aux.READERS.items():
            got = aux.demotions({name: "fails its hash"})
            assert set(got) == set(readers)
            assert all(r.startswith("§10: ") and "fails its hash" in r for r in got.values())

    def test_two_failures_on_one_test_give_it_both_reasons(self) -> None:
        got = aux.demotions({"egghosts": "cannot be read (X)", "raster": "fails its hash"})
        assert set(got) == {"§6.9.1", "§6.9.2", "§6.9.9"}
        assert "cannot be read" in got["§6.9.2"] and "fails its hash" in got["§6.9.2"]
        assert "fails its hash" not in got["§6.9.1"]

    def test_no_failure_demotes_nothing_and_a_foreign_one_is_refused(self) -> None:
        assert aux.demotions({}) == {}
        with pytest.raises(ValueError):
            aux.demotions({"geonames": "fails its hash"})
