"""Bilingual (Vietnamese/English) text normalization and language detection."""

import re
import unicodedata
from typing import Literal

_VI_DIACRITICS_RE = re.compile(
    r"[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]",
    re.IGNORECASE,
)

_VI_NO_ACCENT_HINTS = (
    "xin chao",
    "chao ban",
    "kiem tra",
    "he thong",
    "tai sao",
    "giup toi",
    "co van de",
    "trien khai",
    "khac phuc",
    "ban co the",
    "giai thich",
    "bi loi",
    "cham",
)


def normalize_vi_en(text: str) -> str:
    """Lowercase and strip Vietnamese diacritics so accented and unaccented queries match uniformly."""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", replaced)
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return " ".join(stripped.lower().split())


def detect_language(text: str, preferred_lang: str | None = None) -> Literal["vi", "en"]:
    """Detect whether the user message is Vietnamese (with or without accents) or English."""
    if _VI_DIACRITICS_RE.search(text):
        return "vi"
    norm = normalize_vi_en(text)
    if any(hint in norm for hint in _VI_NO_ACCENT_HINTS):
        return "vi"
    if preferred_lang in ("vi", "en"):
        return preferred_lang  # type: ignore[return-value]
    return "en"
