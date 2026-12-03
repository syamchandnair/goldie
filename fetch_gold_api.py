"""Keep gold_api_rates.csv up to date from GoldAPI.io (international spot gold, in INR).

Makes at most ONE API request per run, and none when the CSV is already current, so two
scheduled runs a day stay well inside the free plan (150 requests/month, shared by all REST calls).
Requests are never retried: errors, including an exhausted quota (HTTP 403), fail the run.
"""
import csv
import os
import sys
from datetime import date, datetime, timedelta, timezone

import requests

CSV_PATH = "gold_api_rates.csv"
HEADER = ["Date", "24ct", "22ct", "XAU_INR_per_oz"]
API_URL = "https://www.goldapi.io/api/history/XAU/INR"
OZ_GRAMS = 31.1034768   # grams per troy ounce
MAX_DAYS = 90           # the history endpoint's limit per request


def read_rows(path):
    """Return {date: [24ct, 22ct, oz_price]} (strings, as stored)."""
    with open(path, newline="") as f:
        reader = csv.reader(f)
        next(reader)  # header
        return {r[0]: r[1:] for r in reader if r}


def write_rows(path, rows):
    with open(path, "w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(HEADER)
        for d in sorted(rows):
            writer.writerow([d] + rows[d])


def plan_range(rows, today):
    """Dates to request as (start, end), or None if the CSV is already up to date.

    `end` is yesterday (UTC): the API does not have today's price yet. `start` is the last
    stored date, re-fetched so a provisional last row gets replaced by the API's own value.
    """
    last = date.fromisoformat(max(rows))
    end = today - timedelta(days=1)
    if last >= end:
        return None
    return last, min(end, last + timedelta(days=MAX_DAYS - 1))


def fetch_prices(start, end, key):
    """One GoldAPI history request -> [(date_str, inr_per_troy_oz), ...]."""
    resp = requests.get(
        API_URL,
        params={"from": start.isoformat(), "to": end.isoformat()},
        headers={"x-access-token": key, "Accept": "application/json"},
        timeout=30,
    )
    if resp.status_code != 200:
        sys.exit(f"GoldAPI returned HTTP {resp.status_code}: {resp.text[:200]}")
    body = resp.json()
    if body.get("metal") != "XAU" or body.get("currency") != "INR":
        sys.exit(f"Unexpected GoldAPI response (metal={body.get('metal')}, currency={body.get('currency')})")
    prices = []
    for p in body.get("prices", []):
        price = float(p["price"])
        if price <= 0:
            sys.exit(f"Bad price for {p.get('date')}: {p.get('price')}")
        prices.append((p["date"], price))
    return prices


def to_row(oz_price):
    g24 = oz_price / OZ_GRAMS
    return [f"{g24:.2f}", f"{g24 * 22 / 24:.2f}", f"{oz_price:.2f}"]


def update(path, today, fetch=fetch_prices, key=None):
    """Bring the CSV up to date. Returns the number of dates added or changed."""
    rows = read_rows(path)
    window = plan_range(rows, today)
    if window is None:
        print(f"Up to date (last row {max(rows)}); no API request made.")
        return 0
    start, end = window
    prices = fetch(start, end, key)
    changed = 0
    for d, oz in prices:
        row = to_row(oz)
        if rows.get(d) != row:
            rows[d] = row
            changed += 1
    if changed:
        write_rows(path, rows)
    print(f"Requested {start}..{end}: {len(prices)} prices returned, {changed} added or changed.")
    return changed


if __name__ == "__main__":
    api_key = os.environ.get("GOLDAPI_KEY")
    if not api_key:
        sys.exit("GOLDAPI_KEY is not set")
    update(CSV_PATH, datetime.now(timezone.utc).date(), key=api_key)
