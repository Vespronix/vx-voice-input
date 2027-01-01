"""Gemini REST API helpers: key validation and translation router with auto-fallback."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Callable

from . import languages

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"

TRANSLATE_FALLBACK_CHAIN = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")


class GeminiAPIError(RuntimeError):
    """Structured error carrying an optional HTTP status code."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def resolve_translate_models(model_pref: str | None) -> list[str]:
    pref = (model_pref or "auto").strip()
    if pref == "gemini-3.5-flash-lite":
        return ["gemini-3.5-flash-lite"]
    if pref == "gemini-3.1-flash-lite":
        return ["gemini-3.1-flash-lite"]
    return list(TRANSLATE_FALLBACK_CHAIN)


def _default_get_json(url: str, headers: dict[str, str], timeout: float = 12.0) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", errors="replace")
        return resp.status, json.loads(body) if body else {}


def _default_post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout: float = 20.0,
) -> tuple[int, dict[str, Any]]:
    raw = json.dumps(payload).encode("utf-8")
    merged_headers = dict(headers)
    merged_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=raw, headers=merged_headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", errors="replace")
        return resp.status, json.loads(body) if body else {}


def validate_api_key(
    api_key: str,
    _requester: Callable[[str, dict[str, str], float], tuple[int, dict[str, Any]]] | None = None,
) -> tuple[bool, str]:
    """Validate a user-supplied Gemini API key via GET /v1beta/models."""
    clean_key = (api_key or "").strip()
    if not clean_key:
        return False, "Please enter a Gemini API key."

    requester = _requester or _default_get_json
    url = f"{GEMINI_API_BASE}/models?pageSize=1"
    headers = {"x-goog-api-key": clean_key}

    try:
        status, _ = requester(url, headers, 12.0)
        if 200 <= status < 300:
            return True, "Gemini API key verified."
        if status == 429:
            return True, "API key valid (Free Tier rate limit currently active)."
        if status in (400, 401, 403):
            return False, "Invalid or unauthorized Gemini API key."
        return False, f"Gemini API returned HTTP {status} during validation."
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            return True, "API key valid (Free Tier rate limit currently active)."
        if exc.code in (400, 401, 403):
            return False, "Invalid or unauthorized Gemini API key."
        return False, f"Gemini API returned HTTP {exc.code} during validation."
    except urllib.error.URLError as exc:
        return False, f"Network error while validating API key: {exc.reason}"
    except Exception:
        return False, "Unable to validate Gemini API key right now."


def _extract_candidate_text(data: dict[str, Any]) -> str:
    candidates = data.get("candidates") or []
    if not candidates:
        return ""
    content = candidates[0].get("content") or {}
    parts = content.get("parts") or []
    texts = [p.get("text", "") for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)]
    return "".join(texts).strip()


def build_polish_instruction(
    source_lang: str,
    target_lang: str | None,
    smart_polish: bool = True,
    custom_dictionary: list[str] | None = None,
    voice_commands: bool = True,
) -> str:
    """Build system instruction for Smart Dictation (self-correction, spelling, punctuation) and/or translation."""
    src_info = languages.get_language_by_code(source_lang)
    src_name = src_info["name"]
    src_script = languages.get_script_instruction(source_lang)

    dict_terms = [t.strip() for t in (custom_dictionary or []) if isinstance(t, str) and t.strip()]
    dict_rule = ""
    if dict_terms:
        dict_rule = f" Always preserve exact spelling for these user-defined terms: {', '.join(dict_terms)}."
    cmd_rule = ""
    if voice_commands:
        cmd_rule = (
            " Convert explicit spoken formatting commands into real formatting/punctuation "
            "('new line'/'نئی سطر' -> line break, 'new paragraph'/'نیا پیراگراف' -> blank line, "
            "'question mark'/'سوالیہ نشان' -> '?'/'؟')."
        )

    clean_tgt = (target_lang or "none").strip()
    is_translating = clean_tgt not in ("", "none") and (
        languages.get_language_by_code(clean_tgt)["target_code"] != src_info["target_code"]
    )

    if is_translating:
        tgt_info = languages.get_language_by_code(clean_tgt)
        tgt_name = tgt_info["name"]
        tgt_script = languages.get_script_instruction(clean_tgt)
        if smart_polish:
            return (
                f"You are an expert voice dictation editor and translator. "
                f"The user spoke in {src_name}. First mentally resolve any spoken self-corrections or retractions "
                f"(for example, if they say 'laptop, sorry, tablet' or 'لیپ ٹاپ، سوری، ٹیبلٹ', discard the retracted item and the correction cue and keep only 'tablet' / 'ٹیبلٹ'), "
                f"fix speech-recognition typos and grammar, and add accurate natural punctuation. "
                f"Then translate the finalized intended sentence accurately into {tgt_name}. "
                f"{tgt_script}{dict_rule}{cmd_rule} "
                "Output ONLY the final translated text with no quotes, markdown, labels, or commentary."
            )
        return (
            f"Translate the user's dictated text accurately and naturally from {src_name} into {tgt_name}. "
            f"{tgt_script}{dict_rule} "
            "Output ONLY the translated text with no quotes, markdown, labels, or commentary."
        )

    # Same-language Smart Polish (no translation)
    return (
        f"You are an expert voice dictation editor for {src_name}. "
        f"{src_script}{dict_rule}{cmd_rule} "
        "Rewrite the raw spoken transcript into clean, final written text:\n"
        "1. Resolve spoken self-corrections by removing retracted words and correction cues "
        "(e.g., 'میرے لیے ایک لیپ ٹاپ، سوری، ٹیبلٹ لے کے آؤ' -> 'میرے لیے ایک ٹیبلٹ لے کے آؤ۔'; "
        "'buy apples, sorry, oranges' -> 'Buy oranges.').\n"
        "2. Fix speech-to-text spelling and orthography errors (e.g., Urdu 'اپ' -> 'آپ', proper word spacing).\n"
        "3. Add accurate natural punctuation automatically (questions get '؟' in Urdu/Arabic/Persian or '?' in LTR languages; statements get '۔' or '.').\n"
        "4. Preserve the speaker's exact meaning and tone. Output ONLY the final cleaned text with no quotes, markdown, labels, or commentary."
    )


