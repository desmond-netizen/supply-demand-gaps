#!/usr/bin/env python3
"""Find places where people need a local service and few companies offer it.

  python3 gapfinder.py scan MS          make a shortlist for one state
  python3 gapfinder.py grade FILE.csv   mark it keep or reject after you check it
"""
import argparse
import csv
import json
import math
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MILES = 20
US_PEOPLE = 341_800_000
BUCKET = "overturemaps-us-west-2"
ANSWERS = ["real_companies", "lead_sites", "nearby_trade_does_it", "company_to_call"]
COLUMNS = ["rank", "trade", "city", "state", "people_20mi", "listed_companies",
           "normal_for_this_size", "est_searches_month", "names_listed", "google", "maps",
           *ANSWERS, "verdict", "why"]


def miles_between(lat1, lon1, lat2, lon2):
    a, b, c, d = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 3959 * 2 * math.asin(math.sqrt(h))


def read_csv(path):
    # Excel on Windows can save as cp1252 instead of UTF-8.
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    return list(csv.DictReader(text.splitlines()))


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_cities(state, max_people):
    rows = [r for r in read_csv(HERE / "data/cities.csv")
            if r["state"] == state and r["main_city"] == "yes" and 40_000 <= int(r["people_20mi"]) <= max_people]
    for r in rows:
        r["lat"], r["lon"], r["people_20mi"] = float(r["lat"]), float(r["lon"]), int(r["people_20mi"])
    return rows


def load_searches():
    out = {}
    for r in read_csv(HERE / "data/searches.csv"):
        value = (r["us_searches_per_month"] or "").replace(",", "").strip()
        if value:
            out[r["trade"]] = float(value)
    return out


def newest_release():
    url = f"https://{BUCKET}.s3.us-west-2.amazonaws.com/?list-type=2&prefix=release/&delimiter=/"
    with urllib.request.urlopen(url, timeout=60) as r:
        found = re.findall(r"release/(\d{4}-\d\d-\d\d\.\d+)/", r.read().decode())
    if not found:
        sys.exit("Could not find an Overture Maps release. Try again later.")
    return max(found)


def download(con, state, cities, path):
    """Save every open business in and just around the state."""
    release = newest_release()
    pad = 0.5  # degrees, a bit more than 20 miles, so border cities see across the line
    west, east = min(c["lon"] for c in cities) - pad, max(c["lon"] for c in cities) + pad
    south, north = min(c["lat"] for c in cities) - pad, max(c["lat"] for c in cities) + pad
    print(f"Downloading {state} businesses from Overture Maps {release}. This takes a few minutes, once per state.")
    con.sql("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2'; SET http_timeout=120000")
    part = path.with_suffix(".part")
    con.sql(f"""COPY (
        SELECT names.primary AS name,
               regexp_replace(lower(coalesce(names.primary, '')), '[^a-z0-9& ]', '', 'g') AS nm,
               taxonomy.primary AS cat,
               right(regexp_replace(coalesce(phones[1], ''), '[^0-9]', '', 'g'), 10) AS phone,
               (bbox.ymin + bbox.ymax) / 2 AS lat, (bbox.xmin + bbox.xmax) / 2 AS lon
        FROM read_parquet('s3://{BUCKET}/release/{release}/theme=places/type=place/*')
        WHERE bbox.xmin BETWEEN {west} AND {east} AND bbox.ymin BETWEEN {south} AND {north}
          AND addresses[1].country = 'US' AND confidence >= 0.4
          AND coalesce(operating_status, 'open') NOT ILIKE '%closed%'
    ) TO '{str(part).replace("'", "''")}' (FORMAT parquet, COMPRESSION zstd)""")
    part.replace(path)


def companies_for(con, trade):
    """Open businesses that match one trade, counted once per phone number."""
    sql = "(regexp_matches(nm, $has)" + (" OR list_contains($cats, cat))" if trade["categories"] else ")")
    args = {"has": trade["name_has"]}
    if trade["categories"]:
        args["cats"] = trade["categories"]
    if trade["name_must_not_have"]:
        sql += " AND NOT regexp_matches(nm, $no)"
        args["no"] = trade["name_must_not_have"]
    return con.execute(f"""SELECT any_value(name), avg(lat), avg(lon) FROM places
        WHERE {sql} GROUP BY coalesce(nullif(phone, ''), nm)""", args).fetchall()


def find_gaps(cities, trades, searches, companies):
    """companies: trade name -> [(name, lat, lon)]. Returns thin markets, best first."""
    gaps = []
    for t in trades:
        for c in cities:
            near = [n for n, lat, lon in companies[t["trade"]]
                    if abs(lat - c["lat"]) < 0.4 and miles_between(c["lat"], c["lon"], lat, lon) <= MILES]
            normal = t["us_companies_per_100k_people"] * c["people_20mi"] / 100_000
            if normal < 1 or len(near) > normal / 2:
                continue
            national = searches.get(t["trade"])
            est = national * c["people_20mi"] / US_PEOPLE if national is not None else None
            missing = 1 - len(near) / normal
            gaps.append({
                "trade": t["trade"], "city": c["city"], "state": c["state"],
                "people_20mi": c["people_20mi"], "listed_companies": len(near),
                "normal_for_this_size": round(normal, 1),
                "est_searches_month": "" if est is None else round(est),
                "names_listed": "; ".join(sorted(near)[:8]),
                "score": (0, normal - len(near)) if est is None else (1, est * missing)})
    return sorted(gaps, key=lambda g: g["score"], reverse=True)


