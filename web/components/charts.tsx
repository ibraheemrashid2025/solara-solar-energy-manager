"use client";
import { useId } from "react";
import { ResponsiveContainer, ComposedChart, Area, Line, XAxis, YAxis, CartesianGrid, Tooltip, ReferenceArea, Bar, ErrorBar } from "recharts";
import type { Day, ResultRow } from "@/lib/types";

export const COLORS = { agent: "#168467", baseline: "#8c9fa6", solar: "#e9b54a", danger: "#cb6864" };
export type Series = { key: string; name: string; color: string; area?: boolean; dash?: boolean };
export function Legend({ items }: { items: { name: string; color: string }[] }) {
  return <div className="legend">{items.map(item => <span key={item.name}><i style={{ background: item.color }} />{item.name}</span>)}</div>;
}
export function EnergyChart({ rows, series, day, unit = "kWh", height = 270 }: { rows: object[]; series: Series[]; day?: Day; unit?: string; height?: number }) {
  const id = useId().replaceAll(":", "");
  return <div className="chart" role="img" aria-label={`${series.map(s => s.name).join(" and ")} by hour, in ${unit}`} style={{ height }}>
    <ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <ComposedChart data={rows} margin={{ top: 14, right: 12, bottom: 4, left: -16 }}>
        <defs>{series.map((s, i) => <linearGradient id={`${id}-${i}`} key={s.key} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={s.color} stopOpacity={.23} /><stop offset="100%" stopColor={s.color} stopOpacity={.015} /></linearGradient>)}</defs>
        <CartesianGrid stroke="#edf1ef" vertical={false} />
        <XAxis type="number" dataKey="hour" domain={[-.5, 23.5]} ticks={[0, 4, 8, 12, 16, 20, 23]} tickFormatter={h => `${String(h).padStart(2, "0")}:00`} tickLine={false} axisLine={false} tick={{ fill: "#76857f", fontSize: 12 }} dy={10} />
        <YAxis tickLine={false} axisLine={false} tick={{ fill: "#76857f", fontSize: 12 }} width={60} />
        <Tooltip labelFormatter={h => `${String(h).padStart(2, "0")}:00`} formatter={(value, name) => [`${Number(value).toFixed(2)} ${unit}`, name]} contentStyle={{ borderRadius: 12, border: "1px solid #e4eae6", fontSize: 13 }} />
        {day?.inputs.filter(r => r.tariff_pkr === 55).map(r => <ReferenceArea key={`peak${r.hour}`} x1={r.hour - .5} x2={r.hour + .5} fill="#edb54d" fillOpacity={.08} />)}
        {day?.outage_hours.map(h => <ReferenceArea key={`out${h}`} x1={h - .5} x2={h + .5} fill="#c76b67" fillOpacity={.10} />)}
        {series.map((s, i) => s.area ? <Area key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2.5} fill={`url(#${id}-${i})`} isAnimationActive={false} /> : <Line key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2.5} strokeDasharray={s.dash ? "5 5" : undefined} dot={false} activeDot={{ r: 4 }} isAnimationActive={false} />)}
      </ComposedChart>
    </ResponsiveContainer>
  </div>;
}
export function ExperimentChart({ rows, metric, std, baseline, unit }: { rows: ResultRow[]; metric: string; std: string; baseline: string; unit: string }) {
  const data = rows.map(row => ({ ...row, baseline: row[baseline], error: row[std] }));
  return <div className="chart" style={{ height: 250 }} role="img" aria-label={`Penalty experiment, ${unit}`}><ResponsiveContainer width="100%" height="100%" minWidth={0}><ComposedChart data={data} margin={{ top: 18, right: 10, bottom: 0, left: -15 }}>
    <CartesianGrid vertical={false} stroke="#edf1ef" /><XAxis dataKey="outage_penalty" axisLine={false} tickLine={false} tick={{ fill: "#76857f", fontSize: 12 }} /><YAxis axisLine={false} tickLine={false} tick={{ fill: "#76857f", fontSize: 12 }} />
    <Tooltip formatter={(v, name) => [`${Number(v).toFixed(3)} ${unit}`, name]} contentStyle={{ borderRadius: 12, border: "1px solid #e4eae6" }} />
    <Bar dataKey={metric} name="Q-learning" fill={COLORS.agent} radius={[5, 5, 0, 0]} maxBarSize={46} isAnimationActive={false}><ErrorBar dataKey="error" width={8} stroke="#174f41" /></Bar>
    <Line dataKey="baseline" name="Baseline" stroke={COLORS.baseline} strokeDasharray="5 5" dot={false} isAnimationActive={false} />
  </ComposedChart></ResponsiveContainer></div>;
}
