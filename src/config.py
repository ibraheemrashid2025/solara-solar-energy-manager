"""Shared, editable physical and learning constants."""

from dataclasses import dataclass
from math import sqrt


SPLIT_SEED = 42
BATTERY_CAPACITY_KWH = 10.0
INITIAL_BATTERY_KWH = 5.0
MAX_CHARGE_KWH = 3.0
MAX_DISCHARGE_KWH = 3.0
ROUND_TRIP_EFFICIENCY = 0.90
OUTAGE_PENALTY_PKR_PER_KWH = 50.0


@dataclass(frozen=True)
class EnvConfig:
    capacity_kwh: float = BATTERY_CAPACITY_KWH
    initial_kwh: float = INITIAL_BATTERY_KWH
    max_charge_kwh: float = MAX_CHARGE_KWH
    max_discharge_kwh: float = MAX_DISCHARGE_KWH
    efficiency: float = sqrt(ROUND_TRIP_EFFICIENCY)
    outage_penalty: float = OUTAGE_PENALTY_PKR_PER_KWH

    def __post_init__(self):
        if not (0 < self.efficiency <= 1):
            raise ValueError("Efficiency must be in (0, 1].")
        if not (0 <= self.initial_kwh <= self.capacity_kwh):
            raise ValueError("Initial energy must fit the battery.")
        if self.max_charge_kwh <= 0 or self.max_discharge_kwh <= 0:
            raise ValueError("Charge and discharge rates must be positive.")
        if self.outage_penalty < 0:
            raise ValueError("Outage penalty cannot be negative.")
