"""Found by exporting goose64, a real libultra game: three things in the generated linker script that the demo ROM never needed."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_maint_shift_layout import load_template  # noqa: E402

A = "glabel fa\n    /* 1 80000400 0 */  nop\n  .L80000408:\n    /* 2 80000404 0 */  nop\n"
B_ = "glabel fb\n    /* 3 80000500 0 */  b  .L80000408\n    /* 4 80000504 0 */  beqz $v0, .L80000508\n  .L80000508:\n    nop\n"


def module(tmp_path, layout="fixed", segments=None):
    (tmp_path / "t").mkdir(exist_ok=True)
    m = load_template(tmp_path / "t")
    m.ROOT = tmp_path
    (tmp_path / "asm").mkdir(exist_ok=True)
    (tmp_path / "fa.s").write_text(A, encoding="utf-8")
    (tmp_path / "fb.s").write_text(B_, encoding="utf-8")
    (tmp_path / "img.z64").write_bytes(bytes(0x2000))
    m.LAYOUT = layout
    m.B = {"image": "img.z64", "symbols": {}, "segments": segments or [],
           "functions": [{"name": "fa", "asm": "fa.s", "vram": 0x80000400, "rom": None}, {"name": "fb", "asm": "fb.s", "vram": 0x80000500, "rom": None}]}
    return m


def test_a_branch_to_a_label_another_function_defines_gets_an_address_in_the_linker_script(tmp_path):
    script = module(tmp_path).linker_script({}, [])
    assert '".L80000408" = 0x80000408;' in script  # fb branches to it, fa defines it: one object per function, so the label is local to fa's
    assert ".L80000508" not in script  # fb's own label stays its own


def test_a_segment_named_with_digits_only_gets_symbols_the_linker_can_parse(tmp_path):
    """splat names a raw segment after its ROM offset; 0x46880 has no hex letter, so `46880_ROM_START = ...` is a syntax error in ld unless it is quoted."""
    seg = {"name": "46880", "kind": "raw", "start": 0x1000, "end": None, "objects": []}
    script = module(tmp_path, segments=[seg]).linker_script({}, [])
    assert '"46880_ROM_START" = 0x1000;' in script and "\n46880_ROM_START" not in script


def test_a_call_to_an_automatically_named_address_nobody_listed_is_defined_from_its_name():
    from decompnet.rom.export import unlisted_targets

    asm = "    jal  func_84001064\n    j    func_800517B4\n    jal  my_named_thing\n    j    .L80000408\n    jal  func_8400103C\n"
    assert unlisted_targets(asm, {"func_800517B4", "func_8400103C"}) == {"func_84001064": 0x84001064}  # known ones, hand-named ones and labels are left alone
