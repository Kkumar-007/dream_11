"""Export the small, display-ready tables the Streamlit dashboard reads.

    python -m dream11.app_data --out outputs --dest app/data

Run it after ``python -m dream11``. The dashboard never re-runs the pipeline:
it only reads these files, so it starts quickly and needs no raw data.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

PREDICTOR_NAMES = {
    "model": "Gradient-boosted model",
    "career_mean": "Career average so far",
    "last5_mean": "Average of last 5 matches",
}


def export(out: Path, dest: Path) -> list[Path]:
    stats, model_dir = out / "statistics", out / "model"
    dest.mkdir(parents=True, exist_ok=True)
    written = []

    def save(df: pd.DataFrame, name: str) -> None:
        path = dest / name
        df.to_csv(path, index=False)
        written.append(path)

    pm = pd.read_csv(stats / "player_match_points.csv", parse_dates=["date"])
    pm = pm[["date", "season", "match_id", "team", "opponent", "player", "runs", "wickets",
             "batting_points", "bowling_points", "fielding_points", "total_points"]].copy()
    pm["date"] = pm["date"].dt.strftime("%Y-%m-%d")
    save(pm, "player_match_points.csv.gz")

    career = pd.read_csv(stats / "player_career_stats.csv")
    save(career[["player", "matches", "runs", "strike_rate", "batting_average", "wickets",
                 "legal_balls_bowled", "economy_rate", "bowling_average", "catches",
                 "total_points", "avg_points"]].round(2), "player_career.csv")

    save(pd.read_csv(stats / "team_statistics.csv"), "team_records.csv")

    report = json.loads((model_dir / "model_report.json").read_text())
    save(pd.DataFrame([{"predictor": PREDICTOR_NAMES[k], "key": k, **v}
                       for k, v in report["metrics"].items()]), "model_metrics.csv")
    save(pd.DataFrame([{
        "baseline": PREDICTOR_NAMES[k], "key": k,
        "mae_diff": v["mae_diff"], "mae_lo": v["mae_diff_95ci"][0], "mae_hi": v["mae_diff_95ci"][1],
        "spearman_diff": v["spearman_diff"], "spearman_lo": v["spearman_diff_95ci"][0],
        "spearman_hi": v["spearman_diff_95ci"][1],
    } for k, v in report["model_vs_baseline"].items()]), "model_vs_baseline.csv")

    preds = pd.read_csv(model_dir / "test_predictions.csv")
    save(preds[["match_id", "date", "player", "team", "total_points",
                "pred_model", "pred_career_mean", "pred_last5_mean"]], "test_predictions.csv")
    return written


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="dream11.app_data", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("outputs"), help="pipeline output folder")
    ap.add_argument("--dest", type=Path, default=Path("app/data"), help="where the dashboard reads from")
    args = ap.parse_args(argv)
    for p in export(args.out, args.dest):
        print(f"  wrote {p} ({p.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
