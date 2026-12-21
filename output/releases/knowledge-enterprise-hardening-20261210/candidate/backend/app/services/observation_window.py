from datetime import datetime, timedelta, timezone


def preceding_day(observed_at: datetime) -> tuple[datetime, datetime]:
    end = observed_at.astimezone(timezone.utc)
    return end - timedelta(days=1), end
