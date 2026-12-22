"""Shell-style globs such as `src/**.cpp` work in search instead of raising pathlib's ValueError.

Agents write `**` next to a name or extension (`src/**.cpp`, `**.h`) and pathlib only accepts `**` as a whole path
component. `search()` now normalizes such patterns and reports a bad glob as a tool error naming valid examples.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from decompnet.app.forkengine import ForkEngine, _path_glob
from decompnet.network import NetworkError


@pytest.mark.parametrize(
    ("given", "want"),
    [
        ("src/**.cpp", "src/**/*.cpp"),
        ("**.h", "**/*.h"),
        ("src/**/*.c", "src/**/*.c"),
        ("src/**", "src/**"),
        ("/include/*.h", "include/*.h"),
        ("src**/x.h", "src*/**/x.h"),
        ("  src/*.c  ", "src/*.c"),
    ],
)
def test_path_glob_normalizes_shell_style_double_stars(given, want):
    assert _path_glob(given) == want


def _engine(root):
    eng = ForkEngine.__new__(ForkEngine)
    eng.get = lambda slug: (None, SimpleNamespace(root=root), None)
    return eng


def test_search_accepts_double_star_next_to_a_name_or_extension(tmp_path):
    (tmp_path / "src" / "a").mkdir(parents=True)
    (tmp_path / "src" / "b").mkdir(parents=True)
    (tmp_path / "src" / "a" / "x.cpp").write_text("int a;\n", encoding="utf-8")
    (tmp_path / "src" / "b" / "x.cpp").write_text("int b;\n", encoding="utf-8")
    (tmp_path / "src" / "x.h").write_text("int h;\n", encoding="utf-8")
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "y.cpp").write_text("int y;\n", encoding="utf-8")
    eng = _engine(tmp_path)

    out = eng.search("game", "int", "src/**.cpp")
    assert "src/a/x.cpp:1: int a;" in out
    assert "src/b/x.cpp:1: int b;" in out
    assert "x.h" not in out and "other/y.cpp" not in out

    headers = eng.search("game", "int", "**.h")
    assert "src/x.h:1: int h;" in headers and "x.cpp" not in headers

    absolute_like = eng.search("game", "int", "/src/**.cpp")
    assert "src/a/x.cpp:1: int a;" in absolute_like and "other/y.cpp" not in absolute_like


def test_search_reports_a_bad_glob_as_a_tool_error(tmp_path, monkeypatch):
    eng = _engine(tmp_path)

    def bad_glob(self, pattern):
        raise ValueError("Invalid pattern")

    monkeypatch.setattr(Path, "glob", bad_glob)
    with pytest.raises(NetworkError, match="bad glob 'src/\\*\\*/\\*\\.cpp'.*src/\\*\\*/\\*\\.cpp"):
        eng.search("game", "int", "src/**.cpp")
