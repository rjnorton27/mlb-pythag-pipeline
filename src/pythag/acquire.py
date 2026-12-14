"""Acquire standings and team metadata from the public MLB Stats API.

Design notes (course concepts in the README):
  * requests with a timeout on every call.
  * Retries with exponential backoff for transient failures (network errors, 429, 5xx);
    other 4xx responses are caller mistakes and fail immediately.
  * On-disk JSON cache keyed by a hash of (url, params), so re-runs cost no API calls.
  * Defensive parsing: a changed API shape raises AcquisitionError naming the field,
    instead of a bare KeyError deep inside a loop.
  * One season failing must not sink the run; failures are collected and reported.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

import pandas as pd
import requests

from . import config

log = logging.getLogger(__name__)


class AcquisitionError(RuntimeError):
    """Raised when data cannot be obtained or does not look as expected."""


def _cache_path(url: str, params: dict, cache_dir: Path) -> Path:
    key = hashlib.sha1(json.dumps([url, params], sort_keys=True).encode()).hexdigest()[:16]
    return cache_dir / f"{key}.json"


def fetch_json(
    url: str,
    params: dict,
    required_key: str,
    session: requests.Session | None = None,
    cache_dir: Path = config.CACHE_DIR,
    refresh: bool = False,
    sleep=time.sleep,
) -> dict:
    """GET one JSON payload with caching and retries. `required_key` must be in the response."""
    path = _cache_path(url, params, cache_dir)
    if path.exists() and not refresh:
        log.info("cache hit %s", path.name)
        return json.loads(path.read_text())

    session = session or requests.Session()
    last_error: Exception | None = None
    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            resp = session.get(url, params=params, timeout=config.REQUEST_TIMEOUT_S)
        except requests.exceptions.RequestException as exc:  # timeouts, DNS, resets
            last_error = exc
        else:
            if resp.status_code == 200:
                payload = resp.json()
                if required_key not in payload:
                    raise AcquisitionError(
                        f"response missing '{required_key}' (got keys {list(payload)})"
                    )
                cache_dir.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(payload))
                return payload
            if resp.status_code != 429 and resp.status_code < 500:
                raise AcquisitionError(f"HTTP {resp.status_code}: {resp.text[:200]}")
            last_error = AcquisitionError(f"HTTP {resp.status_code}")
        if attempt < config.MAX_RETRIES:
            wait = config.BACKOFF_S * 2 ** (attempt - 1)
            log.warning("attempt %d failed (%s); retrying in %.1fs", attempt, _short(last_error), wait)
            sleep(wait)
    raise AcquisitionError(f"gave up after {config.MAX_RETRIES} attempts: {_short(last_error)}")


def _short(exc: Exception | None, limit: int = 160) -> str:
    """requests' errors embed the full URL; keep log lines readable."""
    text = str(exc)
    return text if len(text) <= limit else text[:limit] + "..."


def standings_to_frame(payload: dict, season: int) -> pd.DataFrame:
    """Flatten the nested standings payload (division -> teamRecords) into one row per team."""
    rows = []
    try:
        for division in payload["records"]:
            for rec in division["teamRecords"]:
                rows.append(
                    {
                        "season": season,
                        "team_id": rec["team"]["id"],
                        "team_name": rec["team"]["name"],
                        "wins": rec["wins"],
                        "losses": rec["losses"],
                        "runs_scored": rec["runsScored"],
                        "runs_allowed": rec["runsAllowed"],
                    }
                )
    except (KeyError, TypeError) as exc:
        raise AcquisitionError(f"unexpected standings shape for {season}: missing {exc}") from exc
    if not rows:
        raise AcquisitionError(f"no team records returned for {season}")
    return pd.DataFrame(rows)


def teams_to_frame(payload: dict) -> pd.DataFrame:
    """Team metadata keyed by the stable numeric id (names change; ids do not)."""
    try:
        rows = [
            {
                "team_id": t["id"],
                "current_name": t["name"],
                "abbreviation": t.get("abbreviation"),
                "league": (t.get("league") or {}).get("name"),
                "division": (t.get("division") or {}).get("name"),
            }
            for t in payload["teams"]
        ]
    except (KeyError, TypeError) as exc:
        raise AcquisitionError(f"unexpected teams shape: missing {exc}") from exc
    return pd.DataFrame(rows)


def fetch_teams(season: int, **kw) -> pd.DataFrame:
    payload = fetch_json(config.TEAMS_URL, {"sportId": 1, "season": season}, "teams", **kw)
    return teams_to_frame(payload)


def fetch_all_standings(
    seasons: list[int], **kw
) -> tuple[pd.DataFrame, dict[int, str]]:
    """Fetch every season. Returns (stacked standings, {season: error message})."""
    frames: list[pd.DataFrame] = []
    failures: dict[int, str] = {}
    for season in seasons:
        params = {
            "leagueId": config.LEAGUE_IDS,
            "season": season,
            "standingsTypes": "regularSeason",
        }
        try:
            payload = fetch_json(config.STANDINGS_URL, params, "records", **kw)
            frames.append(standings_to_frame(payload, season))
        except AcquisitionError as exc:
            log.error("season %s failed: %s", season, exc)
            failures[season] = str(exc)
    if not frames:
        raise AcquisitionError(
            f"no season could be fetched ({len(failures)} failed): {', '.join(map(str, failures))}"
        )
    return pd.concat(frames, ignore_index=True), failures
