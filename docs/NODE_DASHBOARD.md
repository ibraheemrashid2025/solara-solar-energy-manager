# Node.js dashboard architecture

The migration preserves `src/`, the dataset/split, all nine Q-tables, and production results. The Streamlit implementation is retained for comparison. No RL policy or battery-physics change is part of this migration.

## Service boundaries

```mermaid
flowchart LR
  UI[React browser interface] --> NODE[Next.js Node.js route handlers]
  NODE --> API[FastAPI Python adapter]
  API --> SERVICE[Read-only application service]
  SERVICE --> CORE[Existing simulator and evaluation functions]
  SERVICE --> FILES[Dataset / split / models / saved results]
  OFFLINE[Offline Python training and experiments] --> FILES
```

`web/components/` contains the four dashboard views and reusable chart components. `web/lib/` contains typed response contracts and display/export utilities. `web/app/api/[...path]/route.ts` is an allowlisted same-origin gateway with a 30-second upstream timeout. Python stays behind it; the browser does not need CORS access to port 8000.

`api/main.py` defines HTTP routes and transport validation. `api/service.py` selects artifacts, verifies provenance, runs the original `evaluate_day`, and serializes responses. It has no Streamlit dependency. Baseline and agent receive separate fresh environments for each uncached simulation. A per-process bounded cache stores completed replay payloads. A lock protects input reload and cache population. This intentionally serializes uncached requests for the small local workload; a larger deployment can use multiple service workers and dedicated immutable model objects.

## API contract

| Python resource | Node.js resource | Behavior |
| --- | --- | --- |
| `GET /health` | `/api/health` | Dataset readiness and number of present models; individual model compatibility is verified on replay |
| `GET /catalog` | `/api/catalog` | Dates/split labels, allowed models, defaults, physics, dataset/split hashes |
| `GET /day?date=...&penalty=50&seed=0` | `/api/day?...` | Both 24-hour traces, raw inputs, daily metrics, model identity, outage hours |
| `GET /results/default` | `/api/results/default` | Saved default penalty-50 three-seed test summary |
| `GET /results/experiments` | `/api/results/experiments` | Saved fixed penalty comparison |
| `GET /results/seeds` | `/api/results/seeds` | Saved default seed-level evaluation |
| `GET /plots/learning-curves` | `/api/plots/learning-curves` | Original saved learning-curve PNG |
| `GET /plots/experiment` | `/api/plots/experiment` | Original saved experiment PNG |

Invalid dates, penalties, and seeds return 422. Required missing/incompatible artifacts return 503 with an actionable message. Missing result tables return `available: false` so the Results view can show a useful notice. Unknown gateway paths return 404. Clients cannot supply filesystem paths. NaN statistics become JSON null.

Replay cache keys include dataset, split, model, and metadata file modification time/size. Reloading inputs clears prior replays. On a replay cache miss, SHA-256 checks bind model bytes to metadata and bind metadata to the current dataset/split. State dimensions, actions, seed, outage penalty, and physical settings are also checked. Artifacts are expected to be maintained by the offline workflow; replace them between jobs, not during a simulation.

## Interface behavior

React owns date/model selection and playback state. Aborted requests and stale responses cannot overwrite a newer selection. A complete day is fetched once; playback uses that immutable trace locally and stops at hour 23. Changing date/model unmounts and resets replay. Previous/next and the slider pause playback. Opening research results does not regenerate evaluation or reinterpret it as the selected seed.

Charts use Recharts, allowing declarative React charts and seed-SD error bars without embedding Python figures for each interaction. The replay energy diagram labels exact values and explicitly describes widths as illustrative. It separates battery withdrawal from delivered energy and reports conversion efficiency. Original training and experiment plots remain available as saved images.

The layout uses separate analysis/replay/research/system views, responsive cards, a mobile navigation drawer, accessible labels and focus styles, reduced-motion support, and expandable detailed accounting. CSV downloads use the same response values as the charts; exports never write server artifacts.

## Scope and operating notes

The app is a local historical simulator. It has no authentication, database, or hardware connection. Both services bind to loopback by default. A hosted deployment needs a Node.js server and a reachable Python service; configure `PYTHON_API_URL` in the Node.js environment. Authentication and deployment-specific access controls should be added if exposing private information to multiple users.

Runtime dependencies are in `requirements-api.txt`; the legacy tooling remains in `requirements.txt`, and `requirements-dev.txt` combines them with the API test client. `web/package-lock.json` locks Node.js dependencies. `node scripts/dev.mjs` manages both local services; `--production` uses a prior Next.js build.

The original tests cover simulator physics, Q-learning, training isolation, evaluation, and Streamlit rendering. `tests/test_api.py` adds all-nine-model selected-day parity, complete hourly response checks, provenance failures/cache invalidation, invalid inputs, results/plots, concurrency, and artifact immutability. API tests use temporary fixture copies for deliberate corruption and never retrain or replace production models.
