"""Non-intrusive GitHub Releases stable update checker (privacy-safe, zero telemetry)."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from . import config_store, diagnostics, paths

GITHUB_REPO = "vespronix/vx-voice-input"
RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases"
CHECK_INTERVAL_SECONDS = 86400  # 24 hours


def parse_semver(tag: str) -> tuple[int, int, int]:
    """Parse a release tag like 'v2.3.0' or '2.3.0-beta' into (major, minor, patch)."""
    clean = (tag or "").strip().lstrip("vV")
    match = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?", clean)
    if not match:
        return (0, 0, 0)
    return (
        int(match.group(1) or 0),
        int(match.group(2) or 0),
        int(match.group(3) or 0),
    )


def is_newer_version(latest: str, current: str) -> bool:
    return parse_semver(latest) > parse_semver(current)


def _default_get_json(url: str, headers: dict[str, str], timeout: float = 8.0) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return resp.status, json.loads(raw) if raw else {}


def check_for_updates(
    force: bool = False,
    _requester: Callable[[str, dict[str, str], float], tuple[int, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Check GitHub Releases API for a newer stable release (skips drafts & prereleases)."""
    cfg = config_store.load_config()
    current = diagnostics.APP_VERSION
    if paths.is_msix_packaged():
        return {
            "checked": False,
            "current_version": current,
            "latest_version": current,
            "update_available": False,
            "dismissed": False,
            "managed_by_store": True,
            "release_url": "ms-windows-store://pdp/?productid=9NWFQR3T8HGQ",
            "release_notes": "",
            "error": "",
        }
    dismissed_ver = (cfg.get("dismissed_update_version") or "").strip()
    now = int(time.time())
    last_check = int(cfg.get("last_update_check") or 0)

    if not force:
        if not cfg.get("auto_check_updates", True):
            return {
                "checked": False,
                "current_version": current,
                "latest_version": current,
                "update_available": False,
                "dismissed": False,
                "release_url": RELEASES_PAGE,
                "release_notes": "",
                "error": "",
            }
        if last_check > 0 and (now - last_check) < CHECK_INTERVAL_SECONDS:
            return {
                "checked": False,
                "current_version": current,
                "latest_version": current,
                "update_available": False,
                "dismissed": False,
                "release_url": RELEASES_PAGE,
                "release_notes": "",
                "error": "",
            }

    requester = _requester or _default_get_json
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"VX-Voice-Input/{current}",
    }

    try:
        status, data = requester(RELEASES_API, headers, 8.0)
        if not (200 <= status < 300) or not isinstance(data, dict):
            return {
                "checked": False,
                "current_version": current,
                "latest_version": current,
                "update_available": False,
                "dismissed": False,
                "release_url": RELEASES_PAGE,
                "release_notes": "",
                "error": f"HTTP {status}",
            }

        if data.get("draft") or data.get("prerelease"):
            return {
                "checked": True,
                "current_version": current,
                "latest_version": current,
                "update_available": False,
                "dismissed": False,
                "release_url": RELEASES_PAGE,
                "release_notes": "",
                "error": "",
            }

        latest_tag = str(data.get("tag_name") or "").strip()
        latest_clean = latest_tag.lstrip("vV") or current
        release_url = str(data.get("html_url") or RELEASES_PAGE).strip()
        notes = str(data.get("body") or "").strip()[:600]
        available = is_newer_version(latest_clean, current)
        dismissed = bool(available and dismissed_ver and parse_semver(dismissed_ver) == parse_semver(latest_clean))

        try:
            config_store.save_config({"last_update_check": now})
        except Exception:
            pass

        return {
            "checked": True,
            "current_version": current,
            "latest_version": latest_clean,
            "update_available": available,
            "dismissed": dismissed,
            "release_url": release_url,
            "release_notes": notes,
            "error": "",
        }
    except urllib.error.HTTPError as exc:
        err = "No published release yet." if exc.code == 404 else f"HTTP {exc.code}"
        return {
            "checked": False,
            "current_version": current,
            "latest_version": current,
            "update_available": False,
            "dismissed": False,
            "release_url": RELEASES_PAGE,
            "release_notes": "",
            "error": err,
        }
    except Exception:
        return {
            "checked": False,
            "current_version": current,
            "latest_version": current,
            "update_available": False,
            "dismissed": False,
            "release_url": RELEASES_PAGE,
            "release_notes": "",
            "error": "Unable to reach GitHub Releases.",
        }
