from datetime import datetime, timedelta
from typing import List, Dict

def dau_by_day(rows: List[dict]) -> Dict[str, int]:
    def parse_time(time_str: str) -> datetime:
        try:
            return datetime.fromisoformat(time_str.replace('Z', '+00:00'))
        except ValueError:
            return datetime.min

    def to_bj_time(dt: datetime) -> datetime:
        return dt + timedelta(hours=8)

    def clean_row(row: dict) -> bool:
        if 'event_time' not in row or not row['event_time']:
            return False
        event_time = parse_time(row['event_time'])
        if event_time.date() < datetime(2026, 9, 1).date() or event_time.date() > datetime(2026, 9, 14).date():
            return False
        event_type = row['event_type'].strip().lower()
        if event_type not in {'view', 'click', 'cart', 'order'}:
            return False
        if not row['user_id']:
            return False
        if row['device_id'].lower().startswith('emu-'):
            return False
        return True

    def unique_events(rows: List[dict]) -> List[dict]:
        seen = set()
        unique_rows = []
        for row in rows:
            if 'event_id' in row and row['event_id']:
                if (row['event_id'],) not in seen:
                    seen.add((row['event_id'],))
                    unique_rows.append(row)
            else:
                key = (row['user_id'], row['device_id'], row['event_type'], row['page'], row['event_time'])
                if key not in seen:
                    seen.add(key)
                    unique_rows.append(row)
        return unique_rows

    if not rows:
        return {}

    cleaned_rows = [row for row in rows if clean_row(row)]
    unique_rows = unique_events(cleaned_rows)

    result = {}
    for row in unique_rows:
        bj_time = to_bj_time(parse_time(row['event_time'])).date()
        result.setdefault(str(bj_time), 0)
        result[str(bj_time)] += 1

    return result
