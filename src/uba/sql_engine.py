"""DuckDB SQL 独立实现（用于交叉校验 pandas 流水线）。

为什么要有两份实现？
    pandas 代码写错时，单测只能验证“我们以为的口径”；用 SQL 把同一套规则
    独立再写一遍、逐日比对 DAU，能抓出时区、去重顺序这类实现级偏差。
"""
from __future__ import annotations

import duckdb
import pandas as pd

from .schema import BOT_DEVICE_PREFIX, VALID_EVENT_TYPES, WINDOW_END_UTC, WINDOW_START_UTC

_SQL = """
WITH raw AS (
    SELECT row_number() OVER () AS rn, * FROM read_csv('{path}', header = true, all_varchar = true)
),
parsed AS (
    -- 注意：read_csv 默认把空字段读成 NULL，必须先 coalesce 成空串，
    -- 否则 event_id 为空的行会在 event_id = '' 判断处被 NULL 吞掉（BUG-004）
    SELECT rn,
           coalesce(trim(event_id), '')              AS event_id,
           coalesce(trim(user_id), '')               AS user_id,
           coalesce(trim(device_id), '')             AS device_id,
           coalesce(lower(trim(event_type)), '')     AS event_type,
           coalesce(trim(page), '')                  AS page,
           try_cast(trim(event_time) AS TIMESTAMPTZ) AS ts
    FROM raw
),
valid AS (
    SELECT * FROM parsed
    WHERE ts IS NOT NULL
      AND ts >= TIMESTAMPTZ '{w_start}'
      AND ts <  TIMESTAMPTZ '{w_end}'
      AND event_type IN {types}
      AND user_id IS NOT NULL AND user_id <> ''
      AND NOT (lower(device_id) LIKE '{bot}%')
),
ranked AS (
    SELECT *,
           CASE WHEN event_id <> '' THEN row_number() OVER (PARTITION BY event_id ORDER BY rn) END AS r_id,
           CASE WHEN event_id =  '' THEN row_number() OVER (PARTITION BY user_id, device_id, event_type, page, ts ORDER BY rn) END AS r_fb
    FROM valid
),
kept AS (
    SELECT * FROM ranked WHERE (event_id <> '' AND r_id = 1) OR (event_id = '' AND r_fb = 1)
)
-- 归日：先把 TIMESTAMPTZ 换成 UTC 墙钟时间，再 +8 小时得到北京时间，最后取日期。
-- 不能直接 CAST(ts AS DATE)：那会按 UTC 日期归日，北京时间 00:00–08:00 的事件会算到前一天。
SELECT CAST((ts AT TIME ZONE 'UTC') + INTERVAL 8 HOUR AS DATE) AS event_date,
       COUNT(DISTINCT user_id) AS dau, COUNT(*) AS events
FROM kept GROUP BY 1 ORDER BY 1
"""


def dau_by_day(raw_csv: str) -> pd.DataFrame:
    """读取原始 CSV，用一条 SQL 完成清洗、去重、按日聚合。"""
    sql = _SQL.format(
        path=str(raw_csv).replace("'", "''"),
        w_start=WINDOW_START_UTC.strftime("%Y-%m-%d %H:%M:%S+00"),
        w_end=WINDOW_END_UTC.strftime("%Y-%m-%d %H:%M:%S+00"),
        types="(" + ", ".join(f"'{t}'" for t in VALID_EVENT_TYPES) + ")",
        bot=BOT_DEVICE_PREFIX,
    )
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    df = con.execute(sql).df()
    con.close()
    df["event_date"] = pd.to_datetime(df["event_date"]).dt.strftime("%Y-%m-%d")
    return df[["event_date", "dau", "events"]]
