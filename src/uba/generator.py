"""合成事件流生成器（受控脏数据注入）。

设计目标
--------
1. 确定性：同一 seed 在任何机器上生成逐字节相同的 CSV（sha256 可校验）。
2. 可解释：用户活跃度、留存衰减、事件类型分布都是显式参数，便于心算核对。
3. 可验证：每类脏数据的注入条数写入 injection_manifest.json，
   清洗后各原因码的计数必须与之逐项相等（见 tests/test_generator.py）。

注意：生成的是合成数据，不含任何真实用户信息，符合任务书“使用合成或脱敏数据”的要求。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .schema import (
    BEIJING_TZ,
    BOT_DEVICE_PREFIX,
    COL_TIME_UTC,
    RAW_COLUMNS,
    VALID_EVENT_TYPES,
    WINDOW_END_BJ,
    WINDOW_START_BJ,
)

START_DATE_BJ = WINDOW_START_BJ.date()  # 2026-09-01
N_DAYS = 14
HOUR_WEIGHTS = np.array(
    [0.5, 0.2, 0.1, 0.1, 0.1, 0.3, 0.8, 1.5, 1.8, 2.0, 2.2, 2.2,
     2.5, 2.0, 1.8, 1.7, 1.8, 2.0, 2.6, 3.0, 3.2, 3.0, 2.2, 1.2]
)
HOUR_WEIGHTS = HOUR_WEIGHTS / HOUR_WEIGHTS.sum()
PAGES = {
    "view": ["home", "search", "category", "detail", "activity"],
    "click": ["detail", "banner", "search_result"],
    "cart": ["cart"],
    "order": ["checkout", "pay_result"],
}
APP_VERSIONS = ["3.2.1", "3.2.0", "3.1.0", "3.0.9"]
APP_VERSION_P = [0.45, 0.30, 0.20, 0.05]
#: 星期因子（2026-09-01 为周二）：周末活跃度更高
WEEKDAY_FACTOR = {0: 0.96, 1: 0.98, 2: 1.00, 3: 1.02, 4: 1.10, 5: 1.16, 6: 1.08}
BAD_TYPE_POOL = ["scroll", "expose", "ping", "submit", "share"]
#: 均无法按 ISO-8601 解析（注意不能放 "2026-09-01 08:00:00" 这类可解析的裸时间）
BAD_TIME_POOL = ["", "N/A", "not-a-timestamp", "2026-13-45T25:61:00Z", "yesterday"]
OOW_TIME_POOL = ["2026-09-18T03:21:00Z", "2026-09-14T16:00:01Z", "2026-08-28T23:59:59Z"]


@dataclass(frozen=True)
class GenConfig:
    seed: int = 20261012
    n_users: int = 24000
    days: int = N_DAYS
    bots: int = 60
    dup_event_id_rate: float = 0.020
    fallback_dup_rate: float = 0.005
    null_user_rate: float = 0.006
    bad_type_rate: float = 0.008
    bad_time_rate: float = 0.010
    out_of_window_rate: float = 0.004


def _hex_ids(rng: np.random.Generator, n: int, length: int = 12) -> list[str]:
    """批量生成定长十六进制 ID（确定性、无碰撞风险可忽略）。"""
    if n == 0:
        return []
    buf = rng.integers(0, 16, size=(n, length), dtype=np.int64)
    return ["".join(f"{d:x}" for d in row) for row in buf]


def _beijing_dt(day_idx: int, seconds_of_day: int) -> datetime:
    base = datetime(START_DATE_BJ.year, START_DATE_BJ.month, START_DATE_BJ.day, tzinfo=BEIJING_TZ)
    return base + timedelta(days=day_idx, seconds=seconds_of_day)


def generate_events(cfg: GenConfig) -> tuple[pd.DataFrame, dict]:
    """生成原始事件表（含脏数据）与注入清单。"""
    rng = np.random.default_rng(cfg.seed)

    # ---- 用户画像 ---------------------------------------------------------
    n = cfg.n_users
    user_ids = [f"u{i:05d}" for i in range(1, n + 1)]
    propensities = np.clip(rng.beta(0.55, 2.0, size=n), 0.03, 0.95)
    platforms = rng.choice(["android", "ios", "web", "pad"], size=n, p=[0.52, 0.30, 0.13, 0.05])
    plat_code = {"android": "a", "ios": "i", "web": "w", "pad": "p"}
    dev_hex = _hex_ids(rng, n, 10)
    device_ids = [f"{plat_code[p]}-{h}" for p, h in zip(platforms, dev_hex)]
    app_vers = rng.choice(APP_VERSIONS, size=n, p=APP_VERSION_P)

    # 新用户按天回流：首日最多，之后指数衰减
    arrival_w = np.array([0.86 ** d for d in range(cfg.days)])
    arrival_w = arrival_w / arrival_w.sum()
    arrival_day = rng.choice(np.arange(cfg.days), size=n, p=arrival_w)

    day_factor = np.array([
        WEEKDAY_FACTOR[(START_DATE_BJ + timedelta(days=d)).weekday()] for d in range(cfg.days)
    ])
    day_factor[9] *= 1.18  # 2026-09-10 模拟一次运营活动带来的活跃尖峰

    rows: list[tuple] = []
    ev_hex_all: list[str] = []
    for d in range(cfg.days):
        eligible = np.nonzero(arrival_day <= d)[0]
        active_prob = propensities[eligible] * day_factor[d]
        active = eligible[rng.random(eligible.size) < active_prob]
        for u in active:
            # 每个活跃用户当天 1~2 个会话，每个会话 1~6 个事件
            n_sessions = 1 if rng.random() < 0.72 else 2
            for _ in range(n_sessions):
                hour = int(rng.choice(24, p=HOUR_WEIGHTS))
                second_of_day = min(hour * 3600 + int(rng.integers(0, 3300)), 86399 - 300)
                n_events = int(min(1 + rng.poisson(2.6), 9))
                has_cart = False
                for j in range(n_events):
                    if j == 0:
                        etype = "view"
                    else:
                        p = [0.50, 0.28, 0.12, 0.10 if has_cart else 0.0]
                        p = np.array(p) / sum(p)
                        etype = str(rng.choice(VALID_EVENT_TYPES, p=p))
                    if etype == "cart":
                        has_cart = True
                    page = str(rng.choice(PAGES[etype]))
                    bj = _beijing_dt(d, second_of_day)
                    rows.append((user_ids[u], device_ids[u], etype, page,
                                 bj.astimezone(timezone.utc), str(app_vers[u])))
                    second_of_day += int(rng.integers(8, 45))  # 同一会话内秒级严格递增
                    if second_of_day >= 86400:
                        break

    base_n = len(rows)

    # ---- 机器人流量：模拟器设备，凌晨高频 view ------------------------------
    for b in range(cfg.bots):
        uid = f"bot_u{b:03d}"
        did = f"{BOT_DEVICE_PREFIX}{b:04x}{'dead' if b % 2 else 'beef'}"
        start_day = int(rng.integers(0, cfg.days - 2))
        for d in range(start_day, min(start_day + 3, cfg.days)):
            sec = 2 * 3600 + int(rng.integers(0, 600))
            n_ev = int(rng.integers(40, 110))
            for _ in range(n_ev):
                bj = _beijing_dt(d, sec)
                rows.append((uid, did, "view", "home", bj.astimezone(timezone.utc), "3.2.1"))
                sec += int(rng.integers(15, 50))
                if sec >= 86400:
                    break
    bot_n = len(rows) - base_n

    df = pd.DataFrame(rows, columns=["user_id", "device_id", "event_type", "page",
                                     COL_TIME_UTC, "app_version"])
    n_all = len(df)
    ids = [f"e{h}" for h in _hex_ids(rng, n_all, 12)]
    df.insert(0, "event_id", ids)
    df["event_time"] = df[COL_TIME_UTC].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df = df[list(RAW_COLUMNS)].astype(str)

    # ---- 受控脏数据注入：只在非机器人行上互不重叠地选行 --------------------
    # 机器人行会在 R5 被整行剔除，若在机器人行上注入重复/缺字段，这些行到不了
    # R6/R7，注入清单就无法与清洗计数逐项对账（BUG-005）。
    non_bot = ~df["device_id"].str.lower().str.startswith(BOT_DEVICE_PREFIX).to_numpy()
    perm = rng.permutation(np.nonzero(non_bot)[0])
    sizes = {
        "R1_BAD_TIME": int(n_all * cfg.bad_time_rate),
        "R2_OUT_OF_WINDOW": int(n_all * cfg.out_of_window_rate),
        "R3_BAD_TYPE": int(n_all * cfg.bad_type_rate),
        "R4_NULL_USER": int(n_all * cfg.null_user_rate),
        "R6_DUP_EVENT_ID": int(n_all * cfg.dup_event_id_rate),
        "R7_DUP_FALLBACK_KEY": int(n_all * cfg.fallback_dup_rate),
    }
    cuts, pos = {}, 0
    for k, s in sizes.items():
        cuts[k] = perm[pos:pos + s]
        pos += s

    extra = df.iloc[cuts["R6_DUP_EVENT_ID"]].copy()          # 重复上报：整行复制
    df.iloc[cuts["R3_BAD_TYPE"], df.columns.get_loc("event_type")] = rng.choice(
        BAD_TYPE_POOL, size=sizes["R3_BAD_TYPE"])
    df.iloc[cuts["R1_BAD_TIME"], df.columns.get_loc("event_time")] = rng.choice(
        BAD_TIME_POOL, size=sizes["R1_BAD_TIME"])
    df.iloc[cuts["R2_OUT_OF_WINDOW"], df.columns.get_loc("event_time")] = rng.choice(
        OOW_TIME_POOL, size=sizes["R2_OUT_OF_WINDOW"])
    df.iloc[cuts["R4_NULL_USER"], df.columns.get_loc("user_id")] = ""
    # event_id 缺失：原行与副本都为空，五元组相同 → 应折叠为 1 条
    fb_idx = cuts["R7_DUP_FALLBACK_KEY"]
    df.iloc[fb_idx, df.columns.get_loc("event_id")] = ""
    fb_copy = df.iloc[fb_idx].copy()

    out = pd.concat([df, extra, fb_copy], ignore_index=True)
    # 打乱到达顺序，模拟真实上报的乱序与重试
    out = out.iloc[rng.permutation(len(out))].reset_index(drop=True)

    manifest = {
        "seed": cfg.seed,
        "config": cfg.__dict__,
        "base_events": int(base_n),
        "bot_events": int(bot_n),
        "injections": {k: int(v) for k, v in sizes.items()},
        "total_rows": int(len(out)),
    }
    return out, manifest


def write_dataset(out_dir: Path, cfg: GenConfig = GenConfig()) -> dict:
    """生成并落盘 events.csv + injection_manifest.json，返回校验摘要。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    df, manifest = generate_events(cfg)
    csv_path = out_dir / "events.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8", lineterminator="\n")
    digest = hashlib.sha256(csv_path.read_bytes()).hexdigest()
    manifest["sha256"] = digest
    manifest["file_bytes"] = csv_path.stat().st_size
    (out_dir / "injection_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest
