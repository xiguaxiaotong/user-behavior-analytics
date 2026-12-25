"""去重规则 D1 / D2（v0.1 初版：仅按 event_id 去重）。

先按最小实现提交，由测试驱动补全：空 event_id 的落回键判重在 v0.2 修复。
"""
from __future__ import annotations

import pandas as pd

FALLBACK_KEY = ["user_id", "device_id", "event_type", "page", "event_time"]


def duplicate_masks(df: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """返回 (D1 重复掩码, D2 重复掩码)。掩码为 True 的行需被剔除。"""
    dup_id = df.duplicated(subset=["event_id"], keep="first")
    dup_fb = pd.Series(False, index=df.index)
    return dup_id, dup_fb
