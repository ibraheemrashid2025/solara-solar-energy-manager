# Solar + Battery Energy Manager

Tabular Q-learning for a 24-hour household solar, battery, tariff and load-shedding simulator. The project includes the validated split, simulator, baseline, training, unseen-day evaluation, outage-penalty experiment, Node.js dashboard, and retained Streamlit reference.

The saved production models and results are already present. You can launch the dashboard **without retraining or rerunning evaluation**. For the methodology and actual figures, read [PROJECT_REPORT.md](docs/PROJECT_REPORT.md); for the current web architecture, see [NODE_DASHBOARD.md](docs/NODE_DASHBOARD.md).

## Presentation and study materials

- [Final PowerPoint presentation with workflow diagram](output/presentation/Solar_Energy_Project_Flowchart.pptx)
- [Final project report](docs/pdf/01_Final_Project_Report.pdf)
- [Roman Urdu study guide](output/pdf/Solar_RL_Study_Guide.pdf)
- [Slide-by-slide speaking script with pointing arrows](output/pdf/Solara_Slide_Script_With_Arrows.pdf)
- [Complete dashboard screenshot guide in Roman Urdu](output/pdf/Solara_Dashboard_Complete_Guide_Roman_Urdu.pdf)
- [Viva preparation guide](docs/pdf/03_Viva_Preparation_Guide.pdf)
- [30-second animated project promo (English)](output/video/Solara_Animated_Promo_English.mp4)

![The four dashboard views](output/pdf/Solara_Dashboard_Guide_Preview.jpg)

## Folder structure

| Path | Contents |
| --- | --- |
| `data/` | Original CSV copy and fixed date split with training-only thresholds |
| `src/` | Config, validation, environment, baseline, Q-learning, training, evaluation, experiment |
| `models/` | Three default Q-tables, six experiment Q-tables and training metadata |
| `results/` | Training histories, evaluation CSVs and actual PNG plots |
| `api/` | Read-only FastAPI adapter over the Python core |
| `web/` | Next.js/React dashboard and Node.js API gateway |
| `dashboard/` | Original Streamlit reference app |
| `tests/` | Automated checks |
| `docs/` | Report, architecture, viva guide, demo script and submission checklist |
| `scripts/` | Reproducible submission archive builder |

## Node.js dashboard (new primary interface)

The professional Solara dashboard uses Next.js/React on Node.js and a read-only FastAPI adapter over the existing Python simulator. Training algorithms, dataset, split, Q-tables, and saved evaluation artifacts are preserved. The original Streamlit dashboard remains available as a reference.

### First-time setup (PowerShell, project root)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-api.txt
npm ci --prefix web
```

Use Node.js 24 LTS and Python 3.11 or newer. The tested Node.js dependency versions are recorded in `web/package-lock.json`.

### Run locally

```powershell
node scripts/dev.mjs
```

Open **http://127.0.0.1:3000**. The launcher starts the Python API on port 8000 and the Node.js dashboard on port 3000; Ctrl+C stops both. Models are already trained, so no training or evaluation command is needed.

For an optimized production build:

```powershell
npm run build --prefix web
node scripts/dev.mjs --production
```

For separate terminals, run `.\.venv\Scripts\python -m uvicorn api.main:app --host 127.0.0.1 --port 8000` from the root, and `npm run dev --prefix web` in the second terminal. API documentation is at http://127.0.0.1:8000/docs. To use another API location, copy `web/.env.example` to `web/.env.local` and set `PYTHON_API_URL` on the Node.js server. The browser talks only to the same-origin Node.js API gateway.

### Dashboard views

- **Energy overview:** selected-day cost, solar utilization, battery energy, reliability, hourly charts, controller actions, and expandable accounting tables.
- **Daily replay:** hour-by-hour policy comparison, bounded playback, three speeds, grid status, and exact measured energy transfers.
- **Research results:** saved unseen-day evaluation, seed uncertainty, penalty comparison, learning curves, and CSV exports. This view is independent of the daily model selector.
- **System & models:** physical settings, architecture, model inventory, dataset provenance, and baseline behavior.

The default selection is the first unseen test day, penalty 50, seed 0. Model changes reset playback. The API validates model hashes and saved metadata against the active dataset, split, state layout, and battery physics. No web endpoint trains models or writes production artifacts. Dataset and model revision changes invalidate the bounded replay cache.

### Verify the migration

```powershell
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q -p no:cacheprovider --basetemp .pytest_tmp_migration
npm run typecheck --prefix web
.\.venv\Scripts\python scripts/verify_web_parity.py
npm run build --prefix web
```

See [the migration architecture](docs/NODE_DASHBOARD.md) for service contracts, verification, and operating notes. If port 3000 or 8000 is occupied, stop the earlier project instance before starting the launcher.

## Environment setup and verification

From the project root on Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m src.data_utils
.\.venv\Scripts\python -m pytest -q -p no:cacheprovider --basetemp .pytest_tmp_readme
```

If `.venv` already exists with the dependencies installed, skip creating it. The workspace-local `--basetemp` and disabled cache provider avoid the known Windows pytest temporary-directory permission issue.

`data/split.json` is the saved seed-42 shuffle of unique dates: 256 training and 65 test days. The split is generated once and loaded thereafter; environment training mode rejects test dates. Solar bin edges are **0** and the median of positive training solar. Thus bins mean zero, positive up to the median, and above the median. Load bin edges are the training 1/3 and 2/3 quantiles. Both sets of edges are stored in `data/split.json`.

## Simulator convention

