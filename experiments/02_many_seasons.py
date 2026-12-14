"""Experiment 2: loop over seasons and stack them.

Known problems with this approach (the redesign in src/pythag/ addresses each):
  * Keying teams by *name* breaks when a franchise renames (Cleveland Indians ->
    Guardians in 2022): the same team shows up as two. Use the numeric team id.
  * 2020 was a 60-game season, so raw win totals are not comparable. Need a games column
    and a short-season flag.
  * One failed request crashes the whole loop; every re-run re-downloads everything.
  * Dict indexing (t["runsScored"]) raises a bare KeyError if the API shape ever changes.
"""
import requests
import pandas as pd

frames = []
for season in range(2015, 2026):
    r = requests.get(
        "https://statsapi.mlb.com/api/v1/standings",
        params={"leagueId": "103,104", "season": season},
    )
    for division in r.json()["records"]:
        for t in division["teamRecords"]:
            frames.append(
                {
                    "season": season,
                    "team": t["team"]["name"],  # <- the rename problem
                    "wins": t["wins"],
                    "losses": t["losses"],
                    "rs": t["runsScored"],
                    "ra": t["runsAllowed"],
                }
            )

df = pd.DataFrame(frames)
df["pyth_pct"] = df.rs**1.83 / (df.rs**1.83 + df.ra**1.83)
df["luck"] = df.wins - df.pyth_pct * (df.wins + df.losses)
print(df.groupby("team")["luck"].mean().sort_values())
