"""Figures and leaderboards built from the derived tables."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # write files, never block on a window
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

MIN_BALLS_FACED = 120   # qualification for strike-rate leaderboards
MIN_BALLS_BOWLED = 120  # qualification for economy leaderboards


def _barh(series: pd.Series, title: str, xlabel: str, path: Path, fmt: str = "{:.0f}"):
    series = series.iloc[::-1]  # largest at the top
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(series) + 1.2))
    bars = ax.barh(series.index, series.values, color="#3b6ea5")
    ax.bar_label(bars, labels=[fmt.format(v) for v in series.values], padding=3, fontsize=9)
    ax.set_title(title, loc="left", fontsize=12)
    ax.set_xlabel(xlabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.margins(x=0.12)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def make_figures(teams: pd.DataFrame, careers: pd.DataFrame, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []

    def save(series, title, xlabel, name, fmt="{:.0f}"):
        p = out_dir / name
        _barh(series, title, xlabel, p, fmt)
        made.append(p)

    t = teams.set_index("team")
    save(t["matches_played"].sort_values(ascending=False),
         "Matches played by team", "Matches", "matches_played_by_team.png")
    save(t["win_pct"].dropna().sort_values(ascending=False),
         "Win % by team (no-results excluded)", "Win %", "win_pct_by_team.png", "{:.1f}")

    c = careers.set_index("player")
    save(c["runs"].nlargest(10), "Top 10 run scorers", "Runs", "top_run_scorers.png")
    save(c["wickets"].nlargest(10), "Top 10 wicket takers", "Wickets", "top_wicket_takers.png")
    save(c.loc[c["balls_faced"] >= MIN_BALLS_FACED, "strike_rate"].nlargest(10),
         f"Highest strike rate (min {MIN_BALLS_FACED} balls faced)", "Strike rate",
         "top_strike_rate.png", "{:.1f}")
    save(c.loc[c["legal_balls_bowled"] >= MIN_BALLS_BOWLED, "economy_rate"].nsmallest(10),
         f"Best economy (min {MIN_BALLS_BOWLED} legal balls)", "Runs per over",
         "best_economy.png", "{:.2f}")
    save(c.loc[c["matches"] >= 30, "avg_points"].nlargest(15),
         "Highest average fantasy points per match (min 30 matches)", "Points per match",
         "top_avg_fantasy_points.png", "{:.1f}")
    return made


def leaderboards(careers: pd.DataFrame, out_dir: Path, n: int = 10) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    bat_cols = ["player", "matches", "runs", "balls_faced", "strike_rate", "batting_average"]
    bowl_cols = ["player", "matches", "wickets", "legal_balls_bowled", "economy_rate", "bowling_average"]

    qual_bat = careers[careers["balls_faced"] >= MIN_BALLS_FACED]
    qual_bowl = careers[careers["legal_balls_bowled"] >= MIN_BALLS_BOWLED]

    batting = pd.concat({
        "most_runs": careers.nlargest(n, "runs")[bat_cols],
        "best_strike_rate": qual_bat.nlargest(n, "strike_rate")[bat_cols],
        "best_average": qual_bat.nlargest(n, "batting_average")[bat_cols],
    }, names=["leaderboard"]).reset_index(level=0)
    bowling = pd.concat({
        "most_wickets": careers.nlargest(n, "wickets")[bowl_cols],
        "best_economy": qual_bowl.nsmallest(n, "economy_rate")[bowl_cols],
        "best_average": qual_bowl[qual_bowl["wickets"] > 0].nsmallest(n, "bowling_average")[bowl_cols],
    }, names=["leaderboard"]).reset_index(level=0)

    batting.to_csv(out_dir / "best_batting.csv", index=False)
    bowling.to_csv(out_dir / "best_bowling.csv", index=False)
