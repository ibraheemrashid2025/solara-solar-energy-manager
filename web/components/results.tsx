"use client";
import { useEffect, useState } from "react";
import { Download, FlaskConical, RefreshCw, Info } from "lucide-react";
import type { ResultTable, ResultRow } from "@/lib/types";
import { fetchJSON, number, downloadCSV } from "@/lib/format";
import { Panel } from "./overview";
import { COLORS, ExperimentChart, Legend } from "./charts";

const n = (r: ResultRow, key: string) => Number(r[key] ?? 0);
const formatStat = (row: ResultRow, mean: string, std: string, digits = 2) => `${number(n(row, mean), digits)}${row[std] == null ? "" : ` ± ${number(n(row, std), digits)}`}`;
function SavedPlot({ name, label }: { name: string; label: string }) {
  const [failed, setFailed] = useState(false);
  return failed ? <div className="notice">{label} is unavailable. Restore it using the offline Python pipeline.</div> : <img className="saved-plot" src={`/api/plots/${name}`} alt={label} onError={() => setFailed(true)} />;
}
export default function Results() {
  const [summary, setSummary] = useState<ResultTable | null>(null), [experiment, setExperiment] = useState<ResultTable | null>(null);
  const [error, setError] = useState(""), [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController(); setError(""); setSummary(null); setExperiment(null);
    Promise.all([fetchJSON<ResultTable>("/api/results/default", controller.signal), fetchJSON<ResultTable>("/api/results/experiments", controller.signal)])
      .then(([s, e]) => { setSummary(s); setExperiment(e); }).catch(e => { if (!controller.signal.aborted) setError(e.message); });
    return () => controller.abort();
  }, [retry]);
  if (error) return <div className="error-state"><Info /><h2>Results could not be loaded</h2><p>{error}</p><button className="button" onClick={() => setRetry(v => v + 1)}><RefreshCw size={16} /> Try again</button></div>;
  if (!summary || !experiment) return <div className="loading-state" role="status"><span className="spinner" /> Loading saved research results…</div>;
  const base = summary.rows.find(r => r.policy === "baseline"), rl = summary.rows.find(r => r.policy === "qlearning");
  const days = base?.test_days ?? experiment.rows[0]?.test_days;
  return <div className="view-content"><div className="research-banner"><span className="research-icon"><FlaskConical size={27} /></span><div><h2>Evidence beyond a single day</h2><p>{days ?? "—"} unseen test days · three independent seeds · fixed dataset split</p></div><span className="badge success">Saved evaluation</span></div>
    <Panel title="Default model performance" subtitle="Penalty 50 · mean daily results. The ± value is sample SD across three seed-level means." action={summary.available && <button className="button small" onClick={() => downloadCSV(summary.rows, "default-evaluation.csv")}><Download size={15} /> Export</button>}>
      {!summary.available || !base || !rl ? <div className="notice">{summary.message || "Default evaluation has an unexpected format."}</div> : <><div className="table-scroll"><table className="results-table"><thead><tr><th>Controller</th><th>Daily cost · PKR</th><th>Unmet demand · kWh/day</th><th>Cost saving</th></tr></thead><tbody>{[base, rl].map(r => <tr key={String(r.policy)}><td><span className={`controller-dot ${r.policy}`} />{r.policy === "baseline" ? "Rule-based baseline" : "Q-learning"}</td><td>{formatStat(r, "mean_daily_cost_pkr", "std_across_seeds_daily_cost_pkr")}</td><td>{formatStat(r, "mean_daily_unmet_kwh", "std_across_seeds_daily_unmet_kwh", 3)}</td><td>{r.policy === "baseline" ? "—" : `${formatStat(r, "mean_cost_savings_pct", "std_across_seeds_cost_savings_pct", 1)}%`}</td></tr>)}</tbody></table></div><div className="notice soft"><Info size={17} /><span>{n(rl, "mean_daily_cost_pkr") < n(base, "mean_daily_cost_pkr") && n(rl, "mean_daily_unmet_kwh") > n(base, "mean_daily_unmet_kwh") ? "The default model lowers grid cost but increases unmet demand. Cost saving alone does not describe reliability." : "Compare electricity cost and unmet demand together when assessing controller performance."} Baseline is evaluated once; no seed SD is assigned to it.</span></div></>}
    </Panel>
    <div className="section-intro"><div><h2>The cost–reliability trade-off</h2><p>Three fixed outage penalties, evaluated on the same unseen days.</p></div>{experiment.available && <button className="button small" onClick={() => downloadCSV(experiment.rows, "penalty-experiment.csv")}><Download size={15} /> Export experiment</button>}</div>
    {!experiment.available ? <div className="notice">{experiment.message}</div> : <><div className="two-grid"><Panel title="Electricity cost" subtitle="Mean daily grid cost · error bars show seed SD."><Legend items={[{ name: "Q-learning", color: COLORS.agent }, { name: "Baseline", color: COLORS.baseline }]} /><ExperimentChart rows={experiment.rows} metric="mean_daily_cost_pkr" std="std_across_seeds_daily_cost_pkr" baseline="baseline_daily_cost_pkr" unit="PKR/day" /><p className="axis-caption">Outage penalty · PKR per unmet kWh</p></Panel><Panel title="Unmet demand" subtitle="Lower is better · error bars show seed SD."><Legend items={[{ name: "Q-learning", color: COLORS.agent }, { name: "Baseline", color: COLORS.baseline }]} /><ExperimentChart rows={experiment.rows} metric="mean_daily_unmet_kwh" std="std_across_seeds_daily_unmet_kwh" baseline="baseline_daily_unmet_kwh" unit="kWh/day" /><p className="axis-caption">Outage penalty · PKR per unmet kWh</p></Panel></div><Panel title="Penalty comparison" subtitle="Common metrics can be compared across penalties; raw rewards cannot."><div className="table-scroll"><table><thead><tr><th>Penalty · PKR/kWh</th><th>Daily cost · PKR</th><th>Unmet demand · kWh</th><th>Cost saving</th></tr></thead><tbody>{experiment.rows.map(r => <tr key={String(r.outage_penalty)}><td><strong>{r.outage_penalty}</strong></td><td>{formatStat(r, "mean_daily_cost_pkr", "std_across_seeds_daily_cost_pkr")}</td><td>{formatStat(r, "mean_daily_unmet_kwh", "std_across_seeds_daily_unmet_kwh", 3)}</td><td>{formatStat(r, "mean_cost_savings_pct", "std_across_seeds_cost_savings_pct", 1)}%</td></tr>)}</tbody></table></div></Panel></>}
    <div className="notice soft"><Info size={17} /><span>These are three predeclared experimental settings, not proof of an optimal policy. The daily model selector does not change this saved research summary.</span></div>
    <Panel title="Learning progress" subtitle="Actual saved training curve · 100-episode moving average · mean and sample SD across seeds."><SavedPlot name="learning-curves" label="Training reward over 10,000 episodes" /></Panel>
    <details className="details-panel"><summary>Original experiment figure</summary><div className="details-body"><SavedPlot name="experiment" label="Saved outage-penalty experiment figure" /></div></details>
  </div>;
}
