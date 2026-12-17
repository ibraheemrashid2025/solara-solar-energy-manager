# Solara demo video script (about 4 minutes 40 seconds)

**Language:** Roman Urdu narration with short English technical labels.  
**Format:** Dashboard screen recording plus the existing workflow and RL slides.  
**Audience:** Reinforcement Learning course instructor and classmates.  
**Target duration:** 4:40, with a final recording between 3 and 5 minutes. Timings are editing targets; rehearse the narration once before recording.

## Recording setup

1. Open PowerShell in `E:\Deep Reinforcement course` and run `node scripts/dev.mjs`.
2. Open `http://127.0.0.1:3000` and allow the dashboard to finish loading. Keep the PowerShell window running.
3. Use the desktop layout. Start on **Energy overview**, date **16 July 2018**, outage penalty **50**, seed **0**. This is an **unseen test day**. Its outage hours are **10, 15 and 16**.
4. Keep `output/presentation/Solar_Energy_Project_Flowchart.pptx` ready. Use slide 3 for the working architecture, slide 5 for training, and slide 6 for the numerical update.
5. `output/presentation/System_Workflow.png` is also ready as an editing asset. Use the actual dashboard recording for application scenes and the saved figures for research claims.
6. Record narration clearly. Keep background music low if used. Add readable subtitles and brief zooms to the current control or chart. Suggested final canvas: 1920 x 1080, landscape, 30 fps.
7. Add the group members' verified names to the opening title during editing. The narration below does not invent names or registration numbers.

## Scene 1 | 0:00-0:25 | Problem and objective

**Show:** Clean opening title, followed by the Energy overview page. Keep the project name and four main metrics visible.

**Narration:**

> Assalam-o-Alaikum. Hamara project Solara, ek solar aur battery energy manager hai. Is ka maqsad ghar ka electricity bill aur load-shedding mein unmet demand ko balance karna hai. Controller har ghante charge, discharge ya idle choose karta hai. Hum ne manually coded tabular Q-learning ko ek fixed baseline ke saath compare kiya hai.

**On-screen caption:** `Solar + battery energy management`

## Scene 2 | 0:25-1:00 | Data, state and model selection

**Show:** Date selector and unseen-test label, then penalty 50 and seed 0. Open **System & models** and briefly show the model registry and state-space information.

**Narration:**

> Synthetic dataset mein 321 complete days hain. Hum ne 256 dates training aur 65 unseen dates testing ke liye rakhi hain. Agent ki state mein hour, battery bin, solar bin, load bin, peak-tariff flag aur outage flag hain. In se 4,320 states banti hain. Har state ke liye teen actions ki Q-values save hoti hain. Penalty aur seed select karne se pehle se trained model load hota hai.

**On-screen caption:** `State: hour, battery, solar, load, tariff, outage`

## Scene 3 | 1:00-1:30 | Working flow diagram

**Show:** Slide 3 from the revised presentation, or `System_Workflow.png`. Reveal or highlight the offline branch, its Yes/No decision, saved Q-tables, and then the web-application branch.

**Narration:**

> Is flow diagram mein left par offline learning hai. Dataset Python simulator tak aata hai. Q-learning training complete hone tak repeat hoti hai, phir Q-table save hoti hai. Right par user ki selection Node.js gateway se Python API tak jati hai. Python saved policy ke saath selected day replay karta hai aur results browser ko deta hai. Charts aur playback Node.js application mein nazar aate hain.

**On-screen caption:** `Offline training / Saved policy / Dashboard replay`

## Scene 4 | 1:30-2:20 | How the agent learns

**Show:** Slide 5's training loop. Trace state, action, environment step, reward and next state, then Q-update. Switch to slide 6 for the short numerical example. Keep the formulas large enough to read.

**Narration:**

> Ek episode ek 24-hour day hai aur battery 5 kWh se start hoti hai. Agent epsilon-greedy rule se action leta hai. Simulator reward aur next state return karta hai, phir selected Q-value update hoti hai. Reward negative grid cost minus outage penalty times unmet kWh hai. Misaal ke taur par do kWh grid use aur tariff 55 ho to, zero unmet load ke saath, reward minus 110 hai. Q-learning is reward ke saath next state's best Q-value ko bhi consider karti hai. Har seed 10,000 episodes train hota hai. Testing mein exploration aur Q-updates band hoti hain.

**On-screen captions:**

- `s -> a -> environment -> r, s' -> Q update`
- `Reward = -grid cost - penalty x unmet kWh`
- `Terminal hour: target = reward`

**Editing note:** The Q-values on slide 6 are an illustrative arithmetic example, not values read from the selected saved model. The implementation uses alpha 0.1 and gamma 0.99.

## Scene 5 | 2:20-2:55 | Selected-day comparison

**Show:** Return to **Energy overview** with date 16 July 2018, penalty 50 and seed 0. Show electricity cost, solar generation, final battery energy and unmet demand. Scroll slowly through generation/demand, battery storage, cumulative cost and controller decisions. Expand **Reliability & detailed data** briefly.

