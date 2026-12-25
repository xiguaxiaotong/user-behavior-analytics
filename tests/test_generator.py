"""生成器与清洗的对账测试：注入清单 == 清洗各原因码计数。"""
from __future__ import annotations

import json

import pandas as pd

from uba.generator import GenConfig, generate_events, write_dataset
from uba.pipeline import run_pipeline


def test_同_seed_两次生成完全一致(tmp_path):
    cfg = GenConfig(seed=11, n_users=300, bots=4)
    m1 = write_dataset(tmp_path / "a", cfg)
    m2 = write_dataset(tmp_path / "b", cfg)
    assert m1["sha256"] == m2["sha256"]
    assert m1["total_rows"] == m2["total_rows"]


def test_不同_seed_生成结果不同(tmp_path):
    m1 = write_dataset(tmp_path / "a", GenConfig(seed=11, n_users=300, bots=4))
    m2 = write_dataset(tmp_path / "b", GenConfig(seed=12, n_users=300, bots=4))
    assert m1["sha256"] != m2["sha256"]


def test_生成表结构合法(tmp_path):
    df, m = generate_events(GenConfig(seed=13, n_users=200, bots=3))
    assert list(df.columns) == ["event_id", "user_id", "device_id", "event_type",
                                "page", "event_time", "app_version"]
    assert len(df) == m["total_rows"]
    # 合成数据：用户编号形如 u00001 / bot_u001，不含任何真实身份信息
    ids = df["user_id"].dropna().astype(str)
    assert ids.str.match(r"^(u\d{5}|bot_u\d{3}|)$").all()


def test_注入清单与清洗计数逐项相等(tmp_path):
    out = tmp_path / "data"
    m = write_dataset(out, GenConfig(seed=17, n_users=600, bots=5))
    res = run_pipeline(out / "events.csv", tmp_path / "out")
    by = res.stats["by_reason"]
    for code, n in m["injections"].items():
        assert by[code] == n, f"{code}: 清洗计数 {by[code]} != 注入 {n}"
    assert by["R5_BOT_DEVICE"] == m["bot_events"]
    assert res.stats["rows_in"] == m["total_rows"]
    assert res.stats["rows_clean"] + res.stats["rows_quarantined"] == m["total_rows"]


def test_清单文件落盘为合法JSON(tmp_path):
    m = write_dataset(tmp_path, GenConfig(seed=19, n_users=150, bots=2))
    saved = json.loads((tmp_path / "injection_manifest.json").read_text(encoding="utf-8"))
    assert saved["sha256"] == m["sha256"]
    assert saved["seed"] == 19


def test_生成数据不含越界窗口之外的有效事件(tmp_path):
    df, _ = generate_events(GenConfig(seed=23, n_users=300, bots=2))
    ts = pd.to_datetime(df["event_time"], format="ISO8601", utc=True, errors="coerce")
    ok = ts.notna()
    # 原始数据里合法时间戳最晚不超过窗口右界 + 注入的越界样本（2026-09-18）
    assert ts[ok].max() <= pd.Timestamp("2026-09-19T00:00:00Z")
