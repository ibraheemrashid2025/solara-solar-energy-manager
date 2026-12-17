"use client";
import { useEffect, useState } from "react";
import { Play, Pause, SkipBack, SkipForward, BatteryMedium, Sun, House, PlugZap, AlertTriangle } from "lucide-react";
import type { Day, HourRow } from "@/lib/types";
import { hourLabel, money, number } from "@/lib/format";
import { Panel } from "./overview";

function EnergyFlow({ row }: { row: HourRow }) {
  const flows = [
    { from: "Solar", to: "Household", value: row.solar_to_load_kwh, color: "#d7a648" },
    { from: "Solar", to: "Battery", value: row.solar_to_charge_kwh, color: "#d7a648" },
    { from: "Grid", to: "Household", value: row.grid_to_load_kwh, color: "#87a7b8" },
    { from: "Grid", to: "Battery", value: row.grid_to_charge_kwh, color: "#87a7b8" },
    { from: "Battery", to: "Household", value: row.battery_to_load_kwh, color: "#168467" },
    { from: "Solar", to: "Curtailed", value: row.curtailed_solar_kwh, color: "#a4b0a9" },
    { from: "Unserved", to: "Household", value: row.unmet_kwh, color: "#c76b67" },
  ].filter(f => f.value > 1e-9);
  const sy: Record<string, number> = { Solar: 43, Grid: 115, Battery: 187, Unserved: 259 };
  const ty: Record<string, number> = { Household: 65, Battery: 155, Curtailed: 245 };
  return <div className="flow-wrap"><svg viewBox="0 0 460 304" role="img" aria-label="Measured hourly energy transfers in kWh">
    {flows.map(f => <path key={`${f.from}${f.to}`} d={`M102 ${sy[f.from]} C225 ${sy[f.from]},225 ${ty[f.to]},350 ${ty[f.to]}`} fill="none" stroke={f.color} strokeOpacity=".3" strokeWidth={Math.max(2, Math.min(18, f.value * 8))}><title>{f.from} to {f.to}: {number(f.value, 3)} kWh</title></path>)}
    {Object.entries(sy).map(([label, y]) => <g key={label}><rect x="8" y={y - 18} width="94" height="36" rx="8" fill={label === "Unserved" ? "#fcf0ee" : "#f0f5f1"} /><text x="55" y={y + 5} textAnchor="middle" fill="#40564a" fontSize="13">{label}</text></g>)}
    {Object.entries(ty).map(([label, y]) => <g key={label}><rect x="350" y={y - 18} width="102" height="36" rx="8" fill="#f0f5f1" /><text x="401" y={y + 5} textAnchor="middle" fill="#40564a" fontSize="13">{label}</text></g>)}
  </svg><div className="flow-values">{flows.length ? flows.map(f => <div key={`${f.from}${f.to}`}><span><i style={{ background: f.color }} />{f.from} → {f.to}</span><strong>{number(f.value, 3)} kWh</strong></div>) : <p>No energy transfers this hour.</p>}</div></div>;
}
function PolicyCard({ day, hour, policy }: { day: Day; hour: number; policy: "qlearning" | "baseline" }) {
  const row = day[policy].hourly[hour];
  const cost = day[policy].hourly.slice(0, hour + 1).reduce((s, r) => s + r.cost_pkr, 0);
  return <Panel title={policy === "qlearning" ? "Q-learning controller" : "Rule-based baseline"} subtitle={policy === "qlearning" ? `Penalty ${day.model.penalty} · seed ${day.model.seed} · greedy policy` : "Solar-only charging · peak-hour discharge"} action={<span className={`action-badge action-${row.action}`}>{["Charge", "Discharge", "Idle"][row.action]}</span>}>
    <div className="battery-readout"><BatteryMedium size={34} /><div><strong>{number(row.battery_kwh)} <small>kWh</small></strong><span>Battery after this hour</span></div><b>{number(row.battery_kwh / day.physics.capacity_kwh * 100, 0)}%</b></div>
    <div className="battery-track"><span style={{ width: `${row.battery_kwh / day.physics.capacity_kwh * 100}%` }} /></div>
    <div className="replay-numbers"><div><span>Grid used</span><strong>{number(row.grid_kwh)} kWh</strong></div><div><span>Cost so far</span><strong>{money(cost)}</strong></div><div><span>Unmet this hour</span><strong className={row.unmet_kwh > 0 ? "danger-text" : ""}>{number(row.unmet_kwh, 3)} kWh</strong></div></div>
    <EnergyFlow row={row} />
    <p className="microcopy">Battery-side withdrawal: {number(row.battery_draw_kwh, 3)} kWh. Storage conversion efficiency: {number(day.physics.efficiency * 100, 2)}% each way. Flow widths are illustrative; values are exact.</p>
  </Panel>;
}
export default function Replay({ day }: { day: Day }) {
  const [hour, setHour] = useState(0), [playing, setPlaying] = useState(false), [speed, setSpeed] = useState(1000);
  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setHour(h => Math.min(23, h + 1)), speed);
    return () => clearInterval(timer);
  }, [playing, speed]);
  useEffect(() => { if (hour === 23) setPlaying(false); }, [hour]);
  const raw = day.inputs[hour];
  const move = (next: number) => { setPlaying(false); setHour(Math.max(0, Math.min(23, next))); };
  return <div className="view-content"><Panel title="A day, one decision at a time" subtitle="Replay historical simulation outputs. No live meter or hardware connection." action={<span className="subtle-tag">Hour {hour + 1} of 24</span>}>
    <div className="replay-toolbar"><div className="play-controls"><button className="icon-button" aria-label="Previous hour" disabled={hour === 0} onClick={() => move(hour - 1)}><SkipBack size={18} /></button><button className="play-button" onClick={() => { if (!playing && hour === 23) setHour(0); setPlaying(p => !p); }}>{playing ? <Pause size={17} /> : <Play size={17} />}{playing ? "Pause" : "Play"}</button><button className="icon-button" aria-label="Next hour" disabled={hour === 23} onClick={() => move(hour + 1)}><SkipForward size={18} /></button><label className="speed-label">Speed<select aria-label="Playback speed" value={speed} onChange={e => setSpeed(Number(e.target.value))}><option value={2000}>Slow</option><option value={1000}>Normal</option><option value={500}>Fast</option></select></label></div><strong className="replay-time">{hourLabel(hour)}</strong></div>
    <input className="hour-slider" type="range" min="0" max="23" value={hour} onChange={e => move(Number(e.target.value))} aria-label="Replay hour" /><div className="range-labels"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>23:00</span></div>
    <div className="hour-context"><span className={raw.outage ? "badge warning" : "badge success"}>{raw.outage ? <AlertTriangle size={14} /> : <PlugZap size={14} />}{raw.outage ? "Grid outage" : "Grid available"}</span><span><Sun size={16} /> Solar {number(raw.solar_kwh)} kWh</span><span><House size={16} /> Demand {number(raw.load_kwh)} kWh</span><span className={raw.tariff_pkr === 55 ? "peak-text" : ""}>Tariff PKR {raw.tariff_pkr}/kWh {raw.tariff_pkr === 55 && "· Peak"}</span></div>
  </Panel><div className="two-grid"><PolicyCard day={day} hour={hour} policy="qlearning" /><PolicyCard day={day} hour={hour} policy="baseline" /></div></div>;
}
