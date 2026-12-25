"""指标口径测试：北京时间归日、会话切分、DAU/新用户、留存、漏斗。"""
from __future__ import annotations

import pandas as pd
from conftest import make_df, row

from uba.cleaner import clean_events
from uba.metrics import daily_metrics, funnel, retention, sessionize


def _clean(rows):
    return clean_events(make_df(rows)).clean


def test_归日按北京时间_UTC16点后算次日():
    # 15:59:59Z = 北京 09-01 23:59:59；16:30:00Z = 北京 09-02 00:30:00
    df = _clean([
        row(event_id="e1", user_id="u1", event_time="2026-09-01T15:59:59Z"),
        row(event_id="e2", user_id="u1", event_time="2026-09-01T16:30:00Z"),
    ])
    daily = daily_metrics(sessionize(df))
    assert daily["event_date"].tolist() == ["2026-09-01", "2026-09-02"]
    assert daily["dau"].tolist() == [1, 1]
    assert daily["new_users"].tolist() == [1, 0]


def test_同一用户同日多事件只算一个DAU():
    df = _clean([
        row(event_id="e1", user_id="u1", event_time="2026-09-02T01:00:00Z"),
        row(event_id="e2", user_id="u1", event_time="2026-09-02T03:00:00Z"),
        row(event_id="e3", user_id="u2", event_time="2026-09-02T04:00:00Z"),
        row(event_id="e4", user_id="u3", event_time="2026-09-03T04:00:00Z"),
    ])
    daily = daily_metrics(sessionize(df))
    assert daily["dau"].tolist() == [2, 1]
    assert daily["events"].tolist() == [3, 1]
    assert daily["new_users"].tolist() == [2, 1]
    assert daily["events_per_user"].tolist() == [1.5, 1.0]


def test_重复事件不得抬高事件数():
    # 相同 event_id 上报三次，经清洗后只剩 1 条
    df = _clean([row(event_id="dup", user_id="u1", event_time="2026-09-02T01:00:00Z")] * 3)
    assert len(df) == 1
    assert daily_metrics(sessionize(df))["events"].tolist() == [1]


def test_会话切分_30分钟为界():
    df = _clean([
        row(event_id="e1", user_id="u1", event_time="2026-09-02T02:00:00Z"),
        row(event_id="e2", user_id="u1", event_time="2026-09-02T02:29:00Z"),  # 29 分钟 -> 同会话
        row(event_id="e3", user_id="u1", event_time="2026-09-02T03:00:00Z"),  # 距上一条 31 分钟 -> 新会话
        row(event_id="e4", user_id="u1", event_time="2026-09-02T03:10:00Z"),  # 同会话
        row(event_id="e5", user_id="u2", event_time="2026-09-02T03:05:00Z"),  # 其他用户独立会话
    ])
    s = sessionize(df)
    by_id = s.set_index("event_id")["session_id"]
    assert by_id["e1"] == by_id["e2"]
    assert by_id["e3"] == by_id["e4"]
    assert by_id["e1"] != by_id["e3"]
    assert by_id["e5"] != by_id["e3"]
    assert s["session_id"].nunique() == 3


def test_留存_精确日留存与观察期截断():
    # u1: 09-01 起活，D1/D3/D7 均回访；u2: 09-01 起活后不再回访
    rows = [row(event_id=f"a{i}", user_id="u1", event_time=t) for i, t in enumerate([
        "2026-09-01T02:00:00Z", "2026-09-02T02:00:00Z", "2026-09-04T02:00:00Z", "2026-09-08T02:00:00Z",
    ])]
    rows.append(row(event_id="b0", user_id="u2", event_time="2026-09-01T02:00:00Z"))
    # 最后一天 09-14 才出现的 u3：D1 不可观察，留存率应为空（不得外推为 0）
    rows.append(row(event_id="c0", user_id="u3", event_time="2026-09-14T02:00:00Z"))
    ret = retention(_clean(rows)).set_index("cohort_date")
    assert ret.loc["2026-09-01", "cohort_size"] == 2
    assert ret.loc["2026-09-01", "d1_users"] == 1
    assert ret.loc["2026-09-01", "d1_rate"] == 0.5
    assert ret.loc["2026-09-01", "d3_rate"] == 0.5
    assert ret.loc["2026-09-01", "d7_rate"] == 0.5
    assert pd.isna(ret.loc["2026-09-14", "d1_rate"])


def test_漏斗_按去重用户与相邻步转化率():
    df = _clean([
        row(event_id="e1", user_id="u1", event_type="view"),
        row(event_id="e2", user_id="u1", event_type="click"),
        row(event_id="e3", user_id="u1", event_type="cart"),
        row(event_id="e4", user_id="u1", event_type="order"),
        row(event_id="e5", user_id="u2", event_type="view"),
        row(event_id="e6", user_id="u2", event_type="click"),
        row(event_id="e7", user_id="u3", event_type="view"),
    ])
    f = funnel(df).set_index("step")
    assert f.loc["view", "users"] == 3
    assert f.loc["click", "users"] == 2
    assert f.loc["cart", "users"] == 1
    assert f.loc["order", "users"] == 1
    assert f.loc["click", "conv_from_prev"] == round(2 / 3, 4)
    assert f.loc["order", "conv_from_view"] == round(1 / 3, 4)


def test_空输入不崩溃():
    # 清洗后的空表（例如全部事件都被隔离）进入指标层时不得抛异常
    empty = pd.DataFrame(columns=["user_id", "event_type", "event_time_utc", "event_date"])
    assert sessionize(empty).empty
    assert daily_metrics(sessionize(empty)).empty
    assert retention(sessionize(empty)).empty
    assert funnel(sessionize(empty)).empty
