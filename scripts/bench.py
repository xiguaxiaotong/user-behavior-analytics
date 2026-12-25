# -*- coding: utf-8 -*-
"""性能对照：向量化实现 vs 逐行 Python 循环。

用法：python scripts/bench.py [outputs/clean_events.csv]
数据依赖：先执行 uba run 生成 outputs/clean_events.csv。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uba.metrics import sessionize  # noqa: E402
from uba.schema import COL_TIME_UTC  # noqa: E402


def sessionize_loop(df: pd.DataFrame, gap_minutes: int = 30) -> pd.DataFrame:
    """逐用户 Python 循环的朴素实现（仅用于性能对照）。"""
    d = df.sort_values(["user_id", COL_TIME_UTC], kind="mergesort").copy()
    out = []
    gap = pd.Timedelta(minutes=gap_minutes)
    for uid, g in d.groupby("user_id", sort=False):
        sid, prev = 0, None
        for ts in g[COL_TIME_UTC]:
            if prev is None or ts - prev > gap:
                sid += 1
            out.append(f"{uid}-s{sid}")
            prev = ts
    d["session_id"] = out
    return d


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "outputs" / "clean_events.csv"
    df = pd.read_csv(path, dtype={"event_id": str, "user_id": str, "device_id": str,
                                  "event_type": str, "page": str, "app_version": str})
    df[COL_TIME_UTC] = pd.to_datetime(df[COL_TIME_UTC], utc=True)
    n = len(df)
    print(f"输入 {n:,} 行（{path}）")

    t = time.perf_counter()
    v = sessionize(df)
    tv = time.perf_counter() - t
    t = time.perf_counter()
    l = sessionize_loop(df)
    tl = time.perf_counter() - t
    sv, sl = v["session_id"].nunique(), l["session_id"].nunique()
    same = v["session_id"].nunique() == l["session_id"].nunique()
    print(f"向量化 groupby diff+cumsum : {tv:.2f}s  会话数 {sv:,}")
    print(f"逐用户 Python 循环         : {tl:.2f}s  会话数 {sl:,}")
    print(f"结果一致: {same}  |  加速比 {tl / tv:.1f}x")
    return 0 if same else 1


if __name__ == "__main__":
    raise SystemExit(main())
