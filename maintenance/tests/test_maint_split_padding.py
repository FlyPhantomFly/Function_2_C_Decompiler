"""Splitting a function resets the head's stale best attempt and retires pure alignment-padding halves.

A split changes the head's extent, so its old best source no longer describes it. A half trimmed down to
alignment padding (MIPS nop words, or GBA Thumb/ARM nops / zero fill) is not something to match: it is marked
'asm' with a reason, its claim is dropped, and the reply points at the half worth continuing with.
"""

from __future__ import annotations

import json
import time

from decompnet.app.engine import RomNetwork
from decompnet.network import Agent
from decompnet.rom import gba, split

NOP = 0x00000000
ADDIU_SP = 0x27BDFFE0
JR_RA = 0x03E00008
PADDING_REASON = "alignment padding (all nops)"


def _rom_net(tmp_path, platform: str = "n64", big_endian: bool = True):
    net = RomNetwork(tmp_path / "decomp.db", tmp_path)
    cfg = {"kind": "rom", "platform": platform, "big_endian": big_endian, "gp": 0}
    with net.store.tx() as db:
        pid = db.execute("INSERT INTO projects(slug,name,description,arch,big_endian,root,config) "
                         "VALUES(?,?,?,?,?,?,?)",
                         ("game", "Game", "", "mips", int(big_endian), str(tmp_path), json.dumps(cfg))).lastrowid
    return net, pid


def _mips_text(name: str, vram: int, words: list[int]) -> str:
    lines = [f"glabel {name}"]
    for i, word in enumerate(words):
        lines.append(f"/* {i * 4:X} {vram + i * 4:08X} {word:08X} */  instr {i}")
    lines.append(f"endlabel {name}")
    return "\n".join(lines)


def _add_fn(net, pid, name, vram, target, asm, n_insns, *, meta=None, best_source=None):
    with net.store.tx() as db:
        fid = db.execute(
            "INSERT INTO functions(project_id,name,size,n_insns,target,relocs,asm,seed,unit,vram,rom_offset,status,"
            "best_score,best_source,best_agent_id,meta) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, name, len(target), n_insns, target, "[]", asm, "draft", "rom", vram, 0, "open", 50,
             best_source, 1, meta)).lastrowid
        db.execute("INSERT INTO claims(function_id,agent_id,claimed_at,expires_at) VALUES(?,?,?,?)",
                   (fid, 1, 0, time.time() + 3600))
    return fid


def _row(net, name):
    return net.store.one("SELECT * FROM functions WHERE name=?", name)


def test_split_clears_the_stale_best_source_and_agent_on_the_head(tmp_path):
    net, pid = _rom_net(tmp_path)
    vram = 0x80001000
    words = [ADDIU_SP, JR_RA]
    asm = _mips_text("head", vram, words)
    target = b"".join(w.to_bytes(4, "big") for w in words)
    _add_fn(net, pid, "head", vram, target, asm, len(words), best_source="void head(void) { return; }")
    reply = net.split_function(Agent(1, "a", None), "game", "head", f"0x{vram + 4:08X}", "tail")
    assert reply.startswith("✅ split") and "Continue with head" in reply
    head = _row(net, "head")
    assert head["best_source"] is None and head["best_score"] is None and head["best_agent_id"] is None
    assert head["seed"] is None
    assert _row(net, "tail")["status"] == "open"


def test_a_pure_padding_head_is_retired_and_its_claim_released(tmp_path):
    net, pid = _rom_net(tmp_path)
    vram = 0x80001000
    words = [NOP, NOP, ADDIU_SP, JR_RA]
    asm = _mips_text("head", vram, words)
    target = b"".join(w.to_bytes(4, "big") for w in words)
    fid = _add_fn(net, pid, "head", vram, target, asm, len(words))
    assert net.store.one("SELECT 1 AS x FROM claims WHERE function_id=?", fid)
    reply = net.split_function(Agent(1, "a", None), "game", "head", f"0x{vram + 8:08X}", "tail")
    head = _row(net, "head")
    assert head["status"] == "asm" and json.loads(head["meta"])["asm_code"] == PADDING_REASON
    assert net.store.one("SELECT 1 AS x FROM claims WHERE function_id=?", fid) is None
    assert "alignment padding" in reply and "pick up tail" in reply and "Continue with head" not in reply
    assert _row(net, "tail")["status"] == "open"


