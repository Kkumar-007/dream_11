"""Command-line entry point.

    python -m dream11 --data-dir data/ipl_json --out outputs
    python -m dream11 --data-dir data/ipl_json --out outputs --skip-model
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import extract, model, plots, scoring


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="dream11", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=Path("data/ipl_json"),
                    help="folder of Cricsheet match JSON files (default: data/ipl_json)")
    ap.add_argument("--out", type=Path, default=Path("outputs"),
                    help="where CSVs, figures and the model report go (default: outputs)")
    ap.add_argument("--rules", type=Path,
                    help="JSON file overriding parts of the default T20 points rules")
    ap.add_argument("--keep-renamed-teams", action="store_true",
                    help="don't merge renamed franchises (e.g. Delhi Daredevils -> Delhi Capitals)")
    ap.add_argument("--test-seasons", type=int, default=1,
                    help="number of most recent seasons held out to evaluate the model")
    ap.add_argument("--skip-model", action="store_true", help="skip model training")
    ap.add_argument("--skip-plots", action="store_true", help="skip figure generation")
    args = ap.parse_args(argv)

    files = sorted(args.data_dir.glob("*.json"))
    if not files:
        ap.error(f"no .json files in {args.data_dir}. Download IPL data from "
                 "https://cricsheet.org/matches/ and unzip it there.")

    rules = scoring.merge_rules(json.loads(args.rules.read_text())) if args.rules else None
    stats_dir = args.out / "statistics"
    stats_dir.mkdir(parents=True, exist_ok=True)

    print(f"Parsing {len(files)} match files from {args.data_dir} ...")
    pm, matches = extract.load_matches(files, merge_renamed_teams=not args.keep_renamed_teams)
    scored = scoring.score(pm, rules)
    careers = scoring.career_table(scored)
    teams = extract.team_table(matches)

    scored.to_csv(stats_dir / "player_match_points.csv", index=False)
    careers.to_csv(stats_dir / "player_career_stats.csv", index=False)
    matches.to_csv(stats_dir / "matches.csv", index=False)
    teams.to_csv(stats_dir / "team_statistics.csv", index=False)
    extract.team_venue_table(matches).to_csv(stats_dir / "team_venues.csv", index=False)
    plots.leaderboards(careers, stats_dir)
    print(f"  {len(matches)} matches, {careers.shape[0]} players -> {stats_dir}/")

    if not args.skip_plots:
        figs = plots.make_figures(teams, careers, args.out / "figures")
        print(f"  {len(figs)} figures -> {args.out / 'figures'}/")

    if not args.skip_model:
        report = model.run(scored, args.out / "model", test_seasons=args.test_seasons)
        print(f"  model trained on {len(report['train_seasons'])} season(s), "
              f"tested on {report['test_seasons']}")
        for name, m in report["metrics"].items():
            print(f"    {name:<12} MAE {m['mae']:>7.2f}   RMSE {m['rmse']:>7.2f}   "
                  f"per-match Spearman {m['mean_match_spearman']:.3f}")
        for base, v in report["model_vs_baseline"].items():
            print(f"    model - {base:<11} MAE {v['mae_diff']:+.2f} {v['mae_diff_95ci']}   "
                  f"Spearman {v['spearman_diff']:+.3f} {v['spearman_diff_95ci']}  (95% bootstrap CI)")


if __name__ == "__main__":
    main()
