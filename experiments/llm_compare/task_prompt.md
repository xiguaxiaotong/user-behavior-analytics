# 大模型同任务对比实验：统一提示词

> 三个候选（本地 qwen2.5:7b / DeepSeek deepseek-chat / 本项目的内置编码智能体）收到**完全相同**的任务描述与输出格式要求；评测用同一套 13 个用例（`cases.py`），自动执行并逐例判定。

---

你是一名数据开发工程师。请用 Python 3 实现函数：

```python
def dau_by_day(rows: list[dict]) -> dict[str, int]:
    ...
```

输入 `rows` 为原始埋点事件列表（按到达顺序排列），每行是字符串字段的字典：
`event_id, user_id, device_id, event_type, page, event_time, app_version`
其中 `event_time` 为 UTC 时间，格式如 `2026-09-01T16:30:00Z`。

按以下顺序判定，命中即丢弃该行：
- R1 `event_time` 无法按 ISO-8601 解析 → 丢弃
- R2 换算为北京时间（UTC+8）后，自然日不在 2026-09-01 ~ 2026-09-14（含两端）→ 丢弃
- R3 `event_type` 去除首尾空白并转小写后不在 `{view, click, cart, order}` → 丢弃
- R4 `user_id` 为空 → 丢弃
- R5 `device_id` 以 `emu-` 开头（忽略大小写）→ 丢弃
- R6 `event_id` 非空且重复出现 → 只保留首次出现的一行
- R7 `event_id` 为空的行，按 `(user_id, device_id, event_type, page, event_time)` 五元组判重 → 只保留首次出现的一行

输出：字典，key 为北京时间的自然日 `"YYYY-MM-DD"`，value 为该日有效事件中去重后的 `user_id` 个数（即 DAU）。
输入为空时返回 `{}`。

只输出一个 Python 代码块，不要任何解释。
