"""Verify all nine API replay policies against every saved unseen-day metric."""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from api.service import EnergyService


def main():
    paths = [p for folder in ("models", "results", "data") for p in (ROOT / folder).rglob("*") if p.is_file()]
    hashes = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    service = EnergyService()
    count = 0
    for penalty in (50, 100, 200):
        folder = ROOT / "results" if penalty == 50 else ROOT / "results/experiment" / f"penalty_{penalty}" / "evaluation"
        saved = pd.read_csv(folder / "per_day_metrics.csv")
        for seed in (0, 1, 2):
            for row in saved[(saved.policy == "qlearning") & (saved.seed == seed)].itertuples():
                replay = service.compare(row.date, penalty, seed)
                metrics = replay["qlearning"]["metrics"]
                assert np.isclose(metrics["cost_pkr"], row.daily_cost_pkr, rtol=1e-10, atol=1e-10)
                assert np.isclose(metrics["unmet_kwh"], row.daily_unmet_kwh, rtol=1e-10, atol=1e-10)
                assert np.isclose(metrics["final_battery_kwh"], row.final_battery_kwh, rtol=1e-10, atol=1e-10)
                baseline = saved[(saved.policy == "baseline") & (saved.date == row.date)].iloc[0]
                assert np.isclose(replay["baseline"]["metrics"]["cost_pkr"], baseline.daily_cost_pkr)
                assert np.isclose(replay["baseline"]["metrics"]["unmet_kwh"], baseline.daily_unmet_kwh)
                count += 1
            print(f"Verified penalty {penalty}, seed {seed}: 65 unseen days", flush=True)
    assert count == 585
    assert hashes == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    print(f"PASS: {count} model-day comparisons. Production artifacts unchanged.")


if __name__ == "__main__":
    main()
