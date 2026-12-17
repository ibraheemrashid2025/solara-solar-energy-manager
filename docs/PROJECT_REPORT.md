# Solar + Battery Energy Manager with Load-Shedding Using Tabular Q-Learning

**Student name:** [STUDENT NAME]  
**Registration number:** [REGISTRATION NUMBER]  
**Second student, if applicable:** [STUDENT NAME / REGISTRATION NUMBER]  
**Course and institution:** [ADD YOUR VERIFIED DETAILS]

## Abstract

This project simulates hourly electricity decisions for a household with solar generation, a battery, time-varying tariffs and grid outages. A manually implemented tabular Q-learning controller chooses whether to charge, discharge or idle. It is compared with a fixed rule-based baseline on 65 unseen days. On this synthetic dataset, the default outage-penalty-50 agent reduced mean daily grid cost from PKR 370.83 to PKR 267.95, while mean daily unmet load increased from 0.2611 to 0.5391 kWh. A separate three-setting experiment showed that penalty 200 achieved lower mean cost and unmet load than the baseline, but the three tested settings do not establish a formally optimal model.

## 1. Problem statement and objectives

A household can use solar energy, store energy in a battery and buy electricity from the grid when it is available. During load-shedding, unmet household demand cannot be purchased. The controller must balance grid cost against reliability without violating battery limits.

The objectives were to: (1) implement a reproducible hourly simulator; (2) write Q-learning directly rather than use a pretrained RL algorithm; (3) compare it with a specified baseline on unseen days; (4) test the effect of outage penalty; and (5) make decisions and results inspectable in a dashboard.

## 2. Dataset and reproducible split

The supplied **synthetic** `data/energy_data.csv` has 7,704 hourly records: 321 complete days from 2018-07-15 through 2019-05-31, each with hours 0–23. Columns are `date`, `hour`, `solar_kwh`, `load_kwh`, `tariff_pkr` and `outage`. Tariffs are 42 or 55 PKR/kWh; `outage=1` means no grid supply. Validation checks columns, dates, 24 hours per day, duplicate date-hour pairs, missing values, nonnegative energy, tariffs and outage flags.

`data/split.json` fixes a seed-42 random split by **unique date**, with 256 training days and 65 unseen test days. No test day participates in training. Solar bins use training-only boundaries 0 and 1.96695 kWh (the median of positive training solar); load bins use training-only one-third and two-thirds quantiles 0.3860667 and 0.8600667 kWh. The saved split and thresholds are reused by every pipeline stage.

## 3. Architecture

```mermaid
flowchart LR
    A[Hourly CSV] --> B[Validation and saved date split]
    B --> C[Gymnasium battery environment]
    C --> D[Rule baseline]
    C --> E[Manual Q-learning training]
    E --> F[Saved Q-tables and histories]
    D --> G[Test-day evaluation]
    F --> G
    G --> H[Result CSVs and plots]
    F --> I[Streamlit dashboard]
    H --> I
    B --> I
```

Detailed architecture and flow diagrams are in [ARCHITECTURE.md](ARCHITECTURE.md).

## 4. Battery and energy accounting

The battery has 10 kWh capacity, starts each day at 5 kWh, and is limited to 3 kWh of charge **input** or 3 kWh of battery **withdrawal** per hour. Charge and discharge efficiency are each `sqrt(0.90) ≈ 0.94868`, giving 90% round-trip efficiency. For example, 3 kWh entering the charger stores about 2.846 kWh; withdrawing 3 kWh delivers about 2.846 kWh to load.

Solar first serves household demand. A charge action uses remaining solar, then grid energy if available and if the controller allows grid charging. A discharge action uses battery energy for residual load. The grid serves remaining demand when available; during an outage it becomes unmet load. Unused solar is curtailed. There is no grid export, simultaneous charging and discharging, negative energy, overcharging or battery underflow. Both controllers use identical battery capacity, efficiency, rate limits and initial energy. The baseline alone disables grid charging by policy.

## 5. Markov Decision Process

