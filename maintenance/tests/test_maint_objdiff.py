"""The per-function judge must not take an extern reference or an empty comparison for a match.

objdiff lists undefined symbols by name too, and it lists every target instruction as unmarked when there is
nothing on the other side to compare with. A function the unit's object only calls has no implementation to judge:
its percentage is unknown (None), never 100%. These tests exercise the JSON reader with synthetic objdiff output,
so they need neither a toolchain nor object files.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from decompnet.forks import objdiff


def _instruction(text="blr", kind=None):
    return {"instruction": {"formatted": text, "size": 4}, **({"diff_kind": kind} if kind else {})}


def _function(**fields):
    return {"name": "demo_function", "kind": "SYMBOL_FUNCTION", "size": "4", "instructions": [_instruction()], **fields}


def _diff(monkeypatch, tmp_path, left, right, symbol="demo_function"):
    left_symbols = left if isinstance(left, list) else [left]
    right_symbols = right if isinstance(right, list) else [right] if right else []
    data = {"left": {"symbols": left_symbols}, "right": {"symbols": right_symbols}}
    monkeypatch.setattr(objdiff, "_run", lambda *args, **kwargs: json.dumps(data))
    return objdiff.diff(None, None, symbol, cwd=Path(tmp_path))


@pytest.mark.parametrize(
    "right",
    [
        {"name": "demo_function", "flags": {"global": True}},
        {"name": "demo_function", "flags": {"global": True}, "match_percent": 100.0},
        {"name": "demo_function", "kind": "SYMBOL_OBJECT", "size": "4"},
        _function(instructions=[]),
        _function(instructions=[], match_percent=100.0),
        None,
    ],
)
def test_an_undefined_or_empty_base_symbol_is_not_a_matched_function(monkeypatch, tmp_path, right):
    """No definition in the base object means nothing was compared, even when every target row looks unmarked."""
    result = _diff(monkeypatch, tmp_path, _function(), right)
    assert result.match_percent is None
    assert not result.matched
    assert result.unit_scores["demo_function"] is None
    assert result.target_size == 4
    assert "blr" in result.target_asm()


def test_an_undefined_base_symbol_does_not_count_as_built_in_unit_scores(monkeypatch, tmp_path):
    result = _diff(monkeypatch, tmp_path, _function(match_percent=100.0),
                   {"name": "demo_function", "flags": {"global": True}}, symbol=None)
    assert result.unit_scores["demo_function"] is None


def test_a_definition_after_an_undefined_copy_is_the_one_compared(monkeypatch, tmp_path):
    extern = {"name": "demo_function", "kind": "SYMBOL_FUNCTION", "flags": {"global": True}}
    defined = _function(match_percent=100.0)
    result = _diff(monkeypatch, tmp_path, _function(match_percent=100.0), [extern, defined])
    assert result.match_percent == 100.0 and result.matched
    assert result.unit_scores["demo_function"] == 100.0


def test_unit_scores_need_a_defined_function_on_the_base_side(monkeypatch, tmp_path):
    left = [
        _function(name="done", match_percent=100.0),
        _function(name="half", match_percent=52.5),
        _function(name="extern_only", match_percent=100.0),
    ]
    right = [
        _function(name="done", match_percent=100.0),
        _function(name="half", match_percent=52.5),
        {"name": "extern_only", "kind": "SYMBOL_FUNCTION", "flags": {"global": True}},
    ]
    result = _diff(monkeypatch, tmp_path, left, right, symbol=None)
    assert result.unit_scores == {"done": 100.0, "half": 52.5, "extern_only": None}


@pytest.mark.parametrize("percent", [100.0, 75.0, 0.0])
def test_a_defined_functions_explicit_match_percentage_is_preserved(monkeypatch, tmp_path, percent):
    result = _diff(monkeypatch, tmp_path, _function(match_percent=percent), _function(match_percent=percent))
    assert result.match_percent == percent
    assert result.matched == (percent == 100.0)
    assert result.unit_scores["demo_function"] == percent


def test_equal_compiled_instructions_can_still_supply_a_missing_percentage(monkeypatch, tmp_path):
    result = _diff(monkeypatch, tmp_path, _function(), _function())
    assert result.match_percent == 100.0 and result.matched


def test_different_instructions_without_a_percentage_do_not_match(monkeypatch, tmp_path):
    result = _diff(monkeypatch, tmp_path,
                   _function(instructions=[_instruction(kind="DIFF_REPLACE")]),
                   _function(instructions=[_instruction("nop", "DIFF_REPLACE")]))
    assert result.match_percent == 0.0 and not result.matched


def test_an_empty_comparison_is_not_a_match(monkeypatch, tmp_path):
    result = _diff(monkeypatch, tmp_path, _function(instructions=[]), _function(instructions=[]))
    assert result.match_percent is None and not result.matched
    assert result.unit_scores.get("demo_function") is None


def test_unpaired_instructions_do_not_supply_a_perfect_match(monkeypatch, tmp_path):
    result = _diff(monkeypatch, tmp_path, _function(instructions=[_instruction(), _instruction()]), _function())
    assert result.match_percent == 0.0 and not result.matched
