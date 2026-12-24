"""Comprehensive world language catalog and script/orthography rules for VX Voice Input."""
from __future__ import annotations

from typing import Any

RTL_LANG_PREFIXES: frozenset[str] = frozenset(
    {"ur", "ar", "fa", "ps", "sd", "he", "iw", "yi", "ug", "dv", "ku", "ks"}
)

POPULAR_INPUT_CODES: tuple[str, ...] = (
    "ur-PK",
    "en-US",
    "ar-SA",
    "pa-PK",
    "ps-AF",
    "sd-PK",
    "hi-IN",
    "fa-IR",
    "tr-TR",
    "zh-CN",
    "es-ES",
    "fr-FR",
    "de-DE",
    "ru-RU",
    "ja-JP",
    "ko-KR",
    "pt-BR",
    "id-ID",
    "bn-BD",
)

POPULAR_TARGET_CODES: tuple[str, ...] = (
    "en",
    "ur",
    "ar",
    "pa",
    "ps",
    "sd",
    "hi",
    "fa",
    "tr",
    "zh-CN",
    "es",
    "fr",
    "de",
    "ru",
    "ja",
    "ko",
    "pt",
    "id",
    "bn",
)

# 1-to-1 catalog of supported world languages (BCP-47 input code -> target code -> script rule)
ALL_LANGUAGES: tuple[dict[str, Any], ...] = (
    {"code": "af-ZA", "target_code": "af", "name": "Afrikaans", "rtl": False},
    {"code": "sq-AL", "target_code": "sq", "name": "Albanian", "rtl": False},
    {"code": "am-ET", "target_code": "am", "name": "Amharic", "rtl": False},
    {
        "code": "ar-SA",
        "target_code": "ar",
        "name": "Arabic (Saudi Arabia)",
        "native_script": "Standard Arabic script (RTL). Use Arabic question mark (؟) and comma (،).",
        "rtl": True,
    },
    {"code": "hy-AM", "target_code": "hy", "name": "Armenian", "rtl": False},
    {"code": "as-IN", "target_code": "as", "name": "Assamese", "rtl": False},
    {"code": "az-AZ", "target_code": "az", "name": "Azerbaijani", "rtl": False},
    {"code": "eu-ES", "target_code": "eu", "name": "Basque", "rtl": False},
    {"code": "be-BY", "target_code": "be", "name": "Belarusian", "rtl": False},
    {"code": "bn-BD", "target_code": "bn", "name": "Bengali", "rtl": False},
    {"code": "bs-BA", "target_code": "bs", "name": "Bosnian", "rtl": False},
    {"code": "bg-BG", "target_code": "bg", "name": "Bulgarian", "rtl": False},
    {"code": "my-MM", "target_code": "my", "name": "Burmese (Myanmar)", "rtl": False},
    {"code": "ca-ES", "target_code": "ca", "name": "Catalan", "rtl": False},
    {"code": "ceb-PH", "target_code": "ceb", "name": "Cebuano", "rtl": False},
    {"code": "zh-CN", "target_code": "zh-CN", "name": "Chinese (Simplified)", "rtl": False},
    {"code": "zh-TW", "target_code": "zh-TW", "name": "Chinese (Traditional)", "rtl": False},
    {"code": "hr-HR", "target_code": "hr", "name": "Croatian", "rtl": False},
    {"code": "cs-CZ", "target_code": "cs", "name": "Czech", "rtl": False},
    {"code": "da-DK", "target_code": "da", "name": "Danish", "rtl": False},
    {"code": "nl-NL", "target_code": "nl", "name": "Dutch", "rtl": False},
    {"code": "en-US", "target_code": "en", "name": "English (US)", "rtl": False},
    {"code": "en-GB", "target_code": "en-GB", "name": "English (UK)", "rtl": False},
    {"code": "et-EE", "target_code": "et", "name": "Estonian", "rtl": False},
    {"code": "fil-PH", "target_code": "tl", "name": "Filipino (Tagalog)", "rtl": False},
    {"code": "fi-FI", "target_code": "fi", "name": "Finnish", "rtl": False},
    {"code": "fr-FR", "target_code": "fr", "name": "French", "rtl": False},
    {"code": "gl-ES", "target_code": "gl", "name": "Galician", "rtl": False},
    {"code": "ka-GE", "target_code": "ka", "name": "Georgian", "rtl": False},
    {"code": "de-DE", "target_code": "de", "name": "German", "rtl": False},
    {"code": "el-GR", "target_code": "el", "name": "Greek", "rtl": False},
    {"code": "gu-IN", "target_code": "gu", "name": "Gujarati", "rtl": False},
    {"code": "ht-HT", "target_code": "ht", "name": "Haitian Creole", "rtl": False},
    {"code": "ha-NG", "target_code": "ha", "name": "Hausa", "rtl": False},
    {"code": "he-IL", "target_code": "he", "name": "Hebrew", "rtl": True},
    {
        "code": "hi-IN",
        "target_code": "hi",
        "name": "Hindi (India)",
        "native_script": "Devanagari script only.",
        "rtl": False,
    },
    {"code": "hu-HU", "target_code": "hu", "name": "Hungarian", "rtl": False},
    {"code": "is-IS", "target_code": "is", "name": "Icelandic", "rtl": False},
    {"code": "ig-NG", "target_code": "ig", "name": "Igbo", "rtl": False},
    {"code": "id-ID", "target_code": "id", "name": "Indonesian", "rtl": False},
    {"code": "ga-IE", "target_code": "ga", "name": "Irish", "rtl": False},
    {"code": "it-IT", "target_code": "it", "name": "Italian", "rtl": False},
    {"code": "ja-JP", "target_code": "ja", "name": "Japanese", "rtl": False},
    {"code": "jv-ID", "target_code": "jv", "name": "Javanese", "rtl": False},
    {"code": "kn-IN", "target_code": "kn", "name": "Kannada", "rtl": False},
    {"code": "kk-KZ", "target_code": "kk", "name": "Kazakh", "rtl": False},
    {"code": "km-KH", "target_code": "km", "name": "Khmer", "rtl": False},
    {"code": "rw-RW", "target_code": "rw", "name": "Kinyarwanda", "rtl": False},
    {"code": "ko-KR", "target_code": "ko", "name": "Korean", "rtl": False},
    {"code": "ku-IQ", "target_code": "ku", "name": "Kurdish", "rtl": True},
    {"code": "ky-KG", "target_code": "ky", "name": "Kyrgyz", "rtl": False},
    {"code": "lo-LA", "target_code": "lo", "name": "Lao", "rtl": False},
    {"code": "lv-LV", "target_code": "lv", "name": "Latvian", "rtl": False},
    {"code": "lt-LT", "target_code": "lt", "name": "Lithuanian", "rtl": False},
    {"code": "lb-LU", "target_code": "lb", "name": "Luxembourgish", "rtl": False},
    {"code": "mk-MK", "target_code": "mk", "name": "Macedonian", "rtl": False},
    {"code": "ms-MY", "target_code": "ms", "name": "Malay", "rtl": False},
    {"code": "ml-IN", "target_code": "ml", "name": "Malayalam", "rtl": False},
    {"code": "mt-MT", "target_code": "mt", "name": "Maltese", "rtl": False},
    {"code": "mi-NZ", "target_code": "mi", "name": "Maori", "rtl": False},
    {"code": "mr-IN", "target_code": "mr", "name": "Marathi", "rtl": False},
    {"code": "mn-MN", "target_code": "mn", "name": "Mongolian", "rtl": False},
    {"code": "ne-NP", "target_code": "ne", "name": "Nepali", "rtl": False},
    {"code": "nb-NO", "target_code": "no", "name": "Norwegian", "rtl": False},
    {"code": "or-IN", "target_code": "or", "name": "Odia", "rtl": False},
    {
        "code": "ps-AF",
        "target_code": "ps",
        "name": "Pashto",
        "native_script": "Perso-Arabic Pashto script (RTL). Never use Devanagari.",
        "rtl": True,
    },
    {
        "code": "fa-IR",
        "target_code": "fa",
        "name": "Persian (Farsi)",
        "native_script": "Perso-Arabic Farsi script (RTL). Use Persian question mark (؟).",
        "rtl": True,
    },
    {"code": "pl-PL", "target_code": "pl", "name": "Polish", "rtl": False},
    {"code": "pt-BR", "target_code": "pt", "name": "Portuguese (Brazil)", "rtl": False},
    {
        "code": "pa-PK",
        "target_code": "pa",
        "name": "Punjabi (Shahmukhi)",
        "native_script": "Perso-Arabic Shahmukhi script (RTL). Prefer Shahmukhi over Gurmukhi.",
        "rtl": True,
    },
    {"code": "ro-RO", "target_code": "ro", "name": "Romanian", "rtl": False},
    {"code": "ru-RU", "target_code": "ru", "name": "Russian", "rtl": False},
    {"code": "sr-RS", "target_code": "sr", "name": "Serbian", "rtl": False},
    {
        "code": "sd-PK",
        "target_code": "sd",
        "name": "Sindhi",
        "native_script": "Perso-Arabic Sindhi script (RTL). Never use Devanagari.",
        "rtl": True,
    },
    {"code": "si-LK", "target_code": "si", "name": "Sinhala", "rtl": False},
    {"code": "sk-SK", "target_code": "sk", "name": "Slovak", "rtl": False},
    {"code": "sl-SI", "target_code": "sl", "name": "Slovenian", "rtl": False},
    {"code": "so-SO", "target_code": "so", "name": "Somali", "rtl": False},
    {"code": "es-ES", "target_code": "es", "name": "Spanish", "rtl": False},
    {"code": "su-ID", "target_code": "su", "name": "Sundanese", "rtl": False},
    {"code": "sw-KE", "target_code": "sw", "name": "Swahili", "rtl": False},
    {"code": "sv-SE", "target_code": "sv", "name": "Swedish", "rtl": False},
    {"code": "tg-TJ", "target_code": "tg", "name": "Tajik", "rtl": False},
    {"code": "ta-IN", "target_code": "ta", "name": "Tamil", "rtl": False},
    {"code": "tt-RU", "target_code": "tt", "name": "Tatar", "rtl": False},
    {"code": "te-IN", "target_code": "te", "name": "Telugu", "rtl": False},
    {"code": "th-TH", "target_code": "th", "name": "Thai", "rtl": False},
    {"code": "tr-TR", "target_code": "tr", "name": "Turkish", "rtl": False},
    {"code": "tk-TM", "target_code": "tk", "name": "Turkmen", "rtl": False},
    {"code": "uk-UA", "target_code": "uk", "name": "Ukrainian", "rtl": False},
    {
        "code": "ur-PK",
        "target_code": "ur",
        "name": "Urdu (Pakistan)",
        "native_script": (
            "Perso-Arabic Urdu script (Nastaliq, RTL) — NEVER use Devanagari/Hindi script. "
            "Use proper Urdu orthography (e.g. آپ not اپ) and Urdu punctuation (۔ for full stop, ؟ for question mark)."
        ),
        "rtl": True,
    },
    {"code": "ug-CN", "target_code": "ug", "name": "Uyghur", "rtl": True},
    {"code": "uz-UZ", "target_code": "uz", "name": "Uzbek", "rtl": False},
    {"code": "vi-VN", "target_code": "vi", "name": "Vietnamese", "rtl": False},
    {"code": "cy-GB", "target_code": "cy", "name": "Welsh", "rtl": False},
    {"code": "xh-ZA", "target_code": "xh", "name": "Xhosa", "rtl": False},
    {"code": "yi-001", "target_code": "yi", "name": "Yiddish", "rtl": True},
    {"code": "yo-NG", "target_code": "yo", "name": "Yoruba", "rtl": False},
    {"code": "zu-ZA", "target_code": "zu", "name": "Zulu", "rtl": False},
)

