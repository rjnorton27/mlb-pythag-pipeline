"""Hand-written API fixtures shared by tests. They mimic the *shape* the code expects
from the MLB Stats API; verify against a real response when you first run the pipeline."""
from unittest.mock import MagicMock


def standings_payload(teams):
    """teams: list of (team_id, name, wins, losses, rs, ra). Split into two 'divisions'."""
    def rec(t):
        tid, name, w, l, rs, ra = t
        return {
            "team": {"id": tid, "name": name},
            "wins": w, "losses": l, "runsScored": rs, "runsAllowed": ra,
        }
    half = max(1, len(teams) // 2)
    return {"records": [{"teamRecords": [rec(t) for t in teams[:half]]},
                        {"teamRecords": [rec(t) for t in teams[half:]]}]}


def teams_payload(teams):
    """teams: list of (team_id, name, abbrev, league, division)."""
    return {"teams": [
        {"id": i, "name": n, "abbreviation": a, "league": {"name": lg}, "division": {"name": dv}}
        for i, n, a, lg, dv in teams
    ]}


def response(status=200, body=None):
    r = MagicMock()
    r.status_code = status
    r.json.return_value = body if body is not None else {}
    r.text = "err"
    return r