Each episode is one 24-hour day. At each hour, the simulator provides an observation, the controller chooses one action, the environment applies the physical rules, and the controller receives a reward and next observation. The observation is a compact approximation of the relevant state; future weather or outages are not directly supplied.

| Component | Implementation |
| --- | --- |
| State | Hour (24), battery energy (5 bins), solar (3 bins), load (3 bins), tariff (2), outage (2) |
| Number of theoretical states | `24 × 5 × 3 × 3 × 2 × 2 = 4,320` |
| Actions | `0` charge, `1` discharge, `2` idle |
| Q-table | `4,320 × 3 = 12,960` state-action values |
| Episode end | After hour 23; no value is bootstrapped from the terminal observation |

The hourly reward is

```text
reward = -(grid_kwh × tariff_pkr) - outage_penalty × unmet_kwh
```

The default outage penalty is 50 PKR per unmet kWh; the experiment uses 50, 100 and 200. This is a training preference parameter, not the electricity tariff. Different penalty weights change reward scales, so experiment comparisons use the common physical metrics of grid cost and unmet load rather than raw reward.

## 6. Manual tabular Q-learning and exploration

The agent stores a value for every discretized state and action. The manually coded update is

```text
Q[s,a] ← Q[s,a] + α × (reward + γ × max_a' Q[s_next,a'] − Q[s,a])
```

For a terminal step, the target is only `reward`; the next-state term is omitted. `α=0.1` controls how far each update moves the estimate, and `γ=0.99` discounts future reward. With epsilon-greedy action selection, the agent chooses a random action with probability epsilon and otherwise chooses an action with the highest stored Q-value. Epsilon starts at 1.0, is multiplied by 0.9995 after each episode, and never falls below 0.05. Evaluation sets greedy selection, so it does not explore or update the Q-table.

## 7. Baseline and training methodology

The baseline charges from **surplus solar only**. If residual load exists at peak tariff, it discharges; otherwise it idles. It does not intentionally discharge during an off-peak outage, even if the battery has energy. This limitation is part of the specified comparison and was not silently improved.

Three independent Q-tables were initialized from zero and trained for **10,000 episodes each** with random seeds **0, 1 and 2**. A seed controls both training-day sampling and epsilon-greedy randomness; the date split uses the separate fixed seed 42. Each training episode samples only a training day, starts with 5 kWh, and records reward, epsilon, daily grid cost and unmet load. Saved metadata includes settings and SHA-256 hashes of the data, split and model. The learning curve uses a 100-episode moving average and shows mean ± sample standard deviation across the three seed curves.

![Actual training learning curves](../results/learning_curves.png)

## 8. Evaluation methodology and actual results

Both controllers were evaluated on **all 65 unseen test days**, starting every day from the same battery level. The baseline was evaluated once; each of the three saved agents was evaluated greedily with no learning. Daily grid costs and unmet loads were averaged by seed, then Q-learning seed means and sample standard deviations were reported. The baseline has no invented seed variability. Cost saving is relative to the baseline's mean daily cost.

| Controller | Mean daily grid cost (PKR) | Mean daily unmet load (kWh) | Mean cost saving vs baseline | Mean final battery (kWh) |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 370.83 | 0.2611 | Reference | 4.7079 |
| Q-learning, penalty 50 (three-seed mean ± SD) | 267.95 ± 14.77 | 0.5391 ± 0.1517 | 27.74% ± 3.98% | 2.6743 ± 0.0868 |

The default agent reduced mean grid cost but **increased** mean unmet load relative to the baseline. A lower bill alone would hide this reliability cost. Per-seed and per-day values are preserved in `results/per_seed_metrics.csv` and `results/per_day_metrics.csv`; the aggregate is `results/results.csv`.

## 9. Outage penalty experiment

Only the outage penalty changed. Each setting used seeds 0, 1 and 2, the same split, 10,000 episodes per seed, the same physical model and the same 65 test days. Default penalty-50 models were reused only when their saved training metadata and hashes matched the experiment configuration. The other six models were stored separately.

