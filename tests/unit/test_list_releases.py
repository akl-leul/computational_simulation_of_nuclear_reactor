"""scripts/list_releases.py: formatting and error handling, without the network."""

from __future__ import annotations

import email.message
import importlib.util
import io
import json
import sys
import urllib.error
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "list_releases.py"

RELEASES: list[dict[str, Any]] = [
    {
        "tag_name": "v2.0.0",
        "name": "RADTHERM 2.0.0",
        "published_at": "2026-12-08T18:00:00Z",
        "prerelease": False,
        "html_url": "https://github.com/o/r/releases/tag/v2.0.0",
        "assets": [
            {"name": "notes.txt", "browser_download_url": "https://x/notes.txt"},
            {"name": "RADTHERM-Setup-2.0.0.exe", "browser_download_url": "https://x/setup.exe"},
        ],
    },
    {"tag_name": "v1.0.0", "name": "RADTHERM 1.0.0", "published_at": None, "prerelease": True},
]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("list_releases", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_format_shows_tag_date_installer_and_page() -> None:
    lr = _load()
    text = lr.format_releases(RELEASES, "o/r")
    lines = text.splitlines()
    assert lines[0].startswith("v2.0.0") and "2026-12-08" in lines[0]
    assert "https://x/setup.exe" in text and "notes.txt" not in text  # only the installer
    assert "https://github.com/o/r/releases/tag/v2.0.0" in text
    assert "v1.0.0" in text and "draft" in text and "(pre-release)" in text


def test_no_releases_points_to_the_page() -> None:
    lr = _load()
    assert (
        lr.format_releases([], "o/r")
        == "No releases published yet: https://github.com/o/r/releases"
    )


def test_fetch_and_main(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lr = _load()
    seen: list[str] = []

    def fake_urlopen(request: Any, timeout: float) -> io.BytesIO:
        seen.append(request.full_url)
        body = RELEASES[0] if request.full_url.endswith("/latest") else RELEASES
        return io.BytesIO(json.dumps(body).encode())

    monkeypatch.setattr(lr.urllib.request, "urlopen", fake_urlopen)
    assert [r["tag_name"] for r in lr.fetch_releases("o/r")] == ["v2.0.0", "v1.0.0"]
    assert [r["tag_name"] for r in lr.fetch_releases("o/r", latest=True)] == ["v2.0.0"]
    assert seen[0].startswith("https://api.github.com/repos/o/r/releases?per_page=")
    assert lr.main(["--repo", "o/r", "--latest"]) == 0
    assert "v2.0.0" in capsys.readouterr().out
    assert lr.main(["--repo", "o/r", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[1]["tag_name"] == "v1.0.0"


def test_errors(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    lr = _load()

    def not_found(request: Any, timeout: float) -> io.BytesIO:
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr(lr.urllib.request, "urlopen", not_found)
    assert lr.fetch_releases("o/r", latest=True) == []  # no release yet is not an error

    def offline(request: Any, timeout: float) -> io.BytesIO:
        raise urllib.error.URLError("no network")

    monkeypatch.setattr(lr.urllib.request, "urlopen", offline)
    assert lr.main(["--repo", "o/r"]) == 1
    assert "cannot reach GitHub" in capsys.readouterr().err


def test_rate_limit_and_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    lr = _load()
    sent: list[str | None] = []

    def limited(request: Any, timeout: float) -> io.BytesIO:
        sent.append(request.get_header("Authorization"))
        headers = email.message.Message()
        headers["X-RateLimit-Remaining"] = "0"
        headers["X-RateLimit-Reset"] = "1796742425"
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", headers, None)

    monkeypatch.setattr(lr.urllib.request, "urlopen", limited)
    monkeypatch.delenv(lr.TOKEN_ENV, raising=False)
    assert lr.main(["--repo", "o/r"]) == 1
    err = capsys.readouterr().err
    assert "rate limit reached" in err and lr.TOKEN_ENV in err
    assert sent == [None]  # anonymous without a token

    monkeypatch.setenv(lr.TOKEN_ENV, "test-token")
    assert lr.main(["--repo", "o/r"]) == 1
    assert sent[-1] == "Bearer test-token"


def test_default_repo_matches_the_readme() -> None:
    lr = _load()
    readme = (SCRIPT.parents[1] / "README.md").read_text(encoding="utf-8")
    assert f"https://github.com/{lr.REPO}/releases" in readme
    assert sys.version_info >= (3, 11)
