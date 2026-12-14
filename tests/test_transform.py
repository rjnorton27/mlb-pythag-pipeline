import pandas as pd
import pytest

from pythag import transform


def raw():
    return pd.DataFrame(
        {
            "season": [2023, 2023, 2023, 2023, 2023],
            "team_id": [1, 2, 2, 3, 4],
            "team_name": ["A", "B", "B", "C", "D"],
            "wins": [100, 60, 60, 81, None],         # row 5: missing wins
            "losses": [62, 102, 102, 81, 80],
            "runs_scored": [800, 600, 600, 700, 700],
            "runs_allowed": [600, 800, 800, 700, 0],  # duplicate B row; D has zero RA
        }
    )


def test_clean_reports_each_drop():
    clean, rep = transform.clean_standings(raw())
    assert rep == {"rows_in": 5, "dropped_missing": 1, "dropped_duplicates": 1,
                   "dropped_invalid": 0, "rows_out": 3}
    assert list(clean["team_id"]) == [1, 2, 3]
    assert list(clean["games"]) == [162, 162, 162]


def test_clean_drops_impossible_rows():
    df = raw().iloc[[0]].copy()
    df["runs_allowed"] = 0
    clean, rep = transform.clean_standings(df)
    assert rep["dropped_invalid"] == 1 and clean.empty


def test_clean_does_not_mutate_input():
    r = raw()
    snap = r.copy()
    transform.clean_standings(r)
    pd.testing.assert_frame_equal(r, snap)


def test_pythag_equal_runs_means_half_the_games():
    df = pd.DataFrame({"wins": [85], "losses": [77], "games": [162],
                       "runs_scored": [700], "runs_allowed": [700]})
    out = transform.add_pythag(df)
    assert out.loc[0, "pyth_pct"] == pytest.approx(0.5)
    assert out.loc[0, "expected_wins"] == pytest.approx(81.0)
    assert out.loc[0, "luck"] == pytest.approx(4.0)


def test_pythag_more_runs_scored_means_higher_expectation():
    df = pd.DataFrame({"wins": [90, 70], "losses": [72, 92], "games": [162, 162],
                       "runs_scored": [800, 600], "runs_allowed": [600, 800]})
    out = transform.add_pythag(df)
    assert out.loc[0, "pyth_pct"] > 0.5 > out.loc[1, "pyth_pct"]
    # Symmetric inputs -> symmetric expectations
    assert out.loc[0, "pyth_pct"] + out.loc[1, "pyth_pct"] == pytest.approx(1.0)


def test_flags_thresholds_and_short_season():
    df = pd.DataFrame({"games": [162, 60, 162], "luck": [5.0, -6.0, 4.9]})
    out = transform.add_flags(df)
    assert out["overperformer"].tolist() == [True, False, False]
    assert out["underperformer"].tolist() == [False, True, False]
    assert out["short_season"].tolist() == [False, True, False]


def test_merge_keeps_renamed_franchise_as_one_team():
    df = pd.DataFrame({"team_id": [114, 114], "season": [2019, 2023],
                       "team_name": ["Cleveland Indians", "Cleveland Guardians"]})
    teams = pd.DataFrame({"team_id": [114], "current_name": ["Cleveland Guardians"],
                          "abbreviation": ["CLE"], "league": ["AL"], "division": ["AL Central"]})
    out = transform.merge_team_meta(df, teams)
    assert set(out["current_name"]) == {"Cleveland Guardians"}


def test_merge_rejects_duplicate_metadata():
    df = pd.DataFrame({"team_id": [1], "team_name": ["A"]})
    teams = pd.DataFrame({"team_id": [1, 1], "current_name": ["A", "A"], "abbreviation": ["a", "a"],
                          "league": ["L", "L"], "division": ["D", "D"]})
    with pytest.raises(pd.errors.MergeError):
        transform.merge_team_meta(df, teams)


def test_merge_falls_back_to_season_name_when_meta_missing():
    df = pd.DataFrame({"team_id": [999], "team_name": ["Old Club"]})
    teams = pd.DataFrame({"team_id": [1], "current_name": ["A"], "abbreviation": ["a"],
                          "league": ["L"], "division": ["D"]})
    out = transform.merge_team_meta(df, teams)
    assert out.loc[0, "current_name"] == "Old Club"


def build():
    rows = []
    # Team 1 over-performs by ~+5 in both full seasons; team 2 equal; 2020 short season for team 1.
    for season in (2022, 2023):
        rows.append((season, 1, "A", 86, 76, 700, 700))   # expected 81 -> luck +5
        rows.append((season, 2, "B", 81, 81, 700, 700))   # expected 81 -> luck 0
    rows.append((2020, 1, "A", 40, 20, 300, 300))
    df = pd.DataFrame(rows, columns=["season", "team_id", "team_name", "wins", "losses",
                                     "runs_scored", "runs_allowed"])
    df["games"] = df.wins + df.losses
    df = transform.add_flags(transform.add_pythag(df))
    teams = pd.DataFrame({"team_id": [1, 2], "current_name": ["A", "B"], "abbreviation": ["a", "b"],
                          "league": ["AL", "NL"], "division": ["East", "East"]})
    return transform.merge_team_meta(df, teams)


def test_team_summary_ranks_by_luck_and_excludes_short_season():
    s = transform.team_summary(build())
    assert list(s["current_name"]) == ["A", "B"]
    top = s.iloc[0]
    assert top["seasons"] == 2          # 2020 short season excluded
    assert top["avg_luck"] == pytest.approx(5.0)
    assert top["over_seasons"] == 2


def test_season_summary_has_one_row_per_season():
    s = transform.season_summary(build())
    assert list(s["season"]) == [2020, 2022, 2023]
    row = s[s["season"] == 2022].iloc[0]
    assert row["teams"] == 2 and row["games"] == 162
    assert row["mean_abs_luck"] == pytest.approx(2.5)
    assert pd.isna(row["pyth_correlation"])  # only 2 teams: correlation is undefined by design


def test_long_and_pivot_shapes():
    df = build()
    long = transform.to_long(df)
    assert set(long["kind"]) == {"wins", "expected_wins"} and len(long) == len(df) * 2
    grid = transform.luck_matrix(df)
    assert grid.shape == (2, 3)  # 2 teams x 3 seasons


def test_correlation_is_nan_without_variation_or_enough_teams():
    flat = pd.DataFrame({"actual_pct": [0.5, 0.5, 0.5], "pyth_pct": [0.5, 0.5, 0.5]})
    assert pd.isna(transform._safe_corr(flat))
    ok = pd.DataFrame({"actual_pct": [0.4, 0.5, 0.6], "pyth_pct": [0.45, 0.5, 0.55]})
    assert transform._safe_corr(ok) == pytest.approx(1.0)
