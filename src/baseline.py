"""Specified simple rule; create its environment with charge_from_grid=False."""


def baseline_action(hour_row):
    """Charge surplus solar first; discharge residual load only at peak tariff."""
    if hour_row.solar_kwh > hour_row.load_kwh:
        return 0
    if hour_row.tariff_pkr == 55 and hour_row.load_kwh > hour_row.solar_kwh:
        return 1
    return 2


def run_baseline_day(env, date):
    """Run the rule through the same battery simulator, with solar-only charging."""
    if env.charge_from_grid:
        raise ValueError("Baseline environment must use charge_from_grid=False.")
    env.reset(options={"date": date})
    hourly = []
    for _, row in env.current_day.iterrows():
        _, _, done, _, info = env.step(baseline_action(row))
        hourly.append(info)
        if done:
            break
    return hourly
