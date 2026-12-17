"""Bounded pipeline tests: never more than one episode per training call."""

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.data_utils import PROJECT_ROOT, load_data, load_split
from src.evaluate import REQUIRED_DAY_COLUMNS, _saving_pct, evaluate_day, evaluate_models
from src.experiment import can_reuse_default, run_experiment
from src.qlearning import QLearningAgent
from src.train import TrainConfig, file_sha256, train_one_seed


@pytest.fixture(scope="module")
def tiny_models(tmp_path_factory):
    root = tmp_path_factory.mktemp("tiny_pipeline")
    data = load_data()
    split = load_split(data)
    config = TrainConfig(episodes=1)
    paths = {}
    histories = {}
    for seed in (0, 1, 2):
        histories[seed], paths[seed] = train_one_seed(
            config, seed, data, split, root / "models", root / "training", progress=False)
    return root, config, data, split, paths, histories


def test_training_uses_only_training_days_and_saves_models(tiny_models):
    root, config, _, split, paths, histories = tiny_models
    for seed in (0, 1, 2):
        assert set(histories[seed].date).issubset(set(split["train_dates"]))
        assert paths[seed].is_file()
        assert (root / "training" / f"train_history_seed{seed}.csv").is_file()
        metadata = json.loads((root / "models" / f"training_seed{seed}.json").read_text())
        assert metadata["completed_episodes"] == config.episodes
        agent = QLearningAgent()
        agent.load(paths[seed])
        assert agent.q.shape == (4320, 3)


def test_training_is_seeded_and_agents_are_independent(tiny_models, tmp_path):
    _, config, data, split, paths, histories = tiny_models
    repeated, repeated_path = train_one_seed(config, 0, data, split,
                                             tmp_path / "models", tmp_path / "results",
                                             progress=False)
    pd.testing.assert_frame_equal(repeated, histories[0])
    assert file_sha256(repeated_path) == file_sha256(paths[0])
    assert file_sha256(paths[0]) != file_sha256(paths[1])
    first, second = QLearningAgent(seed=5), QLearningAgent(seed=5)
    state = [0, 0, 0, 0, 0, 0]
    assert [first.choose_action(state) for _ in range(10)] == [second.choose_action(state) for _ in range(10)]
    first.q[0, 0] = 9
    assert second.q[0, 0] == 0


def test_evaluation_is_unseen_greedy_and_does_not_learn(tiny_models, tmp_path, monkeypatch):
    _, _, data, split, paths, _ = tiny_models
    before = {seed: file_sha256(path) for seed, path in paths.items()}
    original = QLearningAgent.choose_action
    greedy_flags = []

    def checked_choice(self, state, greedy=False):
        greedy_flags.append(greedy)
        return original(self, state, greedy)

    def forbidden_update(*_args, **_kwargs):
        raise AssertionError("Evaluation attempted a Q update")

    monkeypatch.setattr(QLearningAgent, "choose_action", checked_choice)
    monkeypatch.setattr(QLearningAgent, "update", forbidden_update)
    summary, per_seed, per_day = evaluate_models(paths, tmp_path, data, split, max_days=2)
    assert set(per_day.date) == set(split["test_dates"][:2])
    assert len(per_day) == 8  # Two baseline days, plus three seeds per day.
    assert greedy_flags and all(greedy_flags)
    assert before == {seed: file_sha256(path) for seed, path in paths.items()}
    assert summary.test_days.tolist() == [2, 2]
    assert len(per_seed) == 3


