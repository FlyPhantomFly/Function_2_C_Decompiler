"""A batch of functions judged together must not save every function inside each one's source.

`attempt_many` now strips the other definitions before judging a ROM function, and exports strip old multi-function
matches (keeping their attached comments out while leaving pragmas and reccmp markers alone).
"""

from __future__ import annotations

from types import SimpleNamespace

from decompnet.app.engine import RomNetwork
from decompnet.compiler import CompileResult
from decompnet.forks import csource
from decompnet.network import Agent
from decompnet.rom import export as rom_export
from decompnet.rom import export_gba


def test_without_removes_only_named_file_scope_definitions_and_keeps_the_rest():
    src = (
        '#include "x.h"\n'
        "typedef int myint;\n"
        "int helper_proto(int);\n"
        "// attached line comment\n"
        "/* and an attached block\n"
        "   comment */\n"
        "int gone(int x) {\n"
        "    return x + 1;\n"
        "}\n"
        "\n"
        "// separated by a blank line, so not attached\n"
        "int kept(int x) {\n"
        "    return gone(x) + 1;\n"
        "}\n"
        "\n"
        "int other(void) {\n"
        "    int y = 0;\n"
        "    if (y) {\n"
        "        y++;\n"
        "    }\n"
        "    return y;\n"
        "}\n"
    )
    out = csource.without(src, ["gone", "other"])
    assert "int gone(" not in out and "int other(" not in out
    assert "// attached line comment" not in out and "and an attached block" not in out
    assert "typedef int myint;" in out and "int helper_proto(int);" in out
    assert "// separated by a blank line" in out and "int kept(int x)" in out
    assert out.count("int kept(") == 1


def test_without_stops_before_reccmp_markers_pragmas_and_blank_lines():
    src = (
        "#pragma optimize on\n"
        "// kept description above a marker\n"
        "// FUNCTION: 0x80001000\n"
        "// note right above the definition\n"
        "int gone(void) { return 1; }\n"
        "#pragma optimize off\n"
    )
    out = csource.without(src, ["gone"])
    assert "int gone(" not in out
    assert "#pragma optimize on" in out and "#pragma optimize off" in out
    assert "// FUNCTION: 0x80001000" in out and "// kept description above a marker" in out
    assert "note right above the definition" not in out


def test_without_ignores_absent_names_and_calls_inside_bodies():
    src = "int f(void) {\n    while (g() != 0) {\n        h();\n    }\n    return 0;\n}\n"
    assert csource.without(src, ["missing", "g", "h"]) == src


def test_without_removes_multiple_definitions_including_namespaced_and_cpp_methods():
    src = (
        "int a(void) { return 1; }\n"
        "namespace N {\nint b(void) { return 2; }\n}\n"
        "struct C { int m(void); };\n"
        "int C::m(void) { return 3; }\n"
    )
    out = csource.without(src, ["a", "b", "C::m"])
    assert "return 1;" not in out and "return 2;" not in out and "return 3;" not in out
    assert "struct C { int m(void); };" in out


def test_attempt_many_strips_the_other_definitions_before_each_rom_attempt(tmp_path):
    net = RomNetwork(tmp_path / "db.sqlite", tmp_path)
    seen = {}

    def fake_attempt(agent, function, source, project=None):
        seen[function] = source
        return {"text": "ok", "matched": function == "a"}

    net.attempt = fake_attempt
    src = (
        "int a(void) {\n    return 1;\n}\n"
        "int b(void) {\n    return 2;\n}\n"
    )
    result = net.attempt_many(Agent(1, "agent", None), ["a", "b"], src)
    assert "1 of 2 matched" in result
    assert "int a(" in seen["a"] and "int b(" not in seen["a"]
    assert "int b(" in seen["b"] and "int a(" not in seen["b"]


def test_strip_extra_functions_recompiles_only_the_kept_definition(monkeypatch):
    src = "int keep(void) { return 1; }\nint other(void) { return 2; }\n"
    tree = {b"both": ["keep", "other"], b"one": ["keep"]}
    monkeypatch.setattr(rom_export.elfobj, "list_functions", lambda obj: tree[obj])
    calls = []

    class FakeNet:
        def _compile(self, proj, header, source):
            calls.append(source)
            return CompileResult(True, b"one", "")

    out_source, out_compiled, extras = rom_export._strip_extra_functions(
        FakeNet(), {"id": 1}, "h", "keep", src, CompileResult(True, b"both", ""))
    assert out_source == csource.without(src, ["other"])
    assert "int other(" not in out_source and out_compiled.obj == b"one" and extras == []
    assert len(calls) == 1


def test_strip_extra_functions_reports_remaining_or_failed_extras(monkeypatch):
    src = "int keep(void) { return 1; }\nint other(void) { return 2; }\n"
    monkeypatch.setattr(rom_export.elfobj, "list_functions", lambda obj: ["keep", "other"])

    class FakeNet:
        def _compile(self, proj, header, source):
            return CompileResult(False, None, "boom")

    out_source, out_compiled, extras = rom_export._strip_extra_functions(
        FakeNet(), {"id": 1}, "h", "keep", src, CompileResult(True, b"both", ""))
    assert out_source == src and out_compiled.obj == b"both"
    assert extras == ["other"]

    # the trimmed source compiles but still defines an extra function: still reported
    tree_extra = {b"both": ["keep", "other"], b"trimmed": ["keep", "other"]}
    monkeypatch.setattr(rom_export.elfobj, "list_functions", lambda obj: tree_extra[obj])

    class StillExtraNet:
        def _compile(self, proj, header, source):
            return CompileResult(True, b"trimmed", "")

    out_source, out_compiled, extras = rom_export._strip_extra_functions(
        StillExtraNet(), {"id": 1}, "h", "keep", src, CompileResult(True, b"both", ""))
    assert "int other(" not in out_source and extras == ["other"]


def test_gba_check_c_returns_the_trimmed_source_and_rejects_definitions_left_behind(monkeypatch):
    src = "int keep(void) { return 1; }\nint other(void) { return 2; }\n"
    tree = {b"both": ["keep", "other"], b"one": ["keep"], b"still": ["keep", "other"]}
    monkeypatch.setattr(rom_export.elfobj, "list_functions", lambda obj: tree[obj])
    monkeypatch.setattr(export_gba.match_arm, "link", lambda *a, **k: SimpleNamespace(exact=True, placements={}))

    class FakeNet:
        def __init__(self, targets):
            self.targets = targets
            self.compiled = []

        def _context(self, project_id, unit=""):
            return {"header": "/* h */"}

        def _effective_unit(self, row, units):
            return ""

        def _compile(self, proj, header, source):
            self.compiled.append(source)
            return CompileResult(True, self.targets.pop(0), "")

        def symbols(self, project_id):
            return None

        def reader(self, proj):
            return None

    row = {"name": "keep", "vram": 0x08000000, "target": b"\x00\x00", "matched_source": src}
    f = {}
    net = FakeNet([b"both", b"one"])
    source, why = export_gba._check_c(net, {"id": 1}, row, True, set(), f)
    assert why is None and source == csource.without(src, ["other"])
    assert "int other(" not in source and len(net.compiled) == 2
    assert f["own"] == {}

    net = FakeNet([b"both", b"still"])
    source, why = export_gba._check_c(net, {"id": 1}, row, True, set(), {})
    assert source is None and why == "defines other functions too"
