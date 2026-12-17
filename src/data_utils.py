"""Validate the supplied hourly dataset and persist its leakage-free split."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .config import SPLIT_SEED


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "data" / "energy_data.csv"
SPLIT_PATH = PROJECT_ROOT / "data" / "split.json"
COLUMNS = ["date", "hour", "solar_kwh", "load_kwh", "tariff_pkr", "outage"]


def load_data(path=DATA_PATH):
    """Read and strictly validate all dataset assumptions before simulation."""
    df = pd.read_csv(path)
    if list(df.columns) != COLUMNS or df.isna().any().any():
        raise ValueError("Unexpected columns or missing values.")
    dates = pd.to_datetime(df["date"], format="%Y-%m-%d", errors="raise")
    if dates.dt.strftime("%Y-%m-%d").ne(df["date"]).any():
        raise ValueError("Dates must be YYYY-MM-DD.")
    numeric = COLUMNS[1:]
    if not all(pd.api.types.is_numeric_dtype(df[c]) for c in numeric):
        raise ValueError("Hourly measurements must be numeric.")
    if len(df) != 7704 or df["date"].nunique() != 321:
        raise ValueError("Expected 7,704 records on 321 days.")
    if df["date"].min() != "2018-07-15" or df["date"].max() != "2019-05-31":
        raise ValueError("Unexpected date range.")
    if df.duplicated(["date", "hour"]).any():
        raise ValueError("Duplicate date-hour pair.")
    if not df.groupby("date")["hour"].apply(lambda h: sorted(h.tolist()) == list(range(24))).all():
        raise ValueError("Each day must have exactly hours 0 through 23.")
    if not df["tariff_pkr"].isin([42, 55]).all() or not df["outage"].isin([0, 1]).all():
        raise ValueError("Unexpected tariff or outage value.")
    if (df[["solar_kwh", "load_kwh"]] < 0).any().any():
        raise ValueError("Energy cannot be negative.")
    return df.sort_values(["date", "hour"]).reset_index(drop=True)


def create_split(df, path=SPLIT_PATH, seed=SPLIT_SEED):
    """Create one deterministic date split and thresholds using training rows only."""
    dates = np.array(sorted(df["date"].unique()))
    shuffled = np.random.default_rng(seed).permutation(dates)
    cutoff = int(0.8 * len(dates))
    train_dates = sorted(shuffled[:cutoff].tolist())
    test_dates = sorted(shuffled[cutoff:].tolist())
    train = df[df["date"].isin(train_dates)]
    positive_solar = train.loc[train["solar_kwh"] > 0, "solar_kwh"]
    if positive_solar.empty:
        raise ValueError("Positive training solar values are needed for three bins.")
    thresholds = {
        "solar_kwh": [0.0, float(positive_solar.median())],
        "load_kwh": [float(train["load_kwh"].quantile(1 / 3)), float(train["load_kwh"].quantile(2 / 3))],
    }
    split = {"seed": seed, "train_dates": train_dates, "test_dates": test_dates, "thresholds": thresholds}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(split, indent=2) + "\n", encoding="utf-8")
    return split


def load_split(df, path=SPLIT_PATH):
    """Load the saved split; reject missing or changed dates instead of resplitting."""
    split = json.loads(Path(path).read_text(encoding="utf-8"))
    train = set(split["train_dates"])
    test = set(split["test_dates"])
    if train & test or train | test != set(df["date"].unique()):
        raise ValueError("Saved split does not match dataset dates.")
    if len(train) != 256 or len(test) != 65:
        raise ValueError("Saved split has unexpected day counts.")
    for edges in split["thresholds"].values():
        if len(edges) != 2 or edges[0] >= edges[1]:
            raise ValueError("Invalid saved discretization thresholds.")
    return split


if __name__ == "__main__":
    data = load_data()
    split = create_split(data) if not SPLIT_PATH.exists() else load_split(data)
    print(f"Validated {len(data)} rows; train={len(split['train_dates'])} days; test={len(split['test_dates'])} days")
    print("Training-only thresholds:", split["thresholds"])
