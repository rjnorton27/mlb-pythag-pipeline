"""Command-line entry point: acquire -> transform -> save.

    python run_pipeline.py --start 2015 --end 2025
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import acquire, config, save, transform

log = logging.getLogger("pythag")


def run(
    start: int = config.DEFAULT_START_SEASON,
    end: int = config.DEFAULT_END_SEASON,
    out_dir: Path = config.OUTPUT_DIR,
    refresh: bool = False,
    session=None,
    cache_dir: Path = config.CACHE_DIR,
    sleep=None,
) -> dict:
    if start > end:
        raise ValueError(f"start season {start} is after end season {end}")
    kw = {"session": session, "cache_dir": cache_dir, "refresh": refresh}
    if sleep is not None:
        kw["sleep"] = sleep

    teams_meta = acquire.fetch_teams(end, **kw)
    raw, failures = acquire.fetch_all_standings(list(range(start, end + 1)), **kw)

    clean, quality = transform.clean_standings(raw)
    enriched = transform.add_flags(transform.add_pythag(clean))
    merged = transform.merge_team_meta(enriched, teams_meta)
    team_summary = transform.team_summary(merged)
    season_summary = transform.season_summary(merged)

    run_info = {
        "start_season": start,
        "end_season": end,
        "seasons_failed": failures,
        "quality": quality,
        "pythag_exponent": config.PYTHAG_EXPONENT,
    }
    paths = save.save_outputs(merged, team_summary, season_summary, run_info, out_dir)
    log.info("wrote %s", ", ".join(p.name for p in paths.values()))
    return {"paths": paths, "run_info": run_info, "team_summary": team_summary,
            "season_summary": season_summary}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="MLB Pythagorean-expectation pipeline")
    p.add_argument("--start", type=int, default=config.DEFAULT_START_SEASON)
    p.add_argument("--end", type=int, default=config.DEFAULT_END_SEASON)
    p.add_argument("--out", type=Path, default=config.OUTPUT_DIR)
    p.add_argument("--refresh", action="store_true", help="ignore the on-disk cache")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        result = run(args.start, args.end, args.out, refresh=args.refresh)
    except (acquire.AcquisitionError, ValueError) as exc:
        log.error("pipeline failed: %s", exc)
        return 1
    cols = ["rank", "current_name", "seasons", "avg_luck", "over_seasons", "under_seasons"]
    print(result["team_summary"][cols].to_string(index=False))
    if result["run_info"]["seasons_failed"]:
        log.warning("some seasons failed: %s", list(result["run_info"]["seasons_failed"]))
        return 2  # partial success
    return 0


if __name__ == "__main__":
    sys.exit(main())
