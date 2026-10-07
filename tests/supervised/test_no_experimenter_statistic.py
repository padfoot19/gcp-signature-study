"""§6.5: "No experimenter-conditioned statistic is computed."

Test E was removed from the protocol on 2026-06-01, and its code on 2026-08-05, after it had
survived the amendment as importable dead code computing the removed statistic. Nothing tested
either fact. An experimenter-conditioned statistic needs two things: code that computes one, and an
experimenter on the event record to condition on. These pin that neither exists, so adding either
fails here and has to be argued against §6.5 (registry: ``s1-test-e-removed``).
"""

from __future__ import annotations

import dataclasses
import importlib.util

import gcpsig.supervised
from gcpsig.acquisition.registry import EventRecord

#: Names a field recording who selected or contributed an event would plausibly carry.
_SELECTOR_WORDS = ("experimenter", "proposer", "selector", "contributor", "registrant", "nelson")


def test_test_e_is_gone_from_the_package() -> None:
    assert importlib.util.find_spec("gcpsig.supervised.test_e") is None
    assert not hasattr(gcpsig.supervised, "run_test_e")
    assert not any("test_e" in name.lower() for name in gcpsig.supervised.__all__)


def test_the_event_record_names_no_selector() -> None:
    fields = [f.name.lower() for f in dataclasses.fields(EventRecord)]
    assert fields, "EventRecord has no dataclass fields: the check would pass vacuously"
    assert not [f for f in fields if any(word in f for word in _SELECTOR_WORDS)]
