"use client";
import { useState } from "react";
import { Sun, Wallet, BatteryMedium, ShieldCheck, Download, ChevronDown, Zap, Clock3 } from "lucide-react";
import type { Day, HourRow } from "@/lib/types";
import { number, money, downloadCSV, hourLabel } from "@/lib/format";
import { COLORS, EnergyChart, Legend } from "./charts";

export function Panel({ title, subtitle, children, action, className = "" }: { title: string; subtitle?: string; children: React.ReactNode; action?: React.ReactNode; className?: string }) {
  return <section className={`panel ${className}`}><div className="panel-heading"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</div>{children}</section>;
}
export function Stat({ label, value, unit, detail, icon, tone = "green" }: { label: string; value: string; unit?: string; detail: React.ReactNode; icon: React.ReactNode; tone?: string }) {
  return <article className="stat"><div className="stat-top"><span>{label}</span><span className={`stat-icon ${tone}`}>{icon}</span></div><div className="stat-value">{value}<small>{unit}</small></div><div className="stat-detail">{detail}</div></article>;
}
export function policyRows(day: Day) {
  let baseCost = 0, agentCost = 0;
  return day.inputs.map((r, i) => { const b = day.baseline.hourly[i], a = day.qlearning.hourly[i]; baseCost += b.cost_pkr; agentCost += a.cost_pkr;
    return { ...r, baseline_battery: b.battery_kwh, agent_battery: a.battery_kwh, baseline_cost: baseCost, agent_cost: agentCost, baseline_unmet: b.unmet_kwh, agent_unmet: a.unmet_kwh };
  });
}
const compareLegend = [{ name: "Q-learning", color: COLORS.agent }, { name: "Baseline", color: COLORS.baseline }];
export function HourlyTable({ day }: { day: Day }) {
  const [policy, setPolicy] = useState<"baseline" | "qlearning">("qlearning");
  const rows = day[policy].hourly;
  const keys: (keyof HourRow)[] = ["hour", "action", "battery_kwh", "grid_kwh", "cost_pkr", "unmet_kwh", "solar_to_load_kwh", "solar_to_charge_kwh", "grid_to_charge_kwh", "grid_to_load_kwh", "battery_draw_kwh", "battery_to_load_kwh", "curtailed_solar_kwh"];
  const labels = ["Hour", "Action", "Battery · kWh", "Grid · kWh", "Cost · PKR", "Unmet · kWh", "Solar → load", "Solar → charge", "Grid → charge", "Grid → load", "Battery draw", "Battery → load", "Curtailed solar"];
  return <Panel title="Hourly accounting" subtitle="Exact simulator outputs. All energy-flow columns are in kWh." action={<button className="button small" onClick={() => downloadCSV(rows, `${day.date}-${policy}-penalty${day.model.penalty}-seed${day.model.seed}.csv`)}><Download size={15} /> Export CSV</button>}>
    <div className="segmented compact" aria-label="Table controller">{(["qlearning", "baseline"] as const).map(p => <button key={p} aria-pressed={policy === p} className={policy === p ? "active" : ""} onClick={() => setPolicy(p)}>{p === "qlearning" ? "Q-learning" : "Baseline"}</button>)}</div>
    <div className="table-scroll" tabIndex={0} aria-label="Hourly energy accounting"><table><thead><tr>{labels.map(l => <th key={l}>{l}</th>)}</tr></thead><tbody>{rows.map(row => <tr key={row.hour}>{keys.map(key => <td key={key}>{key === "hour" ? hourLabel(row.hour) : key === "action" ? <span className={`action-badge action-${row.action}`}>{["Charge", "Discharge", "Idle"][row.action]}</span> : number(Number(row[key]), 3)}</td>)}</tr>)}</tbody></table></div>
  </Panel>;
}
export default function Overview({ day, onReplay }: { day: Day; onReplay: () => void }) {
  const rows = policyRows(day), base = day.baseline.metrics, agent = day.qlearning.metrics;
  const solarLoad = day.qlearning.hourly.reduce((s, r) => s + r.solar_to_load_kwh, 0);
  const solarCharge = day.qlearning.hourly.reduce((s, r) => s + r.solar_to_charge_kwh, 0);
  const curtailed = Math.max(0, day.solar_kwh - solarLoad - solarCharge);
  const used = day.solar_kwh ? (solarLoad + solarCharge) / day.solar_kwh * 100 : 0;
  return <div className="view-content">
    <div className="stats-grid">
      <Stat label="Electricity cost" value={number(agent.cost_pkr)} unit="PKR" icon={<Wallet size={20} />} detail={<>Baseline <strong>{money(base.cost_pkr)}</strong></>} />
      <Stat label="Solar generation" value={number(day.solar_kwh)} unit="kWh" tone="gold" icon={<Sun size={21} />} detail={<><strong>{number(used, 0)}%</strong> used directly or sent to battery</>} />
      <Stat label="Final battery energy" value={number(agent.final_battery_kwh)} unit="kWh" tone="blue" icon={<BatteryMedium size={21} />} detail={<><strong>{number(agent.final_battery_kwh / day.physics.capacity_kwh * 100, 0)}%</strong> state of charge at end of day</>} />
      <Stat label="Unmet demand" value={number(agent.unmet_kwh, 3)} unit="kWh" tone={agent.unmet_kwh > base.unmet_kwh ? "red" : "green"} icon={<ShieldCheck size={20} />} detail={<>Baseline <strong>{number(base.unmet_kwh, 3)} kWh</strong></>} />
    </div>
    <div className="insight-strip"><span className="insight-icon"><Zap size={18} /></span><p>{day.cost_savings_pct === null ? "Cost saving is undefined because the baseline cost is zero." : <><strong>{number(Math.abs(day.cost_savings_pct), 1)}% {day.cost_savings_pct >= 0 ? "lower" : "higher"} grid cost</strong> compared with the baseline on this day.</>} <span>{agent.unmet_kwh > base.unmet_kwh ? "Unmet demand is higher; consider the reliability trade-off." : "Unmet demand is at or below the baseline."}</span></p></div>
    <div className="primary-grid">
      <Panel title="Generation & demand" subtitle="How solar production meets your household's energy needs." action={<span className="subtle-tag">24-hour profile</span>}>
        <Legend items={[{ name: "Solar generation", color: COLORS.solar }, { name: "Household demand", color: COLORS.agent }]} />
        <EnergyChart rows={rows} day={day} series={[{ key: "solar_kwh", name: "Solar generation", color: COLORS.solar, area: true }, { key: "load_kwh", name: "Household demand", color: COLORS.agent, area: true }]} height={285} />
        <div className="chart-footnote"><span><i className="event-dot outage" /> Grid outage</span><span><i className="event-dot peak" /> Peak tariff · PKR 55/kWh</span></div>
      </Panel>
      <Panel title="Solar utilization" subtitle="Where today's generated energy goes, in kWh." className="solar-panel">
        <div className="donut" style={{ background: `conic-gradient(#168467 0% ${day.solar_kwh ? solarLoad / day.solar_kwh * 100 : 0}%, #a9cdb9 0% ${used}%, #edf1ed 0% 100%)` }}><div><strong>{number(used, 0)}<small>%</small></strong><span>utilized</span></div></div>
        <div className="solar-breakdown">{[["Direct to household", solarLoad, "#168467"], ["Sent to battery", solarCharge, "#a9cdb9"], ["Curtailed", curtailed, "#e1e7e2"]].map(([label, value, color]) => <div key={String(label)}><span><i style={{ background: String(color) }} />{label}</span><strong>{number(Number(value))} <small>kWh</small></strong></div>)}</div>
      </Panel>
    </div>
    <div className="two-grid">
      <Panel title="Battery storage" subtitle="Stored energy after each hour."><Legend items={compareLegend} /><EnergyChart rows={rows} day={day} series={[{ key: "agent_battery", name: "Q-learning", color: COLORS.agent, area: true }, { key: "baseline_battery", name: "Baseline", color: COLORS.baseline, dash: true }]} height={230} /></Panel>
      <Panel title="Cumulative electricity cost" subtitle="Grid spending as the day progresses."><Legend items={compareLegend} /><EnergyChart rows={rows} day={day} unit="PKR" series={[{ key: "agent_cost", name: "Q-learning", color: COLORS.agent, area: true }, { key: "baseline_cost", name: "Baseline", color: COLORS.baseline, dash: true }]} height={230} /></Panel>
    </div>
    <Panel title="Controller decisions" subtitle="One action per hour. Follow the two policies side by side." action={<button className="text-button" onClick={onReplay}><Clock3 size={16} /> Open replay</button>}>
      <div className="action-timeline">{(["qlearning", "baseline"] as const).map(policy => <div className="timeline-row" key={policy}><strong>{policy === "qlearning" ? "Q-learning" : "Baseline"}</strong><div>{day[policy].hourly.map(r => <span key={r.hour} className={`timeline-cell action-${r.action}`} title={`${hourLabel(r.hour)} · ${["Charge", "Discharge", "Idle"][r.action]}`}><span>{String(r.hour).padStart(2, "0")}</span></span>)}</div></div>)}</div>
      <Legend items={[{ name: "Charge", color: "#58a788" }, { name: "Discharge", color: "#dfb86e" }, { name: "Idle", color: "#d7dfdb" }]} />
    </Panel>
    <details className="details-panel"><summary>Reliability & detailed data <ChevronDown size={18} /></summary><div className="details-body"><Panel title="Hourly unmet demand" subtitle="Household demand that could not be supplied during an outage."><Legend items={compareLegend} /><EnergyChart rows={rows} day={day} series={[{ key: "agent_unmet", name: "Q-learning", color: COLORS.agent }, { key: "baseline_unmet", name: "Baseline", color: COLORS.baseline, dash: true }]} /></Panel><HourlyTable day={day} /></div></details>
  </div>;
}
