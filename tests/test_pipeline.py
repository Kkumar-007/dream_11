import json

import numpy as np

from dream11 import extract, model, scoring
from dream11.__main__ import main
from tests.fixtures import write_random_matches


def test_features_use_only_past_matches(tmp_path):
    paths = write_random_matches(tmp_path, seasons=(2020,), per_season=6)
    pm, _ = extract.load_matches(paths)
    scored = scoring.score(pm)
    feats = model.build_features(scored)

    player = feats["player"].value_counts().idxmax()
    mine = feats[feats["player"] == player].sort_values("date")
    pts = mine["total_points"].to_numpy()
    assert np.isnan(mine["career_mean"].iloc[0])
    for i in range(1, len(mine)):
        assert mine["career_mean"].iloc[i] == np.mean(pts[:i])
        assert mine["prev_matches"].iloc[i] == i

    # Changing a player's latest score must not change any of that row's features.
    last = mine.index[-1]
    tweaked = scored.copy()
    mask = (tweaked["player"] == player) & (tweaked["match_id"] == feats.loc[last, "match_id"])
    tweaked.loc[mask, "total_points"] += 1000
    f2 = model.build_features(tweaked)
    row2 = f2[(f2["player"] == player) & (f2["match_id"] == feats.loc[last, "match_id"])]
    assert row2[model.FEATURES].equals(feats.loc[[last], model.FEATURES].set_axis(row2.index))


def test_cli_end_to_end(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    write_random_matches(data)
    out = tmp_path / "out"
    main(["--data-dir", str(data), "--out", str(out)])

    stats = out / "statistics"
    for name in ("player_match_points.csv", "player_career_stats.csv", "team_statistics.csv",
                 "team_venues.csv", "matches.csv", "best_batting.csv", "best_bowling.csv"):
        assert (stats / name).exists(), name
    assert len(list((out / "figures").glob("*.png"))) == 7
    report = json.loads((out / "model" / "model_report.json").read_text())
    assert report["test_seasons"] == ["2021"]
    assert set(report["metrics"]) == {"model", "career_mean", "last5_mean"}
    lo, hi = report["model_vs_baseline"]["career_mean"]["mae_diff_95ci"]
    assert lo <= hi
