"""Experiment 1: can I pull one season of MLB standings and compute expected wins?

Throwaway script: no error handling, no caching, everything hard-coded.
"""
import requests
import pandas as pd

url = "https://statsapi.mlb.com/api/v1/standings"
r = requests.get(url, params={"leagueId": "103,104", "season": 2023})
data = r.json()

rows = []
for division in data["records"]:
    for t in division["teamRecords"]:
        rows.append(
            {
                "team": t["team"]["name"],
                "wins": t["wins"],
                "losses": t["losses"],
                "rs": t["runsScored"],
                "ra": t["runsAllowed"],
            }
        )
df = pd.DataFrame(rows)

# Pythagorean expectation: win% ~ RS^x / (RS^x + RA^x), x ~ 1.83
x = 1.83
df["pyth_pct"] = df.rs**x / (df.rs**x + df.ra**x)
df["expected_wins"] = df.pyth_pct * (df.wins + df.losses)
df["luck"] = df.wins - df.expected_wins
print(df.sort_values("luck").round(1))
