"""Predict a player's fantasy points in their next match.

Design choices that matter more than the choice of regressor:

* **No leakage.** Every feature for a (player, match) row is computed only from
  that player's *earlier* matches (``shift(1)`` before every rolling window).
* **Time-based evaluation.** The model is trained on earlier seasons and tested
  on the most recent one(s); a random split would let it peek at the future.
* **Baselines.** A model is only interesting if it beats "career average so
  far" and "average of the last 5 matches", so both are reported alongside it.
* **Ranking metric.** Picking a fantasy XI is a ranking problem within a match,
  so the report includes the mean per-match Spearman correlation between
  predicted and actual points, not just MAE.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

FEATURES = [
    "prev_matches",
    "career_mean",
    "last5_mean",
    "last10_mean",
    "ewm_mean",
    "last5_bat_mean",
    "last5_bowl_mean",
    "last5_balls_faced",
    "last5_balls_bowled",
    "venue_mean",
    "days_since_last",
]
TARGET = "total_points"


def build_features(scored: pd.DataFrame) -> pd.DataFrame:
    """One row per (player, match) with features from prior matches only."""
    df = scored.sort_values(["player", "date", "match_id"]).copy()
    g = df.groupby("player", sort=False)

    def prior(col, fn):
        # shift(1) first so the current match never contributes to its own features
        return g[col].transform(lambda s: fn(s.shift(1)))

    df["prev_matches"] = g.cumcount()
    df["career_mean"] = prior(TARGET, lambda s: s.expanding().mean())
    df["last5_mean"] = prior(TARGET, lambda s: s.rolling(5, min_periods=1).mean())
    df["last10_mean"] = prior(TARGET, lambda s: s.rolling(10, min_periods=1).mean())
    df["ewm_mean"] = prior(TARGET, lambda s: s.ewm(halflife=5).mean())
    df["last5_bat_mean"] = prior("batting_points", lambda s: s.rolling(5, min_periods=1).mean())
    df["last5_bowl_mean"] = prior("bowling_points", lambda s: s.rolling(5, min_periods=1).mean())
    df["last5_balls_faced"] = prior("balls_faced", lambda s: s.rolling(5, min_periods=1).mean())
    df["last5_balls_bowled"] = prior("legal_balls_bowled", lambda s: s.rolling(5, min_periods=1).mean())
    df["days_since_last"] = g["date"].diff().dt.days

    gv = df.groupby(["player", "venue"], sort=False)[TARGET]
    df["venue_mean"] = gv.transform(lambda s: s.shift(1).expanding().mean())
    return df.sort_values(["date", "match_id", "player"]).reset_index(drop=True)


def _season_order(df: pd.DataFrame) -> list[str]:
    return df.groupby("season")["date"].min().sort_values().index.tolist()


def _per_match_spearman(df: pd.DataFrame, pred_col: str) -> float:
    vals = []
    for _, m in df.groupby("match_id"):
        if len(m) > 2 and m[pred_col].nunique() > 1 and m[TARGET].nunique() > 1:
            vals.append(m[pred_col].rank().corr(m[TARGET].rank()))
    return float(np.mean(vals)) if vals else float("nan")


def _bootstrap_vs(test: pd.DataFrame, a: str, b: str, n_boot: int = 2000, seed: int = 0) -> dict:
    """Paired bootstrap over test matches: is predictor ``a`` better than ``b``?

    Resamples whole matches (players in one match are not independent) and
    returns the difference a - b with a 95% interval, for MAE (negative = a
    better) and mean per-match Spearman (positive = a better).
    """
    per = []
    for _, m in test.groupby("match_id"):
        rho = lambda c: m[c].rank().corr(m[TARGET].rank()) if m[c].nunique() > 1 else np.nan
        per.append((len(m), (m[a] - m[TARGET]).abs().sum() - (m[b] - m[TARGET]).abs().sum(),
                    rho(a) - rho(b)))
    n, d_ae, d_rho = (np.array(x, dtype=float) for x in zip(*per))
    idx = np.random.default_rng(seed).integers(0, len(n), (n_boot, len(n)))
    mae_bs = d_ae[idx].sum(1) / n[idx].sum(1)
    rho_bs = np.nanmean(d_rho[idx], axis=1)
    ci = lambda x: [round(float(v), 3) for v in np.percentile(x, [2.5, 97.5])]
    return {
        "mae_diff": round(float(d_ae.sum() / n.sum()), 3), "mae_diff_95ci": ci(mae_bs),
        "spearman_diff": round(float(np.nanmean(d_rho)), 3), "spearman_diff_95ci": ci(rho_bs),
    }


def train_and_evaluate(
    scored: pd.DataFrame,
    test_seasons: int = 1,
    min_prev_matches: int = 1,
    random_state: int = 42,
):
    """Train on early seasons, evaluate on the last ``test_seasons``.

    Rows for a player's debut (no history) are dropped by default, because no
    method can do better than a constant for them.
    """
    feats = build_features(scored)
    feats = feats[feats["prev_matches"] >= min_prev_matches]

    seasons = _season_order(feats)
    if len(seasons) <= test_seasons:
        raise ValueError(f"Need more than {test_seasons} season(s); found {seasons}")
    test_set = set(seasons[-test_seasons:])
    train = feats[~feats["season"].isin(test_set)]
    test = feats[feats["season"].isin(test_set)].copy()

    model = HistGradientBoostingRegressor(
        max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
        l2_regularization=1.0, random_state=random_state,
    )
    model.fit(train[FEATURES], train[TARGET])
    test["pred_model"] = model.predict(test[FEATURES])
    fallback = train[TARGET].mean()
    test["pred_career_mean"] = test["career_mean"].fillna(fallback)
    test["pred_last5_mean"] = test["last5_mean"].fillna(fallback)

    report = {
        "train_seasons": [s for s in seasons if s not in test_set],
        "test_seasons": sorted(test_set, key=seasons.index),
        "n_train_rows": int(len(train)),
        "n_test_rows": int(len(test)),
        "metrics": {},
    }
    for name in ("pred_model", "pred_career_mean", "pred_last5_mean"):
        err = test[name] - test[TARGET]
        report["metrics"][name.removeprefix("pred_")] = {
            "mae": round(float(err.abs().mean()), 3),
            "rmse": round(float(np.sqrt((err ** 2).mean())), 3),
            "mean_match_spearman": round(_per_match_spearman(test, name), 3),
        }
    report["n_test_matches"] = int(test["match_id"].nunique())
    report["model_vs_baseline"] = {
        base: _bootstrap_vs(test, "pred_model", f"pred_{base}")
        for base in ("career_mean", "last5_mean")
    }
    return model, test, report


def run(scored: pd.DataFrame, out_dir: Path, test_seasons: int = 1) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    _, test, report = train_and_evaluate(scored, test_seasons=test_seasons)
    cols = ["match_id", "date", "season", "team", "player", TARGET,
            "pred_model", "pred_career_mean", "pred_last5_mean"]
    test[cols].round({"pred_model": 2, "pred_career_mean": 2, "pred_last5_mean": 2}).to_csv(out_dir / "test_predictions.csv", index=False)
    (out_dir / "model_report.json").write_text(json.dumps(report, indent=2))
    return report
