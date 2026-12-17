"""Compare fixed outage penalties without choosing a winner on test data."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .data_utils import DATA_PATH, PROJECT_ROOT, SPLIT_PATH, load_data, load_split
from .evaluate import evaluate_models
from .train import TrainConfig, file_sha256, run_signature, train_one_seed


PENALTIES = (50, 100, 200)
SEEDS = (0, 1, 2)
DEFAULT_MODELS_DIR = PROJECT_ROOT / "models"
DEFAULT_RESULTS_DIR = PROJECT_ROOT / "results"


def can_reuse_default(models_dir, config, seed, data_path=DATA_PATH,
                      split_path=SPLIT_PATH):
    """Reuse only when model bytes and all saved training settings match."""
    models_dir = Path(models_dir)
    model_path = models_dir / f"qtable_seed{seed}.npy"
    metadata_path = models_dir / f"training_seed{seed}.json"
    if config.outage_penalty != 50 or not model_path.is_file() or not metadata_path.is_file():
        return False
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        return (metadata["signature"] == run_signature(config, seed, data_path, split_path)
                and metadata["completed_episodes"] == config.episodes
                and metadata["model_sha256"] == file_sha256(model_path))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def plot_experiment(summary, output_path):
    """Show cost, unmet load and savings with variability across three seeds."""
    penalties = summary["outage_penalty"].to_numpy()
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.5))
    measures = [
        ("mean_daily_cost_pkr", "std_across_seeds_daily_cost_pkr", "Mean daily cost (PKR)"),
        ("mean_daily_unmet_kwh", "std_across_seeds_daily_unmet_kwh", "Mean daily unmet load (kWh)"),
        ("mean_cost_savings_pct", "std_across_seeds_cost_savings_pct", "Cost saving vs baseline (%)"),
    ]
    for ax, (mean_col, std_col, label) in zip(axes, measures):
        ax.errorbar(penalties, summary[mean_col], yerr=summary[std_col],
                    marker="o", capsize=4, color="#167a50", label="Q-learning mean ± SD")
        if mean_col == "mean_daily_cost_pkr":
            ax.axhline(summary["baseline_daily_cost_pkr"].iloc[0], color="#61758a",
                       linestyle="--", label="Baseline")
        elif mean_col == "mean_daily_unmet_kwh":
            ax.axhline(summary["baseline_daily_unmet_kwh"].iloc[0], color="#61758a",
                       linestyle="--", label="Baseline")
        else:
            ax.axhline(0, color="#61758a", linestyle="--", label="Baseline")
        ax.set(xlabel="Outage penalty (PKR/unmet kWh)", ylabel=label)
        ax.set_xticks(penalties)
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8)
    fig.suptitle("Outage penalty experiment: common cost and unmet-load metrics")
    fig.tight_layout()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def run_experiment(config=TrainConfig(), production_models_dir=DEFAULT_MODELS_DIR,
                   experiment_models_dir=DEFAULT_MODELS_DIR / "experiment",
                   output_dir=DEFAULT_RESULTS_DIR,
                   histories_dir=DEFAULT_RESULTS_DIR / "experiment",
                   max_days=None, data=None, split=None,
                   data_path=DATA_PATH, split_path=SPLIT_PATH, progress=True):
    """Train or safely reuse each model, then evaluate identical unseen dates."""
    data = load_data(data_path) if data is None else data
    split = load_split(data, split_path) if split is None else split
    rows = []
    for penalty in PENALTIES:
        setting = replace(config, outage_penalty=float(penalty))
        model_paths = {}
        for seed in SEEDS:
            if penalty == 50 and can_reuse_default(production_models_dir, setting, seed,
                                                   data_path, split_path):
                model_paths[seed] = Path(production_models_dir) / f"qtable_seed{seed}.npy"
                if progress:
                    print(f"Penalty 50 seed {seed}: reused matching production model.", flush=True)
            else:
                model_dir = Path(experiment_models_dir) / f"penalty_{penalty}"
                history_dir = Path(histories_dir) / f"penalty_{penalty}"
                _, model_paths[seed] = train_one_seed(setting, seed, data, split,
                                                      model_dir, history_dir,
                                                      data_path, split_path, progress)
        evaluation_dir = Path(histories_dir) / f"penalty_{penalty}" / "evaluation"
        summary, _, _ = evaluate_models(model_paths, evaluation_dir, data, split,
                                        float(penalty), max_days)
        baseline = summary[summary.policy == "baseline"].iloc[0]
        agent = summary[summary.policy == "qlearning"].iloc[0]
        rows.append({"outage_penalty": penalty, "test_days": int(agent.test_days),
                     "baseline_daily_cost_pkr": baseline.mean_daily_cost_pkr,
                     "baseline_daily_unmet_kwh": baseline.mean_daily_unmet_kwh,
                     "mean_daily_cost_pkr": agent.mean_daily_cost_pkr,
                     "std_across_seeds_daily_cost_pkr": agent.std_across_seeds_daily_cost_pkr,
                     "mean_daily_unmet_kwh": agent.mean_daily_unmet_kwh,
                     "std_across_seeds_daily_unmet_kwh": agent.std_across_seeds_daily_unmet_kwh,
                     "mean_cost_savings_pct": agent.mean_cost_savings_pct,
                     "std_across_seeds_cost_savings_pct": agent.std_across_seeds_cost_savings_pct})
    result = pd.DataFrame(rows)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_dir / "experiment_results.csv", index=False)
    plot_experiment(result, output_dir / "experiment_plot.png")
    if progress:
        print(f"Experiment complete: penalties {PENALTIES}; saved {output_dir / 'experiment_results.csv'}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episodes", type=int, default=10_000)
    parser.add_argument("--alpha", type=float, default=0.1)
    parser.add_argument("--gamma", type=float, default=0.99)
    parser.add_argument("--epsilon", type=float, default=1.0)
    parser.add_argument("--min-epsilon", type=float, default=0.05)
    parser.add_argument("--epsilon-decay", type=float, default=0.9995)
    parser.add_argument("--moving-average-window", type=int, default=100)
    parser.add_argument("--max-days", type=int, default=None,
                        help="Smoke test only: maximum two unseen test days.")
    parser.add_argument("--smoke-root", type=Path, default=None,
                        help="Separate all smoke artifacts from production artifacts.")
    args = parser.parse_args()
    config = TrainConfig(args.episodes, args.alpha, args.gamma, args.epsilon,
                         args.min_epsilon, args.epsilon_decay, 50.0,
                         args.moving_average_window)
    if args.smoke_root is None and (config.episodes <= 3 or args.max_days is not None):
        parser.error("Bounded runs require --smoke-root to isolate artifacts.")
    if args.smoke_root is not None and (config.episodes > 3 or args.max_days is None
                                        or not 1 <= args.max_days <= 2):
        parser.error("Smoke runs require at most 3 episodes and 1–2 evaluation days.")
    if args.smoke_root is None:
        run_experiment(config)
    else:
        root = args.smoke_root.resolve()
        if root == PROJECT_ROOT.resolve() or root == DEFAULT_MODELS_DIR.resolve() or root == DEFAULT_RESULTS_DIR.resolve():
            parser.error("--smoke-root must be a separate directory.")
        run_experiment(config, experiment_models_dir=root / "models",
                       output_dir=root / "results", histories_dir=root / "histories",
                       max_days=args.max_days)


if __name__ == "__main__":
    main()
