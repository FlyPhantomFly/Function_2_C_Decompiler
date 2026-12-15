"""A matched source that defines several functions (the first real `decomp run` with a Claude Code agent produced four in one file) made the exported tree unbuildable: the whole source was written
for the function, its object was bigger than the function's slot, and the linker stopped with "cannot move location counter backwards". Such a function now stays assembly, with the reason listed."""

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


def test_a_matched_source_with_other_functions_in_it_is_exported_as_assembly_and_the_tree_still_builds_identical(tmp_path):
    from decompnet.app.engine import RomNetwork

    home = tmp_path / "home"
    (home / ".decomp").mkdir(parents=True)
    net = RomNetwork(home / ".decomp" / "decomp.db", home)
    slug = net.import_rom((ROOT / "src" / "decompnet" / "app" / "static" / "demo" / "demo-quest-64.z64").read_bytes(), confirmed=True, name="demo-quest-64.z64", log=lambda *_: None)
    with net.store.tx() as db:
        db.execute("UPDATE functions SET status='matched', matched_source=?, best_score=0 WHERE vram=?", (SOURCE, 0x800006A8))
    result = net.export_rom(slug, log=lambda *_: None)
    assert any(name == "func_800006A8" and "func_800006F8" in why for name, why in result["fallback"]), result["fallback"]
    done = subprocess.run([sys.executable, "build.py"], cwd=home / slug / "source", capture_output=True, text=True, timeout=600)
    assert done.returncode == 0 and "identical: " in done.stdout and "(0 of " in done.stdout, done.stdout + done.stderr
