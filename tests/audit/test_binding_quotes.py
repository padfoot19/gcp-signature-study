"""Quotations of ``pre_registration.md`` must still be in it (the ``scripts/`` round's chunk 3,
lens 2, C2).

The oracle is the binding text itself: every quoted fragment the registry or a docstring
attributes to it is looked up in it. The power cases draw their genuine passages from the real
document, never from a fixture written in the shape the pattern expects
(``docs/testing_instructions.md`` §2.8).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gcpsig.audit.binding_quotes import (
    ATTRIBUTION_WINDOW,
    PRE_REGISTRATION,
    check,
    normalise,
    quotations,
    registry_quotations,
    source_quotations,
)

_PRE = PRE_REGISTRATION.name


def _real_sentence(pattern: str) -> str:
    """A sentence of the real binding text, located by ``pattern``."""
    match = re.search(pattern + r"[^.]*\.", PRE_REGISTRATION.read_text(encoding="utf-8"))
    assert match, f"the binding text no longer has a sentence matching {pattern!r}"
    return match.group(0)


def test_every_quotation_of_the_pre_registration_is_still_in_it() -> None:
    failures = check(registry_quotations() + source_quotations())
    assert not failures, "\n".join(failures)


def test_the_scan_reaches_the_registry_and_the_docstrings() -> None:
    """158 fragments in the registry and 31 in docstrings on 2026-12-16."""
    registry, source = registry_quotations(), source_quotations()
    assert len(registry) >= 140, len(registry)
    assert len(source) >= 25, len(source)
    assert any(q.where == "src/gcpsig/anomaly/enrichment.py" for q in source)


def test_a_stale_quotation_in_a_registry_or_a_docstring_is_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both readers on files of their own, each holding §2.2's wording before amendment 2026-10-10."""
    stale = f'``docs/{_PRE}`` §2.2 ("shifted rigidly by whole days across the main set")'
    registry = tmp_path / "registry.yaml"
    registry.write_text(f"commitments:\n  - id: case\n    source: '{stale}'\n", encoding="utf-8")
    monkeypatch.setattr("gcpsig.audit.binding_quotes._REPO", tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "module.py").write_text(f"def f():\n    '''{stale}'''\n", encoding="utf-8")
    (in_registry,) = check(registry_quotations(registry))
    (in_source,) = check(source_quotations(tmp_path / "src"))
    assert in_registry.startswith("registry case: ")
    assert in_source.startswith("src/module.py: ")


def test_catches_a_quotation_the_text_does_not_contain() -> None:
    source = f'docs/{_PRE} §5.1 ("every tile is signed twice and the larger one kept")'
    assert len(check(quotations(source, "case", following=False))) == 1


def test_catches_a_superseded_quotation() -> None:
    """Oracle: §2.2 read "by whole days" until amendment 2026-10-10; the registry kept it."""
    source = f'docs/{_PRE} §2.2 ("shifted rigidly by whole days across the main set")'
    assert len(check(quotations(source, "case", following=False))) == 1


def test_an_elision_checks_each_fragment() -> None:
    real = _real_sentence(r"Blinding is enforced").rstrip(".")
    source = f'docs/{_PRE} §3.2 ("{real} ... and every event is scored twice")'
    failures = check(quotations(source, "case", following=False))
    assert len(failures) == 1 and "scored twice" in failures[0]


def test_a_quotation_belongs_to_the_nearer_document() -> None:
    """A References entry quotes the design notes beside the protocol: not the protocol's."""
    doc = (
        '- ``docs/preregistration_design_notes.md`` §11 ("words no binding text contains at all");'
        f" ``docs/{_PRE}`` §5.1."
    )
    assert quotations(doc, "case", following=True, window=ATTRIBUTION_WINDOW) == []


def test_a_block_quote_attributed_after_it_is_read() -> None:
    doc = f'*"words no binding text contains at all"*\n— ``{_PRE}`` §3.2'
    found = quotations(doc, "case", following=True, window=ATTRIBUTION_WINDOW)
    assert len(found) == 1 and len(check(found)) == 1


def test_a_code_literal_does_not_pair_quote_marks() -> None:
    doc = (
        '``kind="stable"`` keeps input order among ties, and ``order="C"`` is the layout'
        f" (``{_PRE}``)."
    )
    assert quotations(doc, "case", following=True, window=ATTRIBUTION_WINDOW) == []


def test_greek_letters_meet_their_latex_spelling() -> None:
    assert normalise("level \u03b1 = 0.05") == normalise(r"level $\alpha=0.05$")