def test_evaluation_metrics_and_dashboard_columns(tiny_models, tmp_path):
    _, _, data, split, paths, _ = tiny_models
    summary, per_seed, per_day = evaluate_models(paths, tmp_path, data, split, max_days=2)
    baseline_days = per_day[per_day.policy == "baseline"]
    baseline = summary[summary.policy == "baseline"].iloc[0]
    rl = summary[summary.policy == "qlearning"].iloc[0]
    assert baseline.mean_daily_cost_pkr == pytest.approx(baseline_days.daily_cost_pkr.mean())
    assert pd.isna(baseline.std_across_seeds_daily_cost_pkr)
    assert rl.mean_daily_cost_pkr == pytest.approx(per_seed.daily_cost_pkr.mean())
    assert rl.std_across_seeds_daily_unmet_kwh == pytest.approx(per_seed.daily_unmet_kwh.std(ddof=1))
    assert rl.mean_cost_savings_pct == pytest.approx(per_seed.cost_savings_pct.mean())
    assert np.isnan(_saving_pct(0, 0))
    day = evaluate_day("qlearning", split["test_dates"][0], paths[0], data, split)
    assert len(day) == 24 and day.dataset_split.eq("test").all()
    assert set(REQUIRED_DAY_COLUMNS).issubset(day.columns)
    train_day = evaluate_day("baseline", split["train_dates"][0], data=data, split=split)
    assert train_day.dataset_split.eq("train").all()


def test_default_reuse_checks_all_metadata(tiny_models, tmp_path):
    root, config, _, _, paths, _ = tiny_models
    copied = tmp_path / "models"
    copied.mkdir()
    (copied / paths[0].name).write_bytes(paths[0].read_bytes())
    source_meta = root / "models" / "training_seed0.json"
    target_meta = copied / source_meta.name
    target_meta.write_bytes(source_meta.read_bytes())
    assert can_reuse_default(copied, config, 0)
    assert not can_reuse_default(copied, replace(config, outage_penalty=100), 0)
    assert not can_reuse_default(copied, replace(config, gamma=0.8), 0)
    metadata = json.loads(target_meta.read_text())
    metadata["signature"]["training"]["episodes"] = 2
    target_meta.write_text(json.dumps(metadata))
    assert not can_reuse_default(copied, config, 0)


def test_experiment_isolates_penalty_models(tmp_path, monkeypatch):
    import src.experiment as experiment

    calls = []

    def fake_train(config, seed, data, split, models_dir, results_dir,
                   data_path, split_path, progress):
        path = Path(models_dir) / f"qtable_seed{seed}.npy"
        calls.append((config.outage_penalty, seed, path))
        return pd.DataFrame(), path

    def fake_evaluate(model_paths, output_dir, data, split, penalty, max_days):
        assert set(model_paths) == {0, 1, 2}
        assert all(f"penalty_{int(penalty)}" in str(path) for path in model_paths.values())
        return (pd.DataFrame([
            {"policy": "baseline", "test_days": 2, "mean_daily_cost_pkr": 100.0,
             "mean_daily_unmet_kwh": 1.0},
            {"policy": "qlearning", "test_days": 2, "mean_daily_cost_pkr": 80.0,
             "std_across_seeds_daily_cost_pkr": 2.0, "mean_daily_unmet_kwh": 0.5,
             "std_across_seeds_daily_unmet_kwh": 0.1, "mean_cost_savings_pct": 20.0,
             "std_across_seeds_cost_savings_pct": 2.0}
        ]), None, None)

    monkeypatch.setattr(experiment, "can_reuse_default", lambda *_args: False)
    monkeypatch.setattr(experiment, "train_one_seed", fake_train)
    monkeypatch.setattr(experiment, "evaluate_models", fake_evaluate)
    result = run_experiment(TrainConfig(episodes=1),
                            production_models_dir=tmp_path / "production",
                            experiment_models_dir=tmp_path / "experiment_models",
                            output_dir=tmp_path / "output",
                            histories_dir=tmp_path / "histories", max_days=2,
                            data=object(), split=object(), progress=False)
    assert len(calls) == 9 and len(result) == 3
    assert {penalty for penalty, _, _ in calls} == {50.0, 100.0, 200.0}
    assert all((tmp_path / "experiment_models") in path.parents for _, _, path in calls)
    assert (tmp_path / "output" / "experiment_results.csv").is_file()
    assert (tmp_path / "output" / "experiment_plot.png").is_file()


def test_smoke_guard_prevents_production_overwrite():
    completed = subprocess.run([sys.executable, "-m", "src.train", "--episodes", "2"],
                               cwd=PROJECT_ROOT, capture_output=True, text=True)
    assert completed.returncode != 0
    assert "separate --models-dir and --results-dir" in completed.stderr
