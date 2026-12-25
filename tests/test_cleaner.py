"""清洗规则 R1–R7 单元测试：每条规则至少一正一反两个用例。"""
from __future__ import annotations

import pytest
from conftest import make_df, row

from uba.cleaner import clean_events
from uba.schema import COL_DATE, COL_REASON, COL_TIME_BJ


def test_合法事件全部保留并派生北京时间日期():
    res = clean_events(make_df([row()]))
    assert len(res.clean) == 1
    assert res.clean.loc[0, COL_DATE] == "2026-09-02"
    assert res.clean.loc[0, COL_TIME_BJ].hour == 10
    assert res.stats["rows_quarantined"] == 0


def test_R1_无法解析的时间被隔离():
    res = clean_events(make_df([row(event_id="e1", event_time="N/A"),
                                row(event_id="e2", event_time="2026-13-45T25:61:00Z"),
                                row(event_id="e3", event_time="")]))
    assert res.stats["by_reason"]["R1_BAD_TIME"] == 3
    assert len(res.clean) == 0
    assert set(res.quarantine[COL_REASON]) == {"R1_BAD_TIME"}


def test_R2_窗口边界按北京时间闭开区间():
    # 2026-08-31T16:00:00Z == 北京 09-01 00:00:00 → 保留；早 1 秒 → 隔离
    # 2026-09-14T15:59:59Z == 北京 09-14 23:59:59 → 保留；2026-09-14T16:00:00Z → 隔离
    df = make_df([
        row(event_id="in_start", event_time="2026-08-31T16:00:00Z"),
        row(event_id="out_start", event_time="2026-08-31T15:59:59Z"),
        row(event_id="in_end", event_time="2026-09-14T15:59:59Z"),
        row(event_id="out_end", event_time="2026-09-14T16:00:00Z"),
    ])
    res = clean_events(df)
    assert res.clean["event_id"].tolist() == ["in_start", "in_end"]
    assert res.stats["by_reason"]["R2_OUT_OF_WINDOW"] == 2


def test_R2_显式时区偏移也能正确换算():
    # +08:00 的 2026-09-01T00:30:00+08:00 即 UTC 2026-08-31T16:30:00Z，属于窗口内 09-01
    res = clean_events(make_df([row(event_time="2026-09-01T00:30:00+08:00")]))
    assert len(res.clean) == 1
    assert res.clean.loc[0, COL_DATE] == "2026-09-01"


def test_R3_事件类型大写与空白被归一_非法值隔离():
    df = make_df([
        row(event_id="e1", event_type="  VIEW "),
        row(event_id="e2", event_type="Click"),
        row(event_id="e3", event_type="scroll"),
        row(event_id="e4", event_type=""),
    ])
    res = clean_events(df)
    assert res.clean["event_type"].tolist() == ["view", "click"]
    assert res.stats["by_reason"]["R3_BAD_TYPE"] == 2


def test_R4_空用户被隔离():
    res = clean_events(make_df([row(event_id="e1", user_id=""),
                                row(event_id="e2", user_id="   "),
                                row(event_id="e3", user_id="u9")]))
    assert res.stats["by_reason"]["R4_NULL_USER"] == 2
    assert res.clean["event_id"].tolist() == ["e3"]


def test_R5_模拟器设备大小写不敏感地被隔离():
    res = clean_events(make_df([
        row(event_id="e1", device_id="emu-0001dead"),
        row(event_id="e2", device_id="EMU-0002beef"),
        row(event_id="e3", device_id="a-0000000001"),
    ]))
    assert res.stats["by_reason"]["R5_BOT_DEVICE"] == 2
    assert res.clean["event_id"].tolist() == ["e3"]


def test_规则优先级_先命中者决定原因码():
    # 同一行同时非法类型 + 空用户 + 模拟器设备 → 应记为 R3_BAD_TYPE（顺序在前）
    res = clean_events(make_df([
        row(event_id="e1", event_type="scroll", user_id="", device_id="emu-1"),
    ]))
    assert res.quarantine.loc[0, COL_REASON] == "R3_BAD_TYPE"
    assert sum(res.stats["by_reason"].values()) == 1


def test_行数守恒_clean_加_quarantine_等于输入():
    df = make_df([
        row(event_id="e1"),
        row(event_id="e1"),
        row(event_id="e2", event_time="bad"),
        row(event_id="e3", user_id=""),
        row(event_id="", user_id="u5", page="detail"),
        row(event_id="", user_id="u5", page="detail"),
    ])
    res = clean_events(df)
    assert res.stats["rows_clean"] + res.stats["rows_quarantined"] == 6
    assert res.stats["rows_clean"] == 2
    assert res.stats["by_reason"] == {
        "R1_BAD_TIME": 1, "R2_OUT_OF_WINDOW": 0, "R3_BAD_TYPE": 0, "R4_NULL_USER": 1,
        "R5_BOT_DEVICE": 0, "R6_DUP_EVENT_ID": 1, "R7_DUP_FALLBACK_KEY": 1,
    }


def test_空白字符被裁剪后判重依然生效():
    res = clean_events(make_df([
        row(event_id=" e1 ", user_id=" u1 "),
        row(event_id="e1", user_id="u1"),
    ]))
    assert len(res.clean) == 1
    assert res.clean.loc[0, "user_id"] == "u1"


def test_全脏数据不崩溃_返回空表并保留统计():
    res = clean_events(make_df([row(event_time="bad"), row(event_type="scroll")]))
    assert len(res.clean) == 0
    assert list(res.clean.columns)[:7] == [c for c in res.clean.columns][:7]
    assert COL_DATE in res.clean.columns
    assert res.stats["valid_ratio"] == 0.0
