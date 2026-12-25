"""异常测试：坏输入要有明确的报错或可解释的降级，不能静默算错。"""
from __future__ import annotations

import pandas as pd
import pytest
from conftest import make_df, row

from uba.cleaner import EmptyInputError, SchemaError, clean_events
from uba.pipeline import run_pipeline


def test_缺少必需列直接报错并指出列名():
    df = make_df([row()]).drop(columns=["event_time"])
    with pytest.raises(SchemaError, match="event_time"):
        clean_events(df)


def test_缺少多列时全部列出():
    df = make_df([row()]).drop(columns=["event_id", "user_id"])
    with pytest.raises(SchemaError) as ei:
        clean_events(df)
    assert "event_id" in str(ei.value) and "user_id" in str(ei.value)


def test_零行数据抛EmptyInputError():
    with pytest.raises(EmptyInputError):
        clean_events(make_df([]))


def test_只有表头的CSV抛EmptyInputError(tmp_path):
    p = tmp_path / "events.csv"
    p.write_text("event_id,user_id,device_id,event_type,page,event_time,app_version\n", encoding="utf-8")
    with pytest.raises(EmptyInputError, match="没有数据行"):
        run_pipeline(p, tmp_path / "out")


def test_完全空文件抛EmptyInputError(tmp_path):
    p = tmp_path / "events.csv"
    p.write_text("", encoding="utf-8")
    with pytest.raises(EmptyInputError):
        run_pipeline(p, tmp_path / "out")


def test_带BOM的CSV能正常读取(tmp_path):
    p = tmp_path / "bom.csv"
    df = make_df([row(event_id="e1")])
    df.to_csv(p, index=False, encoding="utf-8-sig")
    res = run_pipeline(p, tmp_path / "out")
    assert res.stats["rows_clean"] == 1


def test_全部为脏数据时降级为零行结果而不崩溃(tmp_path):
    p = tmp_path / "dirty.csv"
    make_df([
        row(event_id="e1", event_time="N/A"),
        row(event_id="e2", event_type="scroll"),
        row(event_id="e3", user_id=""),
    ]).to_csv(p, index=False, encoding="utf-8")
    res = run_pipeline(p, tmp_path / "out")
    assert res.stats["rows_clean"] == 0
    assert res.stats["rows_quarantined"] == 3
    dau = pd.read_csv(tmp_path / "out" / "dau.csv")
    assert dau.empty and list(dau.columns) == ["event_date", "dau", "events", "sessions",
                                               "new_users", "orders", "buyers", "events_per_user"]


def test_多余列被忽略而不影响结果(tmp_path):
    p = tmp_path / "extra.csv"
    df = make_df([row(event_id="e1")])
    df["extra_col"] = "x"
    df.to_csv(p, index=False, encoding="utf-8")
    res = run_pipeline(p, tmp_path / "out")
    assert res.stats["rows_clean"] == 1


def test_特殊字符作为字段值不会被当作代码执行(tmp_path):
    p = tmp_path / "inject.csv"
    make_df([row(event_id="e1", page="'; DROP TABLE events; --")]).to_csv(p, index=False, encoding="utf-8")
    res = run_pipeline(p, tmp_path / "out")
    assert res.stats["rows_clean"] == 1
    clean = pd.read_csv(tmp_path / "out" / "clean_events.csv")
    assert clean.loc[0, "page"] == "'; DROP TABLE events; --"


def test_时间跨日界点由清洗而非下游负责(tmp_path):
    # 2026-09-01T16:00:00Z 恰好是北京时间 09-02 00:00:00，必须归到 09-02
    p = tmp_path / "edge.csv"
    make_df([
        row(event_id="e1", user_id="u1", event_time="2026-09-01T15:59:59Z"),
        row(event_id="e2", user_id="u2", event_time="2026-09-01T16:00:00Z"),
    ]).to_csv(p, index=False, encoding="utf-8")
    run_pipeline(p, tmp_path / "out")
    dau = pd.read_csv(tmp_path / "out" / "dau.csv").set_index("event_date")
    assert dau.loc["2026-09-01", "dau"] == 1
    assert dau.loc["2026-09-02", "dau"] == 1
