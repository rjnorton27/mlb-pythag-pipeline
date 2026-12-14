"""End-to-end test: fake API in, real CSV/JSON files out. No network."""
import json
from unittest.mock import MagicMock

import pandas as pd
import pytest
from fakes import response, standings_payload, teams_payload

from pythag import pipeline

TEAMS = teams_payload([(1, "Alpha", "ALP", "American League", "AL East"),
                       (2, "Beta", "BET", "National League", "NL East"),
                       (3, "Gamma", "GAM", "National League", "NL East")])


def standings(season):
    # Team 1 outperforms its runs by ~5 wins in every season.
    return standings_payload([
        (1, "Alpha", 86, 76, 700, 700),
        (2, "Beta", 81, 81, 700, 700),
        (3, "Gamma", 76, 86, 700, 700),
    ])


def make_session(bad_seasons=()):
    def fake_get(url, params, timeout):
        if url.endswith("/teams"):
            return response(200, TEAMS)
        if params["season"] in bad_seasons:
            return response(400)
        return response(200, standings(params["season"]))
    session = MagicMock()
    session.get.side_effect = fake_get
    return session


def test_end_to_end(tmp_path):
    result = pipeline.run(2022, 2023, tmp_path / "out", session=make_session(),
                          cache_dir=tmp_path / "cache", sleep=lambda s: None)
    out = tmp_path / "out"
    ts = pd.read_csv(out / "team_summary.csv")
    assert ts.loc[0, "current_name"] == "Alpha"
    assert ts.loc[0, "avg_luck"] == pytest.approx(5.0)
    assert ts.loc[0, "seasons"] == 2

    seasons = pd.read_csv(out / "season_summary.csv")
    assert list(seasons["season"]) == [2022, 2023]
    assert (out / "team_seasons.csv").exists()

    info = json.loads((out / "run_info.json").read_text())
    assert info["seasons_failed"] == {} and info["quality"]["rows_out"] == 6
    assert result["run_info"]["start_season"] == 2022


def test_partial_failure_is_reported_not_fatal(tmp_path):
    pipeline.run(2022, 2023, tmp_path / "out", session=make_session(bad_seasons={2023}),
                 cache_dir=tmp_path / "cache", sleep=lambda s: None)
    info = json.loads((tmp_path / "out" / "run_info.json").read_text())
    assert "2023" in info["seasons_failed"]
    assert list(pd.read_csv(tmp_path / "out" / "season_summary.csv")["season"]) == [2022]


def test_start_after_end_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="after end"):
        pipeline.run(2025, 2020, tmp_path / "out", session=make_session(), cache_dir=tmp_path)


def test_main_returns_exit_code_1_when_everything_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pipeline.config, "CACHE_DIR", tmp_path / "c")
    monkeypatch.setattr(pipeline, "run", lambda *a, **k: (_ for _ in ()).throw(
        pipeline.acquire.AcquisitionError("boom")))
    assert pipeline.main(["--start", "2020", "--end", "2021"]) == 1
