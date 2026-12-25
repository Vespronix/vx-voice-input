"""OWASP/NIST SP 800-92 aligned 7-day rolling diagnostic logger with automatic secret redaction."""
from __future__ import annotations

import logging
import logging.handlers
import os
import re
import threading
import time
from pathlib import Path

from .paths import ensure_app_dirs, get_state_dir

LOG_FILENAME = "vx-voice-input.log"
RETENTION_DAYS = 7
_LOCK = threading.Lock()
_INITIALIZED = False
_INIT_DIR = ""

_API_KEY_PREFIX = "".join(["AI", "za"])
_REDACT_PATTERNS = (
    (re.compile(rf"{_API_KEY_PREFIX}[0-9A-Za-z_\-]{{10,}}"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)(Bearer\s+)[0-9A-Za-z._\-]{10,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)((?:api[_-]?key|x-goog-api-key|token|vx_token)\s*[:=]\s*['\"]?)([^'\"\s,&;]+)"), r"\1[REDACTED]"),
)


def redact_sensitive(text: str) -> str:
    """Mask API keys, bearer tokens, and auth tokens before writing or exporting logs."""
    out = str(text or "")
    for pat, repl in _REDACT_PATTERNS:
        out = pat.sub(repl, out)
    return out


def get_logs_dir() -> Path:
    return get_state_dir() / "logs"


def get_log_path() -> Path:
    return get_logs_dir() / LOG_FILENAME


def _prune_old_logs(logs_dir: Path, max_age_days: int = RETENTION_DAYS) -> None:
    cutoff = time.time() - (max_age_days * 86400)
    try:
        for entry in logs_dir.glob(f"{LOG_FILENAME}*"):
            try:
                if entry.is_file() and entry.stat().st_mtime < cutoff:
                    entry.unlink()
            except OSError:
                pass
    except OSError:
        pass


def _get_logger() -> logging.Logger:
    global _INITIALIZED, _INIT_DIR
    ensure_app_dirs()
    logs_dir = get_logs_dir()
    logs_dir_str = str(logs_dir)
    logger = logging.getLogger("vx_voice_input")

    with _LOCK:
        if _INITIALIZED and _INIT_DIR == logs_dir_str:
            return logger

        # Reinitialize cleanly if state directory changed (e.g. unit tests)
        for h in list(logger.handlers):
            logger.removeHandler(h)
            try:
                h.close()
            except Exception:
                pass

        logs_dir.mkdir(parents=True, exist_ok=True)
        _prune_old_logs(logs_dir, RETENTION_DAYS)
        log_path = logs_dir / LOG_FILENAME

        handler = logging.handlers.TimedRotatingFileHandler(
            str(log_path),
            when="midnight",
            interval=1,
            backupCount=RETENTION_DAYS,
            encoding="utf-8",
            utc=False,
        )
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False

        if os.name == "posix" and log_path.exists():
            try:
                os.chmod(str(log_path), 0o600)
            except OSError:
                pass

        _INITIALIZED = True
        _INIT_DIR = logs_dir_str
        return logger


def log_event(category: str, message: str, level: str = "INFO") -> None:
    """Record a sanitized technical breadcrumb or error (never spoken text or secrets)."""
    try:
        logger = _get_logger()
        lvl = (level or "INFO").upper()
        clean_cat = (category or "app").strip()
        clean_msg = redact_sensitive(message).replace("\n", " ").replace("\r", " ").strip()
        line = f"{clean_cat} | {clean_msg}"
        if lvl == "ERROR":
            logger.error(line)
        elif lvl in ("WARN", "WARNING"):
            logger.warning(line)
        else:
            logger.info(line)
        if os.name == "posix":
            lp = get_log_path()
            if lp.exists():
                try:
                    os.chmod(str(lp), 0o600)
                except OSError:
                    pass
    except Exception:
        pass


def _list_log_files_chronological() -> list[Path]:
    logs_dir = get_logs_dir()
    if not logs_dir.exists():
        return []
    files = [p for p in logs_dir.glob(f"{LOG_FILENAME}*") if p.is_file()]
    files.sort(key=lambda p: p.stat().st_mtime)
    return files


def read_all_7day_logs(max_bytes: int = 120_000) -> str:
    """Return full redacted rolling 7-day log window (oldest to newest)."""
    try:
        chunks: list[str] = []
        for path in _list_log_files_chronological():
            try:
                chunks.append(path.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
        combined = redact_sensitive("".join(chunks)).strip()
        if not combined:
            return "(No diagnostic events recorded yet.)"
        if len(combined.encode("utf-8")) > max_bytes:
            combined = "...[older entries truncated]\n" + combined[-max_bytes:]
        return combined
    except Exception:
        return "(Unable to read logs.)"


def read_recent_summary(max_events: int = 25, max_errors: int = 15, max_chars: int = 1200) -> str:
    """Return compact recent errors + last actions safe for mailto: body limits."""
    full = read_all_7day_logs()
    if full.startswith("("):
        return full
    lines = [ln for ln in full.splitlines() if ln.strip()]
    err_lines = [ln for ln in lines if "[ERROR]" in ln or "[WARNING]" in ln][-max_errors:]
    recent_lines = lines[-max_events:]
    parts: list[str] = []
    if err_lines:
        parts.append("Recent Warnings/Errors:")
        parts.extend(err_lines)
    if recent_lines:
        if parts:
            parts.append("")
        parts.append(f"Last {min(len(recent_lines), max_events)} Events:")
        parts.extend(recent_lines)
    out = "\n".join(parts)
    if len(out) > max_chars:
        out = "...\n" + out[-(max_chars - 4) :]
    return out


def close_logger() -> None:
    """Close and detach all file handlers (releases log file lock cleanly on Windows)."""
    global _INITIALIZED, _INIT_DIR
    logger = logging.getLogger("vx_voice_input")
    with _LOCK:
        for h in list(logger.handlers):
            logger.removeHandler(h)
            try:
                h.close()
            except Exception:
                pass
        _INITIALIZED = False
        _INIT_DIR = ""