# Explicit per-language Google Noto typography presets
_FONT_NASTALIQ = {
    "font_family": "'Noto Nastaliq Urdu', 'Jameel Noori Nastaleeq', 'Noto Naskh Arabic', serif",
    "line_height": 2.1,
    "font_scale": 1.06,
    "font_weight": 400,
    "google_font": "Noto+Nastaliq+Urdu:wght@400;500;600;700",
}
_FONT_ARABIC = {
    "font_family": "'Noto Naskh Arabic', 'Noto Sans Arabic', sans-serif",
    "line_height": 2.15,
    "font_scale": 1.08,
    "google_font": "Noto+Naskh+Arabic:wght@400;500;600;700",
}
_FONT_DEVANAGARI = {
    "font_family": "'Noto Sans Devanagari', sans-serif",
    "line_height": 1.95,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Devanagari:wght@400;500;600;700",
}
_FONT_BENGALI = {
    "font_family": "'Noto Sans Bengali', sans-serif",
    "line_height": 1.95,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Bengali:wght@400;500;600;700",
}
_FONT_GUJARATI = {
    "font_family": "'Noto Sans Gujarati', sans-serif",
    "line_height": 1.9,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Gujarati:wght@400;500;600;700",
}
_FONT_KANNADA = {
    "font_family": "'Noto Sans Kannada', sans-serif",
    "line_height": 1.95,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Kannada:wght@400;500;600;700",
}
_FONT_MALAYALAM = {
    "font_family": "'Noto Sans Malayalam', sans-serif",
    "line_height": 1.95,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Malayalam:wght@400;500;600;700",
}
_FONT_ODIA = {
    "font_family": "'Noto Sans Oriya', sans-serif",
    "line_height": 1.95,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Oriya:wght@400;500;600;700",
}
_FONT_SINHALA = {
    "font_family": "'Noto Sans Sinhala', sans-serif",
    "line_height": 1.95,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Sinhala:wght@400;500;600;700",
}
_FONT_TAMIL = {
    "font_family": "'Noto Sans Tamil', sans-serif",
    "line_height": 1.95,
    "font_scale": 1.02,
    "google_font": "Noto+Sans+Tamil:wght@400;500;600;700",
}
_FONT_TELUGU = {
    "font_family": "'Noto Sans Telugu', sans-serif",
    "line_height": 1.95,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Telugu:wght@400;500;600;700",
}
_FONT_CJK_SC = {
    "font_family": "'Noto Sans SC', 'Noto Sans CJK SC', sans-serif",
    "line_height": 1.85,
    "font_scale": 1.02,
    "google_font": "Noto+Sans+SC:wght@400;500;700",
}
_FONT_CJK_TC = {
    "font_family": "'Noto Sans TC', 'Noto Sans CJK TC', sans-serif",
    "line_height": 1.85,
    "font_scale": 1.02,
    "google_font": "Noto+Sans+TC:wght@400;500;700",
}
_FONT_CJK_JP = {
    "font_family": "'Noto Sans JP', 'Noto Sans CJK JP', sans-serif",
    "line_height": 1.85,
    "font_scale": 1.02,
    "google_font": "Noto+Sans+JP:wght@400;500;700",
}
_FONT_CJK_KR = {
    "font_family": "'Noto Sans KR', 'Noto Sans CJK KR', sans-serif",
    "line_height": 1.85,
    "font_scale": 1.02,
    "google_font": "Noto+Sans+KR:wght@400;500;700",
}
_FONT_THAI = {
    "font_family": "'Noto Sans Thai', 'Noto Looped Thai', sans-serif",
    "line_height": 2.0,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Thai:wght@400;500;600;700",
}
_FONT_LAO = {
    "font_family": "'Noto Sans Lao', 'Noto Looped Lao', sans-serif",
    "line_height": 2.0,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Lao:wght@400;500;600;700",
}
_FONT_KHMER = {
    "font_family": "'Noto Sans Khmer', sans-serif",
    "line_height": 2.1,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Khmer:wght@400;500;600;700",
}
_FONT_MYANMAR = {
    "font_family": "'Noto Sans Myanmar', sans-serif",
    "line_height": 2.1,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Myanmar:wght@400;500;600;700",
}
_FONT_HEBREW = {
    "font_family": "'Noto Sans Hebrew', 'Noto Serif Hebrew', sans-serif",
    "line_height": 1.9,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Hebrew:wght@400;500;600;700",
}
_FONT_ARMENIAN = {
    "font_family": "'Noto Sans Armenian', sans-serif",
    "line_height": 1.85,
    "font_scale": 1.02,
    "google_font": "Noto+Sans+Armenian:wght@400;500;600;700",
}
_FONT_GEORGIAN = {
    "font_family": "'Noto Sans Georgian', sans-serif",
    "line_height": 1.85,
    "font_scale": 1.02,
    "google_font": "Noto+Sans+Georgian:wght@400;500;600;700",
}
_FONT_ETHIOPIC = {
    "font_family": "'Noto Sans Ethiopic', sans-serif",
    "line_height": 1.9,
    "font_scale": 1.04,
    "google_font": "Noto+Sans+Ethiopic:wght@400;500;600;700",
}
_FONT_LATIN = {
    "font_family": "'Inter', 'Noto Sans', system-ui, sans-serif",
    "line_height": 1.75,
    "font_scale": 1.0,
    "google_font": "Noto+Sans:wght@400;500;600;700",
}

