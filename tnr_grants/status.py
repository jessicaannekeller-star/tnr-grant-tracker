"""Work out where each grant stands on a given day.

Kept free of I/O so it is easy to test: every function takes plain values
and the date to evaluate against.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Mapping

CLOSING_SOON_DAYS = 14

# Display order on the site (most urgent first).
STATUS_ORDER = ["closing_soon", "open", "upcoming", "rolling", "tba", "closed"]

STATUS_LABELS = {
    "closing_soon": "Closing soon",
    "open": "Open",
    "upcoming": "Opens soon",
    "rolling": "Year-round",
    "tba": "Dates not announced",
    "closed": "Closed",
}


def to_date(value: Any) -> date | None:
    """Accept a date, an ISO string, or None."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def compute_status(grant: Mapping[str, Any], today: date,
                   soon_days: int = CLOSING_SOON_DAYS) -> str:
    """Return one of STATUS_ORDER for this grant on `today`."""
    opens = to_date(grant.get("open_date"))
    closes = to_date(grant.get("close_date"))

    if grant.get("rolling"):
        return "rolling"
    if grant.get("closed") or (closes and closes < today):
        return "closed"
    if opens and opens > today:
        return "upcoming"
    if closes:  # window has started (or start unknown) and not ended
        return "closing_soon" if (closes - today).days <= soon_days else "open"
    if opens:  # opened, no published close date
        return "open"
    return "tba"


def days_between(start: date, end: date | None) -> int | None:
    return None if end is None else (end - start).days


def enrich(grant: dict, today: date) -> dict:
    """Return a copy of `grant` with computed fields for the front end."""
    g = dict(grant)
    for key in ("open_date", "close_date", "verified", "first_seen"):
        d = to_date(g.get(key))
        g[key] = d.isoformat() if d else None
    status = compute_status(g, today)
    g["milestones"] = [
        {"date": to_date(m["date"]).isoformat(), "label": m["label"]}
        for m in (g.get("milestones") or [])
    ]
    g["status"] = status
    g["status_label"] = STATUS_LABELS[status]
    g["days_to_open"] = days_between(today, to_date(g["open_date"]))
    g["days_to_close"] = days_between(today, to_date(g["close_date"]))
    g.setdefault("source", "curated")
    g.setdefault("dates_estimated", False)
    g.setdefault("eligible", [])
    g.setdefault("criteria", [])
    return g


def sort_key(g: Mapping[str, Any]):
    """Urgent first; within a status, soonest relevant date first.
    Closed grants sort most-recent first."""
    rank = STATUS_ORDER.index(g["status"])
    far = date.max.toordinal()
    if g["status"] == "closed":
        d = to_date(g.get("close_date") or g.get("open_date"))
        return (rank, -(d.toordinal() if d else 0), g["title"])
    key_field = "open_date" if g["status"] == "upcoming" else "close_date"
    d = to_date(g.get(key_field))
    return (rank, d.toordinal() if d else far, g["title"])
