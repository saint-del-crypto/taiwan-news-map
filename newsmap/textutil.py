"""文字處理工具：HTML 清理、標題正規化、相似度。"""

from __future__ import annotations

import html
import re

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_SUFFIX_RE = re.compile(r"\s+[-–—|｜]\s+[^-–—|｜]{2,25}$")
_NON_WORD_RE = re.compile(r"[\W_]+")


def strip_html(text: str | None) -> str:
    """移除 HTML 標籤與多餘空白，並還原 HTML entity。"""
    if not text:
        return ""
    text = html.unescape(text)
    text = _TAG_RE.sub(" ", text)
    return _WS_RE.sub(" ", text).strip()


def collapse_ws(text: str | None) -> str:
    return _WS_RE.sub(" ", text or "").strip()


def strip_source_suffix(title: str) -> str:
    """移除 Google News 標題尾端的「 - 媒體名稱」。

    只處理「空白 + 連字號 + 空白」的形式，避免誤砍標題中本來就有的連字號。
    """
    return _SUFFIX_RE.sub("", title).strip()


def normalize_title(title: str) -> str:
    """產生去重用的標題指紋：移除來源後綴、標點與空白。"""
    cleaned = strip_source_suffix(title)
    return _NON_WORD_RE.sub("", cleaned).lower()


def bigrams(text: str) -> set[str]:
    if len(text) < 2:
        return {text} if text else set()
    return {text[i : i + 2] for i in range(len(text) - 1)}


def dice_similarity(a: set[str], b: set[str]) -> float:
    """Sørensen–Dice 係數，介於 0（完全不同）與 1（完全相同）。"""
    if not a or not b:
        return 0.0
    return 2 * len(a & b) / (len(a) + len(b))


def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "…"
