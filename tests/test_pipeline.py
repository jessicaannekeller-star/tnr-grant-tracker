from datetime import date

import pytest

from tnr_grants import build as b
from tnr_grants.collectors import grants_gov, page_watch
from tnr_grants.status import compute_status, enrich, sort_key

TODAY = date(2026, 12, 4)


# ------------------------------------------------------------------ status

@pytest.mark.parametrize("grant, expected", [
    ({"rolling": True, "close_date": "2020-01-01"}, "rolling"),
    ({"open_date": "2026-12-20", "close_date": "2027-01-20"}, "upcoming"),
    ({"open_date": "2026-11-01", "close_date": "2027-03-01"}, "open"),
    ({"open_date": "2026-11-01", "close_date": "2026-12-18"}, "closing_soon"),
    ({"open_date": "2026-11-01", "close_date": "2026-12-04"}, "closing_soon"),
    ({"open_date": "2026-11-01", "close_date": "2026-12-03"}, "closed"),
    ({"open_date": "2026-09-14", "closed": True}, "closed"),
    ({"open_date": "2026-09-14"}, "open"),
    ({"close_date": "2027-02-01"}, "open"),
    ({}, "tba"),
])
def test_compute_status(grant, expected):
    assert compute_status(grant, TODAY) == expected


def test_enrich_adds_countdowns():
    g = enrich({"id": "x", "title": "X", "open_date": date(2026, 12, 10),
                "close_date": "2027-01-04"}, TODAY)
    assert g["status"] == "upcoming"
    assert g["days_to_open"] == 6
    assert g["days_to_close"] == 31
    assert g["open_date"] == "2026-12-10"


def test_sort_urgent_first_and_newest_past_first():
    gs = [enrich(g, TODAY) for g in [
        {"id": "a", "title": "a", "close_date": "2025-01-01", "open_date": "2024-12-01"},
        {"id": "b", "title": "b", "close_date": "2026-06-01", "open_date": "2026-05-01"},
        {"id": "c", "title": "c", "open_date": "2026-11-01", "close_date": "2026-12-10"},
        {"id": "d", "title": "d", "rolling": True},
    ]]
    assert [g["id"] for g in sorted(gs, key=sort_key)] == ["c", "d", "b", "a"]


# ------------------------------------------------------------------ data

def test_real_grants_yaml_is_valid():
    curated = b.load_yaml(b.DATA / "grants.yaml")
    b.validate(curated)
    assert len(curated) >= 10


@pytest.mark.parametrize("bad, msg", [
    ({"id": "x", "title": "t", "funder": "f", "url": "u"}, "missing region"),
    ({"id": "x", "title": "t", "funder": "f", "url": "u", "region": "r",
      "open_date": "2026-02-01", "close_date": "2026-01-01"}, "before"),
    ({"id": "x", "title": "t", "funder": "f", "url": "u", "region": "r",
      "focus": ["cats"]}, "unknown focus"),
])
def test_validate_rejects_bad_entries(bad, msg):
    with pytest.raises(b.DataError, match=msg):
        b.validate([bad])


def test_ics_has_deadlines_history_and_milestones():
    gs = [enrich(g, TODAY) for g in [
        {"id": "up", "title": "Upcoming, with comma", "funder": "F", "url": "https://x",
         "region": "National", "open_date": "2026-12-20", "close_date": "2027-01-20",
         "milestones": [{"date": "2027-02-10", "label": "Full application due"}]},
        {"id": "old", "title": "Old", "funder": "F", "url": "https://x",
         "region": "National", "open_date": "2025-01-01", "close_date": "2025-02-01"},
        {"id": "roll", "title": "Rolling", "funder": "F", "url": "https://x",
         "region": "National", "rolling": True},
    ]]
    ics = b.to_ics(gs, "20261204T000000Z")
    assert "UID:up-open@tnr-grant-tracker" in ics
    assert "DTSTART;VALUE=DATE:20270120" in ics
    assert "Upcoming\\, with comma" in ics
    assert "SUMMARY:Full application due: Upcoming" in ics
    assert "UID:old-close@tnr-grant-tracker" in ics   # history kept
    assert "roll-" not in ics                         # no dates to show
    assert all(len(line.encode()) <= 75 for line in ics.split("\r\n"))


