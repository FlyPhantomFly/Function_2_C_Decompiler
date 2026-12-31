"""Compiles and edits refuse when the file no longer holds what was written to it.

An external editor or build step can replace a source file while a build is running. The old code would still
record/commit the result (or overwrite the other change on a later undo); now the write is verified byte-for-byte
after every build, the file is left alone, and nothing is recorded.
"""

from __future__ import annotations

import json
import os
from types import SimpleNamespace

import pytest

from decompnet.app.forkengine import ForkEngine, _as_written, _holds, _overwritten, _reads
from decompnet.network import Agent, Network, NetworkError


def _network(tmp_path):
    net = Network(tmp_path / "t.db")
    net.links = {}
    with net.store.tx() as db:
        db.execute("INSERT INTO projects(id,slug,name,description,arch,big_endian,root,config) "
                   "VALUES(7,'game','Game','','ppc',1,?,?)",
                   (str(tmp_path), json.dumps({"kind": "fork"})))
        db.execute("INSERT INTO functions(id,project_id,name,size,n_insns,status,best_score,best_source,unit,meta,asm) "
                   "VALUES(1,7,'F',40,10,'open',0,'','u','{\"symbol\": \"_F\"}','')")
    return net


def _project(net):
    return dict(net.store.one("SELECT * FROM projects WHERE id=7"))


def _attempt_count(net):
    return net.store.one("SELECT COUNT(*) AS n FROM attempts")["n"]


def test_write_verification_helpers_match_text_mode_bytes_and_line_ends(tmp_path):
    path = tmp_path / "x.c"
    assert _as_written("a\nb") == f"a{os.linesep}b".encode()
    path.write_text("a\nb", encoding="utf-8")
    assert _holds(path, "a\nb")
    path.write_text("a\nc", encoding="utf-8")
    assert not _holds(path, "a\nb")
    assert not _holds(tmp_path / "missing.c", "")

    assert _reads(path, "a\nc")
    assert not _reads(path, "a\nb")
    missing = tmp_path / "missing.c"
    assert not _reads(missing, "")
    assert _reads(missing, "", existed=False)
    missing.write_text("", encoding="utf-8")
    assert not _reads(missing, "", existed=False)

    os.utime(path, (1, 1))
    refusal = _overwritten(path, "src/x.c", "your edit")
    assert isinstance(refusal, NetworkError)
    text = str(refusal)
    assert "src/x.c" in text and "your edit" in text
    assert "changed by something else" in text and "left as it is" in text
    assert path.stat().st_mtime > 1
    assert path.read_text(encoding="utf-8") == "a\nc"


class _AttemptProject:
    def __init__(self, root, unit):
        self.root = root
        self._unit = unit

    def safe_path(self, rel, write=False):
        return self.root / rel

    def unit(self, name):
        assert name == "u"
        return self._unit

    def linkable(self):
        return False

    def diff(self, unit, symbol):
        raise AssertionError("diff must not run after the file was changed")


def _attempt_setup(tmp_path, monkeypatch):
    net = _network(tmp_path)
    eng = ForkEngine(net)
    source = tmp_path / "src" / "u.c"
    source.parent.mkdir()
    source.write_text("int _F(void) { return 0; }\n", encoding="utf-8")
    unit = SimpleNamespace(name="u", source="src/u.c", target=None, base=tmp_path / "u.o",
                           complete=False, scratch=None)
    fp = _AttemptProject(tmp_path, unit)
    proj = _project(net)
    cfg = json.loads(proj["config"])
    monkeypatch.setattr(eng, "get", lambda slug: (proj, fp, cfg))
    commits = []
    monkeypatch.setattr(eng, "_commit", lambda *args: commits.append(args))
    return net, eng, source, unit, commits


def test_attempt_refuses_when_the_file_changes_during_its_build(tmp_path, monkeypatch):
    net, eng, source, unit, commits = _attempt_setup(tmp_path, monkeypatch)
    monkeypatch.setattr(eng, "_baseline", lambda proj, fp, unit, before: (None, False))
    builds = []

    def build(proj, fp, unit):
        builds.append(unit.name)
        if len(builds) == 1:
            source.write_text("int _F(void) { return 7; }\n", encoding="utf-8")
        return True, ""

    monkeypatch.setattr(eng, "_build_unit", build)
    with pytest.raises(NetworkError) as caught:
        eng._attempt(Agent(1, "a", None), "game", "F", "int _F(void) { return 1; }\n")
    assert "src/u.c" in str(caught.value)
    assert "changed by something else" in str(caught.value)
    assert source.read_text(encoding="utf-8") == "int _F(void) { return 7; }\n"
    assert builds == ["u", "u"]  # the original build, then a rebuild of the file that is actually there
    assert commits == [] and _attempt_count(net) == 0


def test_attempt_refuses_before_writing_when_the_file_changed_while_preparing(tmp_path, monkeypatch):
    net, eng, source, unit, commits = _attempt_setup(tmp_path, monkeypatch)

    def baseline(proj, fp, unit, before):
        source.write_text("int _F(void) { return 7; }\n", encoding="utf-8")
        return None, False

    monkeypatch.setattr(eng, "_baseline", baseline)
    builds = []
    monkeypatch.setattr(eng, "_build_unit", lambda proj, fp, unit: (builds.append(unit.name), (True, ""))[1])
    with pytest.raises(NetworkError):
        eng._attempt(Agent(1, "a", None), "game", "F", "int _F(void) { return 1; }\n")
    assert source.read_text(encoding="utf-8") == "int _F(void) { return 7; }\n"
    assert builds == ["u"] and commits == [] and _attempt_count(net) == 0


