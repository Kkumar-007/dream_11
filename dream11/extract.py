"""Parse Cricsheet ball-by-ball JSON into per-player, per-match statistics.

Every row of the output describes one player in one match. Career numbers,
fantasy points and model features are all derived from this table, so the
cricket accounting rules live here and nowhere else:

* A wide is not a ball faced. A no-ball is.
* Only legal deliveries (no wide, no no-ball) count towards a bowler's overs.
* Byes, leg byes and penalty runs are not charged to the bowler.
* Run outs, retirements and similar dismissals are not bowler wickets.
* Super-over innings are skipped (fantasy platforms do not score them).
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Iterable

import pandas as pd

# Dismissal kinds credited to the bowler.
BOWLER_WICKET_KINDS = {
    "bowled",
    "caught",
    "caught and bowled",
    "lbw",
    "stumped",
    "hit wicket",
}

# Franchises that changed name. Merging them gives one row per franchise in
# team-level tables; pass ``merge_renamed_teams=False`` to keep them apart.
TEAM_ALIASES = {
    "Delhi Daredevils": "Delhi Capitals",
    "Kings XI Punjab": "Punjab Kings",
    "Royal Challengers Bangalore": "Royal Challengers Bengaluru",
    "Rising Pune Supergiants": "Rising Pune Supergiant",
}

PLAYER_MATCH_COLUMNS = [
    "match_id", "date", "season", "venue", "team", "opponent", "player",
    "runs", "balls_faced", "fours", "sixes", "dismissed",
    "legal_balls_bowled", "runs_conceded", "wickets", "bowled_lbw",
    "dot_balls", "maidens", "catches", "stumpings",
    "run_outs_direct", "run_outs_indirect",
]


def normalise_venue(name: str) -> str:
    """Collapse spelling variants such as 'M.Chinnaswamy Stadium, Bengaluru'.

    Drops the city suffix after the first comma and tidies punctuation.
    It does not merge grounds that were renamed (e.g. Feroz Shah Kotla and
    Arun Jaitley Stadium).
    """
    base = name.split(",")[0]
    base = re.sub(r"\.\s*", " ", base)
    return re.sub(r"\s+", " ", base).strip()


def _team(name: str, merge: bool) -> str:
    return TEAM_ALIASES.get(name, name) if merge else name


def _new_player_row() -> dict:
    return defaultdict(int)


def parse_match(data: dict, match_id: str, merge_renamed_teams: bool = True) -> list[dict]:
    """Return one stats dict per player who took part in the match."""
    info = data["info"]
    teams = [_team(t, merge_renamed_teams) for t in info["teams"]]
    date = info.get("dates", [None])[0]
    season = str(info.get("season", ""))
    venue = normalise_venue(info.get("venue", "Unknown"))

    stats: dict[str, dict] = defaultdict(_new_player_row)
    player_team: dict[str, str] = {}
    listed: set[str] = set()

    # Everyone in the announced XI (plus listed substitutes) gets a row, even
    # if they never batted or bowled: they still earn line-up points.
    for raw_team, players in info.get("players", {}).items():
        team = _team(raw_team, merge_renamed_teams)
        for p in players:
            player_team[p] = team
            listed.add(p)
            stats[p]  # touch to create the row

    for innings in data.get("innings", []):
        if innings.get("super_over"):
            continue
        batting_team = _team(innings["team"], merge_renamed_teams)
        bowling_team = next((t for t in teams if t != batting_team), None)

        for over in innings.get("overs", []):
            # (bowler) -> [legal balls, runs conceded] within this over, for maidens
            over_tally: dict[str, list[int]] = defaultdict(lambda: [0, 0])

            for d in over.get("deliveries", []):
                batter, bowler = d["batter"], d["bowler"]
                player_team.setdefault(batter, batting_team)
                if bowling_team:
                    player_team.setdefault(bowler, bowling_team)

                extras = d.get("extras", {})
                is_wide = "wides" in extras
                is_noball = "noballs" in extras
                legal = not (is_wide or is_noball)
                bat_runs = d["runs"]["batter"]
                not_bowler_runs = (
                    extras.get("byes", 0) + extras.get("legbyes", 0) + extras.get("penalty", 0)
                )
                conceded = d["runs"]["total"] - not_bowler_runs

                b = stats[batter]
                b["runs"] += bat_runs
                if not is_wide:
                    b["balls_faced"] += 1
                if bat_runs == 4 and not d["runs"].get("non_boundary"):
                    b["fours"] += 1
                elif bat_runs == 6:
                    b["sixes"] += 1

                w = stats[bowler]
                w["runs_conceded"] += conceded
                if legal:
                    w["legal_balls_bowled"] += 1
                    if conceded == 0:
                        w["dot_balls"] += 1
                    over_tally[bowler][0] += 1
                over_tally[bowler][1] += conceded

                for wk in d.get("wickets", []):
                    kind = wk.get("kind", "")
                    out = wk.get("player_out")
                    if out:
                        stats[out]["dismissed"] += 1
                    if kind in BOWLER_WICKET_KINDS:
                        w["wickets"] += 1
                        if kind in ("bowled", "lbw"):
                            w["bowled_lbw"] += 1
                    # Substitute fielders (12th men) score nothing on fantasy
                    # platforms unless they are part of the listed squad
                    # (e.g. an Impact Player).
                    fielders = [
                        f.get("name") for f in wk.get("fielders", [])
                        if f.get("name") and not (f.get("substitute") and f.get("name") not in listed)
                    ]
                    if kind == "caught" and fielders:
                        stats[fielders[0]]["catches"] += 1
                    elif kind == "caught and bowled":
                        w["catches"] += 1
                    elif kind == "stumped" and fielders:
                        stats[fielders[0]]["stumpings"] += 1
                    elif kind == "run out":
                        # Cricsheet doesn't record "direct hit"; one fielder named
                        # is the closest available proxy.
                        if len(fielders) == 1:
                            stats[fielders[0]]["run_outs_direct"] += 1
                        else:
                            for f in fielders[-2:]:
                                stats[f]["run_outs_indirect"] += 1

            for bowler, (balls, runs) in over_tally.items():
                if balls == 6 and runs == 0:
                    stats[bowler]["maidens"] += 1

    rows = []
    for player, s in stats.items():
        team = player_team.get(player)
        row = {c: s.get(c, 0) for c in PLAYER_MATCH_COLUMNS[7:]}
        row["dismissed"] = int(row["dismissed"] > 0)
        row.update(
            match_id=match_id,
            date=date,
            season=season,
            venue=venue,
            team=team,
            opponent=next((t for t in teams if t != team), None),
            player=player,
        )
        rows.append(row)
    return rows


def match_summary(data: dict, match_id: str, merge_renamed_teams: bool = True) -> dict:
    info = data["info"]
    teams = [_team(t, merge_renamed_teams) for t in info["teams"]]
    outcome = info.get("outcome", {})
    winner = outcome.get("winner")
    return {
        "match_id": match_id,
        "date": info.get("dates", [None])[0],
        "season": str(info.get("season", "")),
        "venue": normalise_venue(info.get("venue", "Unknown")),
        "team1": teams[0],
        "team2": teams[1] if len(teams) > 1 else None,
        "winner": _team(winner, merge_renamed_teams) if winner else None,
        "result": outcome.get("result", "win" if winner else "unknown"),
    }


def load_matches(paths: Iterable[Path], merge_renamed_teams: bool = True):
    """Parse many Cricsheet files. Returns (player_match_df, matches_df)."""
    player_rows, match_rows, skipped = [], [], []
    for path in sorted(Path(p) for p in paths):
        with open(path) as fh:
            data = json.load(fh)
        if "info" not in data or "innings" not in data:
            skipped.append(path.name)
            continue
        mid = path.stem
        player_rows.extend(parse_match(data, mid, merge_renamed_teams))
        match_rows.append(match_summary(data, mid, merge_renamed_teams))
    if skipped:
        print(f"Skipped {len(skipped)} file(s) without 'info'/'innings': {skipped[:5]}")

    pm = pd.DataFrame(player_rows, columns=PLAYER_MATCH_COLUMNS)
    matches = pd.DataFrame(match_rows)
    for df in (pm, matches):
        if not df.empty:
            df["date"] = pd.to_datetime(df["date"])
    pm = pm.sort_values(["date", "match_id", "team", "player"]).reset_index(drop=True)
    matches = matches.sort_values(["date", "match_id"]).reset_index(drop=True)
    return pm, matches


def team_table(matches: pd.DataFrame) -> pd.DataFrame:
    """Matches, wins, no-results and win % per team (win % excludes no-results)."""
    long = pd.concat(
        [matches.rename(columns={"team1": "team"}), matches.rename(columns={"team2": "team"})]
    )[["team", "winner", "result"]]
    long = long.dropna(subset=["team"])
    g = long.groupby("team")
    out = pd.DataFrame(
        {
            "matches_played": g.size(),
            "wins": g.apply(lambda x: (x["winner"] == x.name).sum(), include_groups=False),
            "no_results": g.apply(lambda x: (x["result"] == "no result").sum(), include_groups=False),
        }
    )
    decided = out["matches_played"] - out["no_results"]
    out["win_pct"] = (100 * out["wins"] / decided.where(decided > 0)).round(1)
    return out.sort_values("win_pct", ascending=False).reset_index()


def team_venue_table(matches: pd.DataFrame) -> pd.DataFrame:
    """Long-format (team, venue, matches) table."""
    long = pd.concat(
        [matches[["team1", "venue"]].rename(columns={"team1": "team"}),
         matches[["team2", "venue"]].rename(columns={"team2": "team"})]
    ).dropna()
    return (
        long.value_counts(["team", "venue"]).rename("matches").reset_index()
        .sort_values(["team", "matches"], ascending=[True, False])
    )
