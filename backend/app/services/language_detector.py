from __future__ import annotations

import re
from collections import Counter
from typing import Any

try:
    from langdetect import DetectorFactory, detect_langs

    DetectorFactory.seed = 0
    HAS_LANGDETECT = True
except Exception:
    HAS_LANGDETECT = False

# Comprehensive language registry covering minority scripts & major world languages
LANGUAGE_META: dict[str, tuple[str, str]] = {
    "km": ("柬埔寨语（高棉语）", "ភាសាខ្មែរ"),
    "zh": ("中文", "中文"),
    "en": ("英语", "English"),
    "th": ("泰语", "ภาษาไทย"),
    "lo": ("老挝语", "ພາສາລາວ"),
    "my": ("缅甸语", "မြန်မာဘာသာ"),
    "vi": ("越南语", "Tiếng Việt"),
    "ja": ("日语", "日本語"),
    "ko": ("韩语", "한국어"),
    "bo": ("藏语", "བོད་སྐད"),
    "mn": ("蒙古语", "ᠮᠣᠩᠭᠣᠯ"),
    "ii": ("彝语", "ꆈꌠ꒿"),
    "ug": ("维吾尔语", "ئۇيغۇرچە"),
    "ar": ("阿拉伯语", "العربية"),
    "fa": ("波斯语", "فارسی"),
    "ru": ("俄语", "Русский"),
    "kk": ("哈萨克语", "Қазақша"),
    "uk": ("乌克兰语", "Українська"),
    "hi": ("印地语", "हिन्दी"),
    "bn": ("孟加拉语", "বাংলা"),
    "ta": ("泰米尔语", "தமிழ்"),
    "el": ("希腊语", "Ελληνικά"),
    "he": ("希伯来语", "עברית"),
    "fr": ("法语", "Français"),
    "de": ("德语", "Deutsch"),
    "es": ("西班牙语", "Español"),
    "pt": ("葡萄牙语", "Português"),
    "it": ("意大利语", "Italiano"),
    "nl": ("荷兰语", "Nederlands"),
    "tr": ("土耳其语", "Türkçe"),
    "id": ("印度尼西亚语", "Bahasa Indonesia"),
    "ms": ("马来语", "Bahasa Melayu"),
    "pl": ("波兰语", "Polski"),
    "sv": ("瑞典语", "Svenska"),
    "unknown": ("未识别语种", "Unknown"),
}

