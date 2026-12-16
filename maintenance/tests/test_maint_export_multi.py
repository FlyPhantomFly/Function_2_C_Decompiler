"""A matched source that defines several functions (the first real `decomp run` with a Claude Code agent produced four in one file) made the exported tree unbuildable: the whole source was written
for the function, its object was bigger than the function's slot, and the linker stopped with "cannot move location counter backwards". Such a function is now exported with only its own definition (the others are dropped from its file); if that doesn't compile or match it stays assembly, with the reason listed."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "maintenance" / "tools"))
import eval_agent  # noqa: E402

pytestmark = pytest.mark.skipif(bool(eval_agent.problem()), reason=eval_agent.problem() or "")

SOURCE = """extern void *func_80000630(s32);
extern void func_80000674(void *, s32, s32);
void func_800006F8(void) {
}

void *func_800006A8(s32 a, s32 b) {
    s32 sz = a * b;
    void *p = func_80000630(sz);
    if (p) func_80000674(p, 0, sz);
    return p;
}
"""


def test_a_matched_source_with_other_functions_in_it_is_exported_as_c_alone_and_the_tree_still_builds_identical(tmp_path):
    from decompnet.app.engine import RomNetwork

    home = tmp_path / "home"
    (home / ".decomp").mkdir(parents=True)
    net = RomNetwork(home / ".decomp" / "decomp.db", home)
    slug = net.import_rom((ROOT / "src" / "decompnet" / "app" / "static" / "demo" / "demo-quest-64.z64").read_bytes(), confirmed=True, name="demo-quest-64.z64", log=lambda *_: None)
    with net.store.tx() as db:
        db.execute("UPDATE functions SET status='matched', matched_source=?, best_score=0 WHERE vram=?", (SOURCE, 0x800006A8))
    result = net.export_rom(slug, log=lambda *_: None)
    assert not [name for name, _ in result["fallback"] if name == "func_800006A8"], result["fallback"]
    written = (home / slug / "source" / "src").glob("**/func_800006A8.c")
    text = next(written).read_text(encoding="utf-8")
    assert "func_800006A8(s32 a, s32 b)" in text and "func_800006F8(void)" not in text, text
    done = subprocess.run([sys.executable, "build.py"], cwd=home / slug / "source", capture_output=True, text=True, timeout=600)
    assert done.returncode == 0 and "identical: " in done.stdout and "(1 of " in done.stdout, done.stdout + done.stderr


def test_only_function_keeps_everything_but_the_other_definitions():
    from decompnet.rom.export import only_function

    src = '#include "x.h"\nstruct S { int a; };\nstatic int t[2] = {1, 2};\nint a(void) { return "}"; }\nint b(void) { /* } */ return 1; }\nint c(int (*f)(int)) { return f(1); }\n'
    out = only_function(src, "b")
    assert '#include "x.h"' in out and "struct S { int a; };" in out and "static int t[2] = {1, 2};" in out
    assert "int b(void) { /* } */ return 1; }" in out
    assert "int a(void)" not in out and "int c(" not in out
    assert only_function(src, "c").count("return f(1)") == 1 and "int b(" not in only_function(src, "c")
