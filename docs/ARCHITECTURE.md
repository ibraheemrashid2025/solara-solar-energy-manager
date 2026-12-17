# Architecture and flowcharts

The current primary interface is the Node.js dashboard, with a read-only Python API. See [NODE_DASHBOARD.md](NODE_DASHBOARD.md) for the implemented web architecture and service contracts. The diagrams below document the preserved Python pipeline and original Streamlit reference.

These diagrams describe the implemented code and saved artifacts. Arrows show data or control flow, not a claim of physical power wiring.

## 1. Complete system architecture

```mermaid
flowchart LR
    CSV["data/energy_data.csv"] --> VALID["src/data_utils.py<br/>validate dataset"]
    VALID --> SPLIT["data/split.json<br/>seed-42 dates and training-only thresholds"]
    CSV --> ENV["src/env.py<br/>24-hour battery simulator"]
    SPLIT --> ENV
    ENV --> TRAIN["src/train.py<br/>three independent Q-learning runs"]
    TRAIN --> MODELS["models/qtable_seed0..2.npy<br/>metadata"]
    TRAIN --> HIST["training histories<br/>learning_curves.png"]
    ENV --> BASE["src/baseline.py<br/>solar-only charging"]
    MODELS --> EVAL["src/evaluate.py<br/>65 unseen test days"]
    BASE --> EVAL
    EVAL --> RESULTS["results.csv<br/>per-seed and per-day CSVs"]
    ENV --> EXP["src/experiment.py<br/>penalties 50, 100, 200"]
    MODELS --> EXP
    EXP --> EXPM["models/experiment/penalty_*/"]
    EXP --> EXPR["experiment_results.csv<br/>experiment_plot.png"]
    CSV --> DASH["dashboard/app.py"]
    SPLIT --> DASH
    MODELS --> DASH
    EXPM --> DASH
    RESULTS --> DASH
    HIST --> DASH
    EXPR --> DASH
```

`src/qlearning.py` supplies the hand-written action selection and update used by training. The dashboard reads saved artifacts and does not train or overwrite them.

## 2. Hourly energy flow

```mermaid
flowchart TD
    H["Hour: solar, load, tariff, outage, battery"] --> FIRST["Solar serves household load first"]
    FIRST --> REM["Compute residual load and surplus solar"]
    REM --> ACT{"Action"}
    ACT -->|Charge| CHARGE["Store surplus solar up to input-rate and capacity limits"]
    CHARGE --> GRIDCH{"Grid available and RL grid charging enabled?"}
    GRIDCH -->|Yes| GRIDIN["Grid supplies remaining allowed charge input"]
    GRIDCH -->|No| NOGRIDIN["No grid charging"]
    ACT -->|Discharge| DISCH["Battery withdrawal up to 3 kWh and available energy;<br/>delivered energy = withdrawal × efficiency"]
    ACT -->|Idle| IDLE["No battery transfer"]
    GRIDIN --> BAL["Remaining household load"]
    NOGRIDIN --> BAL
    DISCH --> BAL
    IDLE --> BAL
    BAL --> AVAIL{"Grid available?"}
    AVAIL -->|Yes| BUY["Grid serves remaining load; purchased grid energy is charged at tariff"]
    AVAIL -->|No| UNMET["Remaining load is unmet; no grid purchase"]
    REM --> CURTAIL["Unused surplus solar is curtailed; no export revenue"]
    BUY --> REWARD["Reward = −grid cost − penalty × unmet kWh"]
    UNMET --> REWARD
```

Charge rate is measured as input energy; discharge rate is measured as battery withdrawal. Both conversion efficiencies are `sqrt(0.90)`. A charge action may use grid energy only in the RL environment and only outside an outage. The baseline disables grid charging.

## 3. Q-learning training loop

```mermaid
flowchart TD
    START["For each seed 0, 1, 2:<br/>new zero-filled 4,320 × 3 Q-table"] --> EP["Sample one of 256 training days<br/>reset battery to 5 kWh"]
    EP --> OBS["Observe six discrete state coordinates"]
    OBS --> PICK{"Epsilon-greedy action"}
    PICK -->|Probability epsilon| RANDOM["Choose random action"]
    PICK -->|Otherwise| GREEDY["Choose highest-Q action"]
    RANDOM --> STEP["Simulate one hour"]
    GREEDY --> STEP
    STEP --> TARGET{"Hour 23 terminal?"}
    TARGET -->|No| BOOT["Target = reward + gamma × max next-state Q"]
    TARGET -->|Yes| TERM["Target = reward only"]
    BOOT --> UPDATE["Q[s,a] += alpha × (target − Q[s,a])"]
    TERM --> UPDATE
    UPDATE --> MORE{"More hours?"}
    MORE -->|Yes| OBS
    MORE -->|No| RECORD["Record reward, epsilon, cost, unmet load;<br/>decay epsilon"]
    RECORD --> EPISODES{"More of 10,000 episodes?"}
    EPISODES -->|Yes| EP
    EPISODES -->|No| SAVE["Save Q-table, history, metadata"]
```

The saved date split is fixed independently with seed 42. No test date is sampled in this loop.

## 4. Nine-model outage penalty experiment

```mermaid
flowchart LR
    FIXED["Same dataset, split, physics,<br/>episodes and other hyperparameters"] --> P50["Penalty 50"]
    FIXED --> P100["Penalty 100"]
    FIXED --> P200["Penalty 200"]
    P50 --> CHECK{"Default metadata and hashes<br/>match exact configuration?"}
    CHECK -->|Yes| REUSE["Reuse models/qtable_seed0..2.npy"]
    CHECK -->|No| NEW50["Train seeds 0, 1, 2<br/>models/experiment/penalty_50/"]
    P100 --> M100["Train seeds 0, 1, 2<br/>models/experiment/penalty_100/"]
    P200 --> M200["Train seeds 0, 1, 2<br/>models/experiment/penalty_200/"]
    REUSE --> TEST["Greedy evaluation on the same 65 test days"]
    NEW50 --> TEST
    M100 --> TEST
    M200 --> TEST
    TEST --> COMMON["Compare mean grid cost, unmet load,<br/>cost saving and seed SD"]
    COMMON --> FILES["results/experiment_results.csv<br/>results/experiment_plot.png"]
```

The default production models are never overwritten by experiment training. Raw rewards are not compared across different penalty weights.

## 5. Dashboard interaction with saved work

```mermaid
flowchart LR
    USER["User selects date,<br/>penalty and seed"] --> APP["Streamlit dashboard"]
    SPLIT["Saved date split"] --> CLASS["Label training or unseen test date"]
    CLASS --> APP
    CSV["Hourly CSV"] --> APP
    SELECT["Existing nine Q-tables"] --> PATH["Select exact model file"]
    PATH --> DAY["evaluate_day: greedy RL replay"]
    APP --> DAY
    APP --> BASE["evaluate_day: fixed baseline replay"]
    DAY --> COMP["Daily charts and 24-hour replay"]
    BASE --> COMP
    FILES["Saved result CSVs and PNG plots"] --> TAB["Results tab: 65-day summary and experiment"]
    COMP --> SCREEN["Dashboard display"]
    TAB --> SCREEN
```

The dashboard calls the existing evaluation interface for one selected date and reads production result files for aggregate evidence. It does not run full evaluation, update Q-values or train models.
