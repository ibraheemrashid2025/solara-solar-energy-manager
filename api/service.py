"""Read-only application service; simulator and learning rules remain in src/."""

import hashlib
import json
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from threading import RLock

import numpy as np
import pandas as pd

from src.config import EnvConfig
from src.data_utils import PROJECT_ROOT, load_data, load_split
from src.evaluate import evaluate_day


PENALTIES = (50, 100, 200)
SEEDS = (0, 1, 2)
PLOTS = {"learning-curves": "learning_curves.png", "experiment": "experiment_plot.png"}


class ArtifactError(Exception):
    """A required saved artifact is missing or incompatible."""


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def records(frame):
    # Pandas JSON converts NaN to null and NumPy scalars to native JSON values.
    return json.loads(frame.to_json(orient="records", double_precision=15))


def daily_metrics(frame):
    if len(frame) != 24 or frame.hour.tolist() != list(range(24)):
        raise ArtifactError("Simulation did not return a complete 24-hour day.")
    return {"cost_pkr": float(frame.cost_pkr.sum()),
            "unmet_kwh": float(frame.unmet_kwh.sum()),
            "final_battery_kwh": float(frame.battery_kwh.iloc[-1]),
            "grid_kwh": float(frame.grid_kwh.sum())}


class EnergyService:
    """Cache immutable replay responses, never mutable Gym environments."""

    def __init__(self, root=PROJECT_ROOT):
        self.root = Path(root)
        self._lock = RLock()
        self._revision = None
        self.data = self.split = None

    def _inputs(self):
        data_path, split_path = self.root / "data/energy_data.csv", self.root / "data/split.json"
        try:
            revision = tuple((p.stat().st_mtime_ns, p.stat().st_size) for p in (data_path, split_path))
            if revision != self._revision:
                data = load_data(data_path)
                split = load_split(data, split_path)
                self.data, self.split = data, split
                self.data_hash, self.split_hash = sha256(data_path), sha256(split_path)
                self._revision = revision
                self._replay.cache_clear()
        except (OSError, ValueError, KeyError) as exc:
            raise ArtifactError("Dataset or saved split is missing or invalid.") from exc

    def _model(self, penalty, seed):
        if penalty not in PENALTIES or seed not in SEEDS:
            raise ValueError("Choose penalty 50, 100, or 200 and seed 0, 1, or 2.")
        folder = self.root / "models"
        if penalty != 50:
            folder = folder / "experiment" / f"penalty_{penalty}"
        return folder / f"qtable_seed{seed}.npy", folder / f"training_seed{seed}.json"

    def catalog(self):
        with self._lock:
            self._inputs()
            models = []
            for penalty in PENALTIES:
                for seed in SEEDS:
                    model, metadata = self._model(penalty, seed)
                    models.append({"penalty": penalty, "seed": seed,
                                   "available": model.is_file() and metadata.is_file()})
            return {"dates": [{"date": date, "split": "test" if date in self.split["test_dates"] else "train"}
                              for date in sorted(self.data.date.unique())],
                    "default_date": self.split["test_dates"][0],
                    "models": models, "penalties": PENALTIES, "seeds": SEEDS,
                    "training_days": len(self.split["train_dates"]),
                    "test_days": len(self.split["test_dates"]),
                    "physics": asdict(EnvConfig()),
                    "dataset_sha256": self.data_hash, "split_sha256": self.split_hash}

    def compare(self, date, penalty, seed):
        with self._lock:
            self._inputs()
            if date not in self.split["train_dates"] and date not in self.split["test_dates"]:
                raise ValueError("The requested date is not in the saved dataset.")
            model, metadata = self._model(penalty, seed)
            try:
                version = tuple((p.stat().st_mtime_ns, p.stat().st_size) for p in (model, metadata))
            except OSError as exc:
                raise ArtifactError("Selected model or its training metadata is missing.") from exc
            return self._replay(date, penalty, seed, self._revision, version)

    @lru_cache(maxsize=64)
    def _replay(self, date, penalty, seed, revision, model_version):
        model, metadata = self._model(penalty, seed)
        try:
            meta = json.loads(metadata.read_text(encoding="utf-8"))
            sig = meta["signature"]
            model_hash = sha256(model)
            valid = (sig["dataset_sha256"] == self.data_hash
                     and sig["split_sha256"] == self.split_hash
                     and meta["model_sha256"] == model_hash
                     and sig["seed"] == seed
                     and sig["training"]["outage_penalty"] == penalty
                     and sig["state_sizes"] == [24, 5, 3, 3, 2, 2]
                     and sig["actions"] == 3
                     and sig["physics"] == asdict(EnvConfig(outage_penalty=float(penalty))))
            if not valid:
                raise ArtifactError("Selected model is incompatible with the current data or simulator settings.")
            table = np.load(model, allow_pickle=False)
            if table.shape != (4320, 3) or not np.isfinite(table).all():
                raise ArtifactError("Selected Q-table is invalid.")
            baseline = evaluate_day("baseline", date, data=self.data, split=self.split, outage_penalty=penalty)
            agent = evaluate_day("qlearning", date, model, self.data, self.split, penalty)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ArtifactError("Selected model could not be validated or replayed.") from exc
        base_metrics, agent_metrics = daily_metrics(baseline), daily_metrics(agent)
        base_cost = base_metrics["cost_pkr"]
        day = self.data[self.data.date == date].sort_values("hour")
        return {"date": date, "dataset_split": "test" if date in self.split["test_dates"] else "train",
                "model": {"penalty": penalty, "seed": seed, "sha256": model_hash,
                          "episodes": meta["completed_episodes"]},
                "physics": asdict(EnvConfig(outage_penalty=float(penalty))),
                "inputs": records(day),
                "baseline": {"hourly": records(baseline), "metrics": base_metrics},
                "qlearning": {"hourly": records(agent), "metrics": agent_metrics},
                "cost_savings_pct": 100 * (base_cost - agent_metrics["cost_pkr"]) / base_cost if base_cost else None,
                "solar_kwh": float(day.solar_kwh.sum()), "load_kwh": float(day.load_kwh.sum()),
                "outage_hours": day.loc[day.outage == 1, "hour"].tolist()}

    def result_table(self, name):
        filenames = {"default": "results.csv", "experiments": "experiment_results.csv", "seeds": "per_seed_metrics.csv"}
        path = self.root / "results" / filenames[name]
        required = {"default": {"policy", "test_days", "mean_daily_cost_pkr", "mean_daily_unmet_kwh"},
                    "experiments": {"outage_penalty", "test_days", "mean_daily_cost_pkr", "mean_daily_unmet_kwh"},
                    "seeds": {"seed", "daily_cost_pkr", "daily_unmet_kwh"}}
        try:
            frame = pd.read_csv(path)
            if not required[name].issubset(frame.columns) or frame.empty:
                raise ValueError("Invalid schema")
            return {"available": True, "rows": records(frame), "message": None}
        except (OSError, ValueError):
            return {"available": False, "rows": [], "message": f"Saved {name} results are missing or invalid. Run offline evaluation to restore them."}

    def plot_path(self, name):
        if name not in PLOTS:
            raise ValueError("Unknown plot.")
        path = self.root / "results" / PLOTS[name]
        if not path.is_file():
            raise ArtifactError("Saved plot is missing. Run the corresponding offline pipeline to restore it.")
        return path
