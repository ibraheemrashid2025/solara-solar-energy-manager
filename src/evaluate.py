"""Evaluate the fixed baseline and saved Q-tables on unseen test days."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .baseline import run_baseline_day
from .config import EnvConfig
from .data_utils import PROJECT_ROOT, load_data, load_split
from .env import SolarBatteryEnv
from .qlearning import QLearningAgent


DEFAULT_MODELS_DIR = PROJECT_ROOT / "models"
DEFAULT_RESULTS_DIR = PROJECT_ROOT / "results"
REQUIRED_DAY_COLUMNS = ["hour", "action", "battery_kwh", "grid_kwh", "cost_pkr", "unmet_kwh"]


def _run_qlearning_day(env, agent, date):
    observation, _ = env.reset(options={"date": date})
    hourly = []
    done = False
    while not done:
        action = agent.choose_action(observation, greedy=True)
        observation, _, done, _, info = env.step(action)
        hourly.append(info)
    return hourly


def evaluate_day(policy_name, date, model_path=None, data=None, split=None,
                 outage_penalty=50.0):
    """Replay any known day; the returned dataset_split flags train versus test."""
    if policy_name not in ("baseline", "qlearning"):
        raise ValueError("policy_name must be 'baseline' or 'qlearning'.")
    data = load_data() if data is None else data
    split = load_split(data) if split is None else split
    date = str(date)
    if date in split["test_dates"]:
        mode = "test"
    elif date in split["train_dates"]:
        mode = "train"
    else:
        raise ValueError(f"Date {date} is not in the saved dataset split.")
    config = EnvConfig(outage_penalty=outage_penalty)
    if policy_name == "baseline":
        env = SolarBatteryEnv(data, split, mode, config, charge_from_grid=False)
        hourly = run_baseline_day(env, date)
    else:
        model_path = Path(model_path) if model_path else DEFAULT_MODELS_DIR / "qtable_seed0.npy"
        if not model_path.is_file():
            raise FileNotFoundError(f"Q-table missing: {model_path}. Run training first.")
        agent = QLearningAgent()
        agent.load(model_path)
        env = SolarBatteryEnv(data, split, mode, config)
        hourly = _run_qlearning_day(env, agent, date)
    frame = pd.DataFrame(hourly)
    frame["dataset_split"] = mode
    return frame[REQUIRED_DAY_COLUMNS + [c for c in frame if c not in REQUIRED_DAY_COLUMNS]]


def _daily_metrics(hourly, date, policy, seed, penalty):
    cost = sum(item["cost_pkr"] for item in hourly)
    unmet = sum(item["unmet_kwh"] for item in hourly)
    return {"date": date, "policy": policy, "seed": seed,
            "daily_cost_pkr": cost, "daily_unmet_kwh": unmet,
            "final_battery_kwh": hourly[-1]["battery_kwh"],
            "total_reward": -cost - penalty * unmet}


def _mean_metrics(rows):
    return {column: float(rows[column].mean()) for column in
            ("daily_cost_pkr", "daily_unmet_kwh", "final_battery_kwh", "total_reward")}


def _saving_pct(baseline_cost, agent_cost):
    return 100.0 * (baseline_cost - agent_cost) / baseline_cost if baseline_cost != 0 else np.nan


def evaluate_models(model_paths=None, output_dir=DEFAULT_RESULTS_DIR,
                    data=None, split=None, outage_penalty=50.0, max_days=None):
    """Aggregate baseline once and each seed separately over test dates only."""
    output_dir = Path(output_dir)
    if max_days is not None and output_dir.resolve() == DEFAULT_RESULTS_DIR.resolve():
        raise ValueError("Partial evaluation requires a separate output directory.")
    if max_days is not None and max_days < 1:
        raise ValueError("max_days must be positive.")
    data = load_data() if data is None else data
    split = load_split(data) if split is None else split
    dates = list(split["test_dates"])
    if max_days is not None:
        dates = dates[:max_days]
    model_paths = model_paths or {seed: DEFAULT_MODELS_DIR / f"qtable_seed{seed}.npy"
                                  for seed in (0, 1, 2)}
    if set(model_paths) != {0, 1, 2}:
        raise ValueError("Evaluation requires models for seeds 0, 1 and 2.")
    agents = {}
    for seed, path in model_paths.items():
        if not Path(path).is_file():
            raise FileNotFoundError(f"Q-table missing for seed {seed}: {path}. Run training first.")
        agents[seed] = QLearningAgent(seed=seed)
        agents[seed].load(path)
    config = EnvConfig(outage_penalty=outage_penalty)
    baseline_env = SolarBatteryEnv(data, split, "test", config, charge_from_grid=False)
    agent_env = SolarBatteryEnv(data, split, "test", config)
    records = []
    for date in dates:
        records.append(_daily_metrics(run_baseline_day(baseline_env, date), date,
                                      "baseline", None, outage_penalty))
        for seed in (0, 1, 2):
            records.append(_daily_metrics(_run_qlearning_day(agent_env, agents[seed], date),
                                          date, "qlearning", seed, outage_penalty))
    per_day = pd.DataFrame(records)
    baseline = _mean_metrics(per_day[per_day.policy == "baseline"])
    seed_records = []
    for seed in (0, 1, 2):
        metrics = _mean_metrics(per_day[(per_day.policy == "qlearning") & (per_day.seed == seed)])
        seed_records.append({"seed": seed, **metrics,
                             "cost_savings_pct": _saving_pct(baseline["daily_cost_pkr"],
                                                              metrics["daily_cost_pkr"])})
    per_seed = pd.DataFrame(seed_records)
    metric_columns = ["daily_cost_pkr", "daily_unmet_kwh", "final_battery_kwh", "total_reward"]
    baseline_row = {"policy": "baseline", "test_days": len(dates), "seeds": 0,
                    **{f"mean_{name}": baseline[name] for name in metric_columns},
                    **{f"std_across_seeds_{name}": np.nan for name in metric_columns},
                    "mean_cost_savings_pct": 0.0, "std_across_seeds_cost_savings_pct": np.nan}
    agent_row = {"policy": "qlearning", "test_days": len(dates), "seeds": 3,
                 **{f"mean_{name}": per_seed[name].mean() for name in metric_columns},
                 **{f"std_across_seeds_{name}": per_seed[name].std(ddof=1) for name in metric_columns},
                 "mean_cost_savings_pct": per_seed.cost_savings_pct.mean(),
                 "std_across_seeds_cost_savings_pct": per_seed.cost_savings_pct.std(ddof=1)}
    summary = pd.DataFrame([baseline_row, agent_row])
    output_dir.mkdir(parents=True, exist_ok=True)
    per_day.to_csv(output_dir / "per_day_metrics.csv", index=False)
    per_seed.to_csv(output_dir / "per_seed_metrics.csv", index=False)
    summary.to_csv(output_dir / "results.csv", index=False)
    return summary, per_seed, per_day


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-dir", type=Path, default=DEFAULT_MODELS_DIR)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    parser.add_argument("--max-days", type=int, default=None,
                        help="Bounded smoke test only; use a separate results directory.")
    args = parser.parse_args()
    paths = {seed: args.models_dir / f"qtable_seed{seed}.npy" for seed in (0, 1, 2)}
    summary, _, _ = evaluate_models(paths, args.results_dir, max_days=args.max_days)
    print(f"Evaluation complete: {int(summary.test_days.iloc[0])} unseen test days; saved {args.results_dir / 'results.csv'}")


if __name__ == "__main__":
    main()
