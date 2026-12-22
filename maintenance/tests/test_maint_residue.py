"""A diff says what still differs once registers, stack slots and order are set aside.

Near misses often show many rows that only differ by register assignment or instruction order, hiding the real
missing or changed instruction past the 60-row cut. The summary's second line names the target-only and yours-only
instructions that remain, or says the difference is only registers/order (which wants a different fix than missing
code).
"""

from __future__ import annotations

import pytest

from decompnet import scoring


def test_a_diff_summary_names_what_differs_beyond_registers_and_order():
    rows = [("r", f"mov eax, [ecx+{4 * i}]", f"mov edx, [ecx+{4 * i}]") for i in range(80)]
    rows += [
        ("|", "movaps xmm1, xmm2", "mov edi, edi"),
        ("<", "nop", ""),  # padding follows from the code before it
        ("i", "movss xmm0, [_D_00412340]", "movss xmm0, [?g_scale@@3MA]   ; target's D_00412340 = 0.5f"),
        ("i", "mov eax, [esp+0x18]", "mov eax, [esp+0x1c]"),
        ("|", "jne 0x10d0", "jne 0x10e4"),
    ]
    text = scoring.render_rows(rows)
    lines = text.splitlines()
    assert lines[0].startswith("80 regalloc, 2 different, 2 operand, 1 missing")
    assert lines[1].startswith("Beyond registers and order: the target has `movaps xmm1, xmm2`; yours has `mov edi, edi`.")
    assert "more rows not shown" in text
    assert "movaps" not in "\n".join(lines[2:])  # the real difference was past the cut; the summary shows it


def test_a_diff_of_only_register_slot_name_and_order_differences_says_so():
    rows = [
        ("r", "lw $v0, 0x54($sp)", "lw $v1, 0x58($sp)"),
        ("o", "addu $a0, $a0, $v0", "move $s0, $a0"),
        ("o", "move $s0, $a0", "addu $a0, $a0, $v0"),
        ("i", "lwz r3, 0x10(r1)", "lwz r4, 0x14(r1)"),
    ]
    assert scoring.residue(rows) == ([], [])
    assert "instructions match the target's" in scoring.render_rows(rows)
    assert scoring.residue([("i", "sub esp, 0xc", "sub esp, 0x10")]) == (["sub esp, 0xc"], ["sub esp, 0x10"])
    assert scoring.residue_line([(" ", "ret", "ret")]) == ""
    assert scoring.shape("call ?Foo@@YAXXZ") == scoring.shape("call _func_00011130@8") == "call S"
    assert scoring.shape("mov ecx, ?g_state@@3UState@@A+0x1946") == scoring.shape("mov edx, _D_0073BACA")


@pytest.mark.parametrize("cs_arch,cs_modes,target,yours,same", [
    # x86: a prefix doesn't hide the opcode after it
    ("X86", ["32"], "f00108", "f02908", False),  # lock add vs lock sub
    ("X86", ["32"], "f3a5", "f3a4", False),  # rep movsd vs rep movsb
    ("X86", ["32"], "f2f00108", "f2f02908", False),  # xacquire lock add vs xacquire lock sub
    # x86: an index's scale in a stack slot is an element's size, not the frame's layout
    ("X86", ["32"], "8b448c18", "8b44cc18", False),  # [esp + ecx*4 + 0x18] vs [esp + ecx*8 + 0x18]
    ("X86", ["32"], "8b448c18", "8b548c1c", True),  # another register and slot: the same
    # ARM/ARM64: shifts and extends stay, frame offsets don't
    ("ARM", ["ARM"], "02019de7", "82019de7", False),  # [sp, r2, lsl #2] vs lsl #3
    ("ARM", ["ARM"], "02019de7", "42019de7", False),  # lsl #2 vs asr #2
    ("ARM64", ["ARM"], "e05b61b8", "e0db61b8", False),  # uxtw #2 vs sxtw #2
    ("ARM", ["ARM"], "010cc1e3", "020cc1e3", False),  # bic r0, r1, #0x100 vs #0x200: a mask, not a branch target
    ("ARM", ["ARM"], "010cc103", "020cc103", False),  # biceq likewise
    ("ARM64", ["ARM"], "007d20d4", "207d20d4", False),  # brk #0x3e8 vs #0x3e9
    # a branch's target (ARM's carries a #) moves with the code before it
    ("ARM", ["ARM"], "400000ea", "410000ea", True),  # b #0x1108 vs b #0x110c
    ("ARM", ["ARM"], "4000000a", "4100000a", True),  # beq
    ("ARM64", ["ARM"], "40000014", "41000014", True),  # b #0x1100 vs b #0x1104
    ("ARM64", ["ARM"], "00081836", "20081836", True),  # tbz w0, #3, #0x1100 vs #0x1104
    ("ARM64", ["ARM"], "000800b4", "200800b4", True),  # cbz x0
    ("ARM", ["ARM"], "10009de5", "14109de5", True),  # ldr r0, [sp, #0x10] vs r1, [sp, #0x14]
    # MIPS and PowerPC: another load size differs, another slot doesn't
    ("MIPS", ["MIPS32", "BIG_ENDIAN"], "8fa20054", "87a20054", False),
    ("MIPS", ["MIPS32", "BIG_ENDIAN"], "8fa20054", "8fa30058", True),
    ("PPC", ["32", "BIG_ENDIAN"], "80610010", "a0610010", False),
    ("PPC", ["32", "BIG_ENDIAN"], "80610010", "80810014", True),
])
def test_the_residue_reads_real_instructions_of_each_arch(cs_arch, cs_modes, target, yours, same):
    import capstone

    mode = sum(getattr(capstone, f"CS_MODE_{m}") for m in cs_modes)
    md = capstone.Cs(getattr(capstone, f"CS_ARCH_{cs_arch}"), mode)
    t, y = (next(md.disasm(bytes.fromhex(code), 0x1000)) for code in (target, yours))
    rows = [("|", f"{t.mnemonic} {t.op_str}", f"{y.mnemonic} {y.op_str}")]
    residue = scoring.residue(rows)
    assert (residue == ([], [])) is same, rows
