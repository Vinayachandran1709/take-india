from datetime import date

import pytest

from app.services.plans import month_end


@pytest.mark.parametrize(
    ("start", "previous", "months", "expected"),
    [
        ("2026-12-28", "2026-12-31", 1, "2027-01-31"),
        ("2026-12-28", "2027-01-05", 1, "2027-02-05"),
        ("2026-12-05", "2026-12-05", 1, "2027-01-05"),
        ("2026-12-28", "2026-12-31", 3, "2027-03-31"),
        ("2026-12-28", "2026-12-31", 6, "2027-06-30"),
        ("2026-12-28", "2026-12-31", 12, "2027-12-31"),
        ("2024-01-31", None, 1, "2024-02-28"),
        ("2026-12-28", "2027-02-09", 1, "2027-03-09"),
    ],
)
def test_renewal_keeps_the_original_day_only_when_the_first_unpaid_day_matches(
    start, previous, months, expected
):
    assert month_end(
        date.fromisoformat(start), months, date.fromisoformat(previous) if previous else None
    ) == date.fromisoformat(expected)


def test_january_31_renewals_keep_the_anchor_across_short_months():
    start = date(2027, 1, 31)
    paid = None
    for expected in (date(2027, 2, 27), date(2027, 3, 30), date(2027, 4, 29)):
        paid = month_end(start, 1, paid)
        assert paid == expected


def test_closeout_dates_show_year_only_when_needed():
    from app.services.display import date_text

    today = date(2027, 1, 9)
    assert date_text(date(2027, 1, 27), today) == "27 Jan"
    assert date_text(date(2026, 12, 31), today) == "31 Dec 2026"
    assert date_text(today, today, weekday=True) == "Sat, 9 Jan"
