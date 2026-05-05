"""Shared pytest fixtures for the gcpsig test suite."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    """Absolute path to the committed test-fixtures directory."""
    return Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def sample_day_csv(fixtures_dir: Path) -> Path:
    """Path to the committed 1998-08-21 GCP daily CSV fixture."""
    return fixtures_dir / "basketdata-1998-08-21.csv"
