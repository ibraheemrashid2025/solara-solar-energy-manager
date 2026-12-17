"""Focused Phase 1 checks for data, battery physics, and tabular learning."""

import numpy as np
import pandas as pd
import pytest

from src.baseline import baseline_action, run_baseline_day
from src.config import EnvConfig
from src.data_utils import create_split, load_data, load_split
from src.env import SolarBatteryEnv
from src.qlearning import N_STATES, QLearningAgent, encode_state


@pytest.fixture(scope="module")
def real_data():
    return load_data()


@pytest.fixture(scope="module")
def real_split(real_data):
    return load_split(real_data)


def small_env(solar=0.0, load=0.0, tariff=42, outage=0, initial=5.0,
              charge_from_grid=True):
    rows = pd.DataFrame({"date": ["2020-01-01"] * 24, "hour": range(24),
                         "solar_kwh": [solar] + [0.0] * 23,
                         "load_kwh": [load] + [0.0] * 23,
                         "tariff_pkr": [tariff] + [42] * 23,
                         "outage": [outage] + [0] * 23})
    split = {"train_dates": ["2020-01-01"], "test_dates": [],
             "thresholds": {"solar_kwh": [0.0, 2.0], "load_kwh": [0.5, 1.0]}}
    env = SolarBatteryEnv(rows, split, config=EnvConfig(initial_kwh=initial),
                          charge_from_grid=charge_from_grid)
    env.reset(seed=1)
    return env


def test_dataset_integrity(real_data):
    assert real_data.shape == (7704, 6)
    assert real_data.groupby("date").size().eq(24).all()
    assert real_data["date"].nunique() == 321


def test_dataset_rejects_duplicate(real_data, tmp_path):
    bad = real_data.copy()
    bad.loc[1, ["date", "hour"]] = bad.loc[0, ["date", "hour"]]
    path = tmp_path / "bad.csv"
    bad.to_csv(path, index=False)
    with pytest.raises(ValueError, match="Duplicate"):
        load_data(path)


def test_split_separation_and_reproducibility(real_data, real_split, tmp_path):
    generated = create_split(real_data, tmp_path / "split.json")
    assert generated == real_split
    assert len(real_split["train_dates"]) == 256
    assert len(real_split["test_dates"]) == 65
    assert not set(real_split["train_dates"]) & set(real_split["test_dates"])
    train = real_data[real_data.date.isin(real_split["train_dates"])]
    assert real_split["thresholds"]["solar_kwh"][1] == train.loc[train.solar_kwh > 0, "solar_kwh"].median()


def test_test_day_cannot_enter_training(real_data, real_split):
    env = SolarBatteryEnv(real_data, real_split, mode="train")
    with pytest.raises(ValueError, match="train split"):
        env.reset(options={"date": real_split["test_dates"][0]})
    test_env = SolarBatteryEnv(real_data, real_split, mode="test")
    first, _ = test_env.reset(options={"date": real_split["test_dates"][0]})
    assert test_env.observation_space.contains(first)


def test_state_encoding_boundaries():
    assert N_STATES == 4320
    assert encode_state([0, 0, 0, 0, 0, 0]) == 0
    assert encode_state([23, 4, 2, 2, 1, 1]) == 4319
    with pytest.raises(ValueError):
        encode_state([24, 0, 0, 0, 0, 0])
    env = small_env(solar=0, load=0.5, initial=10)
    assert env.observation_space.contains(env._observation())


def test_capacity_and_charge_rate():
    env = small_env(solar=10, initial=9)
    _, _, _, _, info = env.step(0)
    assert info["battery_kwh"] == pytest.approx(10)
    assert info["solar_to_charge_kwh"] <= 3
    assert info["grid_to_charge_kwh"] == 0


def test_grid_charge_and_efficiency():
    env = small_env(initial=5)
    _, _, _, _, info = env.step(0)
    assert info["grid_to_charge_kwh"] == pytest.approx(3)
    assert info["battery_kwh"] == pytest.approx(5 + 3 * np.sqrt(0.9))
    assert info["cost_pkr"] == pytest.approx(126)


