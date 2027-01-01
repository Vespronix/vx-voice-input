"""Lightweight offline rule-based transcript cleanup & voice commands for Browser Mode."""
from __future__ import annotations

import re

from . import languages

_VOICE_COMMAND_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # English formatting & punctuation commands
    (re.compile(r"(?i)\bnew\s+paragraph\b"), "\n\n"),
    (re.compile(r"(?i)\bnew\s+line\b"), "\n"),
    (re.compile(r"(?i)\bquestion\s+mark\b"), "?"),
    (re.compile(r"(?i)\bexclamation\s+mark\b"), "!"),
    (re.compile(r"(?i)\bfull\s+stop\b"), "."),
    (re.compile(r"(?i)\bperiod\b"), "."),
    (re.compile(r"(?i)\bcomma\b"), ","),
    # Urdu formatting & punctuation commands
    (re.compile(r"نیا\s+پیراگراف"), "\n\n"),
    (re.compile(r"نئی\s+سطر"), "\n"),
    (re.compile(r"سوالیہ\s+نشان"), "؟"),
    (re.compile(r"(?<!\S)ختمہ(?!\S)"), "۔"),
)


def apply_voice_commands(text: str, lang_code: str = "ur-PK") -> str:
    """Replace spoken formatting/punctuation commands with actual characters offline."""
    out = text or ""
    if not out.strip():
        return ""
    for pat, repl in _VOICE_COMMAND_PATTERNS:
        out = pat.sub(repl, out)
    # Remove spaces directly before punctuation marks or around explicit newlines.
    out = re.sub(r"[ \t]+([?.!,۔؟])", r"\1", out)
    out = re.sub(r"[ \t]*\n[ \t]*", "\n", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def apply_rule_polish(
    text: str,
    lang_code: str = "ur-PK",
    custom_dictionary: list[str] | None = None,
    voice_commands: bool = True,
) -> str:
    """Clean whitespace, duplicate adjacent words, voice commands, custom terms, and punctuation offline."""
    raw = (text or "").strip()
    if not raw:
        return ""

    if voice_commands:
        raw = apply_voice_commands(raw, lang_code=lang_code)

    # Process line-by-line so explicit newline commands are preserved.
    lines_out: list[str] = []
    prefix = (lang_code or "en").strip().lower().split("-")[0]
    is_rtl = prefix in languages.RTL_LANG_PREFIXES

    for line in raw.split("\n"):
        clean = re.sub(r"[ \t]+", " ", line.strip())
        if not clean:
            lines_out.append("")
            continue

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

        if not is_rtl and clean and clean[0].isalpha():
            clean = clean[0].upper() + clean[1:]
        lines_out.append(clean)

    result = "\n".join(lines_out).strip()
    if result and result[-1] not in ".?!۔؟!؛;,\n":
        result += "۔" if is_rtl else "."

    return result
