"""`lui $reg, 0x8000` is an address only when its low half is added: libultra's cache loops use it as the constant 0x80000000 (found on goose64, where 5 of them blocked the layout for no reason)."""

from __future__ import annotations

import pytest
from shift_fixture import tree

from decompnet.rom import shiftaudit


def code(tmp_path, body):
    text = "glabel func_80000460\n" + "".join(f"    /* {i:X} {0x80000460 + 4 * i:08X} 0 */  {line}\n" for i, line in enumerate(body))
    return shiftaudit.audit(tree(tmp_path, {"func_80000460": (0x80000460, text)}, data=""))["code"]


@pytest.mark.parametrize("body", [
    ["lui        $t0, 0x8000", "addu       $t1, $t0, $t3", "cache      0x00, 0x0($t0)"],  # a cache loop
    ["lui        $v0, 0x8000", "or         $a1, $a1, $v0", "sltiu      $v0, $a1, 0x84"],  # or-ed in as a flag
])
def test_the_start_of_kseg0_used_as_a_plain_value_is_not_an_address(tmp_path, body):
    c = code(tmp_path, body)
    assert (c["hardcoded_hi"], c["base_constants"]) == (0, 1)


@pytest.mark.parametrize("body", [
    ["lui        $t0, 0x8000", "addiu      $t0, $t0, 0x1234"],  # the low half is added: an address
    ["lui        $t0, 0x8000", "lw         $a0, 0x1234($t0)"],
    ["lui        $t0, 0x8001", "addu       $t1, $t0, $t3"],  # any other top half is still an address
])
def test_a_lui_whose_low_half_is_added_or_whose_top_half_is_not_0x8000_is_still_pinned(tmp_path, body):
    c = code(tmp_path, body)
    assert (c["hardcoded_hi"], c["base_constants"]) == (1, 0)


def test_overwriting_the_register_ends_the_search(tmp_path):
    c = code(tmp_path, ["lui        $t0, 0x8000", "addiu      $t0, $zero, 5", "lw         $a0, 0x1234($t0)"])
    assert (c["hardcoded_hi"], c["base_constants"]) == (0, 1)
