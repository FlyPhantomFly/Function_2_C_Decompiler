"""last_diff gives an agent every differing row of its last compile without compiling again.

compile_and_diff shows at most 60 rows and cuts long diffs; the cut line now names last_diff, which serves the
full diff of the agent's own last compile from memory (nothing is recorded). Works for ROM and fork projects.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from decompnet import scoring
from decompnet.app import tools
from decompnet.app.forkengine import ForkEngine
from decompnet.elfobj import FunctionObj
from decompnet.forks.objdiff import FunctionDiff
from decompnet.network import Agent, Network, NetworkError


def _rows(n):
    return [("|", f"add eax, {i}", f"add eax, {i + 1}") for i in range(n)]


def test_a_cut_diff_names_last_diff_and_a_full_diff_does_not():
    rows = _rows(200)
    text = scoring.render_rows(rows)
    assert "more rows not shown: fix these first; last_diff(function) shows every row" in text
    assert "last_diff" not in scoring.render_rows(_rows(5))
    assert "last_diff" not in scoring.render_rows(rows, more_hint=False)


def _network(tmp_path):
    net = Network(tmp_path / "t.db")
    with net.store.tx() as db:
        db.execute("INSERT INTO projects(id,slug,name,description,arch,big_endian,root,config) VALUES(7,'game','Game','','ppc',1,?,?)",
                   (str(tmp_path), json.dumps({"kind": "fork"})))
        db.execute("INSERT INTO functions(id,project_id,name,size,n_insns,status,best_score,best_source,unit,meta,asm) "
                   "VALUES(1,7,'F',40,10,'open',0,'int F(void) {}','u','{\"symbol\": \"_F\"}','')")
    return net


def test_last_diff_gives_every_row_of_the_agents_last_compile_without_recording(tmp_path):
    net = _network(tmp_path)
    a, b = Agent(1, "a", None), Agent(2, "b", None)
    with pytest.raises(NetworkError, match="compile_and_diff first"):
        net.last_diff(a, "F", "game")
    net.keep_diff(a.id, 1, _rows(200))
    text = net.last_diff(a, "F", "game")
    assert "not a new compile" in text and "add eax, 199" in text and "not shown" not in text
    assert "200 rows" in text
    assert net.store.one("SELECT COUNT(*) AS n FROM attempts")["n"] == 0  # nothing recorded
    with pytest.raises(NetworkError, match="compile_and_diff first"):
        net.last_diff(b, "F", "game")  # another agent's compile isn't yours
    with pytest.raises(NetworkError, match="context must be an integer"):
        net.last_diff(a, "F", "game", context="wide")
    assert "add eax, 199" in net.last_diff(a, "F", "game", context=100)  # clamped


def test_tools_expose_last_diff_and_the_handler_uses_the_kept_diff(tmp_path):
    net = _network(tmp_path)
    a = Agent(1, "a", None)
    assert "last_diff" in tools.tool_names(True) and "last_diff" in tools.tool_names(False)
    net.keep_diff(a.id, 1, _rows(200))
    out = tools.HANDLERS["last_diff"](net, a, "game", "F")
    assert "add eax, 199" in out and "not shown" not in out


class _FakeRomNetwork(Network):
    def _compile(self, proj, header, source):
        return SimpleNamespace(ok=True, obj=b"", log="")

    def _evaluate(self, fn, proj, obj):
        return FunctionObj("F", "x86_64", False, bytes([0xCC]) * 100 + b"\xC3"), None, []

    def _target_obj(self, fn, proj):
        return FunctionObj("F", "x86_64", False, bytes([0x90]) * 100 + b"\xC3")


def test_a_rom_compile_keeps_its_diff_for_last_diff(tmp_path):
    net = _FakeRomNetwork(tmp_path / "rom.db")
    token = net.register_agent("a")
    agent = net.authenticate(token)
    with net.store.tx() as db:
        db.execute("INSERT INTO projects(id,slug,name,description,arch,big_endian,root,config) VALUES(1,'game','Game','','x86_64',0,?,?)",
                   (str(tmp_path), "{}"))
        db.execute("INSERT INTO context_versions(project_id,version,header,agent_id,message,created_at) VALUES(1,1,'','','',0)")
        db.execute("INSERT INTO functions(id,project_id,name,size,n_insns,target,relocs,asm,status,unit) "
                   "VALUES(1,1,'F',101,101,?,'[]','','open','')", (bytes([0x90]) * 100 + b"\xC3",))
    res = net.attempt(agent, "F", "int F(void) { return 0; }")
    assert "last_diff(function)" in res["text"] and "more rows not shown" in res["text"]
    full = net.last_diff(agent, "F", "game")
    assert "101 rows" in full and "int3" in full and "more rows not shown" not in full


def test_a_fork_compile_keeps_its_diff_for_last_diff_and_its_cut_line_mentions_it(tmp_path, monkeypatch):
    net = _network(tmp_path)
    eng = ForkEngine(net)
    src = tmp_path / "src"
    src.mkdir()
    (src / "u.c").write_text("int _F(void) { return 0; }\n", encoding="utf-8")
    proj = dict(net.store.one("SELECT * FROM projects WHERE id=7"))
    cfg = json.loads(proj["config"])
    unit = SimpleNamespace(name="u", source="src/u.c", target=None, base=None, complete=False, scratch=None)
    rows = _rows(200)

    class FakeProject:
        root = tmp_path

        def safe_path(self, rel, write=False):
            return self.root / rel

        def unit(self, name):
            return unit

        def linkable(self):
            return False

        def diff(self, unit, symbol):
            return FunctionDiff(symbol, 50.0, rows, 4, {symbol: 50.0}, [symbol], {symbol: ["add"] * 200})

    fp = FakeProject()
    monkeypatch.setattr(eng, "get", lambda slug: (proj, fp, cfg))
    monkeypatch.setattr(eng, "_baseline", lambda proj, fp, unit, before: ({}, True))
    monkeypatch.setattr(eng, "_build_unit", lambda proj, fp, unit: (True, ""))
    agent = Agent(1, "a", None)
    res = eng._attempt(agent, "game", "F", "int _F(void) { return 1; }")
    assert "last_diff(function)" in res["text"] and "more rows not shown" in res["text"]
    full = net.last_diff(agent, "F", "game")
    assert "add eax, 199" in full and "more rows not shown" not in full and "not a new compile" in full
    assert "|=different instruction" in full  # the fork diff's legend was kept with its rows
