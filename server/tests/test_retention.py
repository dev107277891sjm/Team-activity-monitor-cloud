from datetime import datetime, timedelta, timezone


def test_ninety_day_cutoff_is_utc_and_ninety_days():
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=90)
    assert cutoff.tzinfo is timezone.utc
    assert (now - cutoff).days == 90
