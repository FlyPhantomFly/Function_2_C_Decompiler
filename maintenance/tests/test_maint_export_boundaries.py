"""Exporting a ROM advances splat data boundaries past functions extended by delay-slot recovery.

Import can rescue a trailing branch delay slot so the function runs into the data block splat still starts at the
old boundary; a matched C object then makes the link move its location counter backwards. Export now moves non-code
boundaries past such project functions (top-level and subsegment boundaries, overlays by ROM offset, capped by
`.bss` VRAM), drops boundaries that become empty, skips named symbols strictly inside a function, and updates
`target_path` even when the config has no literal line for it.
"""

from __future__ import annotations

import copy
from types import SimpleNamespace

import yaml

from decompnet.rom import export


def test_aligns_top_level_list_and_dict_segments_by_rom_offset_including_overlays():
    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": []},
        [0x2000, "data"],
        {"name": "ovl1", "type": "code", "start": 0x4000, "vram": 0x80004000, "subsegments": []},
        {"name": "ovl1_data", "type": "data", "start": 0x4100, "vram": 0x80004100},
        {"name": "ovl2", "type": "code", "start": 0x5000, "vram": 0x80004000, "subsegments": []},
        {"name": "ovl2_data", "type": "data", "start": 0x5100, "vram": 0x80004100},
        [0x9000],
    ]}
    spans = [(0x1FF8, 0x2008), (0x50F8, 0x510C)]
    assert export._align_splat_boundaries(cfg, spans, image_size=0xA000) is True
    segs = cfg["segments"]
    assert segs[1] == [0x2008, "data"]
    assert segs[3]["start"] == 0x4100 and segs[3]["vram"] == 0x80004100  # overlay 1's copy shares VRAM
    assert segs[5]["start"] == 0x510C and segs[5]["vram"] == 0x8000410C
    assert segs[6] == [0x9000]


def test_aligns_dict_non_code_segment_and_updates_its_vram():
    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": []},
        {"name": "data", "type": "data", "start": 0x2000, "vram": 0x80002000, "name": "kept"},
    ]}
    assert export._align_splat_boundaries(cfg, [(0x1FFC, 0x2010)], image_size=0x3000)
    data = cfg["segments"][1]
    assert data["start"] == 0x2010 and data["vram"] == 0x80002010 and data["name"] == "kept"


def test_bss_vram_caps_top_level_extension():
    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000,
         "subsegments": [{"start": 0x1800, "type": "bss", "vram": 0x80001800}]},
        {"name": "data", "type": "data", "start": 0x17F8, "vram": 0x800017F8},
    ]}
    # moving data to 0x1804 would put the code end at 0x80001804, beyond bss at 0x80001800
    assert export._align_splat_boundaries(cfg, [(0x17F0, 0x1804)], image_size=0x2000) is False
    assert cfg["segments"][1]["start"] == 0x17F8

    # ending exactly at the bss address is still allowed
    cfg["segments"][1]["start"] = 0x17F4
    cfg["segments"][1]["vram"] = 0x800017F4
    assert export._align_splat_boundaries(cfg, [(0x17EC, 0x1800)], image_size=0x2000) is True
    assert cfg["segments"][1]["start"] == 0x1800
    assert cfg["segments"][1]["vram"] == 0x80001800


def test_drops_top_level_boundaries_that_reach_the_next_limit_or_image_end():
    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": []},
        [0x2000, "data"],
        [0x2004, "data"],
    ]}
    assert export._align_splat_boundaries(cfg, [(0x1FF8, 0x2004)], image_size=0x3000) is True
    assert [s[0] if isinstance(s, list) else s["start"] for s in cfg["segments"]] == [0x1000, 0x2004]

    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": []},
        {"name": "tail", "type": "data", "start": 0x1FF8, "vram": 0x80001FF8},
    ]}
    assert export._align_splat_boundaries(cfg, [(0x1FF0, 0x2000)], image_size=0x2000) is True
    assert len(cfg["segments"]) == 1 and cfg["segments"][0]["type"] == "code"


def test_code_subsegments_advance_strictly_and_non_code_after_code_inclusively():
    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": [
            [0x1000, "c"],
            [0x1100, "c"],
            [0x1200, "data"],
            [0x1300, "c"],
            [0x1400, "data"],
        ]},
    ]}
    spans = [
        (0x10F8, 0x1108),  # crosses the next code subsegment strictly in the middle
        (0x1200, 0x1208),  # starts exactly at the non-code boundary after code: advances inclusively
        (0x1400, 0x1404),  # also exactly at the boundary
    ]
    assert export._align_splat_boundaries(cfg, spans, image_size=0x2000) is True
    subs = cfg["segments"][0]["subsegments"]
    assert [s[0] for s in subs] == [0x1000, 0x1108, 0x1208, 0x1300, 0x1404]
    assert [s[1] for s in subs] == ["c", "c", "data", "c", "data"]


