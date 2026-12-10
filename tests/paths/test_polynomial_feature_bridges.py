"""The synthetic calibrations' bridges to the §5.1 feature in either form.

Amendment 2026-12-10 (sixth entry): every in-memory synthetic calibration computes the feature at
τ_s* = 3 through its exact polynomial form, any other τ_s through iisignature, and every record
states the form and the map's digest. The harnesses reach the feature through three bridges
(:func:`~gcpsig.paths.polynomial_feature.series_features`,
:func:`~gcpsig.paths.polynomial_feature.stack_features`,
:func:`~gcpsig.paths.polynomial_feature.window_feature_in`) and state it through
:func:`~gcpsig.paths.polynomial_feature.feature_form_echo`.

**Oracles.**
- iisignature's branch of each bridge is production's own function
  (:func:`~gcpsig.paths.features.stack_window_features`,
  :func:`~gcpsig.paths.features.window_feature`,
  :func:`~gcpsig.paths.features.subpath_expected_signature`), compared to the byte: the harnesses'
  bytes before the amendment.
- The polynomial branch is checked against iisignature at the term-scale tolerance of
  ``tests/paths/test_polynomial_feature.py`` (1e-11 of each coordinate's term scale,
  ``docs/phase2_diagnostics.md`` 2026-12-10), and its rows against the windows they came from.
- Which form a τ_s gets, and what a record states, are the amendment's text, by hand.
- Which seconds hold a complete sub-path is counted by hand.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.paths.features import (
    NoCompleteSubpathError,
    stack_window_features,
    subpath_expected_signature,
    window_feature,
)
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_FIELDS,
    FEATURE_FORM_IISIGNATURE,
    FEATURE_FORM_POLYNOMIAL,
    POLYNOMIAL_FEATURE_DIGEST,
    complete_rows,
    effective_feature_form,
    feature_form_echo,
    polynomial_features,
    require_feature_form,
    series_features,
    stack_features,
    window_feature_in,
)
from gcpsig.paths.window import Window

#: ``tests/paths/test_polynomial_feature.py``'s tolerance: a coordinate's difference over its
#: term scale (the polynomial form on the steps' magnitudes; every coefficient is non-negative).
TERM_SCALE_TOLERANCE = 1e-11


def _windows(seed: int, seconds: int, n: int, eggs: int = 4) -> list[Window]:
    sums = np.random.default_rng(seed).binomial(200, 0.5, (seconds, n, eggs)).astype(np.float32)
    return list(_windows_from_trial_sums(sums))


def _with_outage(window: Window, start: int, stop: int) -> Window:
    """``window`` with every egg silent on seconds ``[start, stop)``."""
    mask = np.array(window.valid_mask, copy=True)
    mask[start:stop, :] = False
    return Window(
        t_start=window.t_start,
        duration_seconds=window.duration_seconds,
        egg_ids=window.egg_ids,
        trial_sums=window.trial_sums,
        valid_mask=mask,
    )


def _term_scale(windows: list[Window], depth: int) -> np.ndarray:
    return np.vstack(
        [
            polynomial_features(
                np.abs(w.network_z_series())[None],
                tau=3,
                depth=depth,
                reported=w.reported_seconds()[None],
            )
            for w in windows
        ]
    )


def _assert_within_term_scale(got: np.ndarray, reference: np.ndarray, scale: np.ndarray) -> None:
    assert got.shape == reference.shape
    diff = np.abs(got - reference)
    assert np.all(diff <= TERM_SCALE_TOLERANCE * scale), float(
        np.max(diff / np.maximum(scale, 1e-300))
    )


class TestTheForms:
    def test_only_the_two_forms_are_read(self) -> None:
        assert require_feature_form(FEATURE_FORM_POLYNOMIAL) == "polynomial"
        assert require_feature_form(FEATURE_FORM_IISIGNATURE) == "iisignature"
        for bad in ("Polynomial", "", "pysiglib", "exact"):
            with pytest.raises(ValueError):
                require_feature_form(bad)
            with pytest.raises(ValueError):
                effective_feature_form(bad, tau=3)

    @pytest.mark.parametrize(
        ("form", "tau", "effective"),
        [
            ("polynomial", 3, "polynomial"),
            # "A feature at any other τ_s goes through iisignature", the whole window among them.
            ("polynomial", 5, "iisignature"),
            ("polynomial", 15, "iisignature"),
            ("polynomial", None, "iisignature"),
            ("iisignature", 3, "iisignature"),
            ("iisignature", None, "iisignature"),
        ],
    )
    def test_the_polynomial_form_is_tau_3_s_alone(
        self, form: str, tau: int | None, effective: str
    ) -> None:
        assert effective_feature_form(form, tau=tau) == effective

    def test_a_record_states_the_form_it_was_computed_in_and_the_map_s_digest(self) -> None:
        assert feature_form_echo("polynomial", tau=3) == {
            "feature_form": "polynomial",
            "feature_digest": POLYNOMIAL_FEATURE_DIGEST,
        }
        assert feature_form_echo("polynomial", tau=None) == {
            "feature_form": "iisignature",
            "feature_digest": None,
        }
        assert feature_form_echo("iisignature", tau=3) == {
            "feature_form": "iisignature",
            "feature_digest": None,
        }
        assert tuple(feature_form_echo("polynomial", tau=3)) == FEATURE_FORM_FIELDS


class TestCompleteRows:
    @pytest.mark.parametrize(
        ("flags", "complete"),
        [
            # Sub-paths are seconds 0-2 and 3-5; second 6 begins none.
            ([1, 1, 1, 0, 0, 0, 0], True),
            ([0, 0, 0, 1, 1, 1, 0], True),
            ([1, 1, 0, 1, 1, 0, 1], False),
            ([0, 1, 1, 1, 0, 0, 1], False),
            ([0, 0, 0, 0, 1, 1, 1], False),
            ([1, 1, 1, 1, 1, 1, 1], True),
        ],
    )
    def test_a_row_is_complete_when_some_sub_path_is_reported_throughout(
        self, flags: list[int], complete: bool
    ) -> None:
        assert complete_rows(np.array([flags], dtype=bool)).tolist() == [complete]

    def test_a_row_shorter_than_a_sub_path_holds_none(self) -> None:
        assert complete_rows(np.ones((2, 2), dtype=bool)).tolist() == [False, False]


class TestTheWindowBridge:
    def _mixed(self) -> list[Window]:
        """Windows of two lengths, interleaved, one with an outage: rows must keep their order."""
        short, long_ = _windows(1, 60, 3), _windows(2, 300, 2)
        return [short[0], long_[0], _with_outage(short[1], 6, 40), long_[1], short[2]]

    @pytest.mark.parametrize("depth", [4, 5])
    def test_iisignature_is_production_s_bridge_to_the_byte(self, depth: int) -> None:
        windows = self._mixed()
        got = stack_features(windows, tau=3, depth=depth, form=FEATURE_FORM_IISIGNATURE)
        assert got.tobytes() == stack_window_features(windows, tau=3, depth=depth).tobytes()

    @pytest.mark.parametrize("depth", [4, 5, 6])
    def test_the_polynomial_form_agrees_row_for_row(self, depth: int) -> None:
        windows = self._mixed()
        got = stack_features(windows, tau=3, depth=depth, form=FEATURE_FORM_POLYNOMIAL)
        reference = stack_window_features(windows, tau=3, depth=depth)
        _assert_within_term_scale(got, reference, _term_scale(windows, depth))

    def test_each_row_is_its_own_window_s(self) -> None:
        """A row swapped with another of its length would agree in distribution, not here."""
        windows = self._mixed()
        got = stack_features(windows, tau=3, depth=5, form=FEATURE_FORM_POLYNOMIAL)
        for i, w in enumerate(windows):
            own = window_feature(w, tau=3, depth=5)
            others = [window_feature(v, tau=3, depth=5) for v in windows if v is not w]
            assert np.max(np.abs(got[i] - own)) < 1e-12
            assert all(np.max(np.abs(got[i] - o)) > 1e-6 for o in others)

    def test_another_scale_goes_through_iisignature(self) -> None:
        windows = self._mixed()
        got = stack_features(windows, tau=5, depth=4, form=FEATURE_FORM_POLYNOMIAL)
        assert got.tobytes() == stack_window_features(windows, tau=5, depth=4).tobytes()

    @pytest.mark.parametrize("form", [FEATURE_FORM_POLYNOMIAL, FEATURE_FORM_IISIGNATURE])
    def test_a_window_with_no_complete_sub_path_is_refused_alike(self, form: str) -> None:
        dead = _with_outage(_windows(3, 60, 1)[0], 0, 60)
        with pytest.raises(NoCompleteSubpathError):
            stack_features([_windows(4, 60, 1)[0], dead], tau=3, depth=5, form=form)

    @pytest.mark.parametrize("form", [FEATURE_FORM_POLYNOMIAL, FEATURE_FORM_IISIGNATURE])
    def test_no_window_is_refused_alike(self, form: str) -> None:
        with pytest.raises(ValueError):
            stack_features([], tau=3, depth=5, form=form)

    def test_a_form_that_is_not_one_is_refused(self) -> None:
        with pytest.raises(ValueError):
            stack_features(self._mixed(), tau=3, depth=5, form="exact")

    def test_one_window(self) -> None:
        w = _with_outage(_windows(5, 300, 1)[0], 100, 130)
        iis = window_feature_in(w, tau=3, depth=5, form=FEATURE_FORM_IISIGNATURE)
        assert iis.tobytes() == window_feature(w, tau=3, depth=5).tobytes()
        got = window_feature_in(w, tau=3, depth=5, form=FEATURE_FORM_POLYNOMIAL)
        _assert_within_term_scale(got[None], iis[None], _term_scale([w], 5))


class TestTheSeriesBridge:
    def _series(self) -> tuple[np.ndarray, np.ndarray]:
        rng = np.random.default_rng(6)
        net = rng.standard_normal((4, 120))
        flags = np.ones(net.shape, dtype=bool)
        flags[1, 10:50] = False
        flags[3, ::7] = False
        return net, flags

    @pytest.mark.parametrize("with_flags", [True, False])
    def test_iisignature_is_production_s_feature_row_by_row(self, with_flags: bool) -> None:
        net, flags = self._series()
        reported: Any = flags if with_flags else None
        got = series_features(net, tau=3, depth=5, form=FEATURE_FORM_IISIGNATURE, reported=reported)
        for r in range(net.shape[0]):
            own = subpath_expected_signature(
                net[r], tau=3, depth=5, reported=None if reported is None else flags[r]
            )
            assert got[r].tobytes() == own.tobytes()

    def test_the_polynomial_form_agrees(self) -> None:
        net, flags = self._series()
        got = series_features(net, tau=3, depth=5, form=FEATURE_FORM_POLYNOMIAL, reported=flags)
        reference = series_features(
            net, tau=3, depth=5, form=FEATURE_FORM_IISIGNATURE, reported=flags
        )
        scale = polynomial_features(np.abs(net), tau=3, depth=5, reported=flags)
        _assert_within_term_scale(got, reference, scale)

    @pytest.mark.parametrize("form", [FEATURE_FORM_POLYNOMIAL, FEATURE_FORM_IISIGNATURE])
    def test_a_series_that_is_not_a_table_is_refused(self, form: str) -> None:
        with pytest.raises(ValueError):
            series_features(np.zeros(30), tau=3, depth=5, form=form)
