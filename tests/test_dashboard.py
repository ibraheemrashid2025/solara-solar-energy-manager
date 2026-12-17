"""Bounded dashboard integration checks against saved production artifacts."""

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from dashboard import app
from src.data_utils import load_data, load_split
from src.evaluate import evaluate_day


@pytest.fixture(scope="module")
def project_inputs():
    data = load_data()
    return data, load_split(data)


def test_dashboard_imports_and_all_nine_models_replay(project_inputs):
    data, split = project_inputs
    date = split["test_dates"][0]
    for penalty in (50, 100, 200):
        for seed in (0, 1, 2):
            path = app.checked_model_path(penalty, seed)
            frame = evaluate_day("qlearning", date, model_path=path,
                                 data=data, split=split, outage_penalty=penalty)
            assert len(frame) == 24
            assert list(frame.hour) == list(range(24))
            assert frame.dataset_split.eq("test").all()
            assert app.daily_metrics(frame)["cost_pkr"] >= 0


def test_saved_split_classification_and_default_day(project_inputs):
    data, split = project_inputs
    assert split["test_dates"][0] in set(data.date)
    assert app.date_split(split["test_dates"][0], split) == "test"
    assert app.date_split(split["train_dates"][0], split) == "train"
    with pytest.raises(ValueError):
        app.date_split("2099-01-01", split)


def test_daily_metrics_match_saved_evaluation(project_inputs):
    data, split = project_inputs
    date = split["test_dates"][0]
    baseline = evaluate_day("baseline", date, data=data, split=split)
    agent = evaluate_day("qlearning", date, model_path=app.checked_model_path(50, 0),
                         data=data, split=split)
    saved = pd.read_csv(app.ROOT / "results" / "per_day_metrics.csv")
    for policy, frame, seed in (("baseline", baseline, None), ("qlearning", agent, 0)):
        rows = saved[(saved.date == date) & (saved.policy == policy)]
        if seed is not None:
            rows = rows[rows.seed == seed]
        assert len(rows) == 1
        metrics = app.daily_metrics(frame)
        assert metrics["cost_pkr"] == pytest.approx(rows.daily_cost_pkr.iloc[0])
        assert metrics["unmet_kwh"] == pytest.approx(rows.daily_unmet_kwh.iloc[0])
        assert metrics["final_battery_kwh"] == pytest.approx(rows.final_battery_kwh.iloc[0])
    assert app.cost_savings(0, 0) is None


def test_missing_model_has_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="Trained model is missing"):
        app.checked_model_path(50, 0, root=tmp_path)


def test_playback_is_bounded():
    assert app.advance_replay(0, 0.4, 1.0) == 0
    assert app.advance_replay(0, 2.1, 1.0) == 2
    assert app.advance_replay(22, 5, 0.5) == 23
    assert app.advance_replay(23, 1, 0.5) == 23


def test_streamlit_app_renders_without_server():
    test_app = AppTest.from_file(str(app.ROOT / "dashboard" / "app.py"))
    test_app.run(timeout=30)
    assert not test_app.exception
    assert len(test_app.tabs) == 3
    date_selector = next(box for box in test_app.selectbox if box.label == "Date")
    assert date_selector.value in load_split(load_data())["test_dates"]
