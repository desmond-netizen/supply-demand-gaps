# Supply and demand gaps

Find US towns where people need a local service and few companies offer it.

Pick a state. For 49 trades, the tool counts the companies listed within 30 miles of each main city. It ranks the thin markets by how often each trade turned out to be a real gap when we checked it, and gives you a shortlist to check. It's free and needs no account or API key.

You can use it to pick where to start a service business, where to expand one, or where to build a small website that sends calls to a local company (often called "rank and rent").

## Quick start

You need Python 3.9 or newer.

```bash
git clone https://github.com/desmond-netizen/supply-demand-gaps.git
cd supply-demand-gaps
python3 -m pip install -r requirements.txt
python3 gapfinder.py scan MS
```

Change `MS` to any two-letter state code. The first scan of a state downloads its business listings, which takes a few minutes. After that it takes seconds.

If pip says the environment is "externally managed", run `python3 -m venv .venv && source .venv/bin/activate` first.

Your shortlist is saved as `results/MS.csv`. Open it in Excel or Google Sheets.

## Check every lead

**The shortlist is a list of leads, not proven gaps.** Business listings miss a lot of companies. Names are matched in English only, so towns with many Spanish-named companies can look emptier than they are. When we ran a bigger version of this method, about 3 in 4 of the first candidates failed once we checked live Google results. In larger, busier markets, 97% failed. As a rough guide, expect 1 or 2 real gaps in every 10 leads, and more near the top.

For each lead, open its `google` and `maps` links. Search at least three different ways, such as "well drilling", "well pump repair" and "water well company". Then fill in four columns:

| Column | What to enter |
|---|---|
| `real_companies` | How many real companies do this work within about 20 miles |
| `lead_sites` | How many sites target this town but have no real local company behind them |
| `nearby_trade_does_it` | `yes` if another trade already covers it, such as plumbers doing sewer repair |
| `company_to_call` | `yes` if there's a local company that could take the work |

Save it as a CSV, then run:

```bash
python3 gapfinder.py grade results/MS.csv
```

Each lead is marked `keep` or `reject`, with the reason. A lead is rejected if any of these is true:

- **Too many companies:** 6 or more for under 300,000 people, 10 or more for up to 1 million, or 15 or more above that.
- **Too many lead sites:** 2 or more already target the town.
- **Another trade covers it.**
- **There's no local company to call.** If you plan to do the work yourself, enter `yes` here.

### Let an AI assistant help

Paste this into an assistant that can search the web, then spot-check its answers:

> Try to prove this is NOT a gap: [trade] in [city, state]. Run at least three different searches. List every real company within 20 miles that does this work, with a link for each. List any lead-generation sites targeting the city. Say whether a neighbouring trade already does this job. Don't count directories, and say so if you can't confirm something.

## Add search demand

Few companies only matters if people are looking. To add demand:

1. Look up US monthly searches for a trade in a keyword tool. Google Keyword Planner is free with a Google Ads account, though it may only show a range.
2. Put the number next to the trade in `data/searches.csv`.
3. Run the scan again.

Trades with a number get an estimate for each town: the US number times the town's share of the population. It can easily be off by 3 times in either direction. Towns under about 20 searches a month move to the bottom, because they're probably too small to pay.

More searches won't move a lead up. When we sorted our checked markets by estimated searches, none of the top 25 were real gaps.

- **Watch for curiosity searches.** People search "private investigator" for many reasons. If the plain name gets more than 10 times the "near me" searches, use a smaller number.
- **Keep your hopes realistic.** Many real gaps are tiny. At 100 searches a month, a site ranked first might bring in about one lead a month.

## Before you spend money

1. Call two or three local companies. Ask if they want more work and what they'd pay for a lead.
2. Get a yes before you buy a domain or build a site.
3. Check the state's licence rules, and any rules on selling leads, for that trade.
4. If you build a lead site, say clearly that it's a referral service. Don't pretend to be a local contractor.

## Options

```bash
python3 gapfinder.py scan OH --trade "chimney sweep"   # one trade
python3 gapfinder.py scan TX --top 100 --per-trade 5   # a longer list
python3 gapfinder.py scan TX --max-people 5000000      # include big metros
python3 gapfinder.py scan MS --out results/MS-2.csv    # keep your first file
python3 gapfinder.py scan MS --refresh                 # download fresh listings
```

To add a trade, copy an entry in `data/trades.json` and change its words. `name_has` and `name_must_not_have` are search patterns matched against lowercase business names with punctuation removed. Set `times_checked` and `times_real` to 0 for a new trade, then raise them as you check leads. That's what the ranking learns from.

## How it works

- **Companies:** open US business listings from Overture Maps, matched by category or name and counted once per phone number.
- **Trade record:** we checked 522 markets for these 49 trades using AI web searches, and 84 held up as real gaps. Mobile home repair held up in 8 of 10 checks; chimney sweeps in 0 of 24. Trades with few checks are pulled toward 1 in 10.
- **Ranking:** the trade record, with a boost for towns that have 1 to 3 companies listed. Towns with 9 or more are left out. Zero isn't best, because it often means the listings missed someone.
- **Variety:** each extra town for the same trade counts a bit less, up to three towns per trade.
- **Towns:** main cities with 40,000 to 1 million people within 20 miles. Suburbs near a bigger city are skipped. So are big metros, because they're usually well served; use `--max-people` to include them.

### Does the ranking work?

The first version put the biggest shortages first. That was worse than picking at random, so we replaced it. Both versions, tested on the same 255 checked markets, 49 of them real gaps:

| Order | Real gaps in the top 25 | In the top 50 | In the top 100 |
|---|---|---|---|
| Random | 5 | 10 | 19 |
| First version | 1 | 5 | 13 |
| Now | 12 | 21 | 33 |

This tests the trade record and company count, before the variety step. For each market, the trade record left out every check from the same TV market area. Expect lower results in practice: the markets we checked had already been picked as promising, the cut-offs were chosen on the same data, and nobody phoned the companies.

## Credits

- Business listings: [Overture Maps Foundation](https://overturemaps.org), downloaded when you run a scan. See its [attribution and licence page](https://docs.overturemaps.org/attribution/).
- Population: US Census Bureau.
- The idea of pairing thin local markets with small lead sites was inspired by Chris Koerner's talks on rank and rent. This project isn't affiliated with Chris Koerner.

Code is under the [MIT License](LICENSE). No promises about results: this is a research tool, not business or legal advice.
