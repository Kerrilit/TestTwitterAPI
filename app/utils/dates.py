from datetime import UTC, date, datetime, time, timedelta


def date_start_timestamp(value: date) -> int:
    return int(datetime.combine(value, time.min, tzinfo=UTC).timestamp())


def date_end_exclusive_timestamp(value: date) -> int:
    next_day = value + timedelta(days=1)
    return date_start_timestamp(next_day)


def append_date_filters_to_query(
    query: str,
    *,
    since_date: date | None = None,
    until_date: date | None = None,
) -> str:
    parts = [query.strip()]
    if since_date:
        parts.append(f"since_time:{date_start_timestamp(since_date)}")
    if until_date:
        parts.append(f"until_time:{date_end_exclusive_timestamp(until_date)}")
    return " ".join(parts)