class _EditProject:
    def __init__(self, root, unit, is_unit=True):
        self.root = root
        self._unit = unit
        self._is_unit = is_unit

    def safe_path(self, rel, write=False):
        return self.root / rel

    def units_for(self, rel):
        return [self._unit] if self._is_unit and rel == self._unit.source else []

    def linkable(self):
        return False

    def failed_units(self, failed):
        return set(failed)

    def verify(self):
        return True, ""

    def report(self):
        return {"units": []}

    def diff(self, unit, symbol):
        return SimpleNamespace(unit_scores={"_F": 100.0})


def _edit_setup(tmp_path, monkeypatch, *, source_rel, initial, is_unit):
    net = _network(tmp_path)
    eng = ForkEngine(net)
    source = tmp_path / source_rel
    source.parent.mkdir(parents=True)
    source.write_text(initial, encoding="utf-8")
    unit = SimpleNamespace(name="u", source=source_rel, target=None, base=tmp_path / "u.o",
                           complete=False, scratch=None)
    fp = _EditProject(tmp_path, unit, is_unit=is_unit)
    proj = _project(net)
    cfg = json.loads(proj["config"])
    monkeypatch.setattr(eng, "get", lambda slug: (proj, fp, cfg))
    commits = []
    applied = []
    synced = []
    monkeypatch.setattr(eng, "_commit", lambda *args: commits.append(args))
    monkeypatch.setattr(eng, "_apply_scores", lambda *args, **kwargs: applied.append((args, kwargs)))
    monkeypatch.setattr(eng, "sync", lambda *args, **kwargs: synced.append((args, kwargs)))
    return net, eng, source, commits, applied, synced


def test_edit_source_refuses_when_the_file_changes_during_a_unit_build(tmp_path, monkeypatch):
    net, eng, source, commits, applied, synced = _edit_setup(
        tmp_path, monkeypatch, source_rel="src/u.c", initial="int _F(void) { return 0; }\n", is_unit=True)
    monkeypatch.setattr(eng, "_baseline", lambda proj, fp, unit, text: (None, False))
    builds = []

    def build(proj, fp, unit):
        builds.append(unit.name)
        if len(builds) == 1:
            source.write_text("int _F(void) { return 7; }\n", encoding="utf-8")
        return True, ""

    monkeypatch.setattr(eng, "_build_unit", build)
    with pytest.raises(NetworkError):
        eng.edit_file(Agent(1, "a", None), "game", "src/u.c", "return 0;", "return 1;", "try")
    assert source.read_text(encoding="utf-8") == "int _F(void) { return 7; }\n"
    assert builds == ["u", "u"] and commits == [] and applied == [] and synced == [] and _attempt_count(net) == 0


def test_edit_source_refuses_before_writing_when_the_file_changed_during_baseline(tmp_path, monkeypatch):
    net, eng, source, commits, applied, synced = _edit_setup(
        tmp_path, monkeypatch, source_rel="src/u.c", initial="int _F(void) { return 0; }\n", is_unit=True)
    builds = []

    def baseline(proj, fp, unit, text):
        source.write_text("int _F(void) { return 7; }\n", encoding="utf-8")
        return None, False

    monkeypatch.setattr(eng, "_baseline", baseline)
    monkeypatch.setattr(eng, "_build_unit", lambda proj, fp, unit: (builds.append(unit.name), (True, ""))[1])
    with pytest.raises(NetworkError):
        eng.edit_file(Agent(1, "a", None), "game", "src/u.c", "return 0;", "return 1;", "try")
    assert source.read_text(encoding="utf-8") == "int _F(void) { return 7; }\n"
    assert builds == ["u"] and commits == [] and applied == [] and synced == []


def test_edit_shared_refuses_when_the_header_changes_during_its_build(tmp_path, monkeypatch):
    net, eng, source, commits, applied, synced = _edit_setup(
        tmp_path, monkeypatch, source_rel="include/h.h", initial="#define X 0\n", is_unit=False)
    builds = []

    def build_all(proj, fp, failed=None):
        builds.append(1)
        if len(builds) == 2:  # first is the baseline build, second is after the edit was written
            source.write_text("#define X 7\n", encoding="utf-8")
        return True, ""

    monkeypatch.setattr(eng, "_build_all", build_all)
    with pytest.raises(NetworkError):
        eng.edit_file(Agent(1, "a", None), "game", "include/h.h", "#define X 0", "#define X 1", "try")
    assert source.read_text(encoding="utf-8") == "#define X 7\n"
    assert builds == [1, 1, 1] and commits == [] and applied == [] and synced == []


def test_edit_shared_refuses_before_writing_when_the_header_changed_during_baseline(tmp_path, monkeypatch):
    net, eng, source, commits, applied, synced = _edit_setup(
        tmp_path, monkeypatch, source_rel="include/h.h", initial="#define X 0\n", is_unit=False)
    builds = []

    def build_all(proj, fp, failed=None):
        builds.append(1)
        if len(builds) == 1:
            source.write_text("#define X 7\n", encoding="utf-8")
        return True, ""

    monkeypatch.setattr(eng, "_build_all", build_all)
    with pytest.raises(NetworkError):
        eng.edit_file(Agent(1, "a", None), "game", "include/h.h", "#define X 0", "#define X 1", "try")
    assert source.read_text(encoding="utf-8") == "#define X 7\n"
    assert builds == [1, 1] and commits == [] and applied == [] and synced == []
