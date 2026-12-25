"""指标计算：会话切分、日活（DAU）、留存、漏斗。

所有函数只依赖 cleaner 输出的干净事件表（含 event_date / event_time_utc 列），
不读文件、不依赖全局状态，便于单测与与 SQL 实现交叉比对。
"""
from __future__ import annotations

import pandas as pd

from .schema import (
    COL_DATE,
    COL_SESSION,
    COL_TIME_UTC,
    SESSION_GAP_MINUTES,
    VALID_EVENT_TYPES,
    WINDOW_END_BJ,
    BEIJING_TZ,
)

#: 数据窗口最后一个北京自然日（用于判断留存观察期是否完整）
LAST_DATA_DATE = (WINDOW_END_BJ.astimezone(BEIJING_TZ) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
RETENTION_DAYS = (1, 3, 7)

DAILY_COLUMNS = ["event_date", "dau", "events", "sessions", "new_users", "orders", "buyers", "events_per_user"]
RETENTION_COLUMNS = ["cohort_date", "cohort_size", "d1_users", "d1_rate", "d3_users", "d3_rate", "d7_users", "d7_rate"]
FUNNEL_COLUMNS = ["step", "users", "conv_from_prev", "conv_from_view"]


def sessionize(df: pd.DataFrame, gap_minutes: int = SESSION_GAP_MINUTES) -> pd.DataFrame:
    """按“同一用户相邻事件间隔 > gap_minutes 即切新会话”切分会话。

    输入需含 user_id 与 event_time_utc；返回按 (user_id, event_time_utc) 排序并带 session_id 的新表。
    空表原样返回（补空 session_id 列）。
    """
    if df.empty:
        out = df.copy()
        out[COL_SESSION] = pd.Series(dtype="string")
        return out
    d = df.sort_values(["user_id", COL_TIME_UTC], kind="mergesort").reset_index(drop=True)
    gap = d.groupby("user_id", sort=False)[COL_TIME_UTC].diff()
    starts = gap.isna() | (gap > pd.Timedelta(minutes=gap_minutes))
    # 每个“新会话起点”全局递增编号，同一用户的会话号因此连续且全局唯一
    d[COL_SESSION] = d["user_id"].astype(str) + "-s" + starts.cumsum().astype(str)
    return d


def daily_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """按北京时间自然日汇总：DAU、事件数、会话数、新用户、下单用户数。"""
    if df.empty:
        return pd.DataFrame(columns=DAILY_COLUMNS)
    d = df.copy()
    g = d.groupby(COL_DATE, sort=True)
    out = pd.DataFrame({
        "dau": g["user_id"].nunique(),
        "events": g.size(),
        "sessions": g[COL_SESSION].nunique(),
    })
    first_day = d.groupby("user_id")[COL_DATE].min()
    out["new_users"] = first_day.value_counts().reindex(out.index).fillna(0).astype(int)
    orders = d[d["event_type"] == "order"].groupby(COL_DATE)["user_id"].nunique()
    out["orders"] = (d.assign(_is_order=(d["event_type"] == "order").astype(int))
                      .groupby(COL_DATE)["_is_order"].sum().reindex(out.index).fillna(0).astype(int))
    out["buyers"] = orders.reindex(out.index).fillna(0).astype(int)
    out["events_per_user"] = (out["events"] / out["dau"]).round(3)
    return out.reset_index().rename(columns={"index": "event_date"})[DAILY_COLUMNS]


def retention(df: pd.DataFrame) -> pd.DataFrame:
    """按首活日 cohort 计算 D1 / D3 / D7 精确日留存；观察期不完整的格子留空。"""
    if df.empty:
        return pd.DataFrame(columns=RETENTION_COLUMNS)
    d = df[["user_id", COL_DATE]].drop_duplicates()
    first = d.groupby("user_id")[COL_DATE].min().rename("cohort_date")
    d = d.merge(first, on="user_id", how="left")
    d["offset"] = (pd.to_datetime(d[COL_DATE]) - pd.to_datetime(d["cohort_date"])).dt.days
    size = first.value_counts().sort_index()
    out = pd.DataFrame({"cohort_size": size})
    last_day = pd.Timestamp(LAST_DATA_DATE)
    for n in RETENTION_DAYS:
        cnt = d[d["offset"] == n].groupby("cohort_date")["user_id"].nunique().reindex(out.index).fillna(0).astype(int)
        out[f"d{n}_users"] = cnt
        rate = (cnt / out["cohort_size"]).round(4)
        # 观察期不足的 cohort 不做留存外推
        observable = pd.to_datetime(out.index) + pd.Timedelta(days=n) <= last_day
        out[f"d{n}_rate"] = rate.where(observable)
    out = out.reset_index()
    return out[RETENTION_COLUMNS]


def funnel(df: pd.DataFrame) -> pd.DataFrame:
    """窗口内去重用户漏斗：view -> click -> cart -> order。"""
    if df.empty:
        return pd.DataFrame(columns=FUNNEL_COLUMNS)
    users = {t: int(df.loc[df["event_type"] == t, "user_id"].nunique()) for t in VALID_EVENT_TYPES}
    top = users["view"]
    rows, prev = [], None
    for t in VALID_EVENT_TYPES:
        rows.append({
            "step": t,
            "users": users[t],
            "conv_from_prev": 1.0 if prev is None else (round(users[t] / prev, 4) if prev else None),
            "conv_from_view": 1.0 if not top else round(users[t] / top, 4),
        })
        prev = users[t]
    return pd.DataFrame(rows, columns=FUNNEL_COLUMNS)