def test_code_subsegment_after_code_does_not_advance_when_span_starts_at_boundary():
    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": [
            [0x1000, "c"],
            [0x1100, "asm"],
        ]},
    ]}
    assert export._align_splat_boundaries(cfg, [(0x1100, 0x1110)], image_size=0x2000) is False
    assert cfg["segments"][0]["subsegments"][1][0] == 0x1100


def test_drops_empty_subsegment_boundaries_and_keeps_subsegment_overlays_with_vram():
    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": [
            [0x1000, "c"],
            [0x1100, "data"],
            [0x1108, "data"],
            [0x1200, "data"],
            {"start": 0x1200, "type": "data", "vram": 0x80001200},
        ]},
    ]}
    assert export._align_splat_boundaries(cfg, [(0x10F8, 0x1108)], image_size=0x2000) is True
    subs = cfg["segments"][0]["subsegments"]
    assert [s[0] if isinstance(s, list) else s["start"] for s in subs] == [0x1000, 0x1108, 0x1200, 0x1200]

    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": [
            [0x1000, "c"],
            [0x1FF8, "data"],
        ]},
    ]}
    assert export._align_splat_boundaries(cfg, [(0x1FF0, 0x2000)], image_size=0x2000) is True
    assert cfg["segments"][0]["subsegments"] == [[0x1000, "c"]]

    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": [
            [0x1000, "c"],
            {"start": 0x1100, "type": "data", "vram": 0x80001100},
        ]},
    ]}
    assert export._align_splat_boundaries(cfg, [(0x10F8, 0x1110)], image_size=0x2000) is True
    sub = cfg["segments"][0]["subsegments"][1]
    assert sub["start"] == 0x1110 and sub["vram"] == 0x80001110


def test_noop_and_overlapping_spans_advance_past_every_covering_span():
    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": []},
        [0x2000, "data"],
    ]}
    before = copy.deepcopy(cfg)
    assert export._align_splat_boundaries(cfg, [(0x2000, 0x2008)], image_size=0x3000) is False
    assert cfg == before
    assert export._align_splat_boundaries(cfg, [], image_size=0x3000) is False

    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": []},
        [0x2000, "data"],
    ]}
    # pos=0x1FF8 is inside both spans; the first move lands inside the second, which must advance again
    assert export._align_splat_boundaries(cfg, [(0x1FF0, 0x2002), (0x2001, 0x2010)], image_size=0x3000)
    assert cfg["segments"][1][0] == 0x2010

    # a span beginning exactly at the boundary does not move a data segment after code
    cfg = {"segments": [
        {"name": "main", "type": "code", "start": 0x1000, "vram": 0x80001000, "subsegments": []},
        [0x2000, "data"],
    ]}
    assert export._align_splat_boundaries(cfg, [(0x2000, 0x2010)], image_size=0x3000) is False
    assert cfg["segments"][1] == [0x2000, "data"]


def test_symbol_lines_omit_named_symbols_strictly_inside_functions_but_keep_boundaries():
    rows = [
        {"name": "func_a", "vram": 0x80001000, "size": 0x20},
        {"name": "func_b", "vram": 0x80002000, "size": 0x10},
        {"name": "empty", "vram": 0x80003000, "size": 0},
    ]
    symbols = [
        SimpleNamespace(name="inner", address=0x80001008),
        SimpleNamespace(name="at_end", address=0x80001020),
        SimpleNamespace(name="at_start", address=0x80001000),
        SimpleNamespace(name="func_80001004", address=0x80001004),
        SimpleNamespace(name="after_empty", address=0x80003004),
        SimpleNamespace(name="outside", address=0x80004000),
    ]

    class FakeStore:
        def all(self, query, *args):
            return rows

    class FakeSymbols:
        by_name = {s.name: s for s in symbols}

    net = SimpleNamespace(store=FakeStore(), symbols=lambda pid: FakeSymbols())
    lines = export._symbol_lines(net, {"id": 1})
    text = "\n".join(lines)
    assert "func_a = 0x80001000; // type:func" in lines
    assert "func_b = 0x80002000; // type:func" in lines
    assert "inner =" not in text
    assert "func_80001004" not in text
    assert "at_start =" not in text  # replaced by the function line
    assert "at_end = 0x80001020;" in lines
    assert "after_empty = 0x80003004;" in lines  # zero-sized function spans nothing
    assert "outside = 0x80004000;" in lines


def test_target_path_rewrite_falls_back_to_yaml_options():
    text = "name: Game\noptions:\n  compiler: KMC\nsegments:\n  - [0x0, header]\n"
    out = export._target_path_yaml(text, "baserom.z64")
    doc = yaml.safe_load(out)
    assert doc["options"]["target_path"] == "baserom.z64"
    assert doc["options"]["compiler"] == "KMC" and doc["segments"] == [[0, "header"]]

    text2 = "name: Game\noptions:\n  target_path: rom.z64\n  compiler: KMC\n"
    out2 = export._target_path_yaml(text2, "baserom.exe")
    assert "target_path: baserom.exe" in out2 and "target_path: rom.z64" not in out2
    assert "compiler: KMC" in out2