def test_a_pure_padding_tail_is_retired_and_the_reply_stays_on_the_head(tmp_path):
    net, pid = _rom_net(tmp_path)
    vram = 0x80001000
    words = [ADDIU_SP, NOP]
    asm = _mips_text("head", vram, words)
    target = b"".join(w.to_bytes(4, "big") for w in words)
    _add_fn(net, pid, "head", vram, target, asm, len(words))
    reply = net.split_function(Agent(1, "a", None), "game", "head", f"0x{vram + 4:08X}", "tail")
    tail = _row(net, "tail")
    assert tail["status"] == "asm" and json.loads(tail["meta"])["asm_code"] == PADDING_REASON
    assert "tail was only alignment padding" in reply and "pick up head" in reply


def test_a_padding_tail_that_is_the_heads_delay_slot_is_not_retired(tmp_path):
    net, pid = _rom_net(tmp_path)
    vram = 0x80001000
    words = [JR_RA, NOP]
    asm = _mips_text("head", vram, words)
    target = b"".join(w.to_bytes(4, "big") for w in words)
    _add_fn(net, pid, "head", vram, target, asm, len(words))
    reply = net.split_function(Agent(1, "a", None), "game", "head", f"0x{vram + 4:08X}", "tail")
    tail = _row(net, "tail")
    assert tail["status"] == "open" and tail["meta"] is None
    assert "Continue with head" in reply
    assert split.ends_in_delay_branch(JR_RA.to_bytes(4, "big"), True)
    assert split.ends_in_delay_branch(JR_RA.to_bytes(4, "little"), False)
    assert not split.ends_in_delay_branch(ADDIU_SP.to_bytes(4, "big"), True)


def test_both_halves_padding_are_retired_with_nothing_to_continue(tmp_path):
    net, pid = _rom_net(tmp_path)
    vram = 0x80001000
    words = [NOP, NOP]
    asm = _mips_text("head", vram, words)
    target = b"".join(w.to_bytes(4, "big") for w in words)
    _add_fn(net, pid, "head", vram, target, asm, len(words))
    reply = net.split_function(Agent(1, "a", None), "game", "head", f"0x{vram + 4:08X}", "tail")
    assert _row(net, "head")["status"] == "asm" and _row(net, "tail")["status"] == "asm"
    assert "Both halves" in reply and "nothing left to continue with" in reply


def test_gba_thumb_padding_head_is_retired(tmp_path):
    net, pid = _rom_net(tmp_path, platform="gba", big_endian=False)
    vram = 0x08001000
    target = bytes.fromhex("c046c04600b500bd")  # nop; nop | push {lr}; pop {pc}
    asm = "\tthumb_func_start fn\n_08001004:\n\tpush {lr}\n\tpop {pc}\n"
    fid = _add_fn(net, pid, "fn", vram, target, asm, 4, meta=json.dumps({"keep": True}))
    reply = net.split_function(Agent(1, "a", None), "game", "fn", f"0x{vram + 4:08X}", "tail")
    head = _row(net, "fn")
    assert head["status"] == "asm" and head["best_source"] is None
    meta = json.loads(head["meta"])
    assert meta["asm_code"] == PADDING_REASON and meta["keep"] is True
    assert net.store.one("SELECT 1 AS x FROM claims WHERE function_id=?", fid) is None
    assert "pick up tail" in reply and _row(net, "tail")["status"] == "open"


def test_gba_arm_nop_padding_uses_the_arm_reader(tmp_path):
    net, pid = _rom_net(tmp_path, platform="gba", big_endian=False)
    vram = 0x08001000
    target = bytes.fromhex("0000a0e11eff2fe1")  # mov r0, r0 | bx lr
    asm = "\tarm_func_start fn\n_08001004:\n\tbx lr\n"
    _add_fn(net, pid, "fn", vram, target, asm, 2)
    reply = net.split_function(Agent(1, "a", None), "game", "fn", f"0x{vram + 4:08X}", "tail")
    head = _row(net, "fn")
    assert head["status"] == "asm" and json.loads(head["meta"])["asm_code"] == PADDING_REASON
    assert "alignment padding" in reply and "pick up tail" in reply
    arm_nop = bytes.fromhex("0000a0e1")
    assert gba.is_padding(arm_nop, thumb=False) and not gba.is_padding(arm_nop, thumb=True)
    assert gba.is_padding(bytes.fromhex("c046"), thumb=True) and not gba.is_padding(bytes.fromhex("c046"), thumb=False)
    assert gba.is_padding(bytes.fromhex("00000000"), thumb=True)
    assert not gba.is_padding(b"", thumb=True)