# Explicit 1-to-1 font profile mapping for all 99 supported languages
LANGUAGE_FONT_MAP: dict[str, dict[str, Any]] = {
    "af-ZA": _FONT_LATIN,
    "sq-AL": _FONT_LATIN,
    "am-ET": _FONT_ETHIOPIC,
    "ar-SA": _FONT_ARABIC,
    "hy-AM": _FONT_ARMENIAN,
    "as-IN": _FONT_BENGALI,
    "az-AZ": _FONT_LATIN,
    "eu-ES": _FONT_LATIN,
    "be-BY": _FONT_LATIN,
    "bn-BD": _FONT_BENGALI,
    "bs-BA": _FONT_LATIN,
    "bg-BG": _FONT_LATIN,
    "my-MM": _FONT_MYANMAR,
    "ca-ES": _FONT_LATIN,
    "ceb-PH": _FONT_LATIN,
    "zh-CN": _FONT_CJK_SC,
    "zh-TW": _FONT_CJK_TC,
    "hr-HR": _FONT_LATIN,
    "cs-CZ": _FONT_LATIN,
    "da-DK": _FONT_LATIN,
    "nl-NL": _FONT_LATIN,
    "en-US": _FONT_LATIN,
    "en-GB": _FONT_LATIN,
    "et-EE": _FONT_LATIN,
    "fil-PH": _FONT_LATIN,
    "fi-FI": _FONT_LATIN,
    "fr-FR": _FONT_LATIN,
    "gl-ES": _FONT_LATIN,
    "ka-GE": _FONT_GEORGIAN,
    "de-DE": _FONT_LATIN,
    "el-GR": _FONT_LATIN,
    "gu-IN": _FONT_GUJARATI,
    "ht-HT": _FONT_LATIN,
    "ha-NG": _FONT_LATIN,
    "he-IL": _FONT_HEBREW,
    "hi-IN": _FONT_DEVANAGARI,
    "hu-HU": _FONT_LATIN,
    "is-IS": _FONT_LATIN,
    "ig-NG": _FONT_LATIN,
    "id-ID": _FONT_LATIN,
    "ga-IE": _FONT_LATIN,
    "it-IT": _FONT_LATIN,
    "ja-JP": _FONT_CJK_JP,
    "jv-ID": _FONT_LATIN,
    "kn-IN": _FONT_KANNADA,
    "kk-KZ": _FONT_LATIN,
    "km-KH": _FONT_KHMER,
    "rw-RW": _FONT_LATIN,
    "ko-KR": _FONT_CJK_KR,
    "ku-IQ": _FONT_ARABIC,
    "ky-KG": _FONT_LATIN,
    "lo-LA": _FONT_LAO,
    "lv-LV": _FONT_LATIN,
    "lt-LT": _FONT_LATIN,
    "lb-LU": _FONT_LATIN,
    "mk-MK": _FONT_LATIN,
    "ms-MY": _FONT_LATIN,
    "ml-IN": _FONT_MALAYALAM,
    "mt-MT": _FONT_LATIN,
    "mi-NZ": _FONT_LATIN,
    "mr-IN": _FONT_DEVANAGARI,
    "mn-MN": _FONT_LATIN,
    "ne-NP": _FONT_DEVANAGARI,
    "nb-NO": _FONT_LATIN,
    "or-IN": _FONT_ODIA,
    "ps-AF": _FONT_ARABIC,
    "fa-IR": _FONT_ARABIC,
    "pl-PL": _FONT_LATIN,
    "pt-BR": _FONT_LATIN,
    "pa-PK": _FONT_NASTALIQ,
    "ro-RO": _FONT_LATIN,
    "ru-RU": _FONT_LATIN,
    "sr-RS": _FONT_LATIN,
    "sd-PK": _FONT_ARABIC,
    "si-LK": _FONT_SINHALA,
    "sk-SK": _FONT_LATIN,
    "sl-SI": _FONT_LATIN,
    "so-SO": _FONT_LATIN,
    "es-ES": _FONT_LATIN,
    "su-ID": _FONT_LATIN,
    "sw-KE": _FONT_LATIN,
    "sv-SE": _FONT_LATIN,
    "tg-TJ": _FONT_LATIN,
    "ta-IN": _FONT_TAMIL,
    "tt-RU": _FONT_LATIN,
    "te-IN": _FONT_TELUGU,
    "th-TH": _FONT_THAI,
    "tr-TR": _FONT_LATIN,
    "tk-TM": _FONT_LATIN,
    "uk-UA": _FONT_LATIN,
    "ur-PK": _FONT_NASTALIQ,
    "ug-CN": _FONT_ARABIC,
    "uz-UZ": _FONT_LATIN,
    "vi-VN": _FONT_LATIN,
    "cy-GB": _FONT_LATIN,
    "xh-ZA": _FONT_LATIN,
    "yi-001": _FONT_HEBREW,
    "yo-NG": _FONT_LATIN,
    "zu-ZA": _FONT_LATIN,
}


