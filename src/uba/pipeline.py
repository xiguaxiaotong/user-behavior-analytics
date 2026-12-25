"""端到端流水线编排：加载 -> 清洗 -> 指标 -> 落盘 -> SQL 交叉校验。"""
from __future__ import annotations

import hashlib
import json
import platform
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd

from . import __version__
from .cleaner import EmptyInputError, clean_events
from .metrics import daily_metrics, funnel, retention, sessionize
from .schema import COL_REASON, COL_TIME_UTC, RAW_COLUMNS
from .sql_engine import dau_by_day


@dataclass
class RunResult:
    stats: dict
    timings: dict
    parity: dict
    meta: dict
    outputs: dict = field(default_factory=dict)


def load_raw(path: Path) -> pd.DataFrame:
    """读取原始 CSV：全部按字符串读入，保留原始文本，空值为空串。"""
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except pd.errors.EmptyDataError as exc:
        raise EmptyInputError(f"输入文件 {path} 为空（无表头）") from exc
    if len(df) == 0:
        raise EmptyInputError(f"输入文件 {path} 只有表头、没有数据行")
    return df


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def compare_dau(pd_daily: pd.DataFrame, sql_daily: pd.DataFrame) -> dict:
    """逐日比对两套实现的 dau 与 events。"""
    left = pd_daily[["event_date", "dau", "events"]].rename(columns={"dau": "dau_pd", "events": "events_pd"})
    right = sql_daily.rename(columns={"dau": "dau_sql", "events": "events_sql"})
    m = left.merge(right, on="event_date", how="outer")
    m = m.fillna(-1)
    bad = m[(m["dau_pd"] != m["dau_sql"]) | (m["events_pd"] != m["events_sql"])]
    return {
        "checked": True,
        "matched": bool(len(bad) == 0),
        "days": int(len(m)),
        "mismatches": bad.to_dict(orient="records"),
    }


def run_pipeline(input_csv: str | Path, outdir: str | Path, sql_check: bool = True,
                 with_dashboard: bool = True) -> RunResult:
    input_csv, outdir = Path(input_csv), Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    timings: dict[str, float] = {}
    t0 = time.perf_counter()

    raw = load_raw(input_csv)
    timings["load"] = time.perf_counter() - t0

    t = time.perf_counter()
    cleaned = clean_events(raw)
    timings["clean"] = time.perf_counter() - t

    t = time.perf_counter()
    clean = sessionize(cleaned.clean)
    timings["sessionize"] = time.perf_counter() - t

    t = time.perf_counter()
    daily = daily_metrics(clean)
    ret = retention(clean)
    fun = funnel(clean)
    timings["metrics"] = time.perf_counter() - t

    # ---- 落盘 -----------------------------------------------------------
    keep_cols = list(RAW_COLUMNS) + [COL_TIME_UTC, "event_date", "session_id"]
    clean[keep_cols].to_csv(outdir / "clean_events.csv", index=False, encoding="utf-8")
    cleaned.quarantine.to_csv(outdir / "quarantine.csv", index=False, encoding="utf-8")
    daily.to_csv(outdir / "dau.csv", index=False, encoding="utf-8")
    ret.to_csv(outdir / "retention.csv", index=False, encoding="utf-8")
    fun.to_csv(outdir / "funnel.csv", index=False, encoding="utf-8")

    quality = dict(cleaned.stats)
    quality["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    (outdir / "quality_report.json").write_text(
        json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- SQL 交叉校验 ---------------------------------------------------
    parity: dict = {"checked": False, "matched": None, "days": 0, "mismatches": []}
    if sql_check:
        t = time.perf_counter()
        sql_daily = dau_by_day(input_csv)
        timings["sql"] = time.perf_counter() - t
        parity = compare_dau(daily, sql_daily)

    timings["total"] = time.perf_counter() - t0
    meta = {
        "tool": "uba",
        "version": __version__,
        "input": str(input_csv),
        "input_sha256": sha256_of(input_csv),
        "input_rows": int(len(raw)),
        "clean_rows": int(len(clean)),
        "python": platform.python_version(),
        "pandas": pd.__version__,
        "duckdb": duckdb.__version__,
        "timings_sec": {k: round(v, 4) for k, v in timings.items()},
        "parity": parity,
    }
    if with_dashboard:
        from .dashboard import build_dashboard  # 延迟导入：无 matplotlib 时 --no-dashboard 仍可运行
        t = time.perf_counter()
        html_path = build_dashboard(outdir, quality, daily, ret, fun, meta)
        timings["dashboard"] = time.perf_counter() - t
        timings["total"] = time.perf_counter() - t0
        meta["timings_sec"] = {k: round(v, 4) for k, v in timings.items()}
    (outdir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    outputs = {
        "dau": outdir / "dau.csv",
        "retention": outdir / "retention.csv",
        "funnel": outdir / "funnel.csv",
        "quality": outdir / "quality_report.json",
        "quarantine": outdir / "quarantine.csv",
    }
    if with_dashboard:
        outputs["dashboard"] = html_path
    return RunResult(stats=quality, timings=timings, parity=parity, meta=meta, outputs=outputs)
