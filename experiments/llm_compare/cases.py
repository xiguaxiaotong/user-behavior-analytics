# -*- coding: utf-8 -*-
"""统一评测用例：覆盖 R1–R7 与边界，期望值均由口径手工推导。"""
from __future__ import annotations


def r(**kw) -> dict:
    base = {
        "event_id": "e0001",
        "user_id": "u00001",
        "device_id": "a-0000000001",
        "event_type": "view",
        "page": "home",
        "event_time": "2026-09-02T02:00:00Z",  # 北京 09-02 10:00
        "app_version": "3.2.1",
    }
    base.update(kw)
    return base


CASES: list[dict] = [
    {
        "name": "T1 基础去重：同日两用户多事件",
        "rows": [
            r(event_id="e1", user_id="u1"),
            r(event_id="e2", user_id="u1", event_type="click", page="detail"),
            r(event_id="e3", user_id="u2"),
        ],
        "expected": {"2026-09-02": 2},
    },
    {
        "name": "T2 相同 event_id 重复上报只算一次",
        "rows": [
            r(event_id="dup", user_id="u1"),
            r(event_id="dup", user_id="u1"),
            r(event_id="dup", user_id="u1"),
        ],
        "expected": {"2026-09-02": 1},
    },
    {
        "name": "T3 空 event_id 完全相同五行元组折叠为一条",
        "rows": [
            r(event_id="", user_id="u1", page="detail"),
            r(event_id="", user_id="u1", page="detail"),
        ],
        "expected": {"2026-09-02": 1},
    },
    {
        "name": "T4 UTC 16:30 属于北京次日（时区归日）",
        "rows": [r(event_id="e1", user_id="u1", event_time="2026-09-01T16:30:00Z")],
        "expected": {"2026-09-02": 1},
    },
    {
        "name": "T5 窗口右界：09-14 23:59 保留，09-15 00:00 丢弃",
        "rows": [
            r(event_id="e1", user_id="u1", event_time="2026-09-14T15:59:00Z"),
            r(event_id="e2", user_id="u2", event_time="2026-09-14T16:00:00Z"),
        ],
        "expected": {"2026-09-14": 1},
    },
    {
        "name": "T6 窗口左界：09-01 00:30 保留，08-31 23:30 丢弃",
        "rows": [
            r(event_id="e1", user_id="u1", event_time="2026-08-31T16:30:00Z"),
            r(event_id="e2", user_id="u2", event_time="2026-08-31T15:30:00Z"),
        ],
        "expected": {"2026-09-01": 1},
    },
    {
        "name": "T7 非法时间（空/N/A/非法日期）全部丢弃",
        "rows": [
            r(event_id="e1", user_id="u1", event_time=""),
            r(event_id="e2", user_id="u2", event_time="N/A"),
            r(event_id="e3", user_id="u3", event_time="2026-13-45T25:61:00Z"),
        ],
        "expected": {},
    },
    {
        "name": "T8 事件类型 strip+lower 归一，白名单外丢弃",
        "rows": [
            r(event_id="e1", user_id="u1", event_type="  VIEW "),
            r(event_id="e2", user_id="u2", event_type="Click"),
            r(event_id="e3", user_id="u3", event_type="scroll"),
        ],
        "expected": {"2026-09-02": 2},
    },
    {
        "name": "T9 空 user_id 丢弃",
        "rows": [
            r(event_id="e1", user_id=""),
            r(event_id="e2", user_id="u2"),
        ],
        "expected": {"2026-09-02": 1},
    },
    {
        "name": "T10 模拟器设备（忽略大小写）丢弃",
        "rows": [
            r(event_id="e1", user_id="u1", device_id="emu-0001dead"),
            r(event_id="e2", user_id="u2", device_id="EMU-0002beef"),
            r(event_id="e3", user_id="u3", device_id="a-0000000003"),
        ],
        "expected": {"2026-09-02": 1},
    },
    {
        "name": "T11 不同用户的空 event_id 行不得互相合并",
        "rows": [
            r(event_id="", user_id="u1", page="home"),
            r(event_id="", user_id="u2", page="home"),
            r(event_id="", user_id="u3", page="home"),
        ],
        "expected": {"2026-09-02": 3},
    },
    {
        "name": "T12 空输入返回空字典",
        "rows": [],
        "expected": {},
    },
    {
        "name": "T13 综合：七条规则同时命中",
        "rows": [
            # 09-02 保留：u1 两次（一次重复 event_id 应折叠）
            r(event_id="a1", user_id="u1", event_time="2026-09-02T01:00:00Z"),
            r(event_id="a1", user_id="u1", event_time="2026-09-02T01:00:00Z"),
            # 09-02 保留：u2 空 ID 一条 + 重复一条
            r(event_id="", user_id="u2", page="cart", event_type="cart", event_time="2026-09-02T05:00:00Z"),
            r(event_id="", user_id="u2", page="cart", event_type="cart", event_time="2026-09-02T05:00:00Z"),
            # 09-02 丢弃：模拟器
            r(event_id="b1", user_id="bot1", device_id="emu-9", event_time="2026-09-02T03:00:00Z"),
            # 09-02 丢弃：空用户
            r(event_id="c1", user_id="", event_time="2026-09-02T03:00:00Z"),
            # 09-03 保留：UTC 16:10 -> 北京 09-03 00:10，类型大写归一
            r(event_id="d1", user_id="u3", event_type=" CLICK ", event_time="2026-09-02T16:10:00Z"),
            # 丢弃：窗口外
            r(event_id="f1", user_id="u4", event_time="2026-09-15T01:00:00Z"),
            # 丢弃：时间非法
            r(event_id="g1", user_id="u5", event_time="bad"),
            # 丢弃：类型非法
            r(event_id="h1", user_id="u6", event_type="ping", event_time="2026-09-02T04:00:00Z"),
        ],
        "expected": {"2026-09-02": 2, "2026-09-03": 1},
    },
]
