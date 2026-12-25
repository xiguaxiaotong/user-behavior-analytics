"""去重规则 D1 / D2。

D1（event_id 去重）：event_id 非空的行，相同 event_id 只保留文件顺序中首次出现的一行。
D2（空 ID 落回键去重）：event_id 为空的行，按五元组
    (user_id, device_id, event_type, page, event_time) 判重，只保留首次出现的一行。

为什么 D2 不能简单地把空 event_id 当成同一个值？
    drop_duplicates(subset=["event_id"]) 会把所有空 ID 行视作相同 → 不同用户、不同事件
    被折叠成 1 行，DAU 被系统性低估（v0.1 的真实缺陷，见 tests/test_dedupe.py）。
"""
from __future__ import annotations

import pandas as pd

FALLBACK_KEY = ["user_id", "device_id", "event_type", "page", "event_time"]


def duplicate_masks(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """返回 (D1 重复掩码, D2 重复掩码)。掩码为 True 的行需被剔除。"""
    has_id = df["event_id"].ne("")
    dup_id = has_id & df.duplicated(subset=["event_id"], keep="first")
    dup_fb = (~has_id) & df.duplicated(subset=FALLBACK_KEY, keep="first")
    return dup_id, dup_fb
