"""
EduMinds AI – Relative Time Utility (Sprint 6.4 - Presentation Only)

Provides `format_relative_time` to convert raw dates/timestamps into human-friendly
relative time strings (e.g. "Just now", "5 minutes ago", "Yesterday", "3 days ago", "Last week").
Does NOT mutate stored records, database tables, or business logic.
"""

from datetime import datetime, timezone


def format_relative_time(ts) -> str:
    """
    Format a timestamp into a human-friendly relative string.
    Supports datetime objects, ISO strings, SQLite strings, and YYYY-MM-DD date strings.
    """
    if not ts:
        return ""

    dt = None

    if isinstance(ts, datetime):
        dt = ts
    elif isinstance(ts, str):
        ts_clean = ts.strip()
        if not ts_clean:
            return ""

        # Try common timestamp formats
        for fmt in (
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d",
        ):
            try:
                dt = datetime.strptime(ts_clean, fmt)
                break
            except ValueError:
                continue

        if dt is None:
            try:
                dt = datetime.fromisoformat(ts_clean.replace("Z", "+00:00"))
            except Exception:
                return ts_clean
    else:
        return str(ts)

    if dt is None:
        return str(ts)

    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        now = datetime.now()

    delta = now - dt
    seconds = int(delta.total_seconds())

    if seconds < 0:
        return "Just now"

    minutes = seconds // 60
    hours = seconds // 3600
    days = seconds // 86400

    if seconds < 60:
        return "Just now"
    elif minutes < 60:
        if minutes == 1:
            return "1 minute ago"
        return f"{minutes} minutes ago"
    elif hours < 24:
        if hours == 1:
            return "1 hour ago"
        return f"{hours} hours ago"
    elif days == 1:
        return "Yesterday"
    elif days < 7:
        return f"{days} days ago"
    elif days < 14:
        return "Last week"
    elif days < 30:
        weeks = max(1, days // 7)
        if weeks == 1:
            return "Last week"
        return f"{weeks} weeks ago"
    elif days < 365:
        months = max(1, days // 30)
        if months == 1:
            return "1 month ago"
        return f"{months} months ago"
    else:
        years = max(1, days // 365)
        if years == 1:
            return "1 year ago"
        return f"{years} years ago"
