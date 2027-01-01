"""Modular helpers for VX Voice Input Floating Mic HUD (badge formatting & history saving)."""
from __future__ import annotations

from . import db, logger


def format_lang_badge(cfg: dict) -> str:
    """Format compact language badge for the Floating Mic HUD (e.g., 'UR', 'UR→EN')."""
    src = str(cfg.get("input_language") or "ur-PK").split("-")[0].upper()
    tgt_raw = str(cfg.get("target_language") or "none").strip()
    if tgt_raw and tgt_raw != "none":
        tgt = tgt_raw.split("-")[0].upper()
        if tgt != src:
            return f"{src}→{tgt}"
    return src


def save_floating_dictation(text: str) -> None:
    """Append finalized Floating Mic dictation to the dedicated SQLite session."""
    clean = (text or "").strip()
    if not clean:
        return
    try:
        sessions = db.list_sessions()
        target_id = None
        for s in sessions:
            if (s.get("title") or "").strip() == "Floating Mic Dictation":
                target_id = s.get("id")
                break
        if target_id:
            existing = db.get_session(target_id)
            prev_content = (existing.get("content") or "").strip() if existing else ""
            new_content = f"{prev_content}\n{clean}".strip() if prev_content else clean
            db.update_session(target_id, content=new_content)
        else:
            db.create_session(title="Floating Mic Dictation", content=clean)
    except Exception as exc:
        logger.log_event("hud", f"save_floating_history_failed {exc}", level="WARN")
