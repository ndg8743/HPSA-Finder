import os
import time

from hpsa_finder import hrsa


def test_cached_file_downloads_once_then_reuses(tmp_path, monkeypatch):
    calls = []

    def fake_download(url, dest, *, quiet=False):
        calls.append(url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("x")
        return dest

    monkeypatch.setattr(hrsa, "download", fake_download)
    kw = {"cache_dir": tmp_path / "cache", "quiet": True}
    path = hrsa.cached_file("https://example.org/f.csv", "f.csv", **kw)
    assert path.exists() and len(calls) == 1
    hrsa.cached_file("https://example.org/f.csv", "f.csv", **kw)
    assert len(calls) == 1
    hrsa.cached_file("https://example.org/f.csv", "f.csv", refresh=True, **kw)
    assert len(calls) == 2
    old = time.time() - 30 * 86400
    os.utime(path, (old, old))
    hrsa.cached_file("https://example.org/f.csv", "f.csv", max_age_days=7, **kw)
    assert len(calls) == 3


def test_local_file_skips_cache(tmp_path):
    from hpsa_finder.constants import DISCIPLINES

    local = tmp_path / "mine.csv"
    local.write_text("x")
    assert hrsa.hpsa_file(DISCIPLINES["dental"], str(local)) == local
    assert hrsa.sites_file(str(local)) == local
