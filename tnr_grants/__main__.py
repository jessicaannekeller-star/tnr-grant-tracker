"""Command line entry point.

    python -m tnr_grants update   # run collectors (needs internet)
    python -m tnr_grants build    # rebuild site/data from data/
    python -m tnr_grants all      # both
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import build as b
from .collectors import grants_gov, page_watch


def update(today: date) -> dict:
    sources = b.load_yaml(b.DATA / "sources.yaml")
    report = {"new_federal": [], "changed_pages": [], "errors": []}

    # 1. federal opportunities
    gg = sources.get("grants_gov", {})
    try:
        found = grants_gov.search(gg.get("keywords", []), gg.get("statuses", "posted"), today)
        existing = b.load_json(b.DATA / "discovered.json", [])
        merged, new = grants_gov.merge_discovered(existing, found)
        (b.DATA / "discovered.json").write_text(json.dumps(merged, indent=2) + "\n")
        report["new_federal"] = [{"title": g["title"], "url": g["url"]} for g in new]
    except Exception as exc:
        report["errors"].append(f"grants.gov: {exc}")

    # 2. funder page changes
    state = b.load_json(b.DATA / "page_watch.json", {})
    state, changed = page_watch.check(sources.get("watch", []), state, today)
    (b.DATA / "page_watch.json").write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    report["changed_pages"] = [
        {"name": state[c]["name"], "url": state[c]["url"],
         "highlights": state[c].get("highlights", [])} for c in changed
    ]
    report["errors"] += [f"{e['name']}: {e['error']}" for e in state.values() if e.get("error")]
    return report


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tnr_grants")
    p.add_argument("command", choices=["update", "build", "all"])
    p.add_argument("--today", help="pretend today is YYYY-MM-DD (testing)")
    p.add_argument("--report", type=Path, help="write update report JSON here")
    p.add_argument("--inline", type=Path, help="also write a single-file HTML preview")
    args = p.parse_args(argv)
    today = date.fromisoformat(args.today) if args.today else date.today()

    if args.command in ("update", "all"):
        report = update(today)
        print(f"New federal grants: {len(report['new_federal'])}; "
              f"changed funder pages: {len(report['changed_pages'])}; "
              f"errors: {len(report['errors'])}")
        for err in report["errors"]:
            print(f"  ! {err}")
        if args.report:
            args.report.write_text(json.dumps(report, indent=2))
    if args.command in ("build", "all"):
        payload = b.build(today, inline_html=args.inline)
        c = payload["counts"]
        print(f"Built site: {len(payload['grants'])} grants "
              f"({c['open'] + c['closing_soon']} open, {c['upcoming']} upcoming, "
              f"{c['rolling']} year-round, {c['closed']} past)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
