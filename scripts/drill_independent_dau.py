# -*- coding: utf-8 -*-
"""演练 1：不 import uba，仅用标准库按 R1–R7 独立复算某一天的 DAU。

用法：python scripts/drill_independent_dau.py [YYYY-MM-DD]   （默认 2026-09-12）
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime, timedelta, timezone

BJ = timezone(timedelta(hours=8))
W_START = datetime(2026, 9, 1, tzinfo=BJ)
W_END = datetime(2026, 9, 15, tzinfo=BJ)
TYPES = {"view", "click", "cart", "order"}


def parse(s: str) -> datetime | None:
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def main() -> int:
    day = sys.argv[1] if len(sys.argv) > 1 else "2026-09-12"
    seen_ids: set[str] = set()
    seen_fb: set[tuple] = set()
    users: set[str] = set()
    with open("data/raw/events.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            eid = r["event_id"].strip()
            uid = r["user_id"].strip()
            dev = r["device_id"].strip()
            et = r["event_type"].strip().lower()
            page = r["page"].strip()
            raw_t = r["event_time"].strip()
            t = parse(raw_t)
            if t is None:
                continue
            bj = t.astimezone(BJ)
            if not (W_START <= bj < W_END):
                continue
            if et not in TYPES or not uid or dev.lower().startswith("emu-"):
                continue
            if eid:
                if eid in seen_ids:
                    continue
                seen_ids.add(eid)
            else:
                k = (uid, dev, et, page, raw_t)
                if k in seen_fb:
                    continue
                seen_fb.add(k)
            if bj.strftime("%Y-%m-%d") == day:
                users.add(uid)
    print(f"独立脚本 DAU({day}) = {len(users)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