def test_milestone_needs_date_and_label():
    with pytest.raises(b.DataError, match="milestone"):
        b.validate([{"id": "x", "title": "t", "funder": "f", "url": "u", "region": "r",
                     "milestones": [{"date": "2027-01-01"}]}])


def test_unrelated_federal_grants_are_hidden():
    from tnr_grants.collectors.grants_gov import stored_is_relevant
    assert stored_is_relevant({"title": "Community Cat Spay/Neuter Pilot", "notes": ""})
    assert not stored_is_relevant({"title": "Computational and Data-Enabled Science",
                                   "notes": "Large-scale simulations and data."})
    assert not stored_is_relevant({"title": "Animal and Veterinary Innovation Centers",
                                   "notes": "Partnerships for FDA's Center for Veterinary Medicine."})


# ------------------------------------------------------------------ grants.gov

SEARCH = {"oppHits": [
    {"id": 101, "number": "USDA-1", "title": "Community Cat Spay/Neuter Pilot",
     "agency": "Dept. of Agriculture", "openDate": "11/01/2026",
     "closeDate": "01/15/2027", "oppStatus": "posted"},
    {"id": 202, "number": "FEMA-9", "title": "Hazard Mitigation Shelter Program",
     "agency": "FEMA", "openDate": "10/01/2026", "closeDate": "", "oppStatus": "posted"},
]}
DETAIL = {101: {"synopsis": {"awardCeiling": "50000", "awardFloor": "5,000",
                             "synopsisDesc": "<p>Funds TNR of feral cats.</p>",
                             "applicantTypes": [{"description": "Nonprofits"}]}},
          202: {"synopsis": {"synopsisDesc": "Storm shelters for people."}}}


def fake_post(url, payload):
    if url == grants_gov.SEARCH_URL:
        return SEARCH
    return DETAIL[payload["opportunityId"]]


def test_grants_gov_search_filters_and_maps():
    found = grants_gov.search(["spay neuter", "animal shelter"], "posted", TODAY, post=fake_post)
    assert [g["id"] for g in found] == ["grants-gov-101"]
    g = found[0]
    assert g["open_date"] == "2026-11-01" and g["close_date"] == "2027-01-15"
    assert (g["amount_min"], g["amount_max"]) == (5000, 50000)
    assert g["notes"] == "Funds TNR of feral cats."
    assert g["criteria"] == ["Nonprofits"]


def test_merge_keeps_first_seen_and_history():
    old = [{"id": "grants-gov-1", "title": "old", "first_seen": "2026-01-01"}]
    found = [{"id": "grants-gov-1", "title": "renamed", "first_seen": "2026-12-04"},
             {"id": "grants-gov-2", "title": "new", "first_seen": "2026-12-04"}]
    merged, new = grants_gov.merge_discovered(old, found)
    assert merged[0] == {"id": "grants-gov-1", "title": "renamed", "first_seen": "2026-01-01"}
    assert [g["id"] for g in new] == ["grants-gov-2"]


# ------------------------------------------------------------------ page watch

PAGE_V1 = """<html><header>menu</header><main><h1>Grant</h1>
<p>The application window is November 8-22, 2026.</p></main>
<footer>© 2026</footer><script>var x=1</script></html>"""
PAGE_V2 = PAGE_V1.replace("November 8-22, 2026", "March 1-15, 2027")


def test_page_watch_detects_change_and_extracts_dates():
    src = [{"id": "usa", "name": "USA", "url": "https://example.org"}]
    state, changed = page_watch.check(src, {}, TODAY, fetcher=lambda u: PAGE_V1)
    assert changed == []  # first sighting is a baseline, not an alert
    assert state["usa"]["dates_found"] == ["November 8-22, 2026"]

    state, changed = page_watch.check(src, state, TODAY, fetcher=lambda u: PAGE_V1)
    assert changed == []

    state, changed = page_watch.check(src, state, TODAY, fetcher=lambda u: PAGE_V2)
    assert changed == ["usa"]
    assert state["usa"]["last_changed"] == "2026-12-04"
    assert "March 1-15, 2027" in state["usa"]["highlights"][0]
    assert page_watch.recent_alerts(state, TODAY)[0]["id"] == "usa"


def test_page_watch_records_errors_without_crashing():
    def boom(url):
        raise ConnectionError("down")
    state, changed = page_watch.check(
        [{"id": "x", "name": "X", "url": "u"}], {}, TODAY, fetcher=boom)
    assert changed == [] and "down" in state["x"]["error"]
