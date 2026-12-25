"""Official Linux IBus auto-registration, engine switching, and restoration helper."""
from __future__ import annotations

import ast
import shutil
import subprocess
import time
from typing import Any, Callable

from . import text_inject

ENGINE_NAME = "vx-voice-input"
GNOME_SCHEMA = "org.gnome.desktop.input-sources"


def _parse_gsettings_sources(raw: str) -> list[tuple[str, str]]:
    text = (raw or "").strip()
    if text.startswith("@a(ss)"):
        text = text[len("@a(ss)") :].strip()
    if not text or text == "[]":
        return []
    try:
        parsed = ast.literal_eval(text)
    except (SyntaxError, ValueError):
        return []
    result: list[tuple[str, str]] = []
    if isinstance(parsed, (list, tuple)):
        for item in parsed:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                result.append((str(item[0]), str(item[1])))
    return result


def _format_gsettings_sources(sources: list[tuple[str, str]]) -> str:
    inner = ", ".join(f"('{kind}', '{name}')" for kind, name in sources)
    return f"[{inner}]"


def _run_cmd(
    args: list[str],
    timeout: float = 4.0,
    runner: Callable[..., subprocess.CompletedProcess] | None = None,
) -> subprocess.CompletedProcess | None:
    fn = runner or subprocess.run
    try:
        return fn(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except Exception:
        return None


def get_ibus_status(
    _which: Callable[[str], str | None] | None = None,
    _runner: Callable[..., subprocess.CompletedProcess] | None = None,
    _socket_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Inspect current Linux IBus and GNOME Input Sources readiness."""
    which_fn = _which or shutil.which
    sock_fn = _socket_check or text_inject.is_ibus_available

    ibus_bin = which_fn("ibus")
    gsettings_bin = which_fn("gsettings")

    engine_registered = False
    current_engine = ""
    if ibus_bin:
        listed = _run_cmd([ibus_bin, "list-engine"], runner=_runner)
        if listed and listed.returncode == 0:
            engine_registered = ENGINE_NAME in (listed.stdout or "")
        cur = _run_cmd([ibus_bin, "engine"], runner=_runner)
        if cur and cur.returncode == 0:
            current_engine = (cur.stdout or "").strip()

    gnome_source_added = False
    if gsettings_bin:
        src = _run_cmd([gsettings_bin, "get", GNOME_SCHEMA, "sources"], runner=_runner)
        if src and src.returncode == 0:
            sources = _parse_gsettings_sources(src.stdout or "")
            gnome_source_added = ("ibus", ENGINE_NAME) in sources

    socket_active = bool(sock_fn())
    return {
        "ibus_installed": bool(ibus_bin),
        "engine_registered": engine_registered,
        "gnome_source_added": gnome_source_added,
        "socket_active": socket_active,
        "current_engine": current_engine,
        "ready": bool(ibus_bin and engine_registered),
    }


def remove_from_gnome_sources(
    _which: Callable[[str], str | None] | None = None,
    _runner: Callable[..., subprocess.CompletedProcess] | None = None,
) -> bool:
    """Remove legacy ('ibus', 'vx-voice-input') entry from GNOME top-bar language switcher."""
    which_fn = _which or shutil.which
    gsettings_bin = which_fn("gsettings")
    if not gsettings_bin:
        return True
    src = _run_cmd([gsettings_bin, "get", GNOME_SCHEMA, "sources"], runner=_runner)
    if not src or src.returncode != 0:
        return False
    sources = _parse_gsettings_sources(src.stdout or "")
    target = ("ibus", ENGINE_NAME)
    if target not in sources:
        return True
    cleaned = [entry for entry in sources if entry != target]
    updated = _run_cmd(
        [gsettings_bin, "set", GNOME_SCHEMA, "sources", _format_gsettings_sources(cleaned)],
        runner=_runner,
    )
    return bool(updated and updated.returncode == 0)


def ensure_ibus_registered(
    _which: Callable[[str], str | None] | None = None,
    _runner: Callable[..., subprocess.CompletedProcess] | None = None,
) -> tuple[bool, str]:
    """Refresh user IBus cache silently without cluttering the GNOME top-bar language switcher."""
    which_fn = _which or shutil.which
    ibus_bin = which_fn("ibus")
    if not ibus_bin:
        return False, "IBus is not installed on this system."

    listed = _run_cmd([ibus_bin, "list-engine"], runner=_runner)
    engine_found = bool(listed and listed.returncode == 0 and ENGINE_NAME in (listed.stdout or ""))
    if not engine_found:
        _run_cmd([ibus_bin, "write-cache"], timeout=6.0, runner=_runner)
        listed_after = _run_cmd([ibus_bin, "list-engine"], runner=_runner)
        engine_found = bool(
            listed_after and listed_after.returncode == 0 and ENGINE_NAME in (listed_after.stdout or "")
        )
        if not engine_found:
            # Ask running ibus-daemon to rescan installed component XMLs.
            _run_cmd([ibus_bin, "restart"], timeout=6.0, runner=_runner)
            listed_retry = _run_cmd([ibus_bin, "list-engine"], runner=_runner)
            engine_found = bool(
                listed_retry and listed_retry.returncode == 0 and ENGINE_NAME in (listed_retry.stdout or "")
            )

    if not engine_found:
        return False, "VX Voice Input IBus engine not found. Reinstall the .deb package or re-login."

    # Keep IBus daemon aware of the engine, but never add it to GNOME's taskbar language switcher.
    remove_from_gnome_sources(_which=which_fn, _runner=_runner)
    return True, "Direct cursor typing (IBus) is enabled in background (no taskbar keyboard clutter)."


def _add_to_gnome_sources(
    _which: Callable[[str], str | None] | None = None,
    _runner: Callable[..., subprocess.CompletedProcess] | None = None,
) -> bool:
    """Temporarily append ('ibus', 'vx-voice-input') to GNOME sources during active dictation.

    Returns True if the entry was newly added, False if already present or unavailable.
    """
    which_fn = _which or shutil.which
    gsettings_bin = which_fn("gsettings")
    if not gsettings_bin:
        return False
    src = _run_cmd([gsettings_bin, "get", GNOME_SCHEMA, "sources"], runner=_runner)
    if not src or src.returncode != 0:
        return False
    sources = _parse_gsettings_sources(src.stdout or "")
    target = ("ibus", ENGINE_NAME)
    if target in sources:
        return False
    sources.append(target)
    updated = _run_cmd(
        [gsettings_bin, "set", GNOME_SCHEMA, "sources", _format_gsettings_sources(sources)],
        runner=_runner,
    )
    return bool(updated and updated.returncode == 0)


def activate_for_dictation(
    wait_seconds: float = 0.6,
    _which: Callable[[str], str | None] | None = None,
    _runner: Callable[..., subprocess.CompletedProcess] | None = None,
    _socket_check: Callable[[], bool] | None = None,
) -> str | None:
    """Temporarily enable vx-voice-input for live preedit; return previous engine name."""
    which_fn = _which or shutil.which
    sock_fn = _socket_check or text_inject.is_ibus_available
    ibus_bin = which_fn("ibus")
    if not ibus_bin:
        return None

    status = get_ibus_status(_which=which_fn, _runner=_runner, _socket_check=sock_fn)
    if not status["engine_registered"]:
        ok, _ = ensure_ibus_registered(_which=which_fn, _runner=_runner)
        if not ok:
            return None

    previous_engine = status.get("current_engine") or ""
    if previous_engine == ENGINE_NAME:
        return "xkb:us::eng"

    newly_added = _add_to_gnome_sources(_which=which_fn, _runner=_runner)
    if newly_added and _runner is None:
        time.sleep(0.25)

    switched = _run_cmd([ibus_bin, "engine", ENGINE_NAME], runner=_runner)
    switch_ok = bool(switched and switched.returncode == 0)
    if not switch_ok and _runner is None:
        # On Ubuntu GNOME Wayland, `ibus engine <name>` may return exit code 1 even after switching.
        verify = _run_cmd([ibus_bin, "engine"], runner=_runner)
        if verify and verify.returncode == 0 and (verify.stdout or "").strip() == ENGINE_NAME:
            switch_ok = True
    if not switch_ok:
        remove_from_gnome_sources(_which=which_fn, _runner=_runner)
        return None

    deadline = time.monotonic() + max(0.0, wait_seconds)
    while time.monotonic() < deadline:
        if sock_fn():
            break
        time.sleep(0.05)

    return previous_engine or "xkb:us::eng"


def restore_engine(
    previous_engine: str | None,
    _which: Callable[[str], str | None] | None = None,
    _runner: Callable[..., subprocess.CompletedProcess] | None = None,
) -> None:
    """Restore previous keyboard engine and immediately remove vx-voice-input from GNOME taskbar."""
    which_fn = _which or shutil.which
    ibus_bin = which_fn("ibus")
    if previous_engine and previous_engine != ENGINE_NAME and ibus_bin:
        _run_cmd([ibus_bin, "engine", previous_engine], runner=_runner)
    remove_from_gnome_sources(_which=which_fn, _runner=_runner)
