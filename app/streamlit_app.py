"""IPL fantasy-cricket results dashboard.

Run locally:   streamlit run app/streamlit_app.py
Refresh data:  python -m dream11 --data-dir data/ipl_json --out outputs
               python -m dream11.app_data --out outputs --dest app/data
"""

from __future__ import annotations

from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DATA = Path(__file__).parent / "data"
REPO = "https://github.com/Kkumar-007/ipl-fantasy-analytics"
BLUE, ORANGE = "#3b6ea5", "#d9822b"
MUTED, GRID, REF = "#6b6b66", "#ecebe6", "#a8a69f"

st.set_page_config(page_title="IPL Fantasy Cricket Analytics", page_icon="🏏", layout="centered")

st.html("""
<style>
  .block-container { max-width: 1040px; padding-top: 2.2rem; }
  [data-testid="stMetricValue"] { font-family: "Source Serif 4", serif; }
  [data-testid="stMetricLabel"] p { color: #6b6b66; }
  .kicker { color: #6b6b66; font-size: 0.85rem; letter-spacing: .02em; margin-bottom: -0.6rem; }
  .lede { font-size: 1.15rem; line-height: 1.6; max-width: 62ch; }
  .sub { color: #6b6b66; line-height: 1.55; max-width: 72ch; margin-top: -0.4rem; }
  .sub b, .lede b { color: #1f1f1d; font-variant-numeric: tabular-nums; }
  h1 { font-size: 2.6rem !important; line-height: 1.15 !important; }
  h2 { font-size: 1.45rem !important; padding-top: 1.6rem !important; }
  h3 { font-size: 1.05rem !important; font-family: Inter, sans-serif !important; font-weight: 600 !important; }
</style>
""")


# ---------------------------------------------------------------- data ----
@st.cache_data
def load():
    pm = pd.read_csv(DATA / "player_match_points.csv.gz", parse_dates=["date"])
    return {
        "pm": pm,
        "career": pd.read_csv(DATA / "player_career.csv"),
        "teams": pd.read_csv(DATA / "team_records.csv"),
        "metrics": pd.read_csv(DATA / "model_metrics.csv"),
        "versus": pd.read_csv(DATA / "model_vs_baseline.csv"),
        "preds": pd.read_csv(DATA / "test_predictions.csv", parse_dates=["date"]),
    }


d = load()
pm, career, teams, metrics, versus, preds = (d[k] for k in ("pm", "career", "teams", "metrics", "versus", "preds"))
model = metrics.set_index("key").loc["model"]
vs_career = versus.set_index("key").loc["career_mean"]
years = pm["date"].dt.year


def style(chart: alt.Chart) -> alt.Chart:
    return (
        chart.configure_view(stroke=None)
        .configure_axis(grid=True, gridColor=GRID, domain=False, tickColor=GRID, labelColor=MUTED,
                        titleColor=MUTED, labelFontSize=11, titleFontSize=11, titleFontWeight="normal",
                        labelFont="Inter", titleFont="Inter")
        .configure_text(font="Inter")
    )


# ---------------------------------------------------------------- intro ---
st.html(f'<p class="kicker">IPL {years.min()}–{years.max()} · ball-by-ball data from Cricsheet</p>')
st.title("How predictable are IPL fantasy points?")
rank_clause = ("also ranks players within a match more reliably" if vs_career.spearman_lo > 0
               else "ranks players within a match no more reliably")
st.html(
    f'<p class="lede">A model trained on each player\'s earlier matches predicts their next-match fantasy '
    f"points with an average error of <b>{model.mae:.1f}</b> points. That is only "
    f"<b>{-vs_career.mae_diff:.2f}</b> points better than simply using the player's career average, "
    f"and it {rank_clause}.</p>"
)

cols = st.columns(4)
for col, (label, value) in zip(cols, [
    ("Matches", pm["match_id"].nunique()),
    ("Players", pm["player"].nunique()),
    ("Seasons", years.nunique()),
    ("Player-match scores", len(pm)),
]):
    col.metric(label, f"{value:,}", border=True)

