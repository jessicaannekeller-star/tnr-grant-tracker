# NAWS Grant Tracker

A free, self-updating website that tracks grants **NAWS Humane Society** (Mokena, Will County, Illinois) can apply for: what's open now, what opens next, what's year-round, and past cycles, with a month-by-month calendar of openings and deadlines. Each grant says why it fits NAWS and what to check first.

**Live site:** `https://<your-username>.github.io/tnr-grant-tracker/`

## What it does

- **Updates itself every morning.** A scheduled GitHub Actions job runs the Python pipeline, recalculates every grant's status, and republishes the site.
- **Finds federal grants automatically.** It queries the public Grants.gov API for spay/neuter, feral cat, and companion-animal funding and filters out unrelated hits.
- **Watches funder websites.** Most private funders (Petco Love, PetSmart Charities, state agriculture departments) have no API. The pipeline fingerprints each funder page's visible text and flags it when the text changes. It also pulls out any sentences that mention deadlines.
- **Opens a review issue** on GitHub for each new federal grant or changed funder page, so a person can confirm the details before they go on the site.
- **Keeps history.** Closed cycles stay in the archive, so you can see when a funder usually opens its window. Upcoming windows projected from past cycles are labeled "Estimated."
- **Grant calendar:** a month view of opening days, deadlines and other key dates (like full-application due dates), with a list for phones and one-click subscribe in Google Calendar, Outlook or Apple Calendar.
- **Easy to use:** every available grant listed by default, grouped into open now, opening soon, apply anytime and not yet announced, with past grants on their own tab; optional filters by what the grant pays for and award size; links you can share for any filtered view or grant; a calendar file for each grant; and a calendar feed (`grants.ics`) of all deadlines you can subscribe to.
- **Anyone can contribute:** the "Suggest a grant" link opens a structured GitHub issue form.

## How it works

```mermaid
flowchart LR
    A[GitHub Actions<br/>daily cron] --> B[Grants.gov API<br/>collector]
    A --> C[Funder page<br/>watcher]
    B --> D[(data/discovered.json)]
    C --> E[(data/page_watch.json)]
    F[(data/grants.yaml<br/>human-verified)] --> G[Status engine<br/>+ validation]
    D --> G
    E --> G
    G --> H[site/data/grants.json<br/>site/grants.ics]
    H --> I[GitHub Pages]
    B -. new grant .-> J[GitHub issue]
    C -. page changed .-> J
```

| Part | File | What it shows about the code |
|---|---|---|
| Status engine | `tnr_grants/status.py` | Pure functions, date logic, fully unit-tested |
| Grants.gov collector | `tnr_grants/collectors/grants_gov.py` | REST API client, relevance filtering, merging without losing history |
| Page watcher | `tnr_grants/collectors/page_watch.py` | HTML parsing (BeautifulSoup), change detection by hash, regex date extraction |
| Build | `tnr_grants/build.py` | Data validation, JSON output, RFC 5545 calendar generation |
| Automation | `.github/workflows/daily.yml` | CI/CD: tests, scheduled jobs, committing data, Pages deployment |
| Front end | `site/` | Vanilla JavaScript, accessible markup, responsive CSS, no build step |
| Tests | `tests/` | 20 pytest tests with network calls faked, so they run offline |

## Set it up on GitHub

1. Create a new **public** repository named `tnr-grant-tracker` and upload these files (or `git push` them).
2. In the repository, go to **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Go to **Settings → Actions → General → Workflow permissions** and choose **Read and write permissions**.
4. Open the **Actions** tab, select **Daily grant update**, and click **Run workflow**. In a minute or two the site is live at `https://<your-username>.github.io/tnr-grant-tracker/`.

After that it runs every morning on its own. The first run records each funder page as a baseline; change alerts start on the second day.

## Run it on your computer

```bash
pip install -r requirements.txt
python -m pytest                    # run the tests
python -m tnr_grants update         # check Grants.gov and funder pages (needs internet)
python -m tnr_grants build          # rebuild site/data/grants.json and site/grants.ics
cd site && python -m http.server    # open http://localhost:8000
```

`python -m tnr_grants build --today 2027-02-01` shows how the site would look on another date.

## Add or update a grant

Edit `data/grants.yaml`. Each entry is one application cycle; when a funder opens a new cycle, add a new entry and keep the old one for the archive. The build checks for missing fields, duplicate IDs, and close dates that come before open dates, and fails with a clear message if it finds one.

```yaml
- id: example-foundation-2027
  title: Community Cat Spay/Neuter Grant
  funder: Example Foundation
  url: https://example.org/grants
  region: National            # or a state name
  open_date: 2027-02-01
  close_date: 2027-03-15
  amount_min: 2000
  amount_max: 10000
  eligible: [nonprofit, municipal]
  tnr_fit: direct             # direct | eligible | partial
  criteria:
    - 501(c)(3) with an active TNR program
  verified: 2027-01-20
```

To watch another funder's page, add it under `watch:` in `data/sources.yaml`.

## Notes on the data

Grant details were checked against funder pages on December 4, 2026. Funders change their programs often, so always confirm on the funder's page before you apply. Dates marked "Estimated" are projections, not announcements.

## Ideas for next versions

- A map of state and local programs (GeoJSON + Leaflet), filtered by where your group works
- Email or text alerts when a watched page changes
- Pulling local community-foundation grants for specific counties

---

Built by Jessica Keller · [LinkedIn](https://www.linkedin.com/in/jessica-keller24)
