"""One-day Gymnasium environment with explicit hourly energy accounting."""

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from .config import EnvConfig
from .data_utils import load_data, load_split


class SolarBatteryEnv(gym.Env):
    """Actions: 0 charge, 1 discharge, 2 idle; observations have six discrete fields."""

    metadata = {"render_modes": []}

    def __init__(self, data=None, split=None, mode="train", config=None, charge_from_grid=True):
        super().__init__()
        if mode not in ("train", "test"):
            raise ValueError("mode must be 'train' or 'test'.")
        self.data = load_data() if data is None else data.copy()
        self.split = load_split(self.data) if split is None else split
        self.mode = mode
        self.config = config or EnvConfig()
        self.charge_from_grid = charge_from_grid
        self.dates = tuple(self.split[f"{mode}_dates"])
        if not self.dates:
            raise ValueError("Selected split has no days.")
        self.days = {date: frame.sort_values("hour").reset_index(drop=True)
                     for date, frame in self.data.groupby("date") if date in self.dates}
        if set(self.days) != set(self.dates):
            raise ValueError("Split contains dates missing from data.")
        self.action_space = spaces.Discrete(3)
        self.observation_space = spaces.MultiDiscrete([24, 5, 3, 3, 2, 2])
        self.current_day = None
        self.hour_index = 0
        self.battery_kwh = self.config.initial_kwh

    def _observation(self):
        row = self.current_day.iloc[self.hour_index]
        edges = self.split["thresholds"]
        battery_bin = min(int(self.battery_kwh / self.config.capacity_kwh * 5), 4)
        solar_bin = int(np.searchsorted(edges["solar_kwh"], row.solar_kwh, side="left"))
        load_bin = int(np.searchsorted(edges["load_kwh"], row.load_kwh, side="right"))
        return np.array([int(row.hour), battery_bin, solar_bin, load_bin,
                         int(row.tariff_pkr == 55), int(row.outage)], dtype=np.int64)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        requested = (options or {}).get("date")
        if requested is None:
            date = str(self.np_random.choice(self.dates))
        else:
            date = str(requested)
            if date not in self.days:
                raise ValueError(f"Date {date} is not in the {self.mode} split.")
        self.current_day = self.days[date]
        self.hour_index = 0
        self.battery_kwh = self.config.initial_kwh
        return self._observation(), {"date": date}

    def step(self, action):
        if self.current_day is None or self.hour_index >= 24:
            raise RuntimeError("Call reset() before step() or after episode end.")
        if not self.action_space.contains(action):
            raise ValueError("Action must be 0, 1, or 2.")
        row = self.current_day.iloc[self.hour_index]
        solar = float(row.solar_kwh)
        load = float(row.load_kwh)
        outage = int(row.outage)
        eta = self.config.efficiency
        solar_to_load = min(solar, load)
        residual = load - solar_to_load
        surplus = solar - solar_to_load
        charge_solar = charge_grid = battery_draw = discharge_to_load = 0.0

        # Charge rate is input energy; battery gains input * efficiency.
        if action == 0:
            charge_limit = min(self.config.max_charge_kwh,
                               (self.config.capacity_kwh - self.battery_kwh) / eta)
            charge_solar = min(surplus, charge_limit)
            if self.charge_from_grid and not outage:
                charge_grid = charge_limit - charge_solar
            self.battery_kwh += (charge_solar + charge_grid) * eta
        # Discharge rate is energy removed from battery; load receives draw * efficiency.
        elif action == 1:
            battery_draw = min(self.config.max_discharge_kwh, self.battery_kwh, residual / eta)
            discharge_to_load = battery_draw * eta
            self.battery_kwh -= battery_draw

        remaining = max(0.0, residual - discharge_to_load)
        grid_to_load = 0.0 if outage else remaining
        unmet = remaining if outage else 0.0
        grid = grid_to_load + charge_grid
        cost = grid * float(row.tariff_pkr)
        reward = -cost - self.config.outage_penalty * unmet
        self.battery_kwh = min(self.config.capacity_kwh, max(0.0, self.battery_kwh))
        info = {"date": str(row.date), "hour": int(row.hour), "action": int(action),
                "battery_kwh": self.battery_kwh, "grid_kwh": grid, "cost_pkr": cost,
                "unmet_kwh": unmet, "solar_kwh": solar, "load_kwh": load,
                "outage": outage, "solar_to_load_kwh": solar_to_load,
                "solar_to_charge_kwh": charge_solar, "grid_to_charge_kwh": charge_grid,
                "grid_to_load_kwh": grid_to_load, "battery_draw_kwh": battery_draw,
                "battery_to_load_kwh": discharge_to_load,
                "curtailed_solar_kwh": surplus - charge_solar}
        self.hour_index += 1
        terminated = self.hour_index == 24
        observation = np.zeros(6, dtype=np.int64) if terminated else self._observation()
        return observation, reward, terminated, False, info
