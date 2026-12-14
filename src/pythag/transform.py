"""Clean, enrich, merge, summarize and reshape standings data.

Every function takes and returns a DataFrame and never mutates its input,
so each step is independently testable.
"""
from __future__ import annotations

import pandas as pd

from . import config

NUMERIC = ["season", "team_id", "wins", "losses", "runs_scored", "runs_allowed"]


def clean_standings(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Coerce types, drop missing/duplicate/impossible rows, add games played.

    Returns the cleaned frame and a dict counting what was dropped (a data-quality log).
    """
    df = raw.copy()
    report: dict[str, int] = {"rows_in": len(df)}

    for col in NUMERIC:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    before = len(df)
    df = df.dropna(subset=NUMERIC)
    report["dropped_missing"] = before - len(df)

    before = len(df)
    df = df.drop_duplicates(subset=["team_id", "season"])
    report["dropped_duplicates"] = before - len(df)

    # Impossible rows: no games played, negative counts, or zero runs (breaks the formula).
    bad = (
        (df["wins"] < 0) | (df["losses"] < 0) | (df["wins"] + df["losses"] <= 0)
        | (df["runs_scored"] <= 0) | (df["runs_allowed"] <= 0)
    )
    report["dropped_invalid"] = int(bad.sum())
    df = df[~bad].copy()

    df[NUMERIC] = df[NUMERIC].astype(int)
    df["games"] = df["wins"] + df["losses"]
    report["rows_out"] = len(df)
    return df.reset_index(drop=True), report


def add_pythag(df: pd.DataFrame, exponent: float = config.PYTHAG_EXPONENT) -> pd.DataFrame:
    """Pythagorean expectation: win% ~ RS^x / (RS^x + RA^x).

    `luck` is actual wins minus expected wins: positive = won more than the runs suggest.
    """
    out = df.copy()
    rs = out["runs_scored"] ** exponent
    ra = out["runs_allowed"] ** exponent
    out["pyth_pct"] = rs / (rs + ra)
    out["actual_pct"] = out["wins"] / out["games"]
    out["expected_wins"] = out["pyth_pct"] * out["games"]
    out["luck"] = out["wins"] - out["expected_wins"]
    return out


def add_flags(df: pd.DataFrame) -> pd.DataFrame:
    """Row-level flags. Short seasons (2020: 60 games) are marked so they can be excluded
    from like-for-like comparisons, because luck in wins scales with games played."""
    out = df.copy()
    out["short_season"] = out["games"] < config.SHORT_SEASON_GAMES
    out["overperformer"] = out["luck"] >= config.OVER_THRESHOLD_WINS
    out["underperformer"] = out["luck"] <= -config.OVER_THRESHOLD_WINS
    return out


def merge_team_meta(df: pd.DataFrame, teams: pd.DataFrame) -> pd.DataFrame:
    """Join league/division/current name on team_id. Left merge keeps every standings row;
    validate='m:1' stops duplicate metadata rows from silently multiplying results.
    Merging on the id (not the name) keeps renamed franchises as one team."""
    meta = teams[["team_id", "current_name", "abbreviation", "league", "division"]]
    out = df.merge(meta, on="team_id", how="left", validate="m:1")
    # A team missing from the metadata (e.g. a relocated/defunct id) falls back to its season name.
    out["current_name"] = out["current_name"].fillna(out["team_name"])
    return out


def team_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per franchise across full seasons only, ranked by average luck."""
    full = df[~df["short_season"]]
    grp = full.groupby(["team_id", "current_name", "abbreviation", "league", "division"],
                       as_index=False, dropna=False)
    out = grp.agg(
        seasons=("season", "nunique"),
        avg_luck=("luck", "mean"),
        total_luck=("luck", "sum"),
        luck_std=("luck", "std"),
        over_seasons=("overperformer", "sum"),
        under_seasons=("underperformer", "sum"),
        avg_win_pct=("actual_pct", "mean"),
    ).sort_values("avg_luck", ascending=False).reset_index(drop=True)
    out["rank"] = out.index + 1
    return out.round(3)


def _safe_corr(x: pd.DataFrame) -> float:
    """Correlation of actual vs expected win%, or NaN when it is undefined: fewer than
    3 teams, or no variation in one of the columns (zero std dev makes NumPy warn)."""
    if len(x) < 3 or x["actual_pct"].nunique() < 2 or x["pyth_pct"].nunique() < 2:
        return float("nan")
    return float(x["actual_pct"].corr(x["pyth_pct"]))


def season_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per season: how well does the formula predict wins?"""
    g = df.groupby("season")
    out = g.agg(
        teams=("team_id", "nunique"),
        games=("games", "max"),
        mean_abs_luck=("luck", lambda s: s.abs().mean()),  # lambda inside agg
    )
    corr = g[["actual_pct", "pyth_pct"]].apply(_safe_corr)
    out["pyth_correlation"] = corr
    out["r_squared"] = out["pyth_correlation"] ** 2
    return out.reset_index().round(3)


def to_long(df: pd.DataFrame) -> pd.DataFrame:
    """Melt actual vs expected wins into (kind, wins) rows: the shape Plotly wants for grouped bars."""
    return df.melt(
        id_vars=["season", "team_id", "current_name"],
        value_vars=["wins", "expected_wins"],
        var_name="kind",
        value_name="win_total",
    )


def luck_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Pivot to a team x season grid of luck (heatmap input)."""
    return df.pivot(index="current_name", columns="season", values="luck").round(1)