| Penalty (PKR/unmet kWh) | Mean daily cost (PKR), ± seed SD | Mean unmet load (kWh), ± seed SD | Mean cost saving, ± seed SD |
| ---: | ---: | ---: | ---: |
| 50 | 267.95 ± 14.77 | 0.5391 ± 0.1517 | 27.74% ± 3.98% |
| 100 | 276.10 ± 16.56 | 0.1918 ± 0.1174 | 25.55% ± 4.46% |
| 200 | 274.71 ± 4.03 | 0.0895 ± 0.0440 | 25.92% ± 1.09% |

The shared baseline is **PKR 370.83/day** and **0.2611 kWh/day unmet**. Penalty 200's mean cost and unmet load were both below this baseline on the saved test set. It also had the lowest mean unmet load among these three tested penalties. This is an observed result for this experiment, **not** proof that penalty 200 is generally or formally optimal. The experiment did not search the parameter space or use a second independent validation dataset.

![Actual outage penalty experiment plot](../results/experiment_plot.png)

## 10. Dashboard

The Streamlit dashboard reads the dataset, split, nine saved Q-tables and actual result files without retraining. Its sidebar selects an actual date, identifies training versus test dates, and chooses penalty 50, 100 or 200 with seed 0, 1 or 2. **Daily comparison** plots solar, load, battery energy, actions, cost and unmet demand. **Live replay** steps through 24 hours, displays grid outages and uses actual simulator energy-flow fields. **Results** shows the 65-day summary, learning curve and penalty experiment. A selected day's metrics are labeled separately from the aggregate unseen-day evidence.

## 11. Limitations and future improvements

- The dataset is synthetic, so these numbers do not establish real-world savings or outage performance. A field dataset and validated tariff/outage forecasts would be needed for deployment claims.
- Each day resets the battery to 5 kWh. A real battery carries energy across midnight; a continuous multi-day environment could change the learned policy and measured outcomes.
- Discretization loses detail within bins, and the observation does not include forecasts or battery aging. Finer or forecast-aware states could be studied, with care to avoid excessive state count and leakage.
- The specified baseline ignores off-peak outages and cannot grid-charge. A stronger, predeclared baseline would make the comparison more demanding, but would answer a different question.
- Three seeds describe run-to-run variation but are not a formal statistical guarantee. The fixed test set was also used to report the penalty comparison; selecting a model from it would need a separate validation procedure.

## 12. Conclusion

The project supplies a reproducible simulator and a hand-written tabular Q-learning pipeline. On the saved synthetic test days, the default agent traded reliability for lower grid cost. Raising the outage penalty changed that trade-off; the penalty-200 setting showed lower mean cost and unmet load than the specified baseline. The result is a bounded demonstration of a cost-reliability controller, not a deployment or optimality claim.

## AI assistance disclosure

OpenAI Codex assisted with project code, tests, dashboard, documentation and packaging. The student must review and understand the implementation, verify the commands and figures, and disclose this assistance according to the actual course submission rules. Replace the identity placeholders above before submitting.

## References

1. Watkins, C. J. C. H., and Dayan, P. (1992). [“Q-learning,” *Machine Learning* 8, 279–292](https://doi.org/10.1023/A:1022676722315). Algorithmic background; this project's update rule is implemented in `src/qlearning.py`.
2. Farama Foundation. [Gymnasium environment API](https://gymnasium.farama.org/api/env/). Used for the environment interface and discrete spaces.
3. NumPy. [Array save documentation](https://numpy.org/doc/stable/reference/generated/numpy.save.html). Used for Q-tables and numerical operations.
4. Pandas. [Documentation](https://pandas.pydata.org/docs/). Used for dataset validation, aggregation and CSV output.
5. Matplotlib. [Documentation](https://matplotlib.org/stable/). Used for saved learning and experiment plots.
6. Streamlit. [Documentation](https://docs.streamlit.io/), including [caching](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.cache_data) and [fragments](https://docs.streamlit.io/develop/api-reference/execution-flow/st.fragment). Used for the dashboard and bounded replay.
7. Plotly. [Python documentation](https://plotly.com/python/). Used for interactive charts and energy-flow diagrams in the dashboard.
8. pytest. [Documentation](https://docs.pytest.org/). Used for automated checks.
