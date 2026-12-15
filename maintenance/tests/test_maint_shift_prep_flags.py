"""`decomp shift-prep --layout --apply` used to drop --layout silently and only apply, then say the layout had not changed. The two are separate steps and the command now says so."""

from __future__ import annotations

from shift_fixture import tree as synthetic_tree

from decompnet.app import cli


def test_layout_together_with_apply_is_refused_and_changes_nothing(tmp_path, capsys):
    root = synthetic_tree(tmp_path)
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert cli.main(["shift-prep", str(root), "--layout", "--apply"]) == 2
    err = capsys.readouterr().err
    assert "--layout" in err and "--apply" in err and "separate" in err
    assert {p: p.read_bytes() for p in root.rglob("*") if p.is_file()} == before
