"""Interactive replay and results dashboard. Launch with Streamlit from project root."""

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.data_utils import DATA_PATH, SPLIT_PATH, load_data, load_split
from src.evaluate import evaluate_day


BASELINE = "#526b83"
AGENT = "#087f5b"
SOLAR = "#d39b22"
OUTAGE = "#c84444"
CHARGE = "#0e9467"
DISCHARGE = "#cf7b2c"
IDLE = "#8b99a8"
ACTION_NAMES = {0: "Charge", 1: "Discharge", 2: "Idle"}
ACTION_COLORS = {0: CHARGE, 1: DISCHARGE, 2: IDLE}
ACTION_TEXT_COLORS = {0: "green", 1: "orange", 2: "gray"}
REQUIRED_RESULTS = ("results.csv", "learning_curves.png",
                    "experiment_results.csv", "experiment_plot.png")


def model_path(penalty, seed, root=ROOT):
    """Map a sidebar selection to one of the nine existing production models."""
    if penalty not in (50, 100, 200) or seed not in (0, 1, 2):
        raise ValueError("Choose penalty 50, 100 or 200 and seed 0, 1 or 2.")
    models = Path(root) / "models"
    return (models / f"qtable_seed{seed}.npy" if penalty == 50 else
            models / "experiment" / f"penalty_{penalty}" / f"qtable_seed{seed}.npy")


def checked_model_path(penalty, seed, root=ROOT):
    path = model_path(penalty, seed, root)
    if not path.is_file():
        raise FileNotFoundError(f"Trained model is missing: {path}. Run the Phase 2A commands first.")
    return path


def date_split(date, split):
    if date in split["test_dates"]:
        return "test"
    if date in split["train_dates"]:
        return "train"
    raise ValueError(f"Date {date} is not in the saved split.")


def daily_metrics(frame):
    """Use the same hourly values returned by the simulator, without estimates."""
    if len(frame) != 24 or list(frame.hour) != list(range(24)):
        raise ValueError("Daily evaluation must contain exactly hours 0 through 23.")
    return {"cost_pkr": float(frame.cost_pkr.sum()),
            "unmet_kwh": float(frame.unmet_kwh.sum()),
            "final_battery_kwh": float(frame.battery_kwh.iloc[-1])}


def cost_savings(baseline_cost, agent_cost):
    return 100 * (baseline_cost - agent_cost) / baseline_cost if baseline_cost else None


