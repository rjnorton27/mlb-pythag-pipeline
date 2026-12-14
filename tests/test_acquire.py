"""Acquisition tests use a fake session: no network, so they are fast and deterministic."""
from unittest.mock import MagicMock

import pytest
import requests
from fakes import response, standings_payload, teams_payload

from pythag import acquire, config

URL = config.STANDINGS_URL
PARAMS = {"season": 2023}
GOOD = standings_payload([(1, "A", 90, 72, 800, 700), (2, "B", 70, 92, 650, 760)])
NOSLEEP = {"sleep": lambda s: None}


def test_success_is_cached(tmp_path):
    session = MagicMock()
    session.get.return_value = response(200, GOOD)
    a = acquire.fetch_json(URL, PARAMS, "records", session, tmp_path, **NOSLEEP)
    b = acquire.fetch_json(URL, PARAMS, "records", session, tmp_path, **NOSLEEP)
    assert a == b == GOOD
    assert session.get.call_count == 1  # second call came from disk


def test_refresh_bypasses_cache(tmp_path):
    session = MagicMock()
    session.get.return_value = response(200, GOOD)
    acquire.fetch_json(URL, PARAMS, "records", session, tmp_path, **NOSLEEP)
    acquire.fetch_json(URL, PARAMS, "records", session, tmp_path, refresh=True, **NOSLEEP)
    assert session.get.call_count == 2


def test_retries_with_exponential_backoff(tmp_path):
    session = MagicMock()
    session.get.side_effect = [requests.exceptions.Timeout(), response(503), response(200, GOOD)]
    waits = []
    out = acquire.fetch_json(URL, PARAMS, "records", session, tmp_path, sleep=waits.append)
    assert out == GOOD
    assert waits == [config.BACKOFF_S, config.BACKOFF_S * 2]


def test_gives_up_after_max_retries(tmp_path):
    session = MagicMock()
    session.get.side_effect = requests.exceptions.ConnectionError()
    with pytest.raises(acquire.AcquisitionError, match="gave up"):
        acquire.fetch_json(URL, PARAMS, "records", session, tmp_path, **NOSLEEP)
    assert session.get.call_count == config.MAX_RETRIES


def test_client_error_fails_fast(tmp_path):
    session = MagicMock()
    session.get.return_value = response(400)
    with pytest.raises(acquire.AcquisitionError, match="HTTP 400"):
        acquire.fetch_json(URL, PARAMS, "records", session, tmp_path, **NOSLEEP)
    assert session.get.call_count == 1  # no pointless retries


def test_missing_required_key_is_rejected(tmp_path):
    session = MagicMock()
    session.get.return_value = response(200, {"copyright": "x"})
    with pytest.raises(acquire.AcquisitionError, match="missing 'records'"):
        acquire.fetch_json(URL, PARAMS, "records", session, tmp_path, **NOSLEEP)


def test_standings_flatten_to_one_row_per_team():
    df = acquire.standings_to_frame(GOOD, 2023)
    assert list(df["team_id"]) == [1, 2]
    assert set(df.columns) >= {"season", "team_id", "wins", "losses", "runs_scored", "runs_allowed"}


def test_standings_wrong_shape_raises_readable_error():
    with pytest.raises(acquire.AcquisitionError, match="unexpected standings shape"):
        acquire.standings_to_frame({"records": [{"teamRecords": [{"team": {"id": 1}}]}]}, 2023)


def test_empty_standings_raises():
    with pytest.raises(acquire.AcquisitionError, match="no team records"):
        acquire.standings_to_frame({"records": []}, 2023)


def test_teams_frame():
    payload = teams_payload([(1, "Alpha", "ALP", "American League", "AL East")])
    df = acquire.teams_to_frame(payload)
    assert df.loc[0, "current_name"] == "Alpha" and df.loc[0, "league"] == "American League"


def test_one_failing_season_does_not_sink_the_run(tmp_path):
    session = MagicMock()
    session.get.side_effect = [response(200, GOOD), response(400)]
    df, failures = acquire.fetch_all_standings(
        [2022, 2023], session=session, cache_dir=tmp_path, **NOSLEEP
    )
    assert set(df["season"]) == {2022}
    assert 2023 in failures


def test_all_seasons_failing_raises(tmp_path):
    session = MagicMock()
    session.get.return_value = response(400)
    with pytest.raises(acquire.AcquisitionError, match="no season"):
        acquire.fetch_all_standings([2023], session=session, cache_dir=tmp_path, **NOSLEEP)
