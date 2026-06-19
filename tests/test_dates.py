from datetime import date

from app.utils.dates import append_date_filters_to_query


def test_append_date_filters_to_query_uses_utc_day_bounds() -> None:
    query = append_date_filters_to_query(
        "from:OpenAI",
        since_date=date(2026, 6, 1),
        until_date=date(2026, 6, 2),
    )

    assert query == "from:OpenAI since_time:1780272000 until_time:1780444800"
