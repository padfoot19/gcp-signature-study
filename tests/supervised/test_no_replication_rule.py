"""§4.3 and §7.3 since amendment 2026-11-15: no replication set, and no replication rule.

Until then 2015 was held out, and §7.3 let it downgrade a strong rejection on the main set or
reopen a null one. On its 17 events the rule's outcome hardly depended on the truth
(``docs/phase6_diagnostics.md`` 2026-11-14), and the owner folded 2015 into the main set and
removed the rule. A replication rule needs two things: a set to read, and code that moves the main
verdict on what it shows. These pin that neither exists, so adding either fails here and has to be
argued against the amendment (registry: ``s1-replication-rule-removed``).
"""

from __future__ import annotations

import dataclasses
from datetime import date

import gcpsig.supervised
from gcpsig import config
from gcpsig.eventset.sets import SPLIT_SETS
from gcpsig.supervised import combination, outcome
from gcpsig.supervised.outcome import BaseOutcomeResult, OutcomeInputs

#: What a name reading a second sample would plausibly carry.
_REPLICATION_WORDS = ("replic", "holdout", "held_out", "heldout")


def test_the_split_is_two_sets_and_2015_is_the_main_set_s_last_year() -> None:
    """Oracle: §4.3's table, typed here by hand."""
    assert [(name, lo, hi) for name, (lo, hi) in SPLIT_SETS] == [
        ("tuning", date(1998, 8, 1), date(1999, 12, 31)),
        ("main", date(2000, 1, 1), date(2015, 12, 31)),
    ]
    assert config.MAIN_SET == (date(2000, 1, 1), date(2015, 12, 31))
    assert not hasattr(config, "REPLICATION_SET")


def test_no_split_constant_names_a_third_set() -> None:
    sets = sorted(name for name in vars(config) if name.endswith("_SET"))
    assert sets == ["MAIN_SET", "TUNING_SET"]


def test_the_rule_is_gone_from_the_decision_layer() -> None:
    for name in ("final_verdict", "FinalStatus"):
        assert not hasattr(combination, name)
        assert not hasattr(gcpsig.supervised, name)
        assert name not in gcpsig.supervised.__all__


def test_the_outcome_assembly_reads_no_second_sample() -> None:
    """§7.2's verdict on the main set is final: nothing the assembly takes or returns names a
    replication, and no §7.5 text of its own sends a result there on one."""
    for record in (OutcomeInputs, BaseOutcomeResult):
        fields = [f.name.lower() for f in dataclasses.fields(record)]
        assert fields, f"{record.__name__} has no dataclass fields: the check would pass vacuously"
        assert not [f for f in fields if any(word in f for word in _REPLICATION_WORDS)]
    constants = [name for name in vars(outcome) if name.isupper()]
    assert any(name.startswith("SECTION_7_5_") for name in constants), "no §7.5 text to read"
    assert not [name for name in constants if "REPLICATION" in name]


def test_the_phase3_driver_has_no_replication_run() -> None:
    """Its step 10 went with the set (amendment 2026-11-15): no replication run, and no
    headline-only preparation that served it."""
    import inspect

    from gcpsig.supervised.phase3 import driver

    assert not hasattr(driver, "run_replication")
    assert "headline_only" not in inspect.signature(driver.prepare_phase3).parameters
    assert hasattr(driver, "run_phase3"), "the check would pass on a module that lost its run"
