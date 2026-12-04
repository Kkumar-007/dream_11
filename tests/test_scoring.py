import json
from types import SimpleNamespace

import pytest

from dream11 import extract, scoring
from tests.fixtures import edge_case_match


def row(**kw):
    base = dict(runs=0, balls_faced=0, fours=0, sixes=0, dismissed=0,
                legal_balls_bowled=0, runs_conceded=0, wickets=0, bowled_lbw=0,
                dot_balls=0, maidens=0, catches=0, stumpings=0,
                run_outs_direct=0, run_outs_indirect=0)
    base.update(kw)
    return SimpleNamespace(**base)


def test_full_match_totals(tmp_path):
    p = tmp_path / "1001.json"
    p.write_text(json.dumps(edge_case_match()))
    pm, _ = extract.load_matches([p])
    s = scoring.score(pm).set_index("player")
    # A1: bat 11 + 4 + 6 = 21; bowl 3 dots + 2*30 = 63; 1 catch = 8; XI = 4
    assert s.loc["A1", "total_points"] == 96
    # B2: duck -2; bowl 6 dots + 30 + 8 (lbw) + 12 (maiden) = 56; direct run out 12; XI 4
    assert s.loc["B2", "total_points"] == 70


def test_milestones_not_cumulative():
    # strike rate 100 -> no SR points, so only the milestone bonus is added
    assert scoring.batting_points(row(runs=100, balls_faced=100)) == 100 + 16
    assert scoring.batting_points(row(runs=80, balls_faced=80)) == 80 + 12
    assert scoring.batting_points(row(runs=50, balls_faced=50)) == 50 + 8


@pytest.mark.parametrize("runs, balls, bonus", [
    (171, 100, 6), (170, 100, 4), (150, 100, 2), (100, 100, 0),
    (70, 100, -2), (59, 100, -4), (49, 100, -6),
    (0, 9, 0),  # below the 10-ball minimum: no strike-rate points
])
def test_strike_rate_bands(runs, balls, bonus):
    milestone = scoring._highest(runs, scoring.T20_RULES["batting"]["milestones"])
    assert scoring.batting_points(row(runs=runs, balls_faced=balls)) == runs + milestone + bonus


@pytest.mark.parametrize("conceded, balls, bonus", [
    (9, 12, 6), (11, 12, 4), (14, 12, 2), (16, 12, 0),
    (20, 12, -2), (24, 12, -4), (26, 12, -6),
    (40, 11, 0),  # under 2 overs
])
def test_economy_bands(conceded, balls, bonus):
    assert scoring.bowling_points(row(runs_conceded=conceded, legal_balls_bowled=balls)) == bonus


def test_wicket_haul_and_catch_bonus():
    assert scoring.bowling_points(row(wickets=5)) == 5 * 30 + 12
    assert scoring.fielding_points(row(catches=3)) == 3 * 8 + 4


def test_rule_overrides():
    rules = scoring.merge_rules({"bowling": {"wicket": 25}})
    assert scoring.bowling_points(row(wickets=1), rules) == 25
    assert scoring.T20_RULES["bowling"]["wicket"] == 30  # default untouched