def shortlist(gaps, top, per_trade):
    out, used = [], {}
    for g in gaps:
        if len(out) == top:
            break
        if used.get(g["trade"], 0) == per_trade:
            continue
        used[g["trade"]] = used.get(g["trade"], 0) + 1
        q = urllib.parse.quote_plus(f"{g['trade']} {g['city']} {g['state']}")
        row = {**g, "rank": len(out) + 1, "google": f"https://www.google.com/search?q={q}",
               "maps": f"https://www.google.com/maps/search/?api=1&query={q}"}
        if row["names_listed"][:1] in "=+-@" and row["names_listed"]:
            row["names_listed"] = "'" + row["names_listed"]  # stop spreadsheets running it as a formula
        out.append(row)
    return out


def verdict(row):
    """The keep or reject rules. Returns (verdict, why)."""
    said = {k: (row.get(k) or "").strip().lower() for k in ANSWERS}
    if not all(said.values()):
        return "not checked", "fill in: " + ", ".join(k for k in ANSWERS if not said[k])
    try:
        real, sites = int(said["real_companies"]), int(said["lead_sites"])
        people = int(row["people_20mi"].replace(",", ""))
    except ValueError:
        return "not checked", "real_companies and lead_sites must be whole numbers"
    for k in ANSWERS[2:]:
        if said[k] not in ("yes", "y", "no", "n"):
            return "not checked", f"{k} must be yes or no"
    limit = 6 if people < 300_000 else 10 if people <= 1_000_000 else 15
    if real >= limit:
        return "reject", f"{real} real companies; the limit here is {limit - 1}"
    if sites >= 2:
        return "reject", f"{sites} lead sites already there"
    if said["nearby_trade_does_it"][0] == "y":
        return "reject", "a nearby trade already covers it"
    if said["company_to_call"][0] == "n":
        return "reject", "nobody local to rent the calls to"
    return "keep", "passed every check"


def scan(args):
    state = args.state.upper()
    everywhere = load_cities(state, math.inf)
    if not everywhere:
        sys.exit(f"No cities found for '{args.state}'. Use a two-letter state code such as MS or OH.")
    cities = [c for c in everywhere if c["people_20mi"] <= args.max_people]
    if not cities:
        sys.exit(f"Every market in {state} is bigger than {args.max_people:,} people. Raise --max-people.")
    trades = json.loads((HERE / "data/trades.json").read_text(encoding="utf-8"))
    if args.trade:
        trades = [t for t in trades if t["trade"] == args.trade.lower()]
        if not trades:
            sys.exit(f"'{args.trade}' is not in data/trades.json. Check the spelling or add it.")
    out = Path(args.out) if args.out else HERE / "results" / f"{state}.csv"
    if out.exists() and not args.replace and any((r.get(k) or "").strip() for r in read_csv(out) for k in ANSWERS):
        sys.exit(f"{out} already has your answers in it. Use --out for a new file, or --replace to start over.")
    try:
        import duckdb
    except ImportError:
        sys.exit("DuckDB is missing. Run: python3 -m pip install -r requirements.txt")
    con = duckdb.connect()
    saved = HERE / "downloads" / f"{state}.parquet"
    saved.parent.mkdir(exist_ok=True)
    if args.refresh or not saved.exists():
        download(con, state, everywhere, saved)
    con.execute("CREATE TABLE places AS SELECT * FROM read_parquet(?)", [str(saved)])
    print(f"Checking {len(trades)} trades in {len(cities)} markets...")
    gaps = find_gaps(cities, trades, load_searches(), {t["trade"]: companies_for(con, t) for t in trades})
    rows = shortlist(gaps, args.top, args.per_trade)
    if not rows:
        sys.exit("No thin markets found. Try another state or trade.")
    out.parent.mkdir(parents=True, exist_ok=True)
    write_csv(out, rows)
    print(f"\n{'#':>3}  {'trade':<32}{'city':<22}{'people':>10}{'listed':>8}{'normal':>8}")
    for r in rows[:15]:
        print(f"{r['rank']:>3}  {r['trade']:<32}{r['city']:<22}{r['people_20mi']:>10,}"
              f"{r['listed_companies']:>8}{r['normal_for_this_size']:>8}")
    print(f"\n{len(rows)} leads saved to {out}\nThese are leads, not proven gaps. Check each one, then run: "
          f'python3 gapfinder.py grade "{out}"')


def grade(args):
    rows = read_csv(args.file)
    if not rows or not {"people_20mi", *ANSWERS} <= set(rows[0]):
        sys.exit("That file is not a shortlist made by the scan command.")
    count = {}
    for r in rows:
        r["verdict"], r["why"] = verdict(r)
        count[r["verdict"]] = count.get(r["verdict"], 0) + 1
        if r["verdict"] != "not checked":
            print(f"{r['verdict']:<8}{r['trade']}, {r['city']} {r['state']}: {r['why']}")
    write_csv(args.file, rows)
    print("\n" + ", ".join(f"{n} {v}" for v, n in sorted(count.items())))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("scan", help="make a shortlist for one state")
    s.add_argument("state", help="two-letter state code")
    s.add_argument("--trade", help="check only this trade")
    s.add_argument("--top", type=int, default=50, help="how many leads to keep (default 50)")
    s.add_argument("--per-trade", type=int, default=3, help="most leads per trade (default 3)")
    s.add_argument("--max-people", type=int, default=1_000_000,
                   help="skip markets with more people than this within 20 miles (default 1000000)")
    s.add_argument("--out", help="where to save the shortlist")
    s.add_argument("--replace", action="store_true", help="overwrite a shortlist you already filled in")
    s.add_argument("--refresh", action="store_true", help="download the business listings again")
    s.set_defaults(run=scan)
    g = sub.add_parser("grade", help="mark a filled-in shortlist keep or reject")
    g.add_argument("file")
    g.set_defaults(run=grade)
    args = p.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
