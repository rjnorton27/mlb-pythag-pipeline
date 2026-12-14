"""Write pipeline outputs in formats the dashboard (and anything downstream) can read."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


def _atomic_write(path: Path, write) -> None:
    """Write to a temp file, then rename, so a crash never leaves a half-written output."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    write(tmp)
    os.replace(tmp, path)


def save_outputs(
    team_seasons: pd.DataFrame,
    teams: pd.DataFrame,
    seasons: pd.DataFrame,
    run_info: dict,
    out_dir: Path,
) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "team_seasons": out_dir / "team_seasons.csv",
        "team_summary": out_dir / "team_summary.csv",
        "season_summary": out_dir / "season_summary.csv",
        "run_info": out_dir / "run_info.json",
    }
    _atomic_write(paths["team_seasons"], lambda p: team_seasons.to_csv(p, index=False))
    _atomic_write(paths["team_summary"], lambda p: teams.to_csv(p, index=False))
    _atomic_write(paths["season_summary"], lambda p: seasons.to_csv(p, index=False))
    info = {**run_info, "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _atomic_write(paths["run_info"], lambda p: p.write_text(json.dumps(info, indent=2, default=str)))
    return paths
