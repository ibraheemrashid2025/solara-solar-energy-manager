export type Split = "train" | "test";
export type Physics = { capacity_kwh: number; initial_kwh: number; max_charge_kwh: number; max_discharge_kwh: number; efficiency: number; outage_penalty: number };
export type Catalog = {
  dates: { date: string; split: Split }[]; default_date: string;
  models: { penalty: number; seed: number; available: boolean }[];
  penalties: number[]; seeds: number[]; training_days: number; test_days: number;
  physics: Physics; dataset_sha256: string; split_sha256: string;
};
export type InputRow = { date: string; hour: number; solar_kwh: number; load_kwh: number; tariff_pkr: number; outage: number };
export type HourRow = {
  date: string; hour: number; action: number; battery_kwh: number; grid_kwh: number; cost_pkr: number; unmet_kwh: number;
  solar_kwh: number; load_kwh: number; outage: number; solar_to_load_kwh: number; solar_to_charge_kwh: number;
  grid_to_charge_kwh: number; grid_to_load_kwh: number; battery_draw_kwh: number; battery_to_load_kwh: number;
  curtailed_solar_kwh: number; dataset_split: Split;
};
export type Metrics = { cost_pkr: number; unmet_kwh: number; final_battery_kwh: number; grid_kwh: number };
export type Day = {
  date: string; dataset_split: Split; model: { penalty: number; seed: number; sha256: string; episodes: number };
  physics: Physics; inputs: InputRow[];
  baseline: { hourly: HourRow[]; metrics: Metrics }; qlearning: { hourly: HourRow[]; metrics: Metrics };
  cost_savings_pct: number | null; solar_kwh: number; load_kwh: number; outage_hours: number[];
};
export type ResultRow = Record<string, number | string | null>;
export type ResultTable = { available: boolean; rows: ResultRow[]; message: string | null };
export type View = "overview" | "replay" | "results" | "system";