def test_discharge_rate_and_efficiency():
    env = small_env(load=10, initial=5)
    _, _, _, _, info = env.step(1)
    assert info["battery_draw_kwh"] == pytest.approx(3)
    assert info["battery_to_load_kwh"] == pytest.approx(3 * np.sqrt(0.9))
    assert info["battery_kwh"] == pytest.approx(2)
    env = small_env(load=10, initial=0.5)
    _, _, _, _, info = env.step(1)
    assert info["battery_kwh"] == 0


@pytest.mark.parametrize("action", [0, 1, 2])
def test_energy_conservation(action):
    env = small_env(solar=3, load=4, initial=5)
    before = env.battery_kwh
    _, _, _, _, i = env.step(action)
    assert i["solar_kwh"] == pytest.approx(i["solar_to_load_kwh"] + i["solar_to_charge_kwh"] + i["curtailed_solar_kwh"])
    assert i["load_kwh"] == pytest.approx(i["solar_to_load_kwh"] + i["battery_to_load_kwh"] + i["grid_to_load_kwh"] + i["unmet_kwh"])
    assert i["grid_kwh"] == pytest.approx(i["grid_to_load_kwh"] + i["grid_to_charge_kwh"])
    assert i["battery_kwh"] - before == pytest.approx((i["solar_to_charge_kwh"] + i["grid_to_charge_kwh"]) * env.config.efficiency - i["battery_draw_kwh"])


def test_outage_prevents_grid_charge_and_consumption():
    env = small_env(load=2, outage=1)
    _, reward, _, _, i = env.step(0)
    assert i["grid_kwh"] == 0
    assert i["grid_to_charge_kwh"] == 0
    assert i["unmet_kwh"] == pytest.approx(2)
    assert reward == pytest.approx(-100)


def test_baseline_is_solar_only_and_off_peak_outage_idle():
    assert baseline_action(pd.Series({"solar_kwh": 0, "load_kwh": 2, "tariff_pkr": 42})) == 2
    assert baseline_action(pd.Series({"solar_kwh": 0, "load_kwh": 2, "tariff_pkr": 55})) == 1
    env = small_env(solar=4, load=1, charge_from_grid=False)
    hourly = run_baseline_day(env, "2020-01-01")
    assert hourly[0]["action"] == 0
    assert hourly[0]["grid_to_charge_kwh"] == 0
    assert hourly[0]["solar_to_charge_kwh"] == pytest.approx(3)
    assert len(hourly) == 24


def test_reward_includes_grid_cost_and_unmet():
    env = small_env(solar=1, load=3, tariff=55)
    _, reward, _, _, i = env.step(2)
    assert i["grid_kwh"] == pytest.approx(2)
    assert i["cost_pkr"] == pytest.approx(110)
    assert reward == pytest.approx(-110)


def test_q_learning_update_and_terminal_target():
    agent = QLearningAgent(alpha=0.5, gamma=0.9)
    state = [0, 0, 0, 0, 0, 0]
    next_state = [1, 0, 0, 0, 0, 0]
    agent.q[encode_state(next_state), 2] = 10
    agent.update(state, 1, -2, next_state, False)
    assert agent.q[encode_state(state), 1] == pytest.approx(3.5)
    agent.update(state, 1, -2, next_state, True)
    assert agent.q[encode_state(state), 1] == pytest.approx(0.75)


def test_q_table_save_load_and_greedy(tmp_path):
    agent = QLearningAgent(seed=7)
    state = [0, 0, 0, 0, 0, 0]
    agent.q[0, 2] = 4
    path = tmp_path / "q.npy"
    agent.save(path)
    loaded = QLearningAgent()
    loaded.load(path)
    assert loaded.q.shape == (4320, 3)
    assert loaded.choose_action(state, greedy=True) == 2


def test_episode_ends_at_24_steps():
    env = small_env()
    for hour in range(24):
        _, _, terminated, truncated, info = env.step(2)
        assert info["hour"] == hour
        assert terminated == (hour == 23)
        assert not truncated
    with pytest.raises(RuntimeError):
        env.step(2)
