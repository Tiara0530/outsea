import json
from io import BytesIO

import pytest

from scripts import live_sourcing_browser as acceptance


@pytest.mark.parametrize("deployed,asset,matches", [
    ("current", b"new", True),
    ("old", b"new", False),
    ("current", b"stale", False),
])
def test_acceptance_requires_commit_and_assets(tmp_path, monkeypatch, deployed, asset, matches):
    (tmp_path / "index.html").write_bytes(b"index")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/app.js").write_bytes(b"new")
    responses = {
        "/api/v1/health": json.dumps({"data": {"commit": deployed}}).encode(),
        "/index.html": b"index",
        "/assets/app.js": asset,
    }
    def fetch(url, timeout):
        return BytesIO(responses[url.split("?")[0].removeprefix("https://example.test")])

    clock = iter((0, 0, 10))
    monkeypatch.setattr(acceptance, "urlopen", fetch)
    monkeypatch.setattr(acceptance.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(acceptance.time, "sleep", lambda _: None)
    if matches:
        acceptance.verify_release("https://example.test", "current", tmp_path, timeout=5)
    else:
        with pytest.raises(RuntimeError, match="deployment did not match"):
            acceptance.verify_release("https://example.test", "current", tmp_path, timeout=5)
