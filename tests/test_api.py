"""API contracts and parity with the original, saved Python evaluation."""
import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.service import ArtifactError, EnergyService
from src.data_utils import PROJECT_ROOT
from src.evaluate import evaluate_day


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as instance:
        yield instance


def test_catalog_and_health(client):
    catalog = client.get("/catalog").json()
    assert len(catalog["dates"]) == 321
    assert catalog["training_days"] == 256 and catalog["test_days"] == 65
    assert len(catalog["models"]) == 9 and all(m["available"] for m in catalog["models"])
    assert next(d["split"] for d in catalog["dates"] if d["date"] == catalog["default_date"]) == "test"
    assert client.get("/health").json()["models_available"] == 9


@pytest.mark.parametrize("penalty", [50, 100, 200])
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_day_hourly_and_saved_metrics_parity(client, penalty, seed):
    date = client.get("/catalog").json()["default_date"]
    response = client.get("/day", params={"date": date, "penalty": penalty, "seed": seed})
    assert response.status_code == 200, response.text
    result = response.json()
    folder = PROJECT_ROOT / "results"
    if penalty != 50:
        folder = folder / "experiment" / f"penalty_{penalty}" / "evaluation"
    saved = pd.read_csv(folder / "per_day_metrics.csv")
    model, _ = EnergyService()._model(penalty, seed)
    expected = evaluate_day("qlearning", date, model_path=model, outage_penalty=penalty)
    for policy in ("baseline", "qlearning"):
        hourly = result[policy]["hourly"]
        assert [r["hour"] for r in hourly] == list(range(24))
        assert all(r["dataset_split"] == "test" for r in hourly)
        row = saved[(saved.date == date) & (saved.policy == policy)]
        if policy == "qlearning":
            row = row[row.seed == seed]
            for key in ("action", "battery_kwh", "grid_kwh", "cost_pkr", "unmet_kwh", "solar_to_charge_kwh", "battery_to_load_kwh"):
                assert np.allclose([r[key] for r in hourly], expected[key])
        metrics = result[policy]["metrics"]
        assert metrics["cost_pkr"] == pytest.approx(row.daily_cost_pkr.iloc[0])
        assert metrics["unmet_kwh"] == pytest.approx(row.daily_unmet_kwh.iloc[0])
        assert metrics["final_battery_kwh"] == pytest.approx(row.final_battery_kwh.iloc[0])
    assert result["cost_savings_pct"] == pytest.approx(100 * (result["baseline"]["metrics"]["cost_pkr"] - result["qlearning"]["metrics"]["cost_pkr"]) / result["baseline"]["metrics"]["cost_pkr"])


@pytest.mark.parametrize("params", [
    {"date": "2099-01-01"}, {"date": "bad-date"},
    {"date": "2018-07-15", "penalty": 75}, {"date": "2018-07-15", "seed": 8},
    {"date": "../../models"},
])
def test_rejects_invalid_selections(client, params):
    assert client.get("/day", params=params).status_code == 422


def test_training_dates_are_explicitly_labeled(client):
    catalog = client.get("/catalog").json()
    date = next(d["date"] for d in catalog["dates"] if d["split"] == "train")
    result = client.get("/day", params={"date": date}).json()
    assert result["dataset_split"] == "train"
    assert all(r["dataset_split"] == "train" for r in result["qlearning"]["hourly"])


def test_results_json_nulls_and_plot_allowlist(client):
    result = client.get("/results/default").json()
    assert result["available"]
    assert result["rows"][0]["std_across_seeds_daily_cost_pkr"] is None
    assert len(client.get("/results/experiments").json()["rows"]) == 3
    assert client.get("/plots/learning-curves").headers["content-type"] == "image/png"
    assert client.get("/plots/unknown").status_code == 422


def test_missing_and_incompatible_artifacts(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "models").mkdir()
    for name in ("energy_data.csv", "split.json"):
        shutil.copy2(PROJECT_ROOT / "data" / name, tmp_path / "data" / name)
    service = EnergyService(tmp_path)
    date = service.catalog()["default_date"]
    with pytest.raises(ArtifactError, match="missing"):
        service.compare(date, 50, 0)
    for name in ("qtable_seed0.npy", "training_seed0.json"):
        shutil.copy2(PROJECT_ROOT / "models" / name, tmp_path / "models" / name)
    first = service.compare(date, 50, 0)
    assert first["model"]["seed"] == 0
    path = tmp_path / "models/training_seed0.json"
    meta = json.loads(path.read_text())
    meta["signature"]["physics"]["capacity_kwh"] = 20
    path.write_text(json.dumps(meta))
    with pytest.raises(ArtifactError, match="incompatible"):
        service.compare(date, 50, 0)
    assert not service.result_table("default")["available"]


def test_concurrent_replays_do_not_share_simulation_state(client):
    catalog = client.get("/catalog").json()
    dates = [d["date"] for d in catalog["dates"] if d["split"] == "test"][:2]
    def replay(date):
        return client.get("/day", params={"date": date, "penalty": 200, "seed": 2}).json()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(replay, dates * 2))
    assert results[0] == results[2] and results[1] == results[3]
    assert [r["date"] for r in results] == dates * 2


def test_inference_does_not_write_models_or_results(client):
    paths = list((PROJECT_ROOT / "models").rglob("*")) + list((PROJECT_ROOT / "results").rglob("*"))
    digest = lambda: {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}
    before = digest()
    date = client.get("/catalog").json()["default_date"]
    assert client.get("/day", params={"date": date}).status_code == 200
    assert digest() == before