def advance_replay(hour, elapsed_seconds, interval_seconds):
    """At most one bounded jump per Streamlit fragment rerun; stop at hour 23."""
    if elapsed_seconds < interval_seconds:
        return hour
    return min(23, hour + max(1, int(elapsed_seconds // interval_seconds)))


@st.cache_data(show_spinner=False)
def project_data(data_mtime, split_mtime):
    data = load_data(DATA_PATH)
    return data, load_split(data, SPLIT_PATH)


@st.cache_data(show_spinner=False)
def daily_frame(policy, date, penalty, model_file, data_mtime, split_mtime, model_mtime):
    data, split = project_data(data_mtime, split_mtime)
    return evaluate_day(policy, date, model_path=model_file or None,
                        data=data, split=split, outage_penalty=float(penalty))


@st.cache_data(show_spinner=False)
def result_csv(path_string, mtime):
    return pd.read_csv(path_string)


def add_event_bands(fig, day_rows):
    """Shade actual peak and outage hours; outage red appears above peak orange."""
    for row in day_rows.itertuples():
        if row.tariff_pkr == 55:
            fig.add_vrect(x0=row.hour - 0.5, x1=row.hour + 0.5,
                          fillcolor=DISCHARGE, opacity=0.12, line_width=0, layer="below")
        if row.outage == 1:
            fig.add_vrect(x0=row.hour - 0.5, x1=row.hour + 0.5,
                          fillcolor=OUTAGE, opacity=0.19, line_width=0, layer="below")
    fig.update_xaxes(title="Hour", range=[-0.5, 23.5], dtick=2)
    fig.update_layout(template="plotly_white", height=330, margin=dict(l=10, r=10, t=52, b=10),
                      legend=dict(orientation="h", y=1.15, x=0))
    return fig


def line_chart(day_rows, traces, title, y_title):
    fig = go.Figure()
    for name, y, color in traces:
        fig.add_trace(go.Scatter(x=list(range(24)), y=y, mode="lines+markers",
                                 name=name, line=dict(color=color, width=2.5),
                                 marker=dict(size=5)))
    fig.update_layout(title=title, yaxis_title=y_title, hovermode="x unified")
    return add_event_bands(fig, day_rows)


def action_chart(day_rows, baseline, agent):
    fig = go.Figure()
    for action in (0, 1, 2):
        xs, ys, labels = [], [], []
        for policy, frame, y_value in (("Baseline", baseline, 0), ("Q-learning", agent, 1)):
            hours = frame.loc[frame.action == action, "hour"].tolist()
            xs += hours
            ys += [y_value] * len(hours)
            labels += [policy] * len(hours)
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", name=ACTION_NAMES[action],
                                 marker=dict(color=ACTION_COLORS[action], size=13, symbol="square"),
                                 text=labels, hovertemplate="%{text}, hour %{x}: " + ACTION_NAMES[action] + "<extra></extra>"))
    fig.update_layout(title="Hourly actions", yaxis=dict(tickvals=[0, 1],
                      ticktext=["Baseline", "Q-learning"], range=[-0.5, 1.5]))
    return add_event_bands(fig, day_rows)


def flow_chart(row, title):
    """Each link is a measured simulator info field from the selected hour."""
    labels = ["Solar", "Grid", "Battery", "Household", "Curtailed", "Unserved"]
    flows = [(0, 3, "solar_to_load_kwh"), (0, 2, "solar_to_charge_kwh"),
             (1, 2, "grid_to_charge_kwh"), (1, 3, "grid_to_load_kwh"),
             (2, 3, "battery_to_load_kwh"), (0, 4, "curtailed_solar_kwh"),
             (5, 3, "unmet_kwh")]
    links = [(source, target, float(row[key])) for source, target, key in flows
             if float(row[key]) > 1e-9]
    fig = go.Figure(go.Sankey(
        node=dict(label=labels, pad=13, thickness=13,
                  color=[SOLAR, BASELINE, AGENT, "#334155", IDLE, OUTAGE]),
        link=dict(source=[x[0] for x in links], target=[x[1] for x in links],
                  value=[x[2] for x in links], color="rgba(70, 110, 130, 0.35)")))
    fig.update_layout(title=title, height=270, margin=dict(l=10, r=10, t=38, b=5),
                      font=dict(size=12))
    return fig


def show_daily(day_rows, baseline, agent, date, split_name, penalty, seed):
    st.subheader("Daily comparison")
    st.caption(f"{date} · {split_name.upper()} day · penalty {penalty} · seed {seed}. "
               "These are selected-day values, separate from the 65-day aggregates in Results.")
    base = daily_metrics(baseline)
    rl = daily_metrics(agent)
    left, right = st.columns(2, gap="large")
    with left:
        st.markdown("#### Baseline")
        a, b, c = st.columns(3)
        a.metric("Electricity cost", f"PKR {base['cost_pkr']:,.2f}")
        b.metric("Unmet load", f"{base['unmet_kwh']:.3f} kWh")
        c.metric("Final battery", f"{base['final_battery_kwh']:.2f} kWh")
    with right:
        st.markdown("#### Q-learning")
        a, b, c = st.columns(3)
        a.metric("Electricity cost", f"PKR {rl['cost_pkr']:,.2f}")
        b.metric("Unmet load", f"{rl['unmet_kwh']:.3f} kWh")
        c.metric("Final battery", f"{rl['final_battery_kwh']:.2f} kWh")
    saving = cost_savings(base["cost_pkr"], rl["cost_pkr"])
    st.metric("Selected-day electricity cost saving vs baseline",
              f"{saving:+.1f}%" if saving is not None else "Undefined (baseline cost is zero)")
    st.caption("Shaded hours: red = grid outage; orange = peak tariff (55 PKR/kWh).")

    st.plotly_chart(line_chart(day_rows, [("Solar", day_rows.solar_kwh, SOLAR),
                                          ("Household load", day_rows.load_kwh, BASELINE)],
                                "Solar generation and household demand", "Energy (kWh)"), width="stretch")
    st.plotly_chart(line_chart(day_rows, [("Baseline", baseline.battery_kwh, BASELINE),
                                          ("Q-learning", agent.battery_kwh, AGENT)],
                                "Battery energy after each hour", "Battery energy (kWh)"), width="stretch")
    st.plotly_chart(action_chart(day_rows, baseline, agent), width="stretch")
    st.plotly_chart(line_chart(day_rows, [("Baseline", baseline.cost_pkr.cumsum(), BASELINE),
                                          ("Q-learning", agent.cost_pkr.cumsum(), AGENT)],
                                "Cumulative electricity cost", "Cost (PKR)"), width="stretch")
    st.plotly_chart(line_chart(day_rows, [("Baseline", baseline.unmet_kwh, BASELINE),
                                          ("Q-learning", agent.unmet_kwh, AGENT)],
                                "Hourly unmet demand", "Unmet load (kWh)"), width="stretch")
    with st.expander("Full hourly data"):
        st.markdown("**Baseline**")
        st.dataframe(baseline, hide_index=True, width="stretch")
        st.markdown("**Q-learning**")
        st.dataframe(agent, hide_index=True, width="stretch")


def previous_hour():
    st.session_state.replay_playing = False
    st.session_state.replay_hour = max(0, st.session_state.replay_hour - 1)


def next_hour():
    st.session_state.replay_playing = False
    st.session_state.replay_hour = min(23, st.session_state.replay_hour + 1)


def toggle_play():
    if st.session_state.replay_playing:
        st.session_state.replay_playing = False
    else:
        if st.session_state.replay_hour == 23:
            st.session_state.replay_hour = 0
        st.session_state.replay_last_tick = time.monotonic()
        st.session_state.replay_playing = True


def pause_replay():
    st.session_state.replay_playing = False


def replay_policy_card(name, frame, hour):
    row = frame.iloc[hour]
    st.markdown(f"#### {name}")
    a, b = st.columns(2)
    a.metric("Battery", f"{row.battery_kwh:.2f} kWh")
    b.metric("State of charge", f"{row.battery_kwh / 10 * 100:.0f}%")
    action = int(row.action)
    st.markdown(f"**Action:** :{ACTION_TEXT_COLORS[action]}[{ACTION_NAMES[action]}]")
    a, b, c = st.columns(3)
    a.metric("Solar", f"{row.solar_kwh:.2f} kWh")
    b.metric("Load", f"{row.load_kwh:.2f} kWh")
    c.metric("Grid used", f"{row.grid_kwh:.2f} kWh")
    a, b = st.columns(2)
    a.metric("Cost so far", f"PKR {frame.cost_pkr.iloc[:hour + 1].sum():,.2f}")
    b.metric("Unmet this hour", f"{row.unmet_kwh:.3f} kWh")
    st.plotly_chart(flow_chart(row, f"{name} energy flow · kWh"), width="stretch")


@st.fragment(run_every="500ms")
def replay_panel(day_rows, baseline, agent):
    speed = st.session_state.get("replay_speed", "Normal")
    interval = {"Slow": 2.0, "Normal": 1.0, "Fast": 0.5}[speed]
    if st.session_state.replay_playing:
        now = time.monotonic()
        hour = advance_replay(st.session_state.replay_hour,
                              now - st.session_state.replay_last_tick, interval)
        if hour != st.session_state.replay_hour:
            st.session_state.replay_hour = hour
            st.session_state.replay_last_tick = now
        if hour == 23:
            st.session_state.replay_playing = False

    a, b, c, d = st.columns([1, 1, 1, 1.3])
    with a:
        st.button("Previous hour", on_click=previous_hour, disabled=st.session_state.replay_hour == 0,
                  width="stretch")
    with b:
        st.button("Pause" if st.session_state.replay_playing else "Play",
                  on_click=toggle_play, width="stretch")
    with c:
        st.button("Next hour", on_click=next_hour, disabled=st.session_state.replay_hour == 23,
                  width="stretch")
    with d:
        st.selectbox("Playback speed", ["Slow", "Normal", "Fast"], key="replay_speed")
    st.slider("Hour", 0, 23, key="replay_hour", on_change=pause_replay)
    hour = st.session_state.replay_hour
    st.progress((hour + 1) / 24, text=f"Hour {hour:02d}:00 · {hour + 1} of 24")
    raw = day_rows.iloc[hour]
    if raw.outage == 1:
        st.error("GRID OUTAGE · No grid electricity is available this hour.")
    else:
        st.success("Grid available")
    left, right = st.columns(2, gap="large")
    with left:
        replay_policy_card("Baseline", baseline, hour)
    with right:
        replay_policy_card("Q-learning", agent, hour)
    st.caption("Energy-flow links use the simulator's hourly solar, grid, battery, curtailment and unmet-load accounting.")


def show_replay(day_rows, baseline, agent):
    st.subheader("Live replay")
    st.caption("Step through the day or play automatically. Playback stops at hour 23.")
    replay_panel(day_rows, baseline, agent)


def _read_optional_csv(path):
    if not path.is_file():
        st.warning(f"Missing {path.name}. Run the Phase 2A evaluation or experiment command.")
        return None
    try:
        return result_csv(str(path), path.stat().st_mtime_ns)
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        st.error(f"Could not read {path.name}: {exc}")
        return None


def _show_image(path, caption):
    if path.is_file():
        st.image(str(path), caption=caption, width="stretch")
    else:
        st.warning(f"Missing {path.name}. Run the Phase 2A training or experiment command.")


def experiment_chart(frame, metric, std, baseline, title, units):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=frame.outage_penalty, y=frame[metric], mode="lines+markers",
                            name="Q-learning mean", line=dict(color=AGENT, width=3),
                            error_y=dict(type="data", array=frame[std], visible=True)))
    fig.add_hline(y=float(frame[baseline].iloc[0]), line_dash="dash", line_color=BASELINE,
                  annotation_text="Baseline")
    fig.update_layout(title=title, xaxis_title="Outage penalty (PKR/unmet kWh)",
                      yaxis_title=units, template="plotly_white", height=330,
                      margin=dict(l=10, r=10, t=50, b=10))
    fig.update_xaxes(tickvals=[50, 100, 200])
    return fig


