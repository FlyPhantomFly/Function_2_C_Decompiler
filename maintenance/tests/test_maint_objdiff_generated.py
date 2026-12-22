"""Compiler-made symbols (Visual C++ exception handling, static locals, jump-table labels) are not renames.

A function with exception handling or a static local gets symbols the compiler names after the function
(__ehhandler$..., __unwindfunclet$..., $L278, $LN4, $L0040101B, ...). objdiff accepts a relocation to a generated
symbol where the original has a stub, but reporting it as a rename would tell agents to rename a handler they
cannot name. The real renames around them must still be reported.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from decompnet.forks import objdiff

GENERATED = [
    "@123",
    "$LC0",
    "$L278",
    "$T12",
    "$LN4",
    "$L0040101B",
    "__ehhandler$?func_00401000@@YAXXZ",
    "__unwindfunclet$?func_00401000@@YAXXZ$0",
    "__ehfuncinfo$?func_00401000@@YAXXZ",
    "__catch$0",
    "__tryblocktable$?func_00401000@@YAXXZ",
    "__unwindtable$?func_00401000@@YAXXZ",
    "_$E1",
    "...sth",
    "@stringBase0",
    ".L123",
]

ORDINARY = [
    "func_00401000",
    "lbl_802C2BD0",
    "?func_00401000@@YAXXZ",
    "F",
    "$Lfoo",
    "__ehhandler",
]


@pytest.mark.parametrize("name", GENERATED)
def test_generated_symbol_names_are_recognized(name):
    assert objdiff._GENERATED.match(name)


@pytest.mark.parametrize("name", ORDINARY)
def test_ordinary_symbol_names_are_not_taken_for_generated(name):
    assert not objdiff._GENERATED.match(name)


def _side(name, reloc_targets):
    """An object whose function calls the symbols named in `reloc_targets`, in order."""
    syms = [{"name": name}]
    insns = []
    for target in reloc_targets:
        syms.append({"name": target})
        insns.append({"instruction": {"formatted": "bl target", "size": 4,
                                      "relocation": {"target_symbol": len(syms) - 1}}})
    syms[0].update({"kind": "SYMBOL_FUNCTION", "size": str(4 * len(insns)), "match_percent": 100.0,
                    "instructions": insns})
    return {"symbols": syms}


def _diff(monkeypatch, tmp_path, left, right):
    monkeypatch.setattr(objdiff, "_run", lambda *args, **kwargs: json.dumps({"left": left, "right": right}))
    return objdiff.diff(None, None, "demo_function", cwd=Path(tmp_path))


def test_a_generated_relocation_name_is_not_reported_as_a_rename(monkeypatch, tmp_path):
    result = _diff(monkeypatch, tmp_path, _side("demo_function", ["$L278"]),
                   _side("demo_function", ["func_006450E8"]))
    assert result.renamed == []


def test_an_eh_handler_name_is_not_reported_as_a_rename(monkeypatch, tmp_path):
    result = _diff(monkeypatch, tmp_path,
                   _side("demo_function", ["__ehhandler$?func_00401000@@YAXXZ"]),
                   _side("demo_function", ["func_00401000"]))
    assert result.renamed == []


def test_real_renames_are_still_reported_alongside_generated_ones(monkeypatch, tmp_path):
    result = _diff(monkeypatch, tmp_path,
                   _side("demo_function", ["$LN4", "lbl_80001000"]),
                   _side("demo_function", ["func_00401000", "lbl_80002000"]))
    assert result.renamed == [("lbl_80001000", "lbl_80002000")]