def polish_and_translate(
    text: str,
    source_lang: str,
    target_lang: str,
    api_key: str,
    model_pref: str = "auto",
    smart_polish: bool = True,
    custom_dictionary: list[str] | None = None,
    voice_commands: bool = True,
    _requester: Callable[[str, dict[str, Any], dict[str, str], float], tuple[int, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Run Smart Polish (self-correction + spelling + punctuation) and/or translation in one API call."""
    clean_text = (text or "").strip()
    if not clean_text:
        return {"text": "", "translated": "", "model": "", "fallback_used": False}

    clean_key = (api_key or "").strip()
    if not clean_key:
        raise GeminiAPIError("Gemini API key is required in API Mode.", status_code=400)

    instruction = build_polish_instruction(
        source_lang,
        target_lang,
        smart_polish=smart_polish,
        custom_dictionary=custom_dictionary,
        voice_commands=voice_commands,
    )

    payload = {
        "systemInstruction": {"parts": [{"text": instruction}]},
        "contents": [{"role": "user", "parts": [{"text": clean_text}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 4096},
    }

    headers = {"x-goog-api-key": clean_key}
    requester = _requester or _default_post_json
    chain = resolve_translate_models(model_pref)

    last_status = 502
    last_message = "Request failed across all configured models."

    for idx, model in enumerate(chain):
        url = f"{GEMINI_API_BASE}/models/{model}:generateContent"
        try:
            status, data = requester(url, payload, headers, 35.0)
            if 200 <= status < 300:
                output = _extract_candidate_text(data) or clean_text
                return {
                    "text": output,
                    "translated": output,
                    "model": model,
                    "fallback_used": idx > 0,
                }
            last_status = status
            last_message = f"Model {model} returned HTTP {status}."
            if status not in (429, 500, 503):
                break
        except urllib.error.HTTPError as exc:
            last_status = exc.code
            if exc.code == 429:
                last_message = f"Free Tier quota reached (HTTP 429) on {model}."
            else:
                last_message = f"Model {model} returned HTTP {exc.code}."
            if exc.code not in (429, 500, 503):
                break
        except urllib.error.URLError as exc:
            last_status = 503
            last_message = f"Network error contacting {model}: {exc.reason}"
        except Exception:
            last_status = 502
            last_message = f"Unexpected error on {model}."

    raise GeminiAPIError(last_message, status_code=last_status)


def translate_text(
    text: str,
    source_lang: str,
    target_lang: str,
    api_key: str,
    model_pref: str = "auto",
    _requester: Callable[[str, dict[str, Any], dict[str, str], float], tuple[int, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Translate text using Gemini Flash-Lite with automatic HTTP 429/5xx fallback."""
    return polish_and_translate(
        text=text,
        source_lang=source_lang,
        target_lang=target_lang,
        api_key=api_key,
        model_pref=model_pref,
        smart_polish=False,
        _requester=_requester,
    )
