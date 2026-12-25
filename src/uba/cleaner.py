"""清洗与隔离区：按 R1–R7 固定顺序判定，命中即隔离并记录首个原因码。

设计要点
--------
* 不静默丢弃任何一行：被剔除的行全部进入 quarantine（含 reject_reason），
  行数守恒：rows_in == rows_clean + rows_quarantined。
* 只做“让数据可用”的最小修整：字符串 strip、event_type 小写化；
  不做猜测式修复（如无法解析的时间一律隔离，不填默认值）。
* 时区：event_time 按 ISO-8601 解析为 UTC，再换算为北京时间取自然日。
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import dedupe
from .schema import (
    BEIJING_TZ,
    BOT_DEVICE_PREFIX,
    COL_DATE,
    COL_REASON,
    COL_TIME_BJ,
    COL_TIME_UTC,
    RAW_COLUMNS,
    REASON_ORDER,
    RULE_ORDER,
    VALID_EVENT_TYPES,
    WINDOW_END_UTC,
    WINDOW_START_UTC,
)

_TS = "_ts"


class SchemaError(ValueError):
    """输入缺少必需列。"""


class EmptyInputError(ValueError):
    """输入为空（0 行）。"""


@dataclass
class CleanResult:
    clean: pd.DataFrame
    quarantine: pd.DataFrame
    stats: dict

    def by_reason(self) -> dict[str, int]:
        return self.stats["by_reason"]


def _check_schema(df: pd.DataFrame) -> None:
    missing = [c for c in RAW_COLUMNS if c not in df.columns]
    if missing:
        raise SchemaError(
            f"输入缺少必需列: {missing}；期望列: {list(RAW_COLUMNS)}"
        )


def clean_events(df_raw: pd.DataFrame) -> CleanResult:
    """执行 R1–R7 清洗，返回 clean / quarantine / stats。"""
    _check_schema(df_raw)
    rows_in = len(df_raw)
    if rows_in == 0:
        raise EmptyInputError("输入数据为 0 行，无法清洗；请检查上游文件是否为空")

    df = df_raw.loc[:, list(RAW_COLUMNS)].copy().reset_index(drop=True)
    for col in RAW_COLUMNS:
        df[col] = df[col].astype("string").fillna("").str.strip()
    df["event_type"] = df["event_type"].str.lower()

    quarantined: list[pd.DataFrame] = []
    reasons: dict[str, int] = {code: 0 for code in REASON_ORDER}

    def reject(mask: pd.Series, code: str) -> None:
        nonlocal df
        if mask.any():
            part = df[mask].copy()
            part[COL_REASON] = code
            quarantined.append(part)
            reasons[code] = int(mask.sum())
            # 重置索引：pandas 3 的 duplicated() 返回 RangeIndex，若 df 索引不连续，
            # 后续布尔掩码会按索引对齐错位（见 BUG-002）
            df = df[~mask].copy().reset_index(drop=True)

    # R1 时间可解析（ISO-8601，带 Z 或显式偏移；无偏移的裸时间按 UTC 处理）
    df[_TS] = pd.to_datetime(df["event_time"], format="ISO8601", utc=True, errors="coerce")
    reject(df[_TS].isna(), "R1_BAD_TIME")

    # R2 落在统计窗口内（UTC 边界比较，等价于北京时间 2026-09-01 ~ 2026-09-14）
    reject((df[_TS] < WINDOW_START_UTC) | (df[_TS] >= WINDOW_END_UTC), "R2_OUT_OF_WINDOW")

    # R3 事件类型白名单
    reject(~df["event_type"].isin(VALID_EVENT_TYPES), "R3_BAD_TYPE")

    # R4 用户可归属
    reject(df["user_id"] == "", "R4_NULL_USER")

    # R5 剔除模拟器/脚本流量
    reject(df["device_id"].str.lower().str.startswith(BOT_DEVICE_PREFIX), "R5_BOT_DEVICE")

    # R6 / R7 去重。两把掩码必须分两次算：D1 剔除后行号已变化，
    # 若沿用剔除前算好的 D2 掩码会按索引错位（BUG-002）
    dup_id, _ = dedupe.duplicate_masks(df)
    reject(dup_id, "R6_DUP_EVENT_ID")
    _, dup_fb = dedupe.duplicate_masks(df)
    reject(dup_fb, "R7_DUP_FALLBACK_KEY")

    # 派生时间列：UTC 原值 + 北京时间 + 自然日
    df[COL_TIME_UTC] = df[_TS]
    df[COL_TIME_BJ] = df[_TS].dt.tz_convert(BEIJING_TZ)
    df[COL_DATE] = df[COL_TIME_BJ].dt.strftime("%Y-%m-%d")
    df = df.drop(columns=[_TS]).reset_index(drop=True)

    q_cols = list(RAW_COLUMNS) + [COL_REASON]
    if quarantined:
        quarantine = pd.concat(quarantined, ignore_index=True)[q_cols]
    else:
        quarantine = pd.DataFrame(columns=q_cols)

    rows_out = len(df)
    stats = {
        "rows_in": int(rows_in),
        "rows_clean": int(rows_out),
        "rows_quarantined": int(len(quarantine)),
        "by_reason": reasons,
        "valid_ratio": round(rows_out / rows_in, 6) if rows_in else 0.0,
        "duplicate_ratio": round((reasons["R6_DUP_EVENT_ID"] + reasons["R7_DUP_FALLBACK_KEY"]) / rows_in, 6) if rows_in else 0.0,
        "rule_order": list(RULE_ORDER),
    }
    # 行数守恒断言：任何一行要么进入 clean，要么进入 quarantine
    assert stats["rows_clean"] + stats["rows_quarantined"] == stats["rows_in"]
    return CleanResult(clean=df, quarantine=quarantine, stats=stats)
