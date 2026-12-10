"""The file-reading pin (``tests/conftest.py``, ``iisignature_only``) has power.

Amendment 2026-12-10 (sixth entry): every run that reads trial values from a file computes the §5.1
feature through iisignature. The test modules of those runs take the module-scoped fixture
``iisignature_only``, which makes the polynomial form's one way into its arithmetic,
``polynomial_feature._monomial_means``, raise. A pin that refused nothing would leave every one of
those modules green whatever their runs computed (``docs/testing_instructions.md`` §2.1), so this
module takes the pin too and shows, through the bridges a harness calls
(:func:`~gcpsig.paths.polynomial_feature.stack_features`,
:func:`~gcpsig.paths.polynomial_feature.series_features`,
:func:`~gcpsig.paths.polynomial_feature.window_feature_in`), that the polynomial form is refused
and iisignature is not.

**Oracle.** The pin's contract, stated by the fixture: the polynomial form raises
``PolynomialFormReachedError``; iisignature returns the feature
:func:`~gcpsig.paths.features.stack_window_features` gives, to the byte.
"""

from __future__ import annotations

import numpy as np
import pytest

from gcpsig.controls.runners.power_sweep import _windows_from_trial_sums
from gcpsig.paths.features import stack_window_features
from gcpsig.paths.polynomial_feature import (
    FEATURE_FORM_IISIGNATURE,
    FEATURE_FORM_POLYNOMIAL,
    series_features,
    stack_features,
    window_feature_in,
)
from tests.conftest import PolynomialFormReachedError, PolynomialPin

pytestmark = pytest.mark.usefixtures("iisignature_only")


def _windows() -> list:  # type: ignore[type-arg]
    sums = np.random.default_rng(7).binomial(200, 0.5, (60, 3, 4)).astype(np.float32)
    return list(_windows_from_trial_sums(sums))


def test_the_polynomial_form_is_refused_through_every_bridge() -> None:
    windows = _windows()
    with pytest.raises(PolynomialFormReachedError):
        stack_features(windows, tau=3, depth=5, form=FEATURE_FORM_POLYNOMIAL)
    with pytest.raises(PolynomialFormReachedError):
        window_feature_in(windows[0], tau=3, depth=5, form=FEATURE_FORM_POLYNOMIAL)
    net = np.stack([w.network_z_series() for w in windows])
    with pytest.raises(PolynomialFormReachedError):
        series_features(net, tau=3, depth=5, form=FEATURE_FORM_POLYNOMIAL)


def test_iisignature_is_not_refused_and_is_the_production_feature() -> None:
    windows = _windows()
    got = stack_features(windows, tau=3, depth=5, form=FEATURE_FORM_IISIGNATURE)
    assert got.tobytes() == stack_window_features(windows, tau=3, depth=5).tobytes()


def test_a_polynomial_request_at_another_scale_goes_through_iisignature() -> None:
    """Asked for at τ_s ≠ 3 the form is iisignature (amendment: "any other τ_s"), so not refused."""
    windows = _windows()
    got = stack_features(windows, tau=5, depth=4, form=FEATURE_FORM_POLYNOMIAL)
    assert got.tobytes() == stack_window_features(windows, tau=5, depth=4).tobytes()


def test_a_suspension_computes_the_form_and_the_pin_holds_again_after_it(
    iisignature_only: PolynomialPin,
) -> None:
    """A module whose run is pinned builds the gate's in-memory inputs with the pin suspended
    (``PolynomialPin.suspended``). Inside the block the polynomial form computes, and agrees with
    iisignature to 1e-11 of the feature's largest entry (the bridges' tests hold it term by term,
    ``tests/paths/test_polynomial_feature_bridges.py``); after it, even when the block raised, the
    form is refused again."""
    windows = _windows()
    exact = stack_features(windows, tau=3, depth=5, form=FEATURE_FORM_IISIGNATURE)
    with iisignature_only.suspended():
        got = stack_features(windows, tau=3, depth=5, form=FEATURE_FORM_POLYNOMIAL)
    assert got.shape == exact.shape
    assert np.max(np.abs(got - exact)) <= 1e-11 * np.max(np.abs(exact))
    with pytest.raises(PolynomialFormReachedError):
        stack_features(windows, tau=3, depth=5, form=FEATURE_FORM_POLYNOMIAL)
    with pytest.raises(KeyError), iisignature_only.suspended():
        raise KeyError("a build that failed")
    with pytest.raises(PolynomialFormReachedError):
        stack_features(windows, tau=3, depth=5, form=FEATURE_FORM_POLYNOMIAL)
