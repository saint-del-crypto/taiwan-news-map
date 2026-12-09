"""跨來源去重：把「同一事件」的多家媒體報導合併成一則。"""

from __future__ import annotations

from datetime import datetime

from . import config
from .textutil import bigrams, dice_similarity, normalize_title


def _ts(ev: dict) -> float:
    return datetime.fromisoformat(ev["published_at"]).timestamp()


def dedupe(
    events: list[dict],
    *,
    threshold: float = config.DEDUPE_SIMILARITY,
    window_hours: float = config.DEDUPE_WINDOW_HOURS,
) -> list[dict]:
    """去除重複新聞。

    * 優先保留 ``rank`` 較小（原始媒體）者，其次保留摘要較完整、時間較早者。
    * 以標題字元 bigram 的 Dice 係數判斷相似度（舊版只比對前 18 字，容易誤合併）。
    * 只在 ``window_hours`` 內比較，避免每日例行標題（如開獎、收盤）跨日被合併。
    * 被合併的媒體會記錄在保留者的 ``sources`` 欄位。
    """
    ordered = sorted(
        events,
        key=lambda e: (e.get("rank", 9), -len(e.get("summary", "")), e["published_at"], e["id"]),
    )
    kept: list[dict] = []
    fingerprints: list[tuple[str, set[str], float]] = []
    window = window_hours * 3600

    for ev in ordered:
        norm = normalize_title(ev["title"])
        grams = bigrams(norm)
        ts = _ts(ev)
        match_idx = None
        for i, (k_norm, k_grams, k_ts) in enumerate(fingerprints):
            if abs(ts - k_ts) > window:
                continue
            if norm == k_norm or (
                min(len(norm), len(k_norm)) >= 8 and dice_similarity(grams, k_grams) >= threshold
            ):
                match_idx = i
                break

        if match_idx is None:
            ev = dict(ev)
            ev["sources"] = sorted(set(ev.get("sources", [])) - {ev["source"]})
            kept.append(ev)
            fingerprints.append((norm, grams, ts))
        else:
            host = kept[match_idx]
            extra = set(host.get("sources", [])) | {ev["source"]} | set(ev.get("sources", []))
            extra.discard(host["source"])
            host["sources"] = sorted(extra)

    kept.sort(key=lambda e: (e["published_at"], e["id"]), reverse=True)
    return kept
