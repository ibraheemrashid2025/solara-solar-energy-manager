"""Train independent, reproducible tabular agents on training days only."""

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import EnvConfig
from .data_utils import DATA_PATH, PROJECT_ROOT, SPLIT_PATH, load_data, load_split
from .env import SolarBatteryEnv
from .qlearning import QLearningAgent


DEFAULT_MODELS_DIR = PROJECT_ROOT / "models"
DEFAULT_RESULTS_DIR = PROJECT_ROOT / "results"


@dataclass(frozen=True)
class TrainConfig:
    episodes: int = 10_000
    alpha: float = 0.1
    gamma: float = 0.99
    epsilon: float = 1.0
    min_epsilon: float = 0.05
    epsilon_decay: float = 0.9995
    outage_penalty: float = 50.0
    moving_average_window: int = 100

    def __post_init__(self):
        if self.episodes < 1 or self.moving_average_window < 1:
            raise ValueError("Episodes and moving-average window must be positive.")
        # Reuse the agent's parameter validation before starting any training.
        QLearningAgent(self.alpha, self.gamma, self.epsilon,
                       self.epsilon_decay, self.min_epsilon)
        EnvConfig(outage_penalty=self.outage_penalty)


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_signature(config, seed, data_path=DATA_PATH, split_path=SPLIT_PATH):
    """Everything that must match before reusing a saved model."""
    return {"seed": int(seed), "training": asdict(config),
            "dataset_sha256": file_sha256(data_path),
            "split_sha256": file_sha256(split_path),
            "physics": asdict(EnvConfig(outage_penalty=config.outage_penalty)),
            "state_sizes": [24, 5, 3, 3, 2, 2], "actions": 3}


def train_one_seed(config, seed, data, split, models_dir=DEFAULT_MODELS_DIR,
                   results_dir=DEFAULT_RESULTS_DIR, data_path=DATA_PATH,
                   split_path=SPLIT_PATH, progress=True):
    """Start a fresh Q-table and train on randomly sampled training days."""
    models_dir, results_dir = Path(models_dir), Path(results_dir)
    models_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    env = SolarBatteryEnv(data, split, mode="train",
                          config=EnvConfig(outage_penalty=config.outage_penalty))
    agent = QLearningAgent(config.alpha, config.gamma, config.epsilon,
                           config.epsilon_decay, config.min_epsilon, seed=seed)
    history = []
    for episode in range(1, config.episodes + 1):
        observation, reset_info = env.reset(seed=seed if episode == 1 else None)
        epsilon_used = agent.epsilon
        total_reward = total_cost = total_unmet = 0.0
        done = False
        while not done:
            action = agent.choose_action(observation)
            next_observation, reward, done, _, info = env.step(action)
            agent.update(observation, action, reward, next_observation, done)
            observation = next_observation
            total_reward += reward
            total_cost += info["cost_pkr"]
            total_unmet += info["unmet_kwh"]
        history.append({"seed": seed, "episode": episode, "date": reset_info["date"],
                        "reward": total_reward, "epsilon": epsilon_used,
                        "daily_cost_pkr": total_cost, "daily_unmet_kwh": total_unmet})
        agent.decay_epsilon()
        if progress and episode % 1000 == 0:
            print(f"Seed {seed}: {episode}/{config.episodes} episodes, epsilon={agent.epsilon:.4f}", flush=True)
    model_path = models_dir / f"qtable_seed{seed}.npy"
    agent.save(model_path)
    pd.DataFrame(history).to_csv(results_dir / f"train_history_seed{seed}.csv", index=False)
    metadata = {"signature": run_signature(config, seed, data_path, split_path),
                "completed_episodes": config.episodes,
                "final_epsilon": agent.epsilon,
                "model_sha256": file_sha256(model_path)}
    (models_dir / f"training_seed{seed}.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    if progress:
        print(f"Seed {seed} complete: {config.episodes} episodes; saved {model_path}", flush=True)
    return pd.DataFrame(history), model_path


def plot_learning_curves(histories, output_path, window=100):
    """Plot moving average reward, then mean and sample std across seeds."""
    if window < 1 or not histories:
        raise ValueError("Need histories and a positive moving-average window.")
    lengths = {len(history) for history in histories.values()}
    if len(lengths) != 1:
        raise ValueError("Seed histories must have equal episode counts.")
    curves = np.vstack([
        histories[seed]["reward"].rolling(window, min_periods=1).mean().to_numpy()
        for seed in sorted(histories)
    ])
    episodes = np.arange(1, curves.shape[1] + 1)
    mean = curves.mean(axis=0)
    std = curves.std(axis=0, ddof=1) if len(curves) > 1 else np.zeros_like(mean)
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(episodes, mean, color="#167a50", label="Mean across seeds")
    ax.fill_between(episodes, mean - std, mean + std, color="#167a50",
                    alpha=0.2, label="±1 standard deviation")
    ax.set(title=f"Training reward (moving average: {window} episodes)",
           xlabel="Training episode", ylabel="Daily reward (PKR equivalent)")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def train_all(config, seeds=(0, 1, 2), models_dir=DEFAULT_MODELS_DIR,
              results_dir=DEFAULT_RESULTS_DIR, data=None, split=None,
              data_path=DATA_PATH, split_path=SPLIT_PATH, progress=True):
    if len(set(seeds)) != len(seeds) or not seeds:
        raise ValueError("Provide distinct seeds.")
    data = load_data(data_path) if data is None else data
    split = load_split(data, split_path) if split is None else split
    histories = {}
    for seed in seeds:
        histories[seed], _ = train_one_seed(config, seed, data, split, models_dir,
                                             results_dir, data_path, split_path, progress)
    results_dir = Path(results_dir)
    plot_learning_curves(histories, results_dir / "learning_curves.png",
                         config.moving_average_window)
    (results_dir / "training_config.json").write_text(
        json.dumps({"settings": asdict(config), "seeds": list(seeds),
                    "dataset_sha256": file_sha256(data_path),
                    "split_sha256": file_sha256(split_path)}, indent=2) + "\n",
        encoding="utf-8")
    if progress:
        print(f"Training complete: {len(seeds)} independent models; histories and learning curve saved.")
    return histories


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--episodes", type=int, default=10_000)
    parser.add_argument("--alpha", type=float, default=0.1)
    parser.add_argument("--gamma", type=float, default=0.99)
    parser.add_argument("--epsilon", type=float, default=1.0)
    parser.add_argument("--min-epsilon", type=float, default=0.05)
    parser.add_argument("--epsilon-decay", type=float, default=0.9995)
    parser.add_argument("--outage-penalty", type=float, default=50.0)
    parser.add_argument("--moving-average-window", type=int, default=100)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    parser.add_argument("--models-dir", type=Path, default=DEFAULT_MODELS_DIR)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    args = parser.parse_args()
    config = TrainConfig(args.episodes, args.alpha, args.gamma, args.epsilon,
                         args.min_epsilon, args.epsilon_decay,
                         args.outage_penalty, args.moving_average_window)
    if config.episodes <= 3 and (args.models_dir.resolve() == DEFAULT_MODELS_DIR.resolve()
                                  or args.results_dir.resolve() == DEFAULT_RESULTS_DIR.resolve()):
        parser.error("Short smoke runs require separate --models-dir and --results-dir.")
    train_all(config, tuple(args.seeds), args.models_dir, args.results_dir)


if __name__ == "__main__":
    main()
