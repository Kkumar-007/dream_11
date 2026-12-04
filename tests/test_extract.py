import json

import pytest

from dream11 import extract
from tests.fixtures import edge_case_match


@pytest.fixture
def rows(tmp_path):
    p = tmp_path / "1001.json"
    p.write_text(json.dumps(edge_case_match()))
    pm, matches = extract.load_matches([p])
    return pm.set_index("player"), matches


def test_batting_accounting(rows):
    pm, _ = rows
    a1 = pm.loc["A1"]
    assert a1.runs == 11            # 4 + 1 (off a no-ball) + 6; super over ignored
    assert a1.balls_faced == 5      # the wide is not a ball faced
    assert (a1.fours, a1.sixes) == (1, 1)
    assert a1.dismissed == 1
    assert pm.loc["A3"].balls_faced == 2  # leg-bye ball still counts as faced
    assert pm.loc["B1"].fours == 0        # non-boundary four (all run) is not a boundary


def test_bowling_accounting(rows):
    pm, _ = rows
    b1 = pm.loc["B1"]
    assert b1.legal_balls_bowled == 8     # wide and no-ball excluded
    assert b1.runs_conceded == 13         # byes and leg byes not charged
    assert b1.wickets == 1                # the run out is not his
    assert b1.dot_balls == 6
    b2 = pm.loc["B2"]
    assert (b2.maidens, b2.wickets, b2.bowled_lbw, b2.dot_balls) == (1, 1, 1, 6)
    a1 = pm.loc["A1"]
    assert a1.wickets == 2                # stumping and caught-and-bowled


def test_fielding_accounting(rows):
    pm, _ = rows
    assert pm.loc["B3"].catches == 1
    assert pm.loc["A1"].catches == 1                 # caught and bowled
    assert pm.loc["A2"].stumpings == 1
    assert pm.loc["B2"].run_outs_direct == 1
    assert pm.loc["A2"].run_outs_indirect == 1
    assert pm.loc["A3"].run_outs_indirect == 1
    assert "SUB" not in pm.index                     # 12th-man run out earns nothing


def test_match_and_team_tables(rows):
    pm, matches = rows
    assert set(pm["team"]) == {"Alpha", "Beta"}
    assert pm.loc["A1"].opponent == "Beta"
    assert matches.loc[0, "venue"] == "Test Ground"
    teams = extract.team_table(matches).set_index("team")
    assert teams.loc["Beta", "wins"] == 1
    assert teams.loc["Alpha", "win_pct"] == 0


@pytest.mark.parametrize("raw, clean", [
    ("M.Chinnaswamy Stadium", "M Chinnaswamy Stadium"),
    ("M Chinnaswamy Stadium, Bengaluru", "M Chinnaswamy Stadium"),
    ("Wankhede Stadium,  Mumbai", "Wankhede Stadium"),
])
def test_normalise_venue(raw, clean):
    assert extract.normalise_venue(raw) == clean