# ---------------------------------------------------------------- model ---
test_years = ", ".join(sorted(preds["date"].dt.year.astype(str).unique()))
st.header("Predicting next-match points, tested on a season the model never saw")
st.html(
    f'<p class="sub">Trained on earlier seasons and tested on <b>{test_years}</b> '
    f'(<b>{preds["match_id"].nunique()}</b> matches). Every input uses only matches played before the one '
    "being predicted. MAE is the average miss in points; rank correlation measures how well each predictor "
    "orders the players within a match, which is what picking a fantasy team needs.</p>"
)

with st.container(border=True):
    st.dataframe(
        metrics[["predictor", "mae", "rmse", "mean_match_spearman"]],
        hide_index=True, width="stretch",
        column_config={
            "predictor": st.column_config.TextColumn("Predictor"),
            "mae": st.column_config.NumberColumn("MAE (points)", format="%.2f"),
            "rmse": st.column_config.NumberColumn("RMSE", format="%.2f"),
            "mean_match_spearman": st.column_config.NumberColumn("Rank correlation", format="%.3f"),
        },
    )

left, right = st.columns(2)
with left, st.container(border=True):
    st.subheader("How much better is the model than each baseline?")
    st.html('<p class="sub">Dots are the model\'s improvement; bars are 95% bootstrap intervals over test '
            "matches. An interval that crosses the dashed zero line means no reliable difference.</p>")
    rows = []
    for _, r in versus.iterrows():
        rows.append({"metric": "Lower error (points)", "baseline": "vs " + r.baseline.lower(),
                     "v": -r.mae_diff, "lo": -r.mae_hi, "hi": -r.mae_lo, "label": f"{-r.mae_diff:+.2f}"})
        rows.append({"metric": "Better ranking (correlation)", "baseline": "vs " + r.baseline.lower(),
                     "v": r.spearman_diff, "lo": r.spearman_lo, "hi": r.spearman_hi,
                     "label": f"{r.spearman_diff:+.3f}"})
    diff = pd.DataFrame(rows)
    diff["zero"] = 0.0
    for metric in diff["metric"].unique():
        sub = diff[diff["metric"] == metric]
        ext = max(abs(sub[["lo", "hi"]]).max().max(), 1e-9) * 1.3
        xs = alt.Scale(domain=[-ext, ext])
        y = alt.Y("baseline:N", title=None, axis=alt.Axis(grid=False, labelLimit=220, labelColor="#1f1f1d"))
        tip = [alt.Tooltip("baseline:N", title="Comparison"), alt.Tooltip("v:Q", title="Estimate", format="+.3f"),
               alt.Tooltip("lo:Q", title="95% low", format="+.3f"), alt.Tooltip("hi:Q", title="95% high", format="+.3f")]
        base = alt.Chart(sub).encode(y=y)
        chart = alt.layer(
            base.mark_rule(strokeDash=[3, 3], color=REF).encode(x=alt.X("zero:Q", scale=xs, title=None)),
            base.mark_rule(strokeWidth=5, opacity=0.35, color=BLUE).encode(x=alt.X("lo:Q", scale=xs), x2="hi:Q", tooltip=tip),
            base.mark_circle(size=90, opacity=1, color=BLUE).encode(x=alt.X("v:Q", scale=xs), tooltip=tip),
            base.mark_text(dx=7, align="left", color="#1f1f1d", fontSize=11).encode(x=alt.X("hi:Q", scale=xs), text="label:N"),
        ).properties(height=alt.Step(34), title=alt.Title(metric, anchor="start", fontSize=12, fontWeight=500, color="#1f1f1d"))
        st.altair_chart(style(chart), width="stretch")

