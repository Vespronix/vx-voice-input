"""Lightweight offline rule-based transcript cleanup for Browser Mode (zero API key)."""
from __future__ import annotations

import re

from . import languages


def apply_rule_polish(
    text: str,
    lang_code: str = "ur-PK",
    custom_dictionary: list[str] | None = None,
) -> str:
    """Clean whitespace, duplicate adjacent words, custom terms, and basic punctuation offline."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return ""

    # Remove immediate accidental word stutters (case-insensitive for Latin words)
    words = clean.split(" ")
    deduped: list[str] = []
    for w in words:
        if deduped and deduped[-1].lower() == w.lower():
            continue
        deduped.append(w)
    clean = " ".join(deduped)

    # Enforce exact user spelling for Custom Dictionary terms
    if custom_dictionary:
        for term in custom_dictionary:
            t = (term or "").strip()
            if not t:
                continue
            pattern = re.compile(rf"(?i)\b{re.escape(t)}\b")
            clean = pattern.sub(t, clean)

    prefix = (lang_code or "en").strip().lower().split("-")[0]
    is_rtl = prefix in languages.RTL_LANG_PREFIXES
    if not is_rtl and clean:
        clean = clean[0].upper() + clean[1:]

    if clean and clean[-1] not in ".?!۔؟!؛;":
        clean += "۔" if is_rtl else "."

    return clean
