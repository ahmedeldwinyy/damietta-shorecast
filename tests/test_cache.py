import json

import pytest

from shorecast import httpcache


def test_offline_miss_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(httpcache, "MANIFEST", tmp_path / "manifest.json")
    monkeypatch.setattr(httpcache, "DATA_RAW", tmp_path)
    with pytest.raises(httpcache.CacheMiss):
        httpcache.fetch("https://example.invalid/x", "g", "x.json", offline=True)


def test_manifest_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(httpcache, "MANIFEST", tmp_path / "manifest.json")
    monkeypatch.setattr(httpcache, "DATA_RAW", tmp_path)
    (tmp_path / "g").mkdir()
    (tmp_path / "g" / "x.json").write_text('{"a": 1}')
    body = (tmp_path / "g" / "x.json").read_bytes()
    httpcache.save_manifest({"entries": {"g/x.json": {"url": "u", "status": 200, "fetched_at": "t",
                                                     "bytes": len(body),
                                                     "sha256": httpcache.sha256_bytes(body),
                                                     "path": "p"}}})
    assert json.loads(httpcache.fetch("u", "g", "x.json", offline=True))["a"] == 1
    # corrupt the file and the hash check must fail
    (tmp_path / "g" / "x.json").write_text('{"a": 2}')
    with pytest.raises(httpcache.FetchError):
        httpcache.fetch("u", "g", "x.json", offline=True)