with right, st.container(border=True):
    st.subheader("Predicted vs actual points")
    st.html('<p class="sub">Test player-matches split into ten equal groups by the model\'s prediction. '
            "Points on the dashed line would mean predictions are right on average.</p>")
    cal = preds[["pred_model", "total_points"]].dropna().sort_values("pred_model").reset_index(drop=True)
    cal["group"] = pd.qcut(cal.index, 10, labels=list(range(1, 11))).astype(int)
    cal = cal.groupby("group").agg(predicted=("pred_model", "mean"), actual=("total_points", "mean"),
                                   n=("total_points", "size")).reset_index().round(1)
    top = float(max(cal["predicted"].max(), cal["actual"].max()) * 1.1)
    scale = alt.Scale(domain=[0, top], nice=True)
    tip = [alt.Tooltip("group:O", title="Group"), alt.Tooltip("n:Q", title="Player-matches"),
           alt.Tooltip("predicted:Q", title="Predicted", format=".1f"), alt.Tooltip("actual:Q", title="Actual", format=".1f")]
    chart = (
        alt.Chart(pd.DataFrame({"a": [0, top]})).mark_line(strokeDash=[4, 4], color=REF)
        .encode(x=alt.X("a:Q", scale=scale), y=alt.Y("a:Q", scale=scale))
        + alt.Chart(cal).mark_line(color=BLUE, strokeWidth=2).encode(
            x=alt.X("predicted:Q", scale=scale, title="Mean predicted points"),
            y=alt.Y("actual:Q", scale=scale, title="Mean actual points"))
        + alt.Chart(cal).mark_circle(size=70, color=BLUE, opacity=1).encode(x="predicted:Q", y="actual:Q", tooltip=tip)
    ).properties(height=300)
    st.altair_chart(style(chart), width="stretch")
    spread_pred = cal["predicted"].max() - cal["predicted"].min()
    spread_act = cal["actual"].max() - cal["actual"].min()
    if spread_pred < spread_act:
        st.caption(f"Predictions span {spread_pred:.0f} points across the groups while actual results span "
                   f"{spread_act:.0f}: the model is cautious and underrates the best performers.")

# ---------------------------------------------------------- leaderboard ---
st.header("Career fantasy leaderboard")
st.html('<p class="sub">Points use the Dream11 T20 system, scored match by match and then added up. Choose a '
        "minimum number of matches so short careers don't dominate the averages. Economy is shown only for "
        "players who have bowled at least 10 overs.</p>")
c1, c2, _ = st.columns([1, 1, 2])
min_matches = c1.selectbox("Minimum matches", [10, 30, 50, 100], index=1)
sort_labels = {"avg_points": "Points per match", "total_points": "Total points", "runs": "Runs", "wickets": "Wickets"}
sort_by = c2.selectbox("Rank by", list(sort_labels), format_func=sort_labels.get)
board = career[career["matches"] >= min_matches].sort_values(sort_by, ascending=False).head(25).copy()
board["economy"] = [f"{e:.2f}" if b >= 60 and pd.notna(e) else "–"
                    for e, b in zip(board["economy_rate"], board["legal_balls_bowled"])]
board.insert(0, "rank", range(1, len(board) + 1))
with st.container(border=True):
    st.dataframe(
        board[["rank", "player", "matches", "avg_points", "total_points", "runs", "strike_rate", "wickets", "economy"]],
        hide_index=True, width="stretch", height=35 * (len(board) + 1) + 3,
        column_config={
            "rank": st.column_config.NumberColumn("#", width="small"),
            "player": st.column_config.TextColumn("Player"),
            "matches": st.column_config.NumberColumn("Matches"),
            "avg_points": st.column_config.NumberColumn("Points / match", format="%.2f"),
            "total_points": st.column_config.NumberColumn("Total points", format="%d"),
            "runs": st.column_config.NumberColumn("Runs", format="%d"),
            "strike_rate": st.column_config.NumberColumn("Strike rate", format="%.2f"),
            "wickets": st.column_config.NumberColumn("Wickets", format="%d"),
            "economy": st.column_config.TextColumn("Economy", width="small"),
        },
    )

# ------------------------------------------------------- player explorer ---
st.header("Player explorer")
st.html('<p class="sub">Every match a player has played, with their average for each season. The spread of the '
        "dots is why a single match is so hard to predict.</p>")
eligible = career[career["matches"] >= 20].sort_values("player")
default = career.loc[career["total_points"].idxmax(), "player"]
names = eligible["player"].tolist()
player = st.selectbox("Player", names, index=names.index(default) if default in names else 0,
                      format_func=lambda p: f"{p} ({int(eligible.set_index('player').at[p, 'matches'])} matches)")
