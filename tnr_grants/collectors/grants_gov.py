"""Search Grants.gov (federal) for spay/neuter and community-cat opportunities.

Uses the public Grants.gov REST API, which needs no key:
  POST https://api.grants.gov/v1/api/search2
  POST https://api.grants.gov/v1/api/fetchOpportunity
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Callable, Iterable

import requests

from . import TIMEOUT, USER_AGENT

SEARCH_URL = "https://api.grants.gov/v1/api/search2"
FETCH_URL = "https://api.grants.gov/v1/api/fetchOpportunity"
DETAIL_URL = "https://www.grants.gov/search-results-detail/{id}"

# A hit must mention at least one of these to be kept. Broad keywords such
# as "animal shelter" otherwise pull in unrelated disaster-shelter grants.
RELEVANT = re.compile(
    r"\b(spay(ed|ing)?|neuter(ed|ing)?|feral|stray|community cats?|"
    r"humane societ(y|ies)|animal shelters?|animal rescues?|"
    r"companion animals?|shelter (animals|pets|dogs|cats))\b",
    re.I,
)

Poster = Callable[[str, dict], dict]


def _post(url: str, payload: dict) -> dict:
    resp = requests.post(
        url, json=payload, timeout=TIMEOUT,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
    )
    resp.raise_for_status()
    body = resp.json()
    if body.get("errorcode", 0) not in (0, "0"):
        raise RuntimeError(f"Grants.gov error: {body.get('msg')}")
    return body.get("data") or {}


def parse_gov_date(value: Any) -> str | None:
    """Grants.gov returns MM/DD/YYYY (and sometimes ISO). Return ISO or None."""
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%b %d, %Y"):
        try:
            return datetime.strptime(text[:12].strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _money(value: Any) -> int | None:
    try:
        n = int(float(str(value).replace(",", "").replace("$", "")))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def hit_to_grant(hit: dict, today: date, detail: dict | None = None) -> dict:
    """Convert one search hit (plus optional detail record) to our schema."""
    syn = (detail or {}).get("synopsis") or (detail or {}).get("forecast") or {}
    desc = re.sub(r"<[^>]+>", " ", syn.get("synopsisDesc") or syn.get("forecastDesc") or "")
    desc = re.sub(r"\s+", " ", desc).strip()

    grant = {
        "id": f"grants-gov-{hit['id']}",
        "title": hit.get("title", "").strip(),
        "funder": hit.get("agency") or hit.get("agencyCode") or "Federal agency",
        "url": DETAIL_URL.format(id=hit["id"]),
        "region": "National",
        "open_date": parse_gov_date(hit.get("openDate")),
        "close_date": parse_gov_date(hit.get("closeDate")),
        "dates_estimated": hit.get("oppStatus") == "forecasted",
        "amount_min": _money(syn.get("awardFloor")),
        "amount_max": _money(syn.get("awardCeiling")),
        "eligible": [],
        "tnr_fit": "review",
        "criteria": [],
        "notes": (desc[:400] + "...") if len(desc) > 400 else desc,
        "source": "grants.gov",
        "first_seen": today.isoformat(),
        "opportunity_number": hit.get("number"),
    }
    applicants = syn.get("applicantTypes") or []
    grant["criteria"] = [a.get("description", "") for a in applicants if a.get("description")]
    return grant


def is_relevant(hit: dict, detail: dict | None = None) -> bool:
    syn = (detail or {}).get("synopsis") or {}
    text = " ".join([hit.get("title", ""), syn.get("synopsisDesc") or ""])
    return bool(RELEVANT.search(text))


def stored_is_relevant(grant: dict) -> bool:
    """Same test for a grant already saved in discovered.json."""
    return bool(RELEVANT.search(" ".join([grant.get("title", ""), grant.get("notes", "")])))


def search(keywords: Iterable[str], statuses: str, today: date,
           post: Poster = _post, fetch_details: bool = True) -> list[dict]:
    """Run every keyword search and return de-duplicated, relevant grants."""
    hits: dict[str, dict] = {}
    for kw in keywords:
        data = post(SEARCH_URL, {"keyword": kw, "oppStatuses": statuses, "rows": 100})
        for hit in data.get("oppHits", []):
            hits.setdefault(str(hit["id"]), hit)

    grants = []
    for opp_id, hit in hits.items():
        detail = None
        if fetch_details:
            try:
                detail = post(FETCH_URL, {"opportunityId": int(opp_id)})
            except Exception:  # detail is a bonus; keep the hit without it
                detail = None
        if is_relevant(hit, detail):
            grants.append(hit_to_grant(hit, today, detail))
    return grants


def merge_discovered(existing: list[dict], found: list[dict]) -> tuple[list[dict], list[dict]]:
    """Merge today's results into the stored list.

    Keeps `first_seen` from the stored copy, updates everything else, and
    never drops old entries (they become the archive). Returns
    (merged_list, newly_found).
    """
    by_id = {g["id"]: g for g in existing}
    new = []
    for g in found:
        if g["id"] in by_id:
            first_seen = by_id[g["id"]].get("first_seen", g["first_seen"])
            by_id[g["id"]] = {**by_id[g["id"]], **g, "first_seen": first_seen}
        else:
            by_id[g["id"]] = g
            new.append(g)
    return sorted(by_id.values(), key=lambda g: g["id"]), new
