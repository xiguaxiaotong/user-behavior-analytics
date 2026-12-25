"""回归测试：每个历史缺陷一个最小复现用例，修复后不得复发（编号对应 docs 缺陷记录）。"""
from __future__ import annotations

from conftest import make_df, row
from uba.cleaner import clean_events
from uba.generator import GenConfig, write_dataset
from uba.pipeline import run_pipeline
from uba.sql_engine import dau_by_day

GOLDEN_DAU = [16, 31, 48, 62, 77, 72, 94, 80, 90, 121, 107, 124, 119, 112]
GOLDEN_EVENTS = [75, 139, 191, 297, 380, 339, 419, 401, 389, 542, 497, 544, 539, 489]


def test_BUG001_UTC16点后的事件不得归到当天():
    df = make_df([row(event_id="e1", user_id="u1", event_time="2026-09-01T16:30:00Z")])
    res = clean_events(df)
    assert res.clean.loc[0, "event_date"] == "2026-09-02"


def test_BUG002_多轮剔除后去重掩码不得错位():
    # 先触发 R1 剔除（索引不再连续），再触发 D1、D2：
    # 若复用剔除前算好的 D2 掩码，会按索引错位并误删/漏删
    df = make_df([
        row(event_id="e1", user_id="u1", event_time="N/A"),      # R1
        row(event_id="e2", user_id="u1"),                        # 保留
        row(event_id="e2", user_id="u1"),                        # R6
        row(event_id="", user_id="u2", page="home"),             # 保留
        row(event_id="", user_id="u2", page="home"),             # R7
        row(event_id="e3", user_id="u3"),                        # 保留
    ])
    res = clean_events(df)
    assert res.stats["by_reason"]["R1_BAD_TIME"] == 1
    assert res.stats["by_reason"]["R6_DUP_EVENT_ID"] == 1
    assert res.stats["by_reason"]["R7_DUP_FALLBACK_KEY"] == 1
    assert res.stats["rows_clean"] == 3
    assert res.clean["user_id"].tolist() == ["u1", "u2", "u3"]


def test_BUG003_SQL归日必须加8小时(tmp_path):
    p = tmp_path / "tz.csv"
    make_df([
        row(event_id="e1", user_id="u1", event_time="2026-08-31T16:30:00Z"),  # 北京 09-01 00:30
        row(event_id="e2", user_id="u2", event_time="2026-09-01T16:30:00Z"),  # 北京 09-02 00:30
    ]).to_csv(p, index=False, encoding="utf-8")
    sql = dau_by_day(p)
    assert sql["event_date"].tolist() == ["2026-09-01", "2026-09-02"]


def test_BUG004_SQL不得吞掉空event_id的行(tmp_path):
    p = tmp_path / "nullid.csv"
    make_df([
        row(event_id="", user_id="u1", page="home"),
        row(event_id="", user_id="u2", page="home"),
    ]).to_csv(p, index=False, encoding="utf-8")
    sql = dau_by_day(p)
    assert sql.loc[0, "dau"] == 2
    assert sql.loc[0, "events"] == 2


def test_BUG005_注入清单必须与清洗计数逐项相等(tmp_path):
    m = write_dataset(tmp_path / "raw", GenConfig(seed=41, n_users=700, bots=6))
    res = run_pipeline(tmp_path / "raw" / "events.csv", tmp_path / "out")
    by = res.stats["by_reason"]
    assert all(by[k] == v for k, v in m["injections"].items())
    assert by["R5_BOT_DEVICE"] == m["bot_events"]


def test_黄金快照_固定种子的小数据集指标不再漂移(tmp_path):
    write_dataset(tmp_path / "raw", GenConfig(seed=31, n_users=500, bots=4))
    res = run_pipeline(tmp_path / "raw" / "events.csv", tmp_path / "out")
    import pandas as pd
    dau = pd.read_csv(tmp_path / "out" / "dau.csv")
    assert dau["dau"].tolist() == GOLDEN_DAU
    assert dau["events"].tolist() == GOLDEN_EVENTS
    assert res.parity["matched"] is True
