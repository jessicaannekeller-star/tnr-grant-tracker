"""Open a GitHub issue for each newly found federal grant and each changed
funder page, so a person can review it and update data/grants.yaml.

Run inside GitHub Actions (uses the `gh` CLI and GH_TOKEN). Skips any issue
whose title already exists, so re-runs don't create duplicates.
"""
import json
import subprocess
import sys
from pathlib import Path


def existing_titles() -> set[str]:
    out = subprocess.run(
        ["gh", "issue", "list", "--state", "all", "--limit", "300",
         "--label", "grant-review", "--json", "title"],
        capture_output=True, text=True, check=False)
    if out.returncode != 0:
        return set()
    return {i["title"] for i in json.loads(out.stdout or "[]")}


def ensure_label() -> None:
    subprocess.run(["gh", "label", "create", "grant-review", "--color", "F2C230",
                    "--description", "Needs a human to check and update grants.yaml"],
                   capture_output=True, check=False)


def main(path: str) -> int:
    report_file = Path(path)
    if not report_file.exists():
        print("No update report; nothing to file.")
        return 0
    report = json.loads(report_file.read_text())
    issues = []
    for g in report.get("new_federal", []):
        issues.append((f"New federal grant: {g['title']}",
                       f"Found on Grants.gov: {g['url']}\n\n"
                       "Check whether it fits TNR/community cat work, then set "
                       "`tnr_fit` or remove it."))
    for p in report.get("changed_pages", []):
        lines = "\n".join(f"> {h}" for h in p.get("highlights", [])) or "_No dated sentences found._"
        issues.append((f"Funder page changed: {p['name']}",
                       f"{p['url']}\n\nDeadline-related text now on the page:\n\n{lines}\n\n"
                       "If a new cycle was posted, add it to `data/grants.yaml`."))
    if not issues:
        print("Nothing new to review.")
        return 0

    ensure_label()
    seen = existing_titles()
    for title, body in issues:
        if title in seen:
            print(f"Already filed: {title}")
            continue
        subprocess.run(["gh", "issue", "create", "--title", title, "--body", body,
                        "--label", "grant-review"], check=False)
        print(f"Filed: {title}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "update-report.json"))