def show_results():
    st.subheader("Results on unseen days")
    results_dir = ROOT / "results"
    summary = _read_optional_csv(results_dir / "results.csv")
    if summary is not None:
        try:
            base = summary.loc[summary.policy == "baseline"].iloc[0]
            rl = summary.loc[summary.policy == "qlearning"].iloc[0]
            st.caption(f"Default penalty 50 · {int(base.test_days)} unseen test days · "
                       "Q-learning mean ± sample SD across three seeds; baseline evaluated once.")
            view = pd.DataFrame([
                {"Controller": "Baseline", "Daily cost (PKR)": f"{base.mean_daily_cost_pkr:,.2f}",
                 "Unmet load (kWh)": f"{base.mean_daily_unmet_kwh:.3f}",
                 "Cost saving": "—"},
                {"Controller": "Q-learning", "Daily cost (PKR)":
                 f"{rl.mean_daily_cost_pkr:,.2f} ± {rl.std_across_seeds_daily_cost_pkr:.2f}",
                 "Unmet load (kWh)":
                 f"{rl.mean_daily_unmet_kwh:.3f} ± {rl.std_across_seeds_daily_unmet_kwh:.3f}",
                 "Cost saving":
                 f"{rl.mean_cost_savings_pct:.1f}% ± {rl.std_across_seeds_cost_savings_pct:.1f}%"}
            ])
            st.dataframe(view, hide_index=True, width="stretch")
            if rl.mean_daily_cost_pkr < base.mean_daily_cost_pkr and rl.mean_daily_unmet_kwh > base.mean_daily_unmet_kwh:
                st.info("The default model reduced electricity cost but increased unmet demand relative to the baseline on these test days.")
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            st.error(f"results.csv has unexpected contents: {exc}")

    st.markdown("#### Learning curves")
    _show_image(results_dir / "learning_curves.png",
                "Actual moving-average training reward: mean and standard deviation across seeds")

    st.markdown("#### Outage penalty experiment")
    experiment = _read_optional_csv(results_dir / "experiment_results.csv")
    if experiment is not None:
        try:
            st.caption(f"Penalties 50, 100 and 200 · {int(experiment.test_days.iloc[0])} unseen test days · "
                       "means and sample SD across three seeds. Costs and unmet load are comparable across penalties.")
            st.dataframe(experiment, hide_index=True, width="stretch")
            c1, c2 = st.columns(2, gap="large")
            with c1:
                st.plotly_chart(experiment_chart(experiment, "mean_daily_cost_pkr",
                    "std_across_seeds_daily_cost_pkr", "baseline_daily_cost_pkr",
                    "Mean daily electricity cost", "Cost (PKR/day)"), width="stretch")
            with c2:
                st.plotly_chart(experiment_chart(experiment, "mean_daily_unmet_kwh",
                    "std_across_seeds_daily_unmet_kwh", "baseline_daily_unmet_kwh",
                    "Mean daily unmet load", "Unmet load (kWh/day)"), width="stretch")
            ordered = experiment.sort_values("outage_penalty")
            if (ordered.outage_penalty.tolist() == [50, 100, 200]
                    and ordered.mean_daily_unmet_kwh.iloc[1] < ordered.mean_daily_unmet_kwh.iloc[0]
                    and ordered.mean_daily_unmet_kwh.iloc[2] < ordered.mean_daily_unmet_kwh.iloc[0]):
                st.info("Higher outage penalties improved reliability in this experiment: unmet demand fell relative to penalty 50. "
                        "The cost and unmet-load charts show the trade-off. These three settings do not establish an optimal model.")
            else:
                st.info("Compare cost and unmet demand together. The three fixed penalties do not establish an optimal model.")
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            st.error(f"experiment_results.csv has unexpected contents: {exc}")
    with st.expander("Original experiment plot"):
        _show_image(results_dir / "experiment_plot.png",
                    "Saved cost, unmet-load and savings comparison from the experiment")


