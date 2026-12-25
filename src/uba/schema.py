"""字段定义、清洗规则码与统计口径常量。

本模块是全项目“口径”的单一事实来源：生成器、清洗器、SQL 校验、测试与文档
都从这里引用常量，避免多处硬编码导致口径漂移。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

# ---------------------------------------------------------------- 原始数据
RAW_COLUMNS: tuple[str, ...] = (
    "event_id",
    "user_id",
    "device_id",
    "event_type",
    "page",
    "event_time",
    "app_version",
)

#: 合法行为事件白名单（小写）。清洗时先 strip + lower 再比对。
VALID_EVENT_TYPES: tuple[str, ...] = ("view", "click", "cart", "order")

#: 设备号前缀：模拟器 / 自动化脚本流量，整行剔除且不计入 DAU。
BOT_DEVICE_PREFIX = "emu-"

# ---------------------------------------------------------------- 时区与窗口
#: 统计口径时区固定为北京时间（UTC+8）。北京无夏令时，使用固定偏移，
#: 不依赖操作系统 tzdata，保证跨机器复现结果一致。
BEIJING_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")

#: 数据窗口（按北京自然日，闭区间）：2026-09-01 00:00 至 2026-09-14 24:00。
WINDOW_START_BJ = datetime(2026, 9, 1, 0, 0, 0, tzinfo=BEIJING_TZ)
WINDOW_END_BJ = datetime(2026, 9, 15, 0, 0, 0, tzinfo=BEIJING_TZ)  # 右开
#: 等价 UTC 边界，供解析后直接比较（避免反复做时区换算）。
WINDOW_START_UTC = WINDOW_START_BJ.astimezone(timezone.utc)
WINDOW_END_UTC = WINDOW_END_BJ.astimezone(timezone.utc)

#: 会话切分：同一用户相邻事件间隔超过 30 分钟视为新会话。
SESSION_GAP_MINUTES = 30

# ---------------------------------------------------------------- 派生列
COL_TIME_UTC = "event_time_utc"
COL_TIME_BJ = "event_time_bj"
COL_DATE = "event_date"
COL_SESSION = "session_id"
COL_REASON = "reject_reason"

# ---------------------------------------------------------------- 规则码
#: 清洗规则按下列顺序依次判定，命中即进入隔离区并记录“首个命中”的原因码。
RULE_ORDER: tuple[str, ...] = (
    "R1_BAD_TIME",
    "R2_OUT_OF_WINDOW",
    "R3_BAD_TYPE",
    "R4_NULL_USER",
    "R5_BOT_DEVICE",
    "R6_DUP_EVENT_ID",
    "R7_DUP_FALLBACK_KEY",
)

REASON_DESC: dict[str, str] = {
    "R1_BAD_TIME": "事件时间无法按 ISO-8601 解析（空值、非法日期或非时间戳格式）",
    "R2_OUT_OF_WINDOW": "事件时间落在统计窗口 2026-09-01~2026-09-14（北京时间）之外",
    "R3_BAD_TYPE": "event_type 经 strip+lower 归一后不在白名单 view/click/cart/order 内",
    "R4_NULL_USER": "user_id 为空，无法归属到用户，不参与 DAU 及任何用户级指标",
    "R5_BOT_DEVICE": "device_id 以 emu- 开头，判定为模拟器/脚本流量，整行剔除",
    "R6_DUP_EVENT_ID": "event_id 重复上报，仅保留文件顺序中首次出现的一行",
    "R7_DUP_FALLBACK_KEY": "event_id 为空，按 (user_id, device_id, event_type, page, event_time) 五元组判重，仅保留首次",
}

#: 质量报告里按固定顺序输出各原因码计数，便于逐次运行对比。
REASON_ORDER: tuple[str, ...] = RULE_ORDER