**Narration:**

> Ab selected day ka behavior dekhte hain. Solar pehle household load ko supply karti hai. Battery capacity 10 kWh hai aur dono controllers ki physical limits same hain. Baseline surplus solar se charge aur peak tariff par discharge karta hai. RL ko available grid se charging ki ijazat bhi hai. Yeh cards sirf is selected din ke hain. Kisi ek din ki saving ya loss ko overall model performance nahin kehna chahiye.

**On-screen caption:** `Selected-day behavior, not aggregate performance`

## Scene 6 | 2:55-3:35 | Hour-by-hour replay

**Show:** Open **Daily replay**. Use Next hour, then Play, Normal/Fast and Pause. Move the slider to hour **15** to show the grid outage and exact energy transfers. Keep both controller cards visible where possible.

**Narration:**

> Daily replay mein hum har hour ka action aur energy flow dekh sakte hain. Play selected day's simulation ko animate karta hai aur hour 23 par ruk jata hai. Yeh live meter feed nahin hai. Hour 15 par grid outage hai, is liye grid supply zero hai. Solar, battery aur remaining unmet demand ki values simulator se aati hain. Selected policy har hour par perfect decision nahin karti. Isi liye hum reliability ko bhi evaluate karte hain.

**On-screen caption:** `Historical replay / Actual simulator outputs`

**Verified hour-15 reference:** For date 2018-07-16, penalty 50, seed 0, the saved policy chooses Charge. Solar is 1.3104 kWh, demand is 2.7376 kWh, grid use is 0 and unmet demand is 1.4272 kWh. Battery after the hour is about 4.508 kWh. Use these only if showing that exact selection. Do not describe this hour as an example of the battery successfully serving the outage.

## Scene 7 | 3:35-4:20 | Unseen-day results and penalty experiment

**Show:** Open **Research results**. Show the default-model table, cost/unmet experiment charts, penalty table and learning curve. Highlight cost and unmet demand together. Keep the 65-day scope visible.

**Narration:**

> Research results tamam 65 unseen days par hain. Baseline ka mean daily bill 370.83 PKR aur unmet demand taqreeban 0.261 kWh hai. Penalty 50 par bill 267.95 PKR hota hai, yaani 27.7 percent saving, lekin unmet demand 0.539 kWh tak barhti hai. Penalty 200 par bill 274.71 PKR aur unmet demand 0.089 kWh hai. Is experiment mein higher penalty reliability improve karti hai. Q-learning ke results teen independent seeds ka average hain. Learning curve actual training reward ko dikhati hai.

**On-screen caption:** `Compare cost AND unmet demand across 65 unseen days`

**Reference for labels, not extra spoken text:** Default penalty-50 seed SD is 14.77 PKR/day for cost and 0.1517 kWh/day for unmet demand. Penalty-200 seed SD is 4.03 PKR/day and 0.0440 kWh/day. The baseline is evaluated once, so it has no seed SD. This Results view remains the saved research summary when the daily model selection changes.

## Scene 8 | 4:20-4:40 | Honest conclusion

**Show:** Return to the workflow diagram, followed by a short closing title with the project and group members' verified names.

**Narration:**

> Hamara project RL ke state, action, reward aur next-state concepts ko energy management mein implement karta hai. Actual algorithm tabular Q-learning hai. Neural-network-based DQN future extension ho sakta hai. Data synthetic hai, battery har din reset hoti hai aur hum ne optimality ya real-home deployment prove nahin ki. Shukriya.

**On-screen caption:** `Implemented: tabular Q-learning / Future work: DQN`

## Editing handoff

- Put each scene on its own video segment with its matching narration and subtitle track.
- Use readable screen recordings, the prepared flowchart, and existing RL slides as the visual evidence.
- Prefer brief highlights and smooth cuts. Leave time to read the state, reward formula and results table.
- Check Urdu/Roman Urdu pronunciation for Q-learning, epsilon, kWh and PKR before exporting a full AI voiceover.
- Export a landscape MP4 and check the beginning, formula scene, outage example, results and ending after export.
- Keep the final recording within 3-5 minutes. Adjust the pauses after a rehearsal rather than rushing the narration.

## Final factual check

- The app uses Node.js/Next.js for the dashboard and Python for simulation and RL.
- The four views are Energy overview, Daily replay, Research results, and System & models.
- The code implements tabular Q-learning. It has no neural-network policy or DQN training.
- Training uses the 256 saved training dates; evaluation uses the 65 saved unseen dates.
- The baseline cannot grid-charge and idles during off-peak outages.
- Daily replay is historical and illustrative. Aggregate claims come from the saved unseen-day results.
- Raising the outage penalty changes the objective, so raw rewards across penalties should not be compared directly.
- The existing three settings do not establish an optimal model.

**Project sources:** `src/env.py`, `src/qlearning.py`, `src/train.py`, `src/baseline.py`, `src/evaluate.py`, `docs/NODE_DASHBOARD.md`, `results/results.csv`, and `results/experiment_results.csv`.