def test_a_gate_quoted_with_its_direction_reversed_is_caught() -> None:
    """Oracle: §6.8 item 3's power gate, quoted in ASCII as the registry quotes it, and the same
    words with the comparison turned. Letters-and-digits matching read both as the gate (lens 7,
    V2)."""
    held = f'docs/{_PRE} §6.8 ("set-level power >= 0.80 on generator (ii) at the selection")'
    turned = held.replace(">=", "<=")
    assert check(quotations(held, "case", following=False)) == []
    assert len(check(quotations(turned, "case", following=False))) == 1


def test_a_comparison_meets_its_latex_and_ascii_spellings() -> None:
    assert (
        normalise("rho* ≤ rho_w") == normalise("rho* <= rho_w") == normalise(r"$\rho^*\le\rho_w$")
    )
    assert normalise(r"$\rho^*\leq\rho_w$") != normalise(r"$\rho^*\geq\rho_w$")
    assert normalise("share ≲ 0.15") != normalise("share ≳ 0.15")
    assert normalise("p < 0.05") != normalise("p > 0.05")


@pytest.mark.parametrize(
    ("held", "changed"),
    [
        (
            "1.96\u00b7SE(\u03b3\u0302\u2081) and d < \u22121.96\u00b7SE(d)",
            "1.96\u00b7SE(\u03b3\u0302\u2081) and d < 1.96\u00b7SE(d)",
        ),
        (
            "DECAYING** if \u03b3\u0302\u2081 > 1.96\u00b7SE(\u03b3\u0302\u2081)",
            "DECAYING** if \u03b3\u0302\u2082 > 1.96\u00b7SE(\u03b3\u0302\u2082)",
        ),
        (
            "at \u03c1\\* = 4.11\u00d710\u207b\u2074 over 15 replicates",
            "at \u03c1\\* = 4.11\u00d710\u207b\u2076 over 15 replicates",
        ),
    ],
    ids=["sign", "index", "exponent"],
)
def test_a_rule_quoted_with_a_sign_an_index_or_an_exponent_changed_is_caught(
    held: str, changed: str
) -> None:
    """Oracle: §7.8-C2's DECAYING rule and Test C's ρ\\* as the text writes them, and the same
    words with one sign, index or exponent changed, each of which letters-and-digits matching read
    as the text (lens 8, L4). Each quotation must be read, or a short one would pass unread."""
    for quote, failures in ((held, 0), (changed, 1)):
        found = quotations(f'docs/{_PRE} § ("{quote}")', "case", following=False)
        assert len(found) == 1, quote
        assert len(check(found)) == failures, quote


def test_a_wording_quoted_for_its_history_in_single_quotes_is_not_read() -> None:
    source = f"docs/{_PRE} §2.2 (it read 'shifted rigidly by whole days across the main set')"
    assert quotations(source, "case", following=False) == []


def test_a_short_quotation_does_not_pair_with_the_next() -> None:
    """``s1-gcp-scale-anchor-bracket``: "GCP scale" is too short to read, and its closing mark
    paired with the next quotation's opening mark, reading the prose between as a quotation."""
    real = _real_sentence(r"Blinding is enforced").rstrip(".")
    source = (
        f'docs/{_PRE} §6.8.7 (the two anchor quantities and "GCP scale" for injection, as amended'
        f' since); §3.2 ("{real}")'
    )
    found = quotations(source, "case", following=False)
    assert len(found) == 1
    assert check(found) == []


def test_a_quotation_is_read_with_its_code_literals() -> None:
    """§3.2's sentence names a path, quoted as a literal; blanked, it could never match."""
    doc = (
        'the CI-enforced "Modules under ``src/gcpsig/anomaly/`` (Phase 4) have no import path'
        f' that reaches the event registry" (``docs/{_PRE}`` §3.2).'
    )
    found = quotations(doc, "case", following=True, window=ATTRIBUTION_WINDOW)
    assert len(found) == 1
    assert check(found) == []


def test_a_title_before_the_next_reference_is_not_its_quotation() -> None:
    """``mmd/statistic.py``: a paper's title, then a References entry naming the protocol."""
    doc = (
        '- Alden, Horvath, Issa (2025), "Signature Maximum Mean Discrepancy Two-Sample Statistical'
        f' Tests", arXiv:2506.01718, §2.2.\n- ``docs/{_PRE}`` §6.1.'
    )
    assert quotations(doc, "case", following=True, window=ATTRIBUTION_WINDOW) == []