def _enrich_language(entry: dict[str, Any]) -> dict[str, Any]:
    font_profile = LANGUAGE_FONT_MAP[entry["code"]]
    return {
        **entry,
        "font_family": font_profile["font_family"],
        "line_height": font_profile["line_height"],
        "font_scale": font_profile["font_scale"],
        "font_weight": font_profile.get("font_weight", 400),
        "google_font": font_profile["google_font"],
    }


ENRICHED_LANGUAGES: tuple[dict[str, Any], ...] = tuple(_enrich_language(item) for item in ALL_LANGUAGES)

_BY_INPUT_CODE: dict[str, dict[str, Any]] = {item["code"].lower(): item for item in ENRICHED_LANGUAGES}
_BY_TARGET_CODE: dict[str, dict[str, Any]] = {item["target_code"].lower(): item for item in ENRICHED_LANGUAGES}


def get_font_profile(code: str | None) -> dict[str, Any]:
    """Return typography settings (font_family, line_height, font_scale, font_weight, google_font) for a language."""
    info = get_language_by_code(code)
    return {
        "font_family": info.get("font_family", _FONT_LATIN["font_family"]),
        "line_height": info.get("line_height", _FONT_LATIN["line_height"]),
        "font_scale": info.get("font_scale", _FONT_LATIN["font_scale"]),
        "font_weight": info.get("font_weight", 400),
        "google_font": info.get("google_font", _FONT_LATIN["google_font"]),
    }


