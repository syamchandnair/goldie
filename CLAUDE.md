# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A tiny data-collection repo: a scraper (`fetch_gold.py`) that records the 24K/22K gold rates from https://www.pngjewellers.com/ into `gold_rates.csv`, run on a schedule by GitHub Actions, plus a static page (`index.html`) that charts that CSV and is meant to be hosted on GitHub Pages. There is no build system, test suite, linter config, or README.

## Commands

```bash
pip install requests beautifulsoup4   # the only dependencies (no requirements.txt)
python fetch_gold.py                  # scrape once; appends a row to gold_rates.csv and prints it
GOLDAPI_KEY=<key> python fetch_gold_api.py   # catch gold_api_rates.csv up to yesterday (at most 1 GoldAPI request; none if current)
```

To view the chart locally, serve the repo root (`python3 -m http.server`) and open `/index.html`; opening the file directly fails because browsers block `fetch` on `file://`. Run the scraper from the repo root — the CSV path is relative (`gold_rates.csv`). Running locally appends a real row to the tracked CSV; `git checkout gold_rates.csv` to discard it.

## Architecture

- `fetch_gold.py` — fetches the page, finds `div.metal-pricing-popup` (falls back to whole-page text if that class changes), and regex-matches `24K Gold ₹<n>` / `22K Gold ₹<n>`. If a regex misses, the value is written as the literal string `"N/A"` rather than failing, so a site layout change shows up as `N/A` rows, not a red workflow run. Timestamps are generated in IST (UTC+05:30) and formatted `YYYY-MM-DD HH:MM:SS IST`.
- `.github/workflows/gold-rates.yml` — cron at `30 5,10 * * *` UTC (11:00 and 16:00 IST) plus `workflow_dispatch`. It runs the scraper, then commits and pushes `gold_rates.csv` as `github-actions[bot]` with the message "Update gold rates" (skipped if there's no diff). The git history is mostly these bot commits.
- `gold_rates.csv` — append-only log with header `Date,24ct,22ct`; prices are integers in ₹ (commas stripped).
- `fetch_gold_api.py` + `.github/workflows/gold-api-rates.yml` — keep `gold_api_rates.csv` current. Cron `17 3,21 * * *` UTC plus `workflow_dispatch`; the key is the `GOLDAPI_KEY` Actions secret (the run fails if it is unset). Each run makes **at most one** `GET /api/history/XAU/INR` request and none when the CSV already ends yesterday (UTC), so it stays ≤2 requests/day against the free plan's 150/month (shared with every REST call; never retry on errors, HTTP 403 means quota exhausted). It re-requests from the last stored date through yesterday (max 90 days), which fills gaps and replaces a provisional last row, then the workflow commits as `github-actions[bot]` ("Update spot gold rates", pull --rebase + retry because the PNG workflow also pushes to `main`). The API has no value for today, and weekends repeat Friday's value.
- `gold_api_rates.csv` — daily international spot gold from GoldAPI.io (starts 2025-11-29), header `Date,24ct,22ct,XAU_INR_per_oz`, date-only `YYYY-MM-DD` rows. `XAU_INR_per_oz` is the API price per troy ounce; `24ct` = that ÷ 31.1034768 (₹/gram) and `22ct` = `24ct` × 22/24. It is spot, so it sits ~15–20% below PNG's retail rates (no duty/GST/premiums) and must not be mixed into `gold_rates.csv`.
- `index.html` — single self-contained file (inline CSS/JS, Plotly "basic" bundle from the cdn.plot.ly CDN, no build step) with one tab per entry in the `SOURCES` array (PNG Jewellers → `gold_rates.csv`, Spot (GoldAPI) → `gold_api_rates.csv`); `#png` / `#spot` in the URL select a tab. Each tab is a `createView` instance that loads its CSV and draws its chart only the first time it is shown (Plotly can't size a hidden container). For each CSV it tries `https://raw.githubusercontent.com/syamchandnair/goldie/main/<file>` first (always current, but only reachable from a browser if the repo is public) and falls back to the relative path. The PNG tab's default view is the 5 days before the *latest data point* (the spot tab defaults to the last 12 months, with an All button); period buttons are custom (not Plotly's rangeselector) so ranges are deterministic, and the y-axis is refit to the visible window on every range change (see `onRelayout`). Lines use Plotly's `spline` shape, which can overshoot slightly between points; the markers are the real values.

## Things to know

- CSV schema/format is shared between the scraper, existing history and `index.html`'s parser; keep column order and the timestamp format stable if editing any of them. The page strips the ` IST` suffix (date-only rows get `00:00:00`) and treats the rest as a plain wall-clock time (no timezone conversion), and treats `N/A` values as gaps in the line.
- Rows from 2026-01-01 through 2026-11-20 were backfilled with midnight timestamps (`00:00:00 IST`); live scraper rows (from 2026-11-21) carry real run times.
- Because the bot pushes to the default branch, pull/rebase before pushing local changes to avoid conflicts on `gold_rates.csv`.
