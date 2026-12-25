from datetime import datetime, timedelta, timezone


def dau_by_day(rows: list[dict]) -> dict[str, int]:
    if not rows:
        return {}

    valid_types = {"view", "click", "cart", "order"}
    start_date = datetime(2026, 9, 1).date()
    end_date = datetime(2026, 9, 14).date()
    beijing_tz = timezone(timedelta(hours=8))

    seen_event_ids = set()
    seen_tuples = set()
    day_users: dict[str, set[str]] = {}

    for row in rows:
        event_time_raw = row.get("event_time")
        if not isinstance(event_time_raw, str):
            continue
        try:
            event_time = datetime.fromisoformat(event_time_raw.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            continue
        if event_time.tzinfo is None:
            continue

        beijing_time = event_time.astimezone(beijing_tz)
        day = beijing_time.date()
        if day < start_date or day > end_date:
            continue

        event_type_raw = row.get("event_type")
        if not isinstance(event_type_raw, str):
            continue
        event_type = event_type_raw.strip().lower()
        if event_type not in valid_types:
            continue

        user_id = row.get("user_id")
        if not isinstance(user_id, str) or user_id.strip() == "":
            continue

        device_id = row.get("device_id")
        if isinstance(device_id, str) and device_id.lower().startswith("emu-"):
            continue

        event_id = row.get("event_id")
        if isinstance(event_id, str) and event_id.strip() != "":
            if event_id in seen_event_ids:
                continue
            seen_event_ids.add(event_id)
        else:
            key = (
                user_id,
                device_id,
                event_type,
                row.get("page"),
                event_time_raw,
            )
            if key in seen_tuples:
                continue
            seen_tuples.add(key)

        day_key = day.strftime("%Y-%m-%d")
        day_users.setdefault(day_key, set()).add(user_id)

    return {k: len(v) for k, v in day_users.items()}
