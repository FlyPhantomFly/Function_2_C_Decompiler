"""A branch from one function to a `.L` label that another function defines (splat cut one routine in two; found on goose64). In the fixed layout the build gives such a label its address, which pins it; in the
shifting layout nothing did, so `--layout` was accepted and the build then failed at link time. The audit now calls it a blocker and `shift-prep` fixes it like a jump-table entry: a real label in the function
that has the instruction, and the branch uses it."""

from __future__ import annotations

from shift_fixture import tree

from decompnet.rom import shiftaudit, shiftprep

A = """glabel func_80000460
    /* 1060 80000460 00000000 */  nop
.L80000464:
    /* 1064 80000464 00000000 */  nop
    /* 1068 80000468 03E00008 */  jr         $ra
    /* 106C 8000046C 00000000 */   nop
"""
B = """glabel func_80000470
    /* 1070 80000470 1000FFFB */  b          .L80000464
    /* 1074 80000474 00000000 */   nop
.L80000478:
    /* 1078 80000478 1000FFFE */  b          .L80000478
    /* 107C 8000047C 00000000 */   nop
"""


def make(tmp_path):
    return tree(tmp_path, {"func_80000460": (0x80000460, A), "func_80000470": (0x80000470, B)}, data="")


def test_the_audit_counts_a_branch_into_another_function_and_blocks_on_it(tmp_path):
    report = shiftaudit.audit(make(tmp_path))
    assert report["code"]["cross_function_branches"] == 1  # `b .L80000478` is to its own label: not one
    found = next(f for f in report["findings"] if f["kind"] == "cross-function branch")
    assert (found["value"], found["function"], found["file"], found["line"]) == (0x80000464, "func_80000460", "asm/nonmatchings/main/func_80000470.s", 2)
    assert report["verdict"]["references_ready"] is False and any("another function defines" in b for b in report["verdict"]["blockers"])


def test_prep_gives_the_target_a_real_label_and_the_branch_uses_it_and_the_tree_is_then_ready(tmp_path):
    root = make(tmp_path)
    plan = shiftprep.prepare(root, apply=True)
    assert [(entry["function"], entry["name"]) for entry in plan["labels"]] == [("func_80000460", "jtgt_80000464")]
    a = (root / "asm/nonmatchings/main/func_80000460.s").read_text(encoding="utf-8").splitlines()
    assert a[a.index("jtgt_80000464:") - 1] == ".globl jtgt_80000464" and a[a.index("jtgt_80000464:") + 1].lstrip().startswith("/* 1064 80000464")
    b = (root / "asm/nonmatchings/main/func_80000470.s").read_text(encoding="utf-8")
    assert "b          jtgt_80000464" in b and "b          .L80000478" in b  # only the branch into the other function changed
    after = shiftaudit.audit(root)
    assert after["code"]["cross_function_branches"] == 0 and after["verdict"]["references_ready"] is True


def test_a_branch_and_a_label_in_the_same_file_are_both_edited_in_the_right_places(tmp_path):
    """One file gets both a rewritten branch and an inserted label (it branches to an address inside itself that no label defines, and another function does too): the line numbers must still be right."""
    text = "glabel func_80000460\n    /* 1060 80000460 1000FFFF */  b          .L80000468\n    /* 1064 80000464 00000000 */   nop\n    /* 1068 80000468 00000000 */  nop\n"
    other = "glabel func_80000470\n    /* 1070 80000470 1000FFFB */  b          .L80000468\n    /* 1074 80000474 00000000 */   nop\n"
    root = tree(tmp_path, {"func_80000460": (0x80000460, text), "func_80000470": (0x80000470, other)}, data="")
    shiftprep.prepare(root, apply=True)
    a = (root / "asm/nonmatchings/main/func_80000460.s").read_text(encoding="utf-8")
    assert a.count("jtgt_80000468") == 3 and "b          jtgt_80000468" in a  # the branch, `.globl` and the label
    assert shiftaudit.audit(root)["verdict"]["references_ready"] is True
