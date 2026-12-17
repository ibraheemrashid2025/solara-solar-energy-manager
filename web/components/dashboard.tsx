"use client";
import { useEffect, useState } from "react";
import { Sun, LayoutDashboard, CirclePlay, ChartNoAxesCombined, Workflow, ChevronRight, CalendarDays, Download, Menu, X, RefreshCw, AlertCircle, Leaf, ChevronLeft, Info } from "lucide-react";
import type { Catalog, Day, View } from "@/lib/types";
import { dateLabel, downloadCSV, fetchJSON } from "@/lib/format";
import Overview from "./overview";
import Replay from "./replay";
import Results from "./results";
import System from "./system";
const navigation = [
  { id: "overview" as const, label: "Energy overview", icon: LayoutDashboard, description: "Understand your energy. See every decision." },
  { id: "replay" as const, label: "Daily replay", icon: CirclePlay, description: "Follow the energy flows, one hour at a time." },
  { id: "results" as const, label: "Research results", icon: ChartNoAxesCombined, description: "Explore the evidence across unseen test days." },
  { id: "system" as const, label: "System & models", icon: Workflow, description: "The data, models, and physics behind the decisions." },
];
export default function Dashboard() {
  const [view, setView] = useState<View>("overview"), [catalog, setCatalog] = useState<Catalog | null>(null);
  const [date, setDate] = useState(""), [penalty, setPenalty] = useState(50), [seed, setSeed] = useState(0);
  const [day, setDay] = useState<Day | null>(null), [error, setError] = useState(""), [catalogError, setCatalogError] = useState("");
  const [loading, setLoading] = useState(true), [retry, setRetry] = useState(0), [catalogRetry, setCatalogRetry] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
  useEffect(() => {
    const controller = new AbortController(); setCatalogError("");
    fetchJSON<Catalog>("/api/catalog", controller.signal).then(data => { setCatalog(data); setDate(data.default_date); }).catch(e => { if (!controller.signal.aborted) setCatalogError(e.message); });
    return () => controller.abort();
  }, [catalogRetry]);
  useEffect(() => {
    if (!date || !catalog) return;
    const controller = new AbortController(); setLoading(true); setDay(null); setError("");
    fetchJSON<Day>(`/api/day?date=${encodeURIComponent(date)}&penalty=${penalty}&seed=${seed}`, controller.signal)
      .then(data => { setDay(data); setLoading(false); }).catch(e => { if (!controller.signal.aborted) { setError(e.message); setLoading(false); } });
    return () => controller.abort();
  }, [date, penalty, seed, catalog, retry]);
  useEffect(() => { setMenuOpen(false); }, [view]);
  useEffect(() => {
    if (!menuOpen) return;
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") setMenuOpen(false); };
    window.addEventListener("keydown", close); return () => window.removeEventListener("keydown", close);
  }, [menuOpen]);
  const current = navigation.find(n => n.id === view)!;
  const showDaily = view === "overview" || view === "replay";
  const split = catalog?.dates.find(d => d.date === date)?.split;
  const index = catalog?.dates.findIndex(d => d.date === date) ?? -1;
  function moveDate(direction: number) { if (catalog && index + direction >= 0 && index + direction < catalog.dates.length) setDate(catalog.dates[index + direction].date); }
  return <div className="app-shell"><a href="#main-content" className="skip-link">Skip to dashboard</a>
    {menuOpen && <button className="sidebar-scrim" aria-label="Close navigation" onClick={() => setMenuOpen(false)} />}
    <aside className={`sidebar ${menuOpen ? "open" : ""}`} aria-label="Main navigation" id="main-navigation"><div className="brand"><span className="brand-icon"><Sun size={29} strokeWidth={1.8} /></span><div><strong>solara<span>.</span></strong><small>ENERGY MANAGER</small></div><button className="mobile-close icon-button" aria-label="Close navigation" onClick={() => setMenuOpen(false)}><X size={19} /></button></div>
      <div className="workspace-label">WORKSPACE</div><nav>{navigation.map(item => <button key={item.id} className={`nav-item ${view === item.id ? "active" : ""}`} aria-current={view === item.id ? "page" : undefined} onClick={() => setView(item.id)}><item.icon size={19} strokeWidth={1.7} /><span>{item.label}</span>{view === item.id && <span className="nav-indicator" />}</button>)}</nav>
      <div className="sidebar-bottom"><div className="sidebar-note"><div className="panel-art" aria-hidden="true"><Sun size={30} /><svg viewBox="0 0 180 85"><path d="M35 15h105l18 48H17z" fill="#397762" stroke="#76a08b" strokeWidth="1.5" /><path d="M31 30h115M24 46h128M70 15L61 63M105 15l8 48M87 63v12m-25 0h50" fill="none" stroke="#85af98" strokeWidth="1.3" /></svg></div><h3>Smarter energy decisions.</h3><p>Explore the balance between electricity savings and reliability.</p><span><Leaf size={13} /> Solar + battery intelligence</span></div><div className="sidebar-footer"><span className="avatar">RL</span><div><strong>Solar research project</strong><small>Tabular Q-learning</small></div></div></div>
    </aside>
    <div className="main-shell"><header className="topbar"><div className="breadcrumb"><button className="icon-button menu-button" aria-label="Open navigation" aria-expanded={menuOpen} aria-controls="main-navigation" onClick={() => setMenuOpen(true)}><Menu size={20} /></button><span>Workspace</span><ChevronRight size={14} /><strong>{current.label}</strong></div><span className="simulation-label"><span /> Historical simulation</span></header>
      <main id="main-content"><div className="page-heading"><div><div className="eyebrow">SOLAR + BATTERY ENERGY MANAGER</div><h1>{current.label}</h1><p>{current.description}</p></div>{showDaily && <button className="button" disabled={!day || loading} onClick={() => day && downloadCSV([...day.baseline.hourly.map(r => ({ controller: "baseline", penalty, seed: "", ...r })), ...day.qlearning.hourly.map(r => ({ controller: "qlearning", penalty, seed, ...r }))], `${date}-comparison-penalty${penalty}-seed${seed}.csv`)}><Download size={16} /> Export day</button>}</div>
        {catalogError ? <div className="error-state" role="alert"><AlertCircle size={32} /><h2>Connect your energy workspace</h2><p>{catalogError}</p><button className="button primary" onClick={() => setCatalogRetry(v => v + 1)}><RefreshCw size={16} /> Reconnect</button></div> : !catalog ? <div className="loading-state" role="status"><span className="spinner" /> Connecting to the Python energy service…</div> : <>
          {showDaily && <><div className="selection-bar"><div className="date-control"><CalendarDays size={18} /><label htmlFor="date-select" className="sr-only">Simulation date</label><select id="date-select" value={date} onChange={e => setDate(e.target.value)}>{catalog.dates.map(d => <option key={d.date} value={d.date}>{dateLabel(d.date)} · {d.split === "test" ? "Unseen test" : "Training"}</option>)}</select><div className="date-step"><button aria-label="Previous date" disabled={index <= 0} onClick={() => moveDate(-1)}><ChevronLeft size={15} /></button><button aria-label="Next date" disabled={index >= catalog.dates.length - 1} onClick={() => moveDate(1)}><ChevronRight size={15} /></button></div></div><span className={`badge ${split === "test" ? "success" : "warning"}`}>{split === "test" ? "Unseen test day" : "Training day"}</span><div className="model-controls"><label>Outage penalty<select aria-label="Outage penalty" value={penalty} onChange={e => setPenalty(Number(e.target.value))}>{catalog.penalties.map(p => <option key={p} value={p}>{p} PKR/kWh</option>)}</select></label><label>Seed<select aria-label="Seed" value={seed} onChange={e => setSeed(Number(e.target.value))}>{catalog.seeds.map(s => <option key={s} value={s}>{s}</option>)}</select></label></div></div>
          <div className="selection-caption"><span>{split === "train" ? <><Info size={14} /> Training day: use unseen test dates to assess generalization.</> : <>A complete 24-hour simulation · Q-learning compared with the rule-based baseline</>}</span><span>Battery starts at {catalog.physics.initial_kwh} kWh</span></div></>}
          {view === "results" ? <Results /> : view === "system" ? <System catalog={catalog} /> : error ? <div className="error-state" role="alert"><AlertCircle size={30} /><h2>This day could not be replayed</h2><p>{error}</p><button className="button" onClick={() => setRetry(v => v + 1)}><RefreshCw size={16} /> Try again</button></div> : loading || !day ? <div className="dashboard-skeleton" role="status" aria-label="Loading daily simulation"><div className="stats-grid">{[0,1,2,3].map(n => <div className="skeleton stat" key={n} />)}</div><div className="skeleton skeleton-chart" /><p>Replaying the selected day with your saved Python model…</p></div> : view === "replay" ? <Replay key={`${date}-${penalty}-${seed}`} day={day} /> : <Overview day={day} onReplay={() => setView("replay")} />}
        </>}
        <footer className="page-footer"><span>Solara · Solar + Battery Energy Manager</span><span>Historical synthetic data · Python-powered simulation</span></footer>
      </main>
    </div>
  </div>;
}
