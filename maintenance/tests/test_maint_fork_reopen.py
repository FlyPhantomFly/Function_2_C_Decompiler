"""A fork match that is lost gets its real score back, records why it reopened, and says when a compile lacks it."

A matched function keeps `best_score=0` (identical). When a later measurement finds it no longer matches, that 0
made the queue and briefs call it done. Reopening now stores the measured score and logs a `reopen` event naming
what measured it; a compile whose object doesn't define the function says NOT IN YOUR BUILD instead of showing an
empty 0% diff.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from decompnet.app.forkengine import ForkEngine
from decompnet.forks.objdiff import FunctionDiff
from decompnet.network import Agent, Network


def _network(tmp_path):
    net = Network(tmp_path / "t.db")
    with net.store.tx() as db:
        db.execute("INSERT INTO projects(id,slug,name,description,arch,big_endian,root,config) VALUES(7,'game','Game','','ppc',1,?,?)",
                   (str(tmp_path), json.dumps({"kind": "fork"})))
        db.execute("INSERT INTO functions(id,project_id,name,size,n_insns,status,best_score,best_source,unit,meta,asm) "
                   "VALUES(1,7,'F',40,10,'matched',0,'int F(void) {}','u','{\"symbol\": \"_F\"}','')")
        db.execute("INSERT INTO functions(id,project_id,name,size,n_insns,status,best_score,best_source,unit,meta,asm) "
                   "VALUES(2,7,'G',40,10,'open',0,'int G(void) {}','u','{\"symbol\": \"_G\"}','')")
    return net


def _events(net):
    return [(r["kind"], r["detail"]) for r in net.store.all("SELECT kind, detail FROM events ORDER BY id")]


def test_a_lost_match_gets_its_measured_score_and_a_reopen_event(tmp_path):
    net = _network(tmp_path)
    eng = ForkEngine(net)
    eng._apply_scores({"id": 7, "root": str(tmp_path)}, "u", {"_F": 52.7, "_G": 90.0},
                      via="unit diff before a compile")
    rows = {r["name"]: r for r in net.store.all("SELECT name, status, best_score FROM functions")}
    assert rows["F"]["status"] == "open" and rows["F"]["best_score"] > 0
    assert rows["G"]["best_score"] > 0  # reopened before the fix: mended at the next measurement
    assert _events(net) == [("reopen", "F (unit diff before a compile: 52.70%)")]


def test_a_reopen_missing_from_the_object_clears_the_zero_score(tmp_path):
    net = _network(tmp_path)
    eng = ForkEngine(net)
    eng._apply_scores({"id": 7, "root": str(tmp_path)}, "u", {"_F": None},
                      via="unit diff after a compile of F")
    row = net.store.one("SELECT status, best_score FROM functions WHERE name='F'")
    assert row["status"] == "open" and row["best_score"] is None
    assert _events(net) == [("reopen", "F (unit diff after a compile of F: isn't in the build's object)")]


def _sync_engine(tmp_path, monkeypatch):
    net = _network(tmp_path)
    eng = ForkEngine(net)
    proj = dict(net.store.one("SELECT * FROM projects WHERE id=7"))
    cfg = json.loads(proj["config"])
    fp = SimpleNamespace(units=lambda: [SimpleNamespace(name="u", source="src/u.c")], root=tmp_path)
    monkeypatch.setattr(eng, "get", lambda slug: (proj, fp, cfg))
    return net, eng


def test_sync_reopening_a_match_does_not_keep_score_zero_and_logs_why(tmp_path, monkeypatch):
    net, eng = _sync_engine(tmp_path, monkeypatch)
    rep = {"units": [{"name": "u", "functions": [{"name": "_F", "size": 40, "fuzzy_match_percent": 52.7}]}],
           "measures": {"matched_code_percent": 12.5, "matched_functions": 0, "total_functions": 1}}
    eng.sync("game", log=lambda *_: None, rep=rep)
    row = net.store.one("SELECT status, best_score FROM functions WHERE name='F'")
    assert row["status"] == "open" and row["best_score"] > 0
    assert ("reopen", "F (full report: 52.70%)") in _events(net)


def test_sync_reopening_a_broken_unit_says_the_unit_does_not_build(tmp_path, monkeypatch):
    net, eng = _sync_engine(tmp_path, monkeypatch)
    rep = {"units": [{"name": "u", "functions": [{"name": "_F", "size": 40, "fuzzy_match_percent": 100.0}]}],
           "measures": {"matched_code_percent": 0.0, "matched_functions": 0, "total_functions": 1}}
    eng.sync("game", log=lambda *_: None, rep=rep, broken={"u"})
    row = net.store.one("SELECT status, best_score FROM functions WHERE name='F'")
    assert row["status"] == "open" and row["best_score"] is None
    assert ("reopen", "F (full report, the unit doesn't build: isn't in the build's object)") in _events(net)


def test_a_compile_whose_object_does_not_define_the_function_says_so(tmp_path, monkeypatch):
    net = _network(tmp_path)
    eng = ForkEngine(net)
    src = tmp_path / "src"
    src.mkdir()
    (src / "u.c").write_text("int _F(void) { return 0; }\n", encoding="utf-8")
    proj = dict(net.store.one("SELECT * FROM projects WHERE id=7"))
    cfg = json.loads(proj["config"])
    unit = SimpleNamespace(name="u", source="src/u.c", target=None, base=None, complete=False, scratch=None)

    class FakeProject:
        root = tmp_path

        def safe_path(self, rel, write=False):
            return self.root / rel

        def unit(self, name):
            assert name == "u"
            return unit

        def linkable(self):
            return False

        def diff(self, unit, symbol):
            return FunctionDiff(symbol, None, [("|", "blr", "nop")], 4, {symbol: None}, [symbol],
                                {symbol: ["blr"]})

    fp = FakeProject()
    monkeypatch.setattr(eng, "get", lambda slug: (proj, fp, cfg))
    monkeypatch.setattr(eng, "_baseline", lambda proj, fp, unit, before: ({}, True))
    monkeypatch.setattr(eng, "_build_unit", lambda proj, fp, unit: (True, ""))

    res = eng._attempt(Agent(1, "a", None), "game", "F", "int _F(void) { return 1; }")
    assert res["matched"] is False
    assert "NOT IN YOUR BUILD: u compiled, but its object doesn't define _F, so there is nothing to compare yet." in res["text"]
    assert "NOT IN YOUR BUILD" in res["text"]


def test_the_missing_note_names_the_symbol_when_the_row_name_has_a_quote(tmp_path):
    net = _network(tmp_path)
    with net.store.tx() as db:
        db.execute("UPDATE functions SET name=? WHERE id=1", ("_F'",))
    fn = net.store.one("SELECT * FROM functions WHERE id=1")
    note = ForkEngine._missing_note(SimpleNamespace(name="u"), fn)
    assert "_F," in note and "_F'" not in note
