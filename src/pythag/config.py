"""Central configuration. The MLB Stats API is public and needs no key, so no secrets exist."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT / ".cache"
OUTPUT_DIR = ROOT / "output"

API_BASE = "https://statsapi.mlb.com/api/v1"
STANDINGS_URL = f"{API_BASE}/standings"
TEAMS_URL = f"{API_BASE}/teams"
LEAGUE_IDS = "103,104"  # American League, National League

DEFAULT_START_SEASON = 2015
DEFAULT_END_SEASON = 2025

PYTHAG_EXPONENT = 1.83  # empirically fitted exponent for baseball
OVER_THRESHOLD_WINS = 5.0  # |wins - expected wins| at or beyond this counts as over/under-performing
SHORT_SEASON_GAMES = 150  # fewer games than this (e.g. 2020's 60) is flagged as a short season

REQUEST_TIMEOUT_S = 30
MAX_RETRIES = 3
BACKOFF_S = 1.5
