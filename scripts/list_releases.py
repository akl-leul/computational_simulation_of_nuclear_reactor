"""List RADTHERM's GitHub releases: tag, date, title and the installer download link.

Uses GitHub's public REST API (no login needed for a public repository). Examples::

    python scripts/list_releases.py
    python scripts/list_releases.py --latest
    python scripts/list_releases.py --repo owner/name --json

With the GitHub CLI installed, ``gh release list`` shows the same list.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any

REPO = "akl-leul/computational_simulation_of_nuclear_reactor"
"""The project's GitHub repository (owner/name)."""
API = "https://api.github.com/repos/{repo}/releases"
TIMEOUT_S = 20.0
PER_PAGE = 100
USER_AGENT = "radtherm-list-releases"
TOKEN_ENV = "GITHUB_TOKEN"
"""Optional token for a higher API rate limit (anonymous: 60 requests per hour)."""


def fetch_releases(repo: str = REPO, latest: bool = False) -> list[dict[str, Any]]:
    """The repository's releases, newest first (only the latest one with ``latest``).

    Raises:
        RuntimeError: If GitHub cannot be reached or answers with an error.
    """
    url = API.format(repo=repo) + ("/latest" if latest else f"?per_page={PER_PAGE}")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
    token = os.environ.get(TOKEN_ENV, "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return []
        if exc.code in (403, 429) and exc.headers.get("X-RateLimit-Remaining") == "0":
            reset = exc.headers.get("X-RateLimit-Reset", "")
            when = (
                time.strftime("%H:%M", time.localtime(int(reset))) if reset.isdigit() else "a while"
            )
            raise RuntimeError(
                f"GitHub API rate limit reached; try again after {when} "
                f"or set {TOKEN_ENV} to a GitHub token"
            ) from exc
        raise RuntimeError(f"GitHub answered {exc.code} for {url}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"cannot reach GitHub: {exc.reason}") from exc
    return [data] if latest else list(data)


def format_releases(releases: list[dict[str, Any]], repo: str = REPO) -> str:
    """A plain-text table of releases with the installer (``.exe``) download links."""
    if not releases:
        return f"No releases published yet: https://github.com/{repo}/releases"
    lines = []
    for rel in releases:
        date = (rel.get("published_at") or rel.get("created_at") or "")[:10] or "draft"
        flags = " (pre-release)" if rel.get("prerelease") else ""
        lines.append(f"{rel.get('tag_name', '?'):<10} {date}  {rel.get('name') or ''}{flags}")
        for asset in rel.get("assets", []):
            if str(asset.get("name", "")).lower().endswith(".exe"):
                lines.append(f"           {asset['browser_download_url']}")
        if rel.get("html_url"):
            lines.append(f"           {rel['html_url']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", default=REPO, help="owner/name (default: %(default)s)")
    parser.add_argument("--latest", action="store_true", help="only the latest release")
    parser.add_argument("--json", action="store_true", help="print GitHub's JSON")
    args = parser.parse_args(argv)
    try:
        releases = fetch_releases(args.repo, latest=args.latest)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(releases, indent=2) if args.json else format_releases(releases, args.repo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
