"""Hand-built and random Cricsheet-format matches for tests."""

from __future__ import annotations

import json
import random
from pathlib import Path


def d(batter, bowler, bat=0, extras=None, wicket=None, non_boundary=False):
    extras = extras or {}
    runs = {"batter": bat, "extras": sum(extras.values()), "total": bat + sum(extras.values())}
    if non_boundary:
        runs["non_boundary"] = True
    out = {"batter": batter, "bowler": bowler, "non_striker": "x", "runs": runs}
    if extras:
        out["extras"] = extras
    if wicket:
        out["wickets"] = [wicket]
    return out


def edge_case_match() -> dict:
    """A tiny match exercising every accounting rule in extract.py.

    Expected values are spelled out in tests/test_extract.py.
    """
    inn_a = {
        "team": "Alpha",
        "overs": [
            {"over": 0, "deliveries": [
                d("A1", "B1", 4),
                d("A1", "B1", 0, {"wides": 1}),
                d("A1", "B1", 1, {"noballs": 1}),
                d("A1", "B1", 0, {"byes": 2}),
                d("A1", "B1", 6),
                d("A1", "B1", 0, wicket={"player_out": "A1", "kind": "caught",
                                         "fielders": [{"name": "B3"}]}),
                d("A2", "B1"),
                d("A2", "B1", wicket={"player_out": "A2", "kind": "run out",
                                      "fielders": [{"name": "SUB", "substitute": True}]}),
            ]},
            {"over": 1, "deliveries": [d("A2", "B2") for _ in range(5)] + [
                d("A2", "B2", wicket={"player_out": "A2", "kind": "lbw"}),
            ]},
            {"over": 2, "deliveries": [
                d("A3", "B1", 0, {"legbyes": 1}),
                d("A3", "B1", 0, wicket={"player_out": "A3", "kind": "run out",
                                         "fielders": [{"name": "B2"}]}),
            ]},
        ],
    }
    inn_b = {
        "team": "Beta",
        "overs": [
            {"over": 0, "deliveries": [
                d("B1", "A1", 4, non_boundary=True),
                d("B1", "A1", wicket={"player_out": "B1", "kind": "stumped",
                                      "fielders": [{"name": "A2"}]}),
                d("B2", "A1", wicket={"player_out": "B2", "kind": "caught and bowled",
                                      "fielders": [{"name": "A1"}]}),
                d("B3", "A1", wicket={"player_out": "B3", "kind": "run out",
                                      "fielders": [{"name": "A2"}, {"name": "A3"}]}),
            ]},
        ],
    }
    super_over = {
        "team": "Alpha", "super_over": True,
        "overs": [{"over": 0, "deliveries": [d("A1", "B3", 6)]}],
    }
    return {
        "meta": {"data_version": "1.1.0"},
        "info": {
            "dates": ["2020-04-01"],
            "season": "2020",
            "teams": ["Alpha", "Beta"],
            "venue": "Test Ground, Somewhere",
            "players": {"Alpha": ["A1", "A2", "A3"], "Beta": ["B1", "B2", "B3"]},
            "outcome": {"winner": "Beta", "by": {"wickets": 1}},
        },
        "innings": [inn_a, inn_b, super_over],
    }


def write_random_matches(folder: Path, seasons=(2019, 2020, 2021), per_season=12, seed=0) -> list[Path]:
    """Write plausible random T20 matches so the whole pipeline can run."""
    rng = random.Random(seed)
    teams = {t: [f"{t[:3]} P{i}" for i in range(1, 15)] for t in
             ("Lions", "Tigers", "Hawks", "Sharks")}
    venues = ["Ground One, City", "Ground Two", "Ground.Three, Town"]
    paths = []
    for season in seasons:
        for m in range(per_season):
            t1, t2 = rng.sample(sorted(teams), 2)
            xi = {t: rng.sample(teams[t], 11) for t in (t1, t2)}
            innings = []
            for bat, bowl in ((t1, t2), (t2, t1)):
                order, bowlers = xi[bat][:], xi[bowl][-5:]
                striker, nxt, overs = 0, 2, []
                for o in range(20):
                    bowler = bowlers[o % 5]
                    dels, legal = [], 0
                    while legal < 6 and striker < 11:
                        r = rng.random()
                        if r < 0.04:
                            dels.append(d(order[striker], bowler, 0, {"wides": 1}))
                            continue
                        legal += 1
                        if r < 0.09 and nxt < 11:
                            kind = rng.choice(["caught", "bowled", "lbw", "run out"])
                            w = {"player_out": order[striker], "kind": kind}
                            if kind in ("caught", "run out"):
                                w["fielders"] = [{"name": rng.choice(xi[bowl])}]
                            dels.append(d(order[striker], bowler, 0, wicket=w))
                            striker, nxt = nxt, nxt + 1
                        else:
                            dels.append(d(order[striker], bowler, rng.choice([0, 0, 1, 1, 2, 4, 6])))
                    overs.append({"over": o, "deliveries": dels})
                    if nxt >= 11:
                        break
                innings.append({"team": bat, "overs": overs})
            data = {
                "info": {
                    "dates": [f"{season}-04-{m + 1:02d}"],
                    "season": str(season),
                    "teams": [t1, t2],
                    "venue": rng.choice(venues),
                    "players": xi,
                    "outcome": {"winner": rng.choice([t1, t2])} if m % 9 else {"result": "no result"},
                },
                "innings": innings,
            }
            p = folder / f"{season}{m:03d}.json"
            p.write_text(json.dumps(data))
            paths.append(p)
    return paths
