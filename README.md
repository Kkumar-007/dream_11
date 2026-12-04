# IPL Fantasy Cricket Analytics

[![tests](https://github.com/Kkumar-007/ipl-fantasy-analytics/actions/workflows/tests.yml/badge.svg)](https://github.com/Kkumar-007/ipl-fantasy-analytics/actions/workflows/tests.yml)
[![Open the dashboard](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://ipl-fantasy-analytics.streamlit.app)

**Live dashboard: [ipl-fantasy-analytics.streamlit.app](https://ipl-fantasy-analytics.streamlit.app)**. Model results, a career leaderboard, a player explorer and team records, all from the full 2008–2026 run.

Turn ball-by-ball IPL data from [Cricsheet](https://cricsheet.org) into:

- **Per-match fantasy points** for every player, using a configurable T20 points system based on Dream11's
- **Career and team statistics**, plus batting and bowling leaderboards
- **A model that predicts next-match fantasy points**, evaluated on a held-out season against simple baselines

```
Cricsheet JSON ──► per-player, per-match stats ──► fantasy points ──► career / team tables + figures
                                                                └──► next-match points model
```

> Not affiliated with or endorsed by Dream11. "Dream11" is used here only to name the points system being modelled.

---

## Quick start

```bash
git clone https://github.com/Kkumar-007/ipl-fantasy-analytics.git
cd ipl-fantasy-analytics
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Download the IPL data (**JSON** format) from <https://cricsheet.org/matches/> and unzip it into `data/ipl_json/`:

```bash
mkdir -p data && cd data
curl -LO https://cricsheet.org/downloads/ipl_json.zip
unzip ipl_json.zip -d ipl_json && cd ..
```

Run the whole pipeline:

```bash
python -m dream11 --data-dir data/ipl_json --out outputs
```

Useful flags:

| Flag | What it does |
|---|---|
| `--rules my_rules.json` | Override any part of the points system (see [Scoring](#scoring)) |
| `--test-seasons 2` | Hold out the last two seasons for model evaluation instead of one |
| `--keep-renamed-teams` | Keep e.g. *Delhi Daredevils* and *Delhi Capitals* as separate teams |
| `--skip-model`, `--skip-plots` | Run only part of the pipeline |

## Outputs

```
outputs/
├── statistics/
│   ├── player_match_points.csv   one row per player per match: raw stats + batting/bowling/fielding/total points
│   ├── player_career_stats.csv   one row per player: totals, strike rate, averages, economy, avg points per match
│   ├── team_statistics.csv       matches, wins, no-results, win % per team
│   ├── team_venues.csv           matches per (team, venue)
│   ├── matches.csv               one row per match: date, season, venue, teams, result
│   ├── best_batting.csv          most runs / best strike rate / best average (qualified)
│   └── best_bowling.csv          most wickets / best economy / best average (qualified)
├── figures/                      7 bar charts (team records, top batters/bowlers, top fantasy averages)
└── model/
    ├── model_report.json         MAE, RMSE and per-match rank correlation, model vs baselines
    └── test_predictions.csv      predicted vs actual points for every held-out player-match
```

`player_match_points.csv` is the central table. Everything else is derived from it, so it is the one to load for your own analysis.

## Results

All 1,243 IPL matches on Cricsheet, 2008 to May 2026.

<p float="left">
  <img src="docs/figures/top_avg_fantasy_points.png" width="49%" />
  <img src="docs/figures/win_pct_by_team.png" width="49%" />
</p>
<p float="left">
  <img src="docs/figures/top_run_scorers.png" width="49%" />
  <img src="docs/figures/top_wicket_takers.png" width="49%" />
</p>

### Predicting next-match fantasy points

Trained on 2008–2025, tested on the 2026 season (74 matches, 1,733 player-matches with at least one previous appearance):

| Predictor | MAE | RMSE | Mean per-match Spearman |
|---|---|---|---|
| Gradient-boosted model | **35.5** | **45.2** | **0.223** |
| Career average so far | 36.2 | 45.9 | 0.205 |
| Average of last 5 matches | 38.4 | 49.1 | 0.149 |

Paired bootstrap over test matches (95% intervals, in `model_report.json`):

- **Model vs career average:** MAE lower by 0.70 points [0.19, 1.22]; ranking correlation higher by 0.018 [−0.008, 0.047], which is not distinguishable from zero.
- **Model vs last-5 average:** MAE lower by 2.95 [2.12, 3.77]; ranking correlation higher by 0.075 [0.042, 0.108].

Holding out three seasons instead of one (`--test-seasons 3`) gives the same ordering.

**What this says.** A player's long-run average carries almost all of the signal in these features; the model adds a small, real improvement in error but no reliable improvement in *ranking* players, which is what team selection needs. Recent form is a worse guide than the career average: over five matches, T20 fantasy scores are mostly noise. A rank correlation of about 0.2 also means that most of the variation in a match is not predictable from a player's own history. Batting position, the opposition's attack and venue conditions are the obvious next inputs.

## Dashboard

The live dashboard is a Streamlit app in [`app/streamlit_app.py`](app/streamlit_app.py). It reads small, display-ready tables from `app/data/`, so it starts quickly and never re-runs the pipeline.

Run it locally:

```bash
pip install -r app/requirements.txt
streamlit run app/streamlit_app.py
```

After a new pipeline run, refresh its data and commit `app/data/`; the hosted app redeploys on push:

```bash
python -m dream11 --data-dir data/ipl_json --out outputs
python -m dream11.app_data --out outputs --dest app/data
```

## How it works

### 1. Extraction ([`dream11/extract.py`](dream11/extract.py))

Each Cricsheet match file is turned into one row per player. The cricket accounting follows the Laws, not just the raw delivery count:

| Rule | Why it matters |
|---|---|
| Wides are not balls faced; no-balls are | Otherwise strike rates are understated |
| Only legal deliveries count towards a bowler's overs | Otherwise economy rates are understated |
| Byes, leg byes and penalty runs are not charged to the bowler | Otherwise economy rates are overstated |
| Run outs and retirements are not bowler wickets | Otherwise wicket counts and points are inflated |
| A four that was run (`non_boundary`) is not a boundary | Avoids awarding boundary bonuses wrongly |
| Super-over innings are excluded | Fantasy platforms don't score them |
| Substitute fielders outside the listed squad score nothing | 12th men aren't in anyone's fantasy team |
| Maidens are counted per bowler per over | Handles overs split between two bowlers |

Venue names are lightly normalised (`M.Chinnaswamy Stadium, Bengaluru` → `M Chinnaswamy Stadium`). Renamed franchises are merged by default; see `TEAM_ALIASES` in the same file.

### 2. Scoring ([`dream11/scoring.py`](dream11/scoring.py))

Points are computed **per match** and only then summed or averaged. That ordering matters: a century bonus or a strike-rate band only makes sense for a single innings, not for a career total.

The default rules (`T20_RULES`) follow the T20 table on Dream11's points-system page as of December 2026:

| Batting | | Bowling | | Fielding | |
|---|---|---|---|---|---|
| Run | +1 | Dot ball | +1 | Catch | +8 |
| Boundary bonus | +4 | Wicket (not run out) | +30 | 3-catch bonus | +4 |
| Six bonus | +6 | LBW / bowled bonus | +8 | Stumping | +12 |
| 25 / 50 / 75 / 100 runs | +4 / +8 / +12 / +16 | 3 / 4 / 5 wicket haul | +4 / +8 / +12 | Run out (direct) | +12 |
| Duck | −2 | Maiden | +12 | Run out (assisted) | +6 |

Plus +4 for being in the playing XI, economy-rate bands (minimum 2 overs) and strike-rate bands (minimum 10 balls). Milestone and haul bonuses are not cumulative: only the highest reached applies.

Platforms change these numbers often. To use different values, write only the parts you want to change to a JSON file:

```json
{ "bowling": { "wicket": 25 }, "economy": { "min_balls": 12, "bands": [[0, 5, 6], [5, 6, 4]] } }
```

and pass it with `--rules`.

**Approximations.** Cricsheet records neither player roles nor whether a run out was a direct hit, so: the duck penalty and strike-rate points apply to every player (Dream11 exempts specialist bowlers), and a run out with a single named fielder is treated as a direct hit.

### 3. Prediction ([`dream11/model.py`](dream11/model.py))

The task: given everything known *before* a match, predict how many fantasy points a player will score in it.

- **Features** (all computed from earlier matches only): matches played so far, career mean, last-5 and last-10 means, exponentially weighted mean, recent batting and bowling points, recent balls faced and bowled, mean at this venue, days since the last match.
- **Split:** train on earlier seasons, test on the most recent one(s). A random split would leak future form into training.
- **Model:** scikit-learn `HistGradientBoostingRegressor`, which handles the missing values a player's first few matches produce.
- **Baselines:** "career average so far" and "average of last 5 matches". The model is only worth using if it beats these.
- **Metrics:** MAE and RMSE, plus the **mean per-match Spearman correlation** between predicted and actual points. Choosing a fantasy XI is a ranking problem within one match, so the rank metric is the one closest to the real use case.

Results are written to `outputs/model/model_report.json`, including paired bootstrap intervals for the model-minus-baseline differences; see [Results](#results) for the current numbers.

## Project structure

```
dream11/
├── extract.py      Cricsheet JSON → per-player-per-match DataFrame; team and venue tables
├── scoring.py      configurable points rules, per-match scoring, career aggregation
├── model.py        leak-free features, time-based split, model + baselines
├── plots.py        figures and leaderboards
├── app_data.py     exports the tables the dashboard reads
└── __main__.py     command-line interface
app/                Streamlit dashboard (streamlit_app.py) and its data
tests/              unit tests on a hand-built match + an end-to-end run on synthetic data
notebooks/          the original exploratory notebook (archived; see the note at its top)
```

## Tests

```bash
pip install pytest
pytest
```

The tests use a hand-built match that contains every tricky case (wides, no-balls, byes, leg byes, a four that was run, stumpings, caught-and-bowled, direct and assisted run outs, a substitute fielder, a maiden and a super over) and check each derived number by hand. A separate test confirms that changing a player's score in a match leaves that match's features unchanged, i.e. that the model cannot see the answer. The suite runs on every push via GitHub Actions.

## Roadmap

- Batting position, opposition bowling strength and toss result as model features
- Player roles (from squad lists) so bowler exemptions in the rules can be applied
- A team-selection step: pick the best XI under the platform's credit and per-team constraints from predicted points

## Data and acknowledgements

Ball-by-ball data comes from [Cricsheet](https://cricsheet.org), maintained by Stephen Rushe. It is released under the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/), so credit Cricsheet if you publish results built on it. Raw data is not stored in this repository.
