from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from uba.schema import RAW_COLUMNS  # noqa: E402


def row(**kw) -> dict:
    base = {
        "event_id": "e0001",
        "user_id": "u00001",
        "device_id": "a-0000000001",
        "event_type": "view",
        "page": "home",
        "event_time": "2026-09-02T02:00:00Z",  # 北京时间 09-02 10:00
        "app_version": "3.2.1",
    }
    base.update(kw)
    return base


def make_df(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=list(RAW_COLUMNS)).astype("string")


@pytest.fixture
def one_row():
    return row


@pytest.fixture
def two_rows():
    return make_df([row(), row(event_id="e0002", user_id="u00002")])