# Vietnamese specific diacritics to distinguish reliably from other Latin scripts
_VIETNAMESE_CHARS = set(
    "ăâđêôơưĂÂĐÊÔƠƯ"
    "áàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ"
    "ÁÀẢÃẠẤẦẨẪẬẮẰẲẴẶÉÈẺẼẸẾỀỂỄỆÍÌỈĨỊÓÒỎÕỌỐỒỔỖỘỚỜỞỠỢÚÙỦŨỤỨỪỬỮỰÝỲỶỸỴ"
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_LATEX_CMD_RE = re.compile(r"\\[a-zA-Z]+")


def _clean_text(text: str) -> str:
    cleaned = _HTML_TAG_RE.sub(" ", text or "")
    cleaned = _LATEX_CMD_RE.sub(" ", cleaned)
    return cleaned.strip()


def _classify_char_script(ch: str) -> str | None:
    cp = ord(ch)
    # Khmer (Cambodian)
    if 0x1780 <= cp <= 0x17FF or 0x19E0 <= cp <= 0x19FF:
        return "km"
    # Thai
    if 0x0E00 <= cp <= 0x0E7F:
        return "th"
    # Lao
    if 0x0E80 <= cp <= 0x0EFF:
        return "lo"
    # Myanmar / Burmese
    if 0x1000 <= cp <= 0x109F or 0xAA60 <= cp <= 0xAA7F:
        return "my"
    # Tibetan
    if 0x0F00 <= cp <= 0x0FFF:
        return "bo"
    # Traditional Mongolian
    if 0x1800 <= cp <= 0x18AF:
        return "mn"
    # Yi
    if 0xA000 <= cp <= 0xA4CF:
        return "ii"
    # Hangul (Korean)
    if 0xAC00 <= cp <= 0xD7AF or 0x1100 <= cp <= 0x11FF or 0x3130 <= cp <= 0x318F:
        return "ko"
    # Hiragana / Katakana (Japanese)
    if 0x3040 <= cp <= 0x30FF or 0x31F0 <= cp <= 0x31FF:
        return "ja"
    # CJK Unified Ideographs
    if 0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF or 0x20000 <= cp <= 0x2A6DF:
        return "zh"
    # Arabic / Uyghur / Persian
    if 0x0600 <= cp <= 0x06FF or 0x0750 <= cp <= 0x077F or 0xFB50 <= cp <= 0xFDFF:
        return "ar_script"
    # Cyrillic (Russian / Kazakh / Ukrainian)
    if 0x0400 <= cp <= 0x052F:
        return "cyrillic"
    # Devanagari (Hindi)
    if 0x0900 <= cp <= 0x097F:
        return "hi"
    # Bengali
    if 0x0980 <= cp <= 0x09FF:
        return "bn"
    # Tamil
    if 0x0B80 <= cp <= 0x0BFF:
        return "ta"
    # Greek
    if 0x0370 <= cp <= 0x03FF:
        return "el"
    # Hebrew
    if 0x0590 <= cp <= 0x05FF:
        return "he"
    # Latin
    if (0x0041 <= cp <= 0x005A) or (0x0061 <= cp <= 0x007A) or (0x00C0 <= cp <= 0x024F) or (0x1E00 <= cp <= 0x1EFF):
        return "latin"
    return None


def _refine_arabic(text: str) -> str:
    # Uyghur specific Arabic letters (ە, ۆ, ۈ, ۇ, ې, ى, ڭ)
    uyghur_markers = set("ەۆۈۇېڭ")
    persian_markers = set("پچژگ")
    if any(ch in uyghur_markers for ch in text):
        return "ug"
    if any(ch in persian_markers for ch in text):
        return "fa"
    return "ar"


def _refine_cyrillic(text: str) -> str:
    kazakh_markers = set("ӘәҒғҚқҢңӨөҰұҮүҺһ")
    ukrainian_markers = set("ЄєІіЇїҐґ")
    if any(ch in kazakh_markers for ch in text):
        return "kk"
    if any(ch in ukrainian_markers for ch in text):
        return "uk"
    return "ru"


def _refine_latin(text: str) -> str:
    vi_hits = sum(1 for ch in text if ch in _VIETNAMESE_CHARS)
    if vi_hits >= 2:
        return "vi"
    latin_only = "".join(ch for ch in text if _classify_char_script(ch) == "latin" or ch.isspace())
    latin_only = " ".join(latin_only.split())
    if len(latin_only) >= 18 and HAS_LANGDETECT:
        try:
            langs = detect_langs(latin_only)
            if langs:
                top = langs[0]
                code = top.lang.split("-")[0]
                if code in LANGUAGE_META and top.prob >= 0.55:
                    return code
        except Exception:
            pass
    return "en"


COUNTRY_BY_LANG: dict[str, str] = {
    "km": "柬埔寨",
    "zh": "中国",
    "de": "德国",
    "en": "英语国家",
    "th": "泰国",
    "lo": "老挝",
    "my": "缅甸",
    "vi": "越南",
    "ja": "日本",
    "ko": "韩国",
    "fr": "法国",
    "es": "西班牙/拉美",
    "pt": "葡萄牙/巴西",
    "it": "意大利",
    "nl": "荷兰",
    "ru": "俄罗斯",
    "kk": "哈萨克斯坦",
    "uk": "乌克兰",
    "ar": "阿拉伯地区",
    "fa": "伊朗",
    "tr": "土耳其",
    "hi": "印度",
    "bn": "孟加拉国",
    "id": "印度尼西亚",
    "ms": "马来西亚",
    "bo": "中国西藏",
    "mn": "蒙古/内蒙古",
    "ug": "中国新疆",
    "ii": "中国彝族地区",
}


def infer_country_from_language(code: str) -> str:
    return COUNTRY_BY_LANG.get(code or "", "其他/国际")


def get_language_meta(code: str) -> tuple[str, str]:
    return LANGUAGE_META.get(code, LANGUAGE_META["unknown"])


def detect_languages_in_text(text: str) -> list[dict[str, Any]]:
    """Return sorted language distribution for a block, page, or full document."""
    cleaned = _clean_text(text)
    if not cleaned:
        return []

    raw_counts: Counter[str] = Counter()
    for ch in cleaned:
        script = _classify_char_script(ch)
        if script:
            raw_counts[script] += 1

    if not raw_counts:
        return []

    # If Kana is present alongside Kanji, attribute shared CJK to Japanese when Kana ratio is significant
    resolved: Counter[str] = Counter()
    ja_kana = raw_counts.get("ja", 0)
    zh_cjk = raw_counts.get("zh", 0)

    for script, count in raw_counts.items():
        if script == "zh" and ja_kana > 0 and ja_kana >= max(3, int(zh_cjk * 0.15)):
            resolved["ja"] += count
        elif script == "ar_script":
            resolved[_refine_arabic(cleaned)] += count
        elif script == "cyrillic":
            resolved[_refine_cyrillic(cleaned)] += count
        elif script == "latin":
            resolved[_refine_latin(cleaned)] += count
        else:
            resolved[script] += count

    total = sum(resolved.values())
    if total == 0:
        return []

    result: list[dict[str, Any]] = []
    for code, count in resolved.most_common():
        ratio = round(count / total, 4)
        if ratio < 0.02 and len(result) > 0:
            continue
        name, native = get_language_meta(code)
        result.append(
            {
                "code": code,
                "name": name,
                "native": native,
                "ratio": ratio,
                "char_count": int(count),
            }
        )
    return result


def detect_primary_language(text: str) -> tuple[str, str, str]:
    langs = detect_languages_in_text(text)
    if not langs:
        return ("", "", "")
    top = langs[0]
    return (top["code"], top["name"], top["native"])


def merge_language_distributions(items: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter()
    for dist in items:
        for item in dist:
            counts[item["code"]] += int(item.get("char_count", 0))
    total = sum(counts.values())
    if total == 0:
        return []
    merged: list[dict[str, Any]] = []
    for code, count in counts.most_common():
        ratio = round(count / total, 4)
        if ratio < 0.015 and len(merged) > 0:
            continue
        name, native = get_language_meta(code)
        merged.append(
            {
                "code": code,
                "name": name,
                "native": native,
                "ratio": ratio,
                "char_count": int(count),
            }
        )
    return merged