me = career.set_index("player").loc[player]
games = pm[pm["player"] == player].copy()
best = games.loc[games["total_points"].idxmax()]
with st.container(border=True):
    m = st.columns(5)
    m[0].metric("Matches", f"{int(me.matches)}")
    m[1].metric("Points per match", f"{me.avg_points:.2f}")
    m[2].metric("Runs", f"{int(me.runs):,}")
    m[3].metric("Wickets", f"{int(me.wickets)}")
    m[4].metric("Best match", f"{int(best.total_points)}",
                help=f"{best.date:%d %b %Y} vs {best.opponent}: {int(best.runs)} runs, {int(best.wickets)} wickets")
    games["year"] = games["date"].dt.year
    seasons = games.groupby("year").agg(avg=("total_points", "mean"), n=("total_points", "size"),
                                        mid=("date", "median")).reset_index()
    seasons["avg"] = seasons["avg"].round(1)
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%Y", tickCount="year"))
    chart = (
        alt.Chart(games).mark_circle(size=28, opacity=0.4, color=BLUE).encode(
            x=x, y=alt.Y("total_points:Q", title="Fantasy points"),
            tooltip=[alt.Tooltip("date:T", title="Date", format="%d %b %Y"), alt.Tooltip("opponent:N", title="Opponent"),
                     alt.Tooltip("total_points:Q", title="Points"), alt.Tooltip("runs:Q", title="Runs"),
                     alt.Tooltip("wickets:Q", title="Wickets")])
        + alt.Chart(seasons).mark_line(color=ORANGE, strokeWidth=2.5, point=alt.OverlayMarkDef(size=55, color=ORANGE))
        .encode(x=alt.X("mid:T"), y="avg:Q",
                tooltip=[alt.Tooltip("year:O", title="Season"), alt.Tooltip("avg:Q", title="Points per match", format=".1f"),
                         alt.Tooltip("n:Q", title="Matches")])
    ).properties(height=340)
    st.altair_chart(style(chart), width="stretch")
    st.caption("Blue dots: one match each. Orange line: season average.")

# ---------------------------------------------------------------- teams ---
st.header("Team records")
st.html('<p class="sub">Share of decided matches won; no-results are left out. Renamed franchises are merged '
        "(for example, Delhi Daredevils into Delhi Capitals).</p>")
t = teams.dropna(subset=["win_pct"]).sort_values("win_pct", ascending=False)
y = alt.Y("team:N", sort="-x", title=None, axis=alt.Axis(grid=False, labelLimit=240, labelFontSize=12, labelColor="#1f1f1d"))
tip = [alt.Tooltip("team:N", title="Team"), alt.Tooltip("win_pct:Q", title="Win %", format=".1f"),
       alt.Tooltip("wins:Q", title="Wins"), alt.Tooltip("matches_played:Q", title="Matches")]
chart = (
    alt.Chart(t).mark_bar(color=BLUE, cornerRadiusEnd=2, height=16).encode(
        x=alt.X("win_pct:Q", title="Win %", scale=alt.Scale(domain=[0, float(t["win_pct"].max()) * 1.12])), y=y, tooltip=tip)
    + alt.Chart(t).mark_text(align="left", dx=5, fontSize=11, color="#1f1f1d").encode(
        x="win_pct:Q", y=y, text=alt.Text("win_pct:Q", format=".1f"))
    + alt.Chart(pd.DataFrame({"x": [50]})).mark_rule(strokeDash=[3, 3], color=REF).encode(x="x:Q")
).properties(height=26 * len(t))
with st.container(border=True):
    st.altair_chart(style(chart), width="stretch")

# ---------------------------------------------------------------- about ---
with st.expander("How the numbers are made"):
    st.markdown(f"""
Match data comes from [Cricsheet](https://cricsheet.org) (Open Data Commons Attribution License).
The code, tests and full method are on [GitHub]({REPO}).

- **Fantasy points** follow Dream11's T20 table as of December 2026: +1 a run, +4 a four, +6 a six, milestone
  bonuses, +30 a wicket, +8 for bowled or LBW, +1 a dot ball, +12 a maiden, +8 a catch, economy and strike-rate
  bands, and +4 for being in the XI.
- **Approximations:** the data has no player roles, so the duck penalty and strike-rate points apply to everyone;
  a run out with one named fielder counts as a direct hit; substitute fielders score nothing.
- **The model** is a gradient-boosted regressor using a player's career average, recent averages, recent batting
  and bowling points, balls faced and bowled, venue average and days since their last match, all from earlier
  matches only. A player's first appearance is left out of the test.
- **Intervals** come from resampling whole test matches 2,000 times.

Not affiliated with or endorsed by Dream11.
""")
