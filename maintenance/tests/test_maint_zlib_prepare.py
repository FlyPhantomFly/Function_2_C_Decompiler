"""The zlib 1.1.4 source for the demo ROM must be fetched reliably but never unverified.

zlib.net has served a damaged archive for longer than the old 3-attempt retry; prepare.py now tries every
pinned source with backoff, and accepts bytes only when their sha256 matches that source's pin.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("zlib_prepare", ROOT / "projects/zlib-n64/prepare.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Resp:
    def __init__(self, data: bytes):
        self._data = data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def test_download_falls_back_to_another_pinned_source(monkeypatch):
    prep = _load()
    good = b"good-zlib-archive"
    good_hash = hashlib.sha256(good).hexdigest()
    monkeypatch.setattr(prep, "SOURCES", [
        ("https://bad.example/zlib.tar.gz", "0" * 64),
        ("https://good.example/zlib.tar.gz", good_hash),
    ])
    monkeypatch.setattr(prep.time, "sleep", lambda s: None)

    calls = []

    def fake_urlopen(url, timeout=60):
        calls.append(url)
        if "bad" in url:
            return _Resp(b"corrupted")
        return _Resp(good)

    monkeypatch.setattr(prep.urllib.request, "urlopen", fake_urlopen)
    assert prep._download() == good
    assert "https://good.example/zlib.tar.gz" in calls


def test_download_refuses_when_no_source_matches(monkeypatch):
    prep = _load()
    monkeypatch.setattr(prep, "SOURCES", [
        ("https://a.example/zlib.tar.gz", "0" * 64),
        ("https://b.example/zlib.tar.gz", "1" * 64),
    ])
    monkeypatch.setattr(prep.time, "sleep", lambda s: None)
    monkeypatch.setattr(prep.urllib.request, "urlopen", lambda url, timeout=60: _Resp(b"wrong"))
    with pytest.raises(SystemExit, match="could not fetch a verified zlib 1.1.4 archive"):
        prep._download()


def test_download_retries_a_source_before_giving_up(monkeypatch):
    prep = _load()
    good = b"eventually-good"
    good_hash = hashlib.sha256(good).hexdigest()
    monkeypatch.setattr(prep, "SOURCES", [("https://flaky.example/zlib.tar.gz", good_hash)])
    sleeps = []
    monkeypatch.setattr(prep.time, "sleep", lambda s: sleeps.append(s))

    attempts = {"n": 0}

    def flaky(url, timeout=60):
        attempts["n"] += 1
        if attempts["n"] < 3:
            return _Resp(b"bad")
        return _Resp(good)

    monkeypatch.setattr(prep.urllib.request, "urlopen", flaky)
    assert prep._download() == good
    assert attempts["n"] == 3
    assert sleeps  # backed off between retries
