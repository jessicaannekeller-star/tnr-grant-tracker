"""Turn the data files into the published site data:
  site/data/grants.json  - everything the web page shows
  site/grants.ics        - calendar feed of open dates and deadlines
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from .collectors.grants_gov import stored_is_relevant
from .collectors.page_watch import recent_alerts
from .status import STATUS_ORDER, enrich, sort_key

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE = ROOT / "site"

REQUIRED = ("id", "title", "funder", "url", "region")
FOCUS = {"tnr", "spay-neuter", "medical", "adoption", "dogs", "shelter-operations", "capital"}


class DataError(ValueError):
    pass


def load_yaml(path: Path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def validate(grants: list[dict]) -> None:
    """Catch typos in grants.yaml before they reach the site."""
    seen = set()
    for i, g in enumerate(grants):
        where = g.get("id", f"entry #{i + 1}")
        missing = [k for k in REQUIRED if not g.get(k)]
        if missing:
            raise DataError(f"{where}: missing {', '.join(missing)}")
        if g["id"] in seen:
            raise DataError(f"{where}: duplicate id")
        seen.add(g["id"])
        o, c = g.get("open_date"), g.get("close_date")
        if o and c and str(c) < str(o):
            raise DataError(f"{where}: close_date is before open_date")
        for m in g.get("milestones") or []:
            if not m.get("date") or not m.get("label"):
                raise DataError(f"{where}: each milestone needs a date and a label")
        bad = set(g.get("focus") or []) - FOCUS
        if bad:
            raise DataError(f"{where}: unknown focus {', '.join(sorted(bad))}")
        lo, hi = g.get("amount_min"), g.get("amount_max")
        if lo and hi and hi < lo:
            raise DataError(f"{where}: amount_max is below amount_min")


def assemble(curated: list[dict], discovered: list[dict], watch_state: dict,
             today: date, watched_ids: set[str] | None = None) -> dict:
    validate(curated)
    discovered = [g for g in discovered if stored_is_relevant(g)]
    if watched_ids is not None:  # drop pages no longer in sources.yaml
        watch_state = {k: v for k, v in watch_state.items() if k in watched_ids}
    grants = [enrich(g, today) for g in curated + discovered]
    grants.sort(key=sort_key)
    counts = {s: sum(g["status"] == s for g in grants) for s in STATUS_ORDER}
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "today": today.isoformat(),
        "counts": counts,
        "grants": grants,
        "alerts": recent_alerts(watch_state, today),
        "sources": [
            {"name": e["name"], "url": e["url"], "last_checked": e.get("last_checked"),
             "error": e.get("error")}
            for e in watch_state.values()
        ],
    }


# ---------------------------------------------------------------- calendar

def _ics_escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;")
                .replace(",", "\\,").replace("\n", "\\n"))


def _fold(line: str) -> str:
    """RFC 5545: lines longer than 75 octets are folded."""
    out, raw = [], line.encode("utf-8")
    while len(raw) > 75:
        cut = 75
        while (raw[cut] & 0xC0) == 0x80:  # don't split a UTF-8 character
            cut -= 1
        out.append(raw[:cut].decode())
        raw = b" " + raw[cut:]
    out.append(raw.decode())
    return "\r\n".join(out)


def to_ics(grants: list[dict], stamp: str) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//NAWS Grant Tracker//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:NAWS grant deadlines"]
    # Past cycles stay in the feed so a subscribed calendar keeps the history.
    for g in grants:
        if g.get("rolling"):
            continue
        events = []
        if g.get("open_date"):
            events.append(("open", g["open_date"], f"Opens: {g['title']}"))
        if g.get("close_date"):
            events.append(("close", g["close_date"], f"Deadline: {g['title']}"))
        for i, m in enumerate(g.get("milestones") or []):
            events.append((f"m{i}", m["date"], f"{m['label']}: {g['title']}"))
        for kind, day, summary in events:
            if g.get("dates_estimated") and not kind.startswith("m"):
                summary += " (estimated)"
            ymd = day.replace("-", "")
            next_day = date.fromordinal(date.fromisoformat(day).toordinal() + 1)
            desc = f"{g['funder']}\n{g['url']}"
            lines += [
                "BEGIN:VEVENT",
                f"UID:{g['id']}-{kind}@tnr-grant-tracker",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{ymd}",
                f"DTEND;VALUE=DATE:{next_day.strftime('%Y%m%d')}",
                f"SUMMARY:{_ics_escape(summary)}",
                f"DESCRIPTION:{_ics_escape(desc)}",
                f"URL:{g['url']}",
                "END:VEVENT",
            ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"


# ---------------------------------------------------------------- outputs

def build(today: date | None = None, inline_html: Path | None = None) -> dict:
    today = today or date.today()
    payload = assemble(
        curated=load_yaml(DATA / "grants.yaml") or [],
        discovered=load_json(DATA / "discovered.json", []),
        watch_state=load_json(DATA / "page_watch.json", {}),
        today=today,
        watched_ids={w["id"] for w in (load_yaml(DATA / "sources.yaml") or {}).get("watch", [])},
    )
    (SITE / "data").mkdir(parents=True, exist_ok=True)
    (SITE / "data" / "grants.json").write_text(
        json.dumps(payload, indent=2), encoding="utf-8")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (SITE / "grants.ics").write_text(to_ics(payload["grants"], stamp),
                                     encoding="utf-8", newline="")
    if inline_html:
        inline_html.write_text(single_file(payload), encoding="utf-8")
    return payload


def single_file(payload: dict) -> str:
    """One self-contained HTML file (data, CSS and JS inlined) for previews."""
    html = (SITE / "index.html").read_text(encoding="utf-8")
    css = (SITE / "style.css").read_text(encoding="utf-8")
    js = (SITE / "app.js").read_text(encoding="utf-8")
    data = json.dumps(payload).replace("</", "<\\/")
    html = html.replace('<link rel="stylesheet" href="style.css">',
                        f"<style>\n{css}\n</style>")
    html = html.replace('<script src="app.js" defer></script>',
                        f"<script>window.__GRANTS__ = {data};</script>\n"
                        f"<script>\n{js}\n</script>")
    return html
