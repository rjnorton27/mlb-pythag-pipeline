"""Streamlit dashboard built ONLY from the pipeline's output files.

    streamlit run dashboard/app.py
"""
import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

OUT = Path(__file__).resolve().parents[1] / "output"

st.set_page_config(page_title="MLB: Pythagorean luck", layout="wide")


@st.cache_data  # widget clicks rerun the script; the files are only read once
def load(out_dir: str):
    out = Path(out_dir)
    return (
        pd.read_csv(out / "team_seasons.csv"),
        pd.read_csv(out / "team_summary.csv"),
        pd.read_csv(out / "season_summary.csv"),
        json.loads((out / "run_info.json").read_text()),
    )


if not (OUT / "team_seasons.csv").exists():
    st.error("No pipeline output found. Run `python run_pipeline.py` first (see README).")
    st.stop()

team_seasons, team_summary, season_summary, info = load(str(OUT))

st.title("Do runs scored and allowed predict wins?")
st.caption(
    f"MLB regular seasons {info['start_season']}-{info['end_season']} from the MLB Stats API. "
    f"Expected wins use the Pythagorean exponent {info['pythag_exponent']}. "
    f"Last run: {info['finished_utc']}"
)
if info["seasons_failed"]:
    st.warning(f"Missing seasons (API errors): {', '.join(info['seasons_failed'])}")

# ---- sidebar filters ----
seasons = sorted(team_seasons["season"].unique())
lo, hi = st.sidebar.select_slider("Seasons", options=seasons, value=(seasons[0], seasons[-1]))
include_short = st.sidebar.checkbox("Include short seasons (2020)", value=False)
leagues = sorted(team_seasons["league"].dropna().unique())
picked_leagues = st.sidebar.multiselect("League", leagues, default=leagues)

view = team_seasons[team_seasons["season"].between(lo, hi) & team_seasons["league"].isin(picked_leagues)]
if not include_short:
    view = view[~view["short_season"]]
if view.empty:
    st.info("Nothing to show with these filters.")
    st.stop()

# ---- headline numbers ----
corr = view["actual_pct"].corr(view["pyth_pct"])
best = view.loc[view["luck"].idxmax()]
worst = view.loc[view["luck"].idxmin()]
c1, c2, c3 = st.columns(3)
c1.metric("Correlation (actual vs expected win%)", f"{corr:.3f}" if pd.notna(corr) else "n/a")
c2.metric("Luckiest team-season", f"{best['current_name']} {int(best['season'])}", f"+{best['luck']:.1f} wins")
c3.metric("Unluckiest team-season", f"{worst['current_name']} {int(worst['season'])}", f"{worst['luck']:.1f} wins")

left, right = st.columns(2)
with left:
    st.subheader("Actual vs expected wins (every team-season)")
    fig = px.scatter(
        view, x="expected_wins", y="wins", color="league",
        hover_data=["current_name", "season", "runs_scored", "runs_allowed", "luck"],
        labels={"expected_wins": "Expected wins (from runs)", "wins": "Actual wins"},
    )
    lo_v, hi_v = float(view["expected_wins"].min()), float(view["expected_wins"].max())
    fig.add_shape(type="line", x0=lo_v, y0=lo_v, x1=hi_v, y1=hi_v, line=dict(dash="dash", color="gray"))
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Points above the dashed line won more games than their runs suggest.")
with right:
    st.subheader("Average luck by franchise (full seasons)")
    ts = team_summary[team_summary["league"].isin(picked_leagues)].sort_values("avg_luck")
    bar = px.bar(ts, x="avg_luck", y="current_name", orientation="h", color="avg_luck",
                 color_continuous_scale="RdBu", color_continuous_midpoint=0,
                 labels={"avg_luck": "Avg wins above expectation", "current_name": ""})
    bar.update_layout(height=650)
    st.plotly_chart(bar, use_container_width=True)

st.subheader("Luck heatmap: team x season (wins above expectation)")
grid = view.pivot(index="current_name", columns="season", values="luck").round(1)
st.plotly_chart(
    px.imshow(grid, aspect="auto", color_continuous_scale="RdBu", color_continuous_midpoint=0,
              labels={"color": "wins vs expected"}),
    use_container_width=True,
)

st.subheader("How well does the formula fit each season?")
st.dataframe(season_summary, hide_index=True, use_container_width=True)

with st.expander("Data quality for this run"):
    st.json(info["quality"])
