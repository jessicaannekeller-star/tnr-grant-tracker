"""Watch funder web pages and flag when their text changes.

Most private funders (Petco Love, PetSmart Charities, state programs) have
no API. Instead of scraping fragile page layouts, we fingerprint each
page's visible text. When the fingerprint changes we record what dates and
deadline-related sentences now appear, so a person can review it quickly.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date
from typing import Callable

import requests
from bs4 import BeautifulSoup

from . import TIMEOUT, USER_AGENT

Fetcher = Callable[[str], str]

MONTHS = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|"
          r"July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|"
          r"Dec(?:ember)?)")
DATE_RE = re.compile(
    rf"\b{MONTHS}\.?\s+\d{{1,2}}(?:\s*[-–]\s*\d{{1,2}})?,?\s+20\d\d\b"
    r"|\b\d{1,2}/\d{1,2}/20\d\d\b",
    re.I,
)
KEYWORDS = re.compile(r"\b(deadline|due|open(s|ed)?|close[sd]?|window|apply|"
                      r"application|cycle|letter of (interest|intent))\b", re.I)


def fetch(url: str) -> str:
    resp = requests.get(url, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    return resp.text


def visible_text(html: str) -> str:
    """Strip scripts, navigation and footers; collapse whitespace."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header",
                     "form", "svg", "iframe"]):
        tag.decompose()
    main = soup.find("main") or soup.body or soup
    text = main.get_text(" ")
    return re.sub(r"\s+", " ", text).strip()


def fingerprint(text: str) -> str:
    # Case-insensitive so cosmetic re-capitalisation doesn't trigger alerts.
    # Headers/footers (copyright years, menus) were already removed.
    return hashlib.sha256(text.lower().encode()).hexdigest()


def find_dates(text: str) -> list[str]:
    seen, out = set(), []
    for m in DATE_RE.finditer(text):
        d = re.sub(r"\s+", " ", m.group(0))
        if d.lower() not in seen:
            seen.add(d.lower())
            out.append(d)
    return out[:12]


def deadline_sentences(text: str, limit: int = 4) -> list[str]:
    """Sentences mentioning both a deadline word and a date: the most
    useful lines for a reviewer."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    hits = [s.strip() for s in sentences
            if KEYWORDS.search(s) and DATE_RE.search(s) and len(s) < 300]
    return hits[:limit]


def check(sources: list[dict], state: dict, today: date,
          fetcher: Fetcher = fetch) -> tuple[dict, list[str]]:
    """Check every source. Returns (new_state, ids_that_changed_today).

    A page seen for the first time is recorded but not reported as changed.
    """
    new_state = dict(state)
    changed: list[str] = []
    for src in sources:
        prev = state.get(src["id"], {})
        entry = {**prev, "name": src["name"], "url": src["url"],
                 "last_checked": today.isoformat()}
        try:
            text = visible_text(fetcher(src["url"]))
        except Exception as exc:  # network, 403, 404 ...
            entry["error"] = f"{type(exc).__name__}: {exc}"[:200]
            new_state[src["id"]] = entry
            continue

        entry.pop("error", None)
        digest = fingerprint(text)
        if prev.get("hash") and prev["hash"] != digest:
            entry["last_changed"] = today.isoformat()
            changed.append(src["id"])
        entry["hash"] = digest
        entry["dates_found"] = find_dates(text)
        entry["highlights"] = deadline_sentences(text)
        new_state[src["id"]] = entry
    return new_state, changed


def recent_alerts(state: dict, today: date, within_days: int = 14) -> list[dict]:
    """Pages that changed recently, newest first, for the site's alert strip."""
    alerts = []
    for sid, e in state.items():
        changed = e.get("last_changed")
        if changed and (today - date.fromisoformat(changed)).days <= within_days:
            alerts.append({"id": sid, "name": e["name"], "url": e["url"],
                           "changed": changed,
                           "highlights": e.get("highlights", [])[:2]})
    return sorted(alerts, key=lambda a: a["changed"], reverse=True)
