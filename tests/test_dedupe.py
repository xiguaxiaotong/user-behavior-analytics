"""去重规则 D1 / D2 单元测试。"""
from __future__ import annotations

from conftest import make_df, row

from uba.dedupe import duplicate_masks


def _kept(df):
    d1, d2 = duplicate_masks(df)
    return df[~(d1 | d2)].reset_index(drop=True)


def test_d1_同一_event_id_只保留首条():
    df = make_df([
        row(event_id="e1", user_id="u1"),
        row(event_id="e1", user_id="u1"),
    ])
    d1, d2 = duplicate_masks(df)
    assert d1.tolist() == [False, True]
    assert int(d2.sum()) == 0
    assert len(_kept(df)) == 1


def test_d1_三条相同_event_id_剔除两条():
    df = make_df([row(event_id="e9")] * 3)
    d1, _ = duplicate_masks(df)
    assert int(d1.sum()) == 2
    assert len(_kept(df)) == 1


def test_d2_空_event_id_按五元组判重():
    df = make_df([
        row(event_id="", user_id="u1", page="detail"),
        row(event_id="", user_id="u1", page="detail"),
    ])
    _, d2 = duplicate_masks(df)
    assert d2.tolist() == [False, True]


def test_d2_五元组任一字段不同则保留():
    df = make_df([
        row(event_id="", user_id="u1", page="detail"),
        row(event_id="", user_id="u1", page="cart"),
        row(event_id="", user_id="u2", page="detail"),
        row(event_id="", user_id="u1", page="detail", device_id="a-0000000002"),
        row(event_id="", user_id="u1", page="detail", event_time="2026-09-02T02:00:01Z"),
    ])
    _, d2 = duplicate_masks(df)
    assert not d2.any(), "五元组不同的行不应被判为重复"


def test_空_event_id_互不合并_不同用户各自保留():
    # 这是 v0.1 初版的真实缺陷：subset=['event_id'] 会把所有空 ID 行当重复折叠成 1 行
    df = make_df([
        row(event_id="", user_id="u1"),
        row(event_id="", user_id="u2"),
        row(event_id="", user_id="u3"),
        row(event_id="e100", user_id="u4"),
    ])
    assert len(_kept(df)) == 4


def test_d1_与_d2_互不干扰():
    df = make_df([
        row(event_id="e1", user_id="u1"),
        row(event_id="e1", user_id="u1"),          # D1 剔除
        row(event_id="", user_id="u2", page="home"),
        row(event_id="", user_id="u2", page="home"),  # D2 剔除
        row(event_id="", user_id="u2", page="cart"),  # 保留
    ])
    d1, d2 = duplicate_masks(df)
    assert d1.tolist() == [False, True, False, False, False]
    assert d2.tolist() == [False, False, False, True, False]
    assert len(_kept(df)) == 3
