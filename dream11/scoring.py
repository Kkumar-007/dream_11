"""Fantasy points for one player in one match.

The default rule set follows the T20 table on Dream11's points-system page as
of December 2026. Platforms revise these numbers regularly, so every value
lives in ``T20_RULES`` and can be overridden without touching the logic.

Known approximations (Cricsheet data has no player roles or direct-hit flag):

* The duck penalty and strike-rate points are applied to every player,
  although Dream11 exempts specialist bowlers.
* A run out with exactly one named fielder is treated as a direct hit.
* Milestone bonuses are not cumulative: a century earns only the century
  bonus, a 5-wicket haul only the 5-wicket bonus.
"""

from __future__ import annotations

import copy

import pandas as pd

T20_RULES: dict = {
    "batting": {
        "run": 1,
        "four_bonus": 4,
        "six_bonus": 6,
        # (threshold, bonus) - highest reached applies
        "milestones": [(100, 16), (75, 12), (50, 8), (25, 4)],
        "duck": -2,
    },
    "bowling": {
        "dot_ball": 1,
        "wicket": 30,
        "bowled_lbw_bonus": 8,
        "haul_bonus": [(5, 12), (4, 8), (3, 4)],
        "maiden": 12,
    },
    "fielding": {
        "catch": 8,
        "three_catch_bonus": 4,
        "stumping": 12,
        "run_out_direct": 12,
        "run_out_indirect": 6,
    },
    "other": {"playing_xi": 4},
    # Bands are (lower_inclusive, upper_exclusive, points). Gaps score zero.
    "economy": {
        "min_balls": 12,
        "bands": [
            (0, 5, 6), (5, 6, 4), (6, 7.01, 2),
            (10, 11.01, -2), (11.01, 12.01, -4), (12.01, float("inf"), -6),
        ],
    },
    "strike_rate": {
        "min_balls": 10,
        "bands": [
            (170.01, float("inf"), 6), (150.01, 170.01, 4), (130, 150.01, 2),
            (60, 70.01, -2), (50, 60, -4), (0, 50, -6),
        ],
    },
}


def merge_rules(overrides: dict | None) -> dict:
    """Deep-merge user overrides into a copy of ``T20_RULES``."""
    rules = copy.deepcopy(T20_RULES)
    for section, values in (overrides or {}).items():
        if isinstance(values, dict):
            rules.setdefault(section, {}).update(values)
        else:
            rules[section] = values
    return rules


def _band(value: float, bands) -> int:
    value = round(value, 2)  # platforms quote rates to two decimals
    for lo, hi, pts in bands:
        if lo <= value < hi:
            return pts
    return 0


def _highest(value: int, ladder) -> int:
    for threshold, pts in ladder:  # ladder is sorted high -> low
        if value >= threshold:
            return pts
    return 0


def batting_points(r, rules=T20_RULES) -> int:
    b = rules["batting"]
    pts = r.runs * b["run"] + r.fours * b["four_bonus"] + r.sixes * b["six_bonus"]
    pts += _highest(r.runs, b["milestones"])
    if r.dismissed and r.runs == 0:
        pts += b["duck"]
    sr = rules["strike_rate"]
    if r.balls_faced >= sr["min_balls"]:
        pts += _band(100 * r.runs / r.balls_faced, sr["bands"])
    return pts


def bowling_points(r, rules=T20_RULES) -> int:
    b = rules["bowling"]
    pts = (
        r.dot_balls * b["dot_ball"]
        + r.wickets * b["wicket"]
        + r.bowled_lbw * b["bowled_lbw_bonus"]
        + r.maidens * b["maiden"]
        + _highest(r.wickets, b["haul_bonus"])
    )
    eco = rules["economy"]
    if r.legal_balls_bowled >= eco["min_balls"]:
        pts += _band(6 * r.runs_conceded / r.legal_balls_bowled, eco["bands"])
    return pts


def fielding_points(r, rules=T20_RULES) -> int:
    f = rules["fielding"]
    pts = (
        r.catches * f["catch"]
        + r.stumpings * f["stumping"]
        + r.run_outs_direct * f["run_out_direct"]
        + r.run_outs_indirect * f["run_out_indirect"]
    )
    if r.catches >= 3:
        pts += f["three_catch_bonus"]
    return pts


def score(player_match: pd.DataFrame, rules: dict | None = None) -> pd.DataFrame:
    """Add batting/bowling/fielding/total points columns to a per-match table."""
    rules = rules or T20_RULES
    df = player_match.copy()
    rows = list(df.itertuples(index=False))
    df["batting_points"] = [batting_points(r, rules) for r in rows]
    df["bowling_points"] = [bowling_points(r, rules) for r in rows]
    df["fielding_points"] = [fielding_points(r, rules) for r in rows]
    df["total_points"] = (
        df["batting_points"] + df["bowling_points"] + df["fielding_points"]
        + rules["other"]["playing_xi"]
    )
    return df


def career_table(scored: pd.DataFrame) -> pd.DataFrame:
    """Aggregate per-match rows into one row per player.

    Points are summed over matches *after* being computed per match, which is
    what makes milestone and rate bonuses meaningful.
    """
    g = scored.groupby("player")
    out = g.agg(
        matches=("match_id", "nunique"),
        runs=("runs", "sum"),
        balls_faced=("balls_faced", "sum"),
        fours=("fours", "sum"),
        sixes=("sixes", "sum"),
        dismissals=("dismissed", "sum"),
        wickets=("wickets", "sum"),
        legal_balls_bowled=("legal_balls_bowled", "sum"),
        runs_conceded=("runs_conceded", "sum"),
        catches=("catches", "sum"),
        total_points=("total_points", "sum"),
        avg_points=("total_points", "mean"),
    )
    out["strike_rate"] = 100 * out["runs"] / out["balls_faced"].where(out["balls_faced"] > 0)
    out["batting_average"] = out["runs"] / out["dismissals"].where(out["dismissals"] > 0)
    overs = out["legal_balls_bowled"] / 6
    out["economy_rate"] = out["runs_conceded"] / overs.where(overs > 0)
    out["bowling_average"] = out["runs_conceded"] / out["wickets"].where(out["wickets"] > 0)
    return out.round(2).sort_values("total_points", ascending=False).reset_index()
