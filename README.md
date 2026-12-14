# MLB Pythagorean Luck Pipeline

**Author:** [YOUR NAME] · **Course:** IST 356 Final Project

This project is a data pipeline that answers one question for baseball fans and fantasy/analytics enthusiasts: *how well do runs scored and runs allowed predict a team's wins, and which franchises consistently won more (or fewer) games than their run totals suggest?* It downloads eleven MLB regular seasons (2015-2025) of standings and team metadata from the public MLB Stats API, cleans and validates them, computes each team's Pythagorean expected wins, merges in league/division data, summarizes "luck" (actual minus expected wins) per team and per season, writes the results to CSV, and feeds a Streamlit dashboard with Plotly charts.

## Pipeline at a glance

```
MLB Stats API ─► acquire.py ─► transform.py ─► save.py ─► output/*.csv ─► dashboard/app.py
 (standings,     (requests,     (pandas: clean,  (atomic    team_seasons, team_summary,   (Streamlit,
  teams)          retry, cache)  merge, groupby,   writes)    season_summary, run_info      Plotly)
                                 melt/pivot)
```

## Install and run

Requires Python 3.10+ and internet access (the API needs no key).

```bash
git clone <this-repo-url> && cd mlb-pythag-pipeline
python3 -m venv .venv && source .venv/bin/activate    # Mac/Linux. Windows: python -m venv .venv, then .venv\Scripts\activate
pip install -r requirements.txt

python run_pipeline.py          # 1. run the pipeline (first run downloads ~12 API responses, then cached in .cache/)
streamlit run dashboard/app.py  # 2. open the dashboard
python -m pytest                # 3. run the tests (no network needed)
```

Options: `--start 2015 --end 2025 --out output --refresh` (`--refresh` ignores the cache).
Exit codes: `0` success, `1` total failure, `2` partial success (some seasons failed; see `output/run_info.json`).

## Data source

| Source | What | How it is obtained |
|---|---|---|
| [MLB Stats API](https://statsapi.mlb.com) (`/api/v1/standings`, `/api/v1/teams`) | Wins, losses, runs scored and allowed per team per season; team league/division | `requests` calls in `acquire.py`; public, no API key |

## The method

Pythagorean expectation estimates a team's winning percentage as `RS^x / (RS^x + RA^x)` with `x = 1.83` (runs scored, runs allowed). A team's **luck** is actual wins minus expected wins. The 2020 season (60 games) is flagged and excluded from franchise rankings because wins-based luck scales with games played.

## Project layout

```
run_pipeline.py   launcher (works on any OS)
src/pythag/       config.py · acquire.py · transform.py · save.py · pipeline.py
dashboard/        app.py (Streamlit)
tests/            unit tests + end-to-end test using a fake API session
experiments/      early throwaway attempts kept on purpose
```

## How the code evolved

`git log --oneline` shows the path: two throwaway experiments (`experiments/`) → acquisition module (retries, cache, defensive parsing) → transform module → CLI pipeline with exit codes and end-to-end tests → dashboard. `experiments/02_many_seasons.py` lists the problems the redesign fixed (keying on team name instead of id, the shortened 2020 season, no error handling or caching).

## Known limitations

- Pythagorean "luck" is a statistical estimate, not proof of luck: bullpen quality, run timing and in-season trades also explain gaps.
- Only team-level standings are used; no player or game-level data.
- Franchise metadata comes from the latest season; ids are stable across renames, but relocated/defunct teams would fall back to their season-time names.
- The dashboard has no automated tests.

## AI use statement

> **Edit this section so it is true for you.** The course requires an honest account of which tools you used and what you used them for.

- **Tool:** Claude (Anthropic), via claude.ai.
- **Used for:** [e.g. drafting the initial versions of `acquire.py`, `transform.py`, the tests, the Streamlit dashboard and this README].
- **What I did myself:** [e.g. chose the topic, ran the pipeline against the live API, checked the output against known standings, reviewed and ran the tests].
- **Corrections to AI output:** [describe at least one real case where the AI's output was wrong or incomplete and how you found and fixed it].
