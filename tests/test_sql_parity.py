"""交叉校验：pandas 流水线与 DuckDB SQL 实现的逐日 DAU 必须完全一致。"""
from __future__ import annotations

import pandas as pd
import pytest

from uba.generator import GenConfig, generate_events
from uba.pipeline import compare_dau, run_pipeline
from uba.sql_engine import dau_by_day


@pytest.fixture(scope="module")
def mini_csv(tmp_path_factory):
    d = tmp_path_factory.mktemp("mini")
    df, _ = generate_events(GenConfig(seed=7, n_users=1200, bots=6))
    p = d / "events.csv"
    df.to_csv(p, index=False, encoding="utf-8", lineterminator="\n")
    return p


def test_dau两套实现逐日完全一致(mini_csv, tmp_path):
    res = run_pipeline(mini_csv, tmp_path)
    assert res.parity["checked"] is True
    assert res.parity["days"] == 14
    assert res.parity["matched"], f"逐日差异: {res.parity['mismatches']}"
    assert res.parity["mismatches"] == []


def test_SQL独立跑出同一份DAU(mini_csv, tmp_path):
    res = run_pipeline(mini_csv, tmp_path)
    pd_daily = pd.read_csv(tmp_path / "dau.csv")
    sql_daily = dau_by_day(mini_csv)
    assert sql_daily["dau"].sum() == pd_daily["dau"].sum()
    assert sql_daily["events"].sum() == pd_daily["events"].sum()


def test_比对器能发现人为偏差():
    a = pd.DataFrame({"event_date": ["2026-09-01", "2026-09-02"], "dau": [100, 120], "events": [300, 340]})
    b = pd.DataFrame({"event_date": ["2026-09-01", "2026-09-02"], "dau": [100, 119], "events": [300, 340]})
    r = compare_dau(a, b)
    assert r["matched"] is False
    assert len(r["mismatches"]) == 1
    assert r["mismatches"][0]["event_date"] == "2026-09-02"