def main():
    st.set_page_config(page_title="Solar + Battery Energy Manager", layout="wide",
                       initial_sidebar_state="expanded")
    st.markdown("""
    <style>
      :root { --energy-green:#087f5b; --energy-ink:#183449; --energy-soft:#edf7f3; }
      .block-container { max-width: 1380px; padding-top: 1.5rem; }
      h1,h2,h3 { color: var(--energy-ink); letter-spacing: -0.02em; }
      .hero { background:linear-gradient(110deg,#123b4e,#087f5b); color:white;
              padding:1.3rem 1.6rem; border-radius:16px; margin-bottom:1rem; }
      .hero h1 { color:white; margin:0; font-size:2rem; }
      .hero p { margin:.4rem 0 0; color:#e2f5ee; }
      [data-testid="stMetric"] { background:#f4f8f7; border:1px solid #dde9e5;
              border-radius:12px; padding:.75rem; }
      .stButton button { min-height:44px; }
      @media (prefers-reduced-motion: reduce) { * { transition:none !important; animation:none !important; } }
    </style>
    <div class="hero"><h1>Solar + Battery Energy Manager</h1>
    <p>Explore one day of energy decisions, then inspect the unseen-day evidence.</p></div>
    """, unsafe_allow_html=True)
    try:
        data, split = project_data(DATA_PATH.stat().st_mtime_ns, SPLIT_PATH.stat().st_mtime_ns)
    except (FileNotFoundError, ValueError, OSError) as exc:
        st.error(f"Dataset or saved split is unavailable: {exc}")
        st.stop()

    dates = sorted(data.date.unique().tolist())
    first_test = split["test_dates"][0]
    with st.sidebar:
        st.markdown("### Explore a day")
        selected_date = st.selectbox("Date", dates, index=dates.index(first_test),
                                     format_func=lambda date: f"{date} · {date_split(date, split).upper()}")
        selected_split = date_split(selected_date, split)
        st.info("Unseen test date" if selected_split == "test" else
                "Training date — use test dates for unseen-day evidence")
        penalty = st.selectbox("Outage penalty model (PKR/unmet kWh)", (50, 100, 200))
        seed = st.selectbox("RL seed", (0, 1, 2))
        with st.expander("How the decision process works"):
            st.markdown("""**State:** hour, five battery bins, three solar bins, three load bins, peak/off-peak tariff, and outage flag (4,320 states).  
**Actions:** charge, discharge, or idle.  
**Reward:** negative grid cost minus the chosen outage penalty × unmet kWh.  
**Learning:** seeded, tabular Q-learning with epsilon-greedy training. This dashboard uses greedy decisions only.  
**Episode:** one 24-hour day; battery starts at 5 kWh.""")

    try:
        selected_model = checked_model_path(penalty, seed)
        base = daily_frame("baseline", selected_date, penalty, "",
                           DATA_PATH.stat().st_mtime_ns, SPLIT_PATH.stat().st_mtime_ns, 0)
        agent = daily_frame("qlearning", selected_date, penalty, str(selected_model),
                            DATA_PATH.stat().st_mtime_ns, SPLIT_PATH.stat().st_mtime_ns,
                            selected_model.stat().st_mtime_ns)
        day_rows = data.loc[data.date == selected_date].sort_values("hour").reset_index(drop=True)
        daily_metrics(base)
        daily_metrics(agent)
        daily_error = None
    except (FileNotFoundError, ValueError, OSError) as exc:
        daily_error = str(exc)

    selection = (selected_date, penalty, seed)
    if st.session_state.get("replay_selection") != selection:
        st.session_state.replay_selection = selection
        st.session_state.replay_hour = 0
        st.session_state.replay_playing = False
        st.session_state.replay_last_tick = time.monotonic()
    if "replay_speed" not in st.session_state:
        st.session_state.replay_speed = "Normal"

    comparison, replay, results = st.tabs(["Daily comparison", "Live replay", "Results"])
    with comparison:
        if daily_error:
            st.error(daily_error)
        else:
            show_daily(day_rows, base, agent, selected_date, selected_split, penalty, seed)
    with replay:
        if daily_error:
            st.error(daily_error)
        else:
            show_replay(day_rows, base, agent)
    with results:
        show_results()


if __name__ == "__main__":
    main()