def get_language_by_code(code: str | None) -> dict[str, Any]:
    """Resolve an input BCP-47 code or target language code to its metadata entry."""
    raw = (code or "ur-PK").strip()
    low = raw.lower()
    if low in _BY_INPUT_CODE:
        return _BY_INPUT_CODE[low]
    if low in _BY_TARGET_CODE:
        return _BY_TARGET_CODE[low]
    prefix = low.split("-", 1)[0]
    if prefix in _BY_TARGET_CODE:
        return _BY_TARGET_CODE[prefix]
    for item in ENRICHED_LANGUAGES:
        if item["code"].lower().startswith(prefix + "-"):
            return item
    return {
        "code": raw,
        "target_code": prefix,
        "name": raw,
        "rtl": prefix in RTL_LANG_PREFIXES,
        **_FONT_LATIN,
    }


def get_script_instruction(code: str | None) -> str:
    """Return explicit script and orthography guidance for the given language."""
    info = get_language_by_code(code)
    custom = info.get("native_script")
    if custom:
        return str(custom)
    return f"Write strictly in the standard native script for {info['name']}."


def get_catalog_payload() -> dict[str, Any]:
    """Return structured language dropdown lists (popular first, full A-Z below) and font map."""
    popular_input = [
        _BY_INPUT_CODE[c.lower()] for c in POPULAR_INPUT_CODES if c.lower() in _BY_INPUT_CODE
    ]
    popular_input_set = {item["code"] for item in popular_input}
    all_input = sorted(
        [item for item in ENRICHED_LANGUAGES if item["code"] not in popular_input_set],
        key=lambda x: x["name"].lower(),
    )

    popular_target = [
        _BY_TARGET_CODE[c.lower()] for c in POPULAR_TARGET_CODES if c.lower() in _BY_TARGET_CODE
    ]
    popular_target_set = {item["target_code"] for item in popular_target}
    all_target = sorted(
        [item for item in ENRICHED_LANGUAGES if item["target_code"] not in popular_target_set],
        key=lambda x: x["name"].lower(),
    )

    fonts_by_code: dict[str, dict[str, Any]] = {}
    for item in ENRICHED_LANGUAGES:
        profile = {
            "font_family": item["font_family"],
            "line_height": item["line_height"],
            "font_scale": item["font_scale"],
            "font_weight": item.get("font_weight", 400),
            "google_font": item["google_font"],
        }
        fonts_by_code[item["code"]] = profile
        fonts_by_code[item["target_code"]] = profile

    return {
        "popular_input": popular_input,
        "all_input": all_input,
        "popular_target": popular_target,
        "all_target": all_target,
        "rtl_prefixes": sorted(RTL_LANG_PREFIXES),
        "fonts_by_code": fonts_by_code,
    }
