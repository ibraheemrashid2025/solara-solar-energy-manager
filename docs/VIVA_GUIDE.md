# Viva guide: 25 short questions and answers

1. **What problem does the project solve?** It chooses hourly battery actions to balance grid electricity cost and unmet demand during outages.
2. **What is reinforcement learning here?** A controller tries actions in the simulator and updates values from rewards instead of being told the correct action for each hour.
3. **What are the agent and environment?** The Q-learning controller is the agent; the hourly solar, battery, load and grid simulator is the environment.
4. **What is one state?** The current hour, battery bin, solar bin, load bin, tariff category and outage flag.
5. **Why are there 4,320 theoretical states?** Multiply `24 × 5 × 3 × 3 × 2 × 2` categories.
6. **What is the Q-table size?** It has 4,320 state rows and three action columns, or 12,960 stored values.
7. **What actions can the agent choose?** `0` charges, `1` discharges and `2` leaves the battery idle.
8. **What is an episode?** One day of 24 hourly decisions; the battery resets to 5 kWh at the start.
9. **What is the reward?** Negative purchased-grid cost minus the outage penalty times unmet kWh.
10. **Why penalize unmet load?** It gives the agent a reason to preserve electricity for outages rather than minimize the bill alone.
11. **What does the Q-learning update do?** It moves one Q-value toward the observed reward plus the estimated best future value.
12. **What happens on the last hour?** The update uses only the immediate reward because no next step exists in that episode.
13. **What do alpha and gamma mean?** Alpha 0.1 is the update step size; gamma 0.99 weights later rewards.
14. **What is epsilon-greedy exploration?** With probability epsilon the agent tries a random action; otherwise it chooses its highest-valued action.
15. **How does epsilon change?** It starts at 1.0, is multiplied by 0.9995 after each episode, and stops decreasing at 0.05.
16. **How is battery efficiency modeled?** Charging and discharging each use `sqrt(0.90)`, giving 90% round-trip efficiency.
17. **What limits battery movement?** Capacity is 10 kWh; at most 3 kWh enters the charger or leaves the battery per hour.
18. **What happens to solar and grid energy?** Solar serves load first. Excess solar can charge; remaining load uses the grid when available, otherwise it is unmet. Unused solar is curtailed.
19. **What is the baseline?** It charges only from surplus solar, discharges residual load at peak tariff and otherwise idles; it can leave off-peak outage demand unmet.
20. **Why use seeds 0, 1 and 2?** They create three reproducible but independent training runs, showing how outcomes vary with random actions and sampled days.
21. **How are training and test days separated?** A saved seed-42 split assigns 256 unique dates to training and 65 different dates to testing. Training never samples test dates.
22. **How is evaluation fair?** Both controllers use the same battery physics and initial energy on the same 65 unseen days. The Q-learning policies act greedily and do not learn during evaluation.
23. **What happened at penalty 50?** Mean daily cost fell from PKR 370.83 to PKR 267.95, but unmet load rose from 0.2611 to 0.5391 kWh. Lower cost came with worse reliability.
24. **What did penalty 200 show, and how can you demonstrate it?** Its mean cost was PKR 274.71 and unmet load 0.0895 kWh, both below the baseline on this test set. In the dashboard, select a test date and penalty/seed for a daily replay, then show the Results tab for the 65-day evidence. One day alone is not proof.
25. **What are the main limitations?** The data are synthetic, the battery resets every day, state bins lose detail and the prescribed baseline is simple. Penalty 200 is not proven optimal or ready for real deployment.