Battery capacity is 10 kWh, starts at 5 kWh each day, and has 3 kWh/hour maximum charge input and 3 kWh/hour maximum battery withdrawal. Charge and discharge efficiencies are each `sqrt(0.90)`. A 3 kWh charge input stores `3 * sqrt(0.90)` kWh; a 3 kWh battery withdrawal supplies `3 * sqrt(0.90)` kWh to load. These choices make a complete charge/discharge cycle 90% efficient. Solar supplies load first. Charging uses surplus solar first, then grid energy if allowed. Remaining load uses the grid when available and becomes unmet load during outages. There is no export revenue. Hourly reward is negative grid cost minus 50 PKR per unmet kWh.

`SolarBatteryEnv(mode="train")` samples training days with a seeded Gymnasium RNG; `reset(options={"date": "YYYY-MM-DD"})` selects a day in the environment's split. Use `mode="test"` for unseen-day evaluation. The observation is `[hour, battery_bin, solar_bin, load_bin, peak_tariff, outage]`; the Q-table has 4,320 rows and three actions (charge, discharge, idle). The terminal observation is a zero placeholder and is never used for bootstrapping.

The baseline uses the same battery simulator with `charge_from_grid=False`. It charges from surplus solar, otherwise discharges residual demand at peak tariff, otherwise idles. In particular, it **does not discharge during off-peak outages** and can therefore leave load unmet despite available battery energy. The RL environment permits grid charging before an outage. These are intentional policy differences in charging eligibility; battery rates, efficiency and initial energy are identical.

`QLearningAgent` provides epsilon-greedy selection, explicit one-step updates, epsilon decay, greedy evaluation and NumPy save/load.

## Reproduce training and evaluation manually

The saved models and results can be used immediately. Run these commands **only if you intentionally want to regenerate production artifacts**; they replace the corresponding saved outputs. From the project root in Windows PowerShell, allow each command to finish before starting the next:

```powershell
.\.venv\Scripts\python -m src.train
.\.venv\Scripts\python -m src.evaluate
.\.venv\Scripts\python -m src.experiment
```

Training defaults to 10,000 episodes per seed (0, 1, 2), alpha 0.1, gamma 0.99, initial epsilon 1.0, minimum epsilon 0.05, epsilon decay 0.9995, outage penalty 50 and a 100-episode moving-average window. Use `--help` on each script for CLI settings. Training samples **only** the 256 saved training days and writes `models/qtable_seed{0,1,2}.npy`, matching `models/training_seed{0,1,2}.json` metadata, `results/train_history_seed{0,1,2}.csv`, `results/training_config.json`, and `results/learning_curves.png`.

The dataset and split SHA-256 hashes, split seed, hyperparameters, per-seed RNG seeds and training histories are saved. Keep the original `data/energy_data.csv` and `data/split.json` unchanged when reproducing the reported figures. The Q-tables are NumPy `.npy` files; no neural-network framework is used.

Evaluation greedily scores the three saved Q-tables and the solar-only baseline on **all 65 unseen test days**. It writes `results/results.csv`, `results/per_seed_metrics.csv`, and `results/per_day_metrics.csv`. The baseline is evaluated once, so its seed standard-deviation cells are blank. The Q-learning cells show mean and sample standard deviation across seed-level means. Cost savings are relative to the baseline mean daily cost; they are blank if baseline cost is zero. Final battery and reward are supplementary diagnostics. `evaluate_day("baseline", date)` and `evaluate_day("qlearning", date)` return hourly DataFrames; the `dataset_split` column identifies training versus unseen test dates. Q-learning uses seed 0 by default for single-day replay.

The experiment compares outage penalties 50, 100 and 200, each with seeds 0, 1 and 2 and all other settings equal. It reuses a default penalty-50 model only if its saved metadata, data and split hashes, and model hash match exactly. Other models are written under `models/experiment/penalty_*/`, leaving default models untouched. Per-penalty histories and evaluations are under `results/experiment/penalty_*/`; the common-metric summary and chart are `results/experiment_results.csv` and `results/experiment_plot.png`. Look for changes in unmet load and electricity cost together; reward values with different penalty weights are not directly comparable. This experiment reports the three fixed settings and does not choose a model using test performance.

For a separate, bounded smoke run (at most three training episodes per seed and two test days), use:

```powershell
.\.venv\Scripts\python -m src.train --episodes 3 --models-dir smoke\models --results-dir smoke\training
.\.venv\Scripts\python -m src.evaluate --models-dir smoke\models --results-dir smoke\evaluation --max-days 2
.\.venv\Scripts\python -m src.experiment --episodes 3 --max-days 2 --smoke-root smoke\experiment
```

All smoke artifacts stay under `smoke/` and do not overwrite production output.

## Dashboard

Install the dashboard dependencies and launch it manually from the project root in Windows PowerShell:

```powershell
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m streamlit run dashboard\app.py
```

The sidebar chooses an actual date, classifies it using `data/split.json`, and selects one of the nine saved Q-tables by outage penalty (50, 100, 200) and seed (0, 1, 2). It defaults to an unseen test day with penalty 50 and seed 0. The dashboard never trains models or rewrites results.

- **Daily comparison:** selected-day costs, unmet demand, final battery, cost saving, five hourly charts with outage and peak-hour bands, and full hourly accounting tables.
- **Live replay:** hour slider, previous/next, play/pause, three speeds, grid status and actual simulator energy flows. Playback stops at hour 23 and resets after a date or model change.
- **Results:** actual 65-day baseline and three-seed Q-learning metrics, saved learning curves, and the fixed outage-penalty comparison. Missing artifacts show clear messages.

## Submission package

`docs/SUBMISSION_CHECKLIST.md` lists the included files and remaining manual tasks. Rebuild and verify the ZIP after editing any included file:

```powershell
.\.venv\Scripts\python scripts\package_submission.py
```
