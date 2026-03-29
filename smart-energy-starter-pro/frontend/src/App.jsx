import React, { useEffect, useMemo, useState } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer } from 'recharts';


/* ---------- tiny helper ---------- */
function useFetch(url) {
  const [data, setData] = useState(null);
  useEffect(() => {
    let mounted = true;
    fetch(url)
      .then((r) => r.json())
      .then((d) => mounted && setData(d))
      .catch(() => mounted && setData(null));
    return () => (mounted = false);
  }, [url]);
  return data;
}
const fmtDate = (d)=> d.toISOString().slice(0,10);

/* ---------- layout & nav ---------- */
const pages = [
  { id: "overview", label: "Overview" },
  { id: "forecast", label: "Forecast" },
  { id: "recommendations", label: "Recommendations" },
  { id: "policies", label: "Policy Status" },
  { id: "actions", label: "Actions" },
  { id: "alerts", label: "Alerts" },
  { id: "leaderboard", label: "Leaderboard" },
  { id: "tokens", label: "Green Credits" },
  { id: "reports", label: "Reports" },
  { id: "settings", label: "Settings" },
  

];

const THEMES = ["light", "dark", "mint"];

function Nav({ active, onChange }) {
  return (

    <header className="topbar">
      <div className="brand">
        <span className="brand-dot" />
        Smart Energy Orchestrator
      </div>
      <nav className="tabs">
        {pages.map((p) => (
          <button
            key={p.id}
            className={`tab ${active === p.id ? "active" : ""}`}
            onClick={() => onChange(p.id)}
            aria-current={active === p.id ? "page" : undefined}
          >
            {p.label}
          </button>
        ))}
      </nav>
    </header>
  );
}



/* ---------- common UI ---------- */
function Section({ title, children, right }) {
  return (
    <div className="card">
      <div className="card-head">
        <h2 className="section-title">{title}</h2>
        <div>{right}</div>
      </div>
      {children}
    </div>
  );
}

function Status({ status }) {
  const color = (status||"").toLowerCase()==="green" ? "green" : (status||"").toLowerCase()==="red" ? "red" : "yellow";
  return <span className={`badge ${color}`}>Status: {String(status||"").toUpperCase()}</span>;
}

function KPIs({ kpis }) {
  if (!kpis) return null;
  const items = [
    ["Grid kW", kpis.grid_kw?.toFixed?.(1)],
    ["PV kW", kpis.pv_kw?.toFixed?.(1)],
    ["Wind kW", kpis.wind_kw?.toFixed?.(1)],
    ["Battery SoC %", kpis.battery_soc_pct?.toFixed?.(0)],
    ["Cost Today (₹)", kpis.cost_today_inr?.toFixed?.(0)],
    ["CO₂ Avoided (kg)", kpis.co2_avoided_kg?.toFixed?.(1)],
    ["Renewable Self-Consumption %", kpis.renewable_self_cons_pct?.toFixed?.(1)],
  ];
  return (
    <div className="kpis">
      {items.map(([k, v]) => (
        <div key={k} className="kpi">
          <div className="kpi-label">{k}</div>
          <div className="kpi-value">{v ?? "--"}</div>
        </div>
      ))}
    </div>
  );
}

function Timeline() {
  const hours = [...Array(24).keys()];
  const label = (h) => h.toString().padStart(2, "0");

  return (
    <div className="timeline">
      {hours.map((h) => {
        let cls = "tcell caution";
        let tooltip = `${label(h)}:00 – Balanced (Caution)`;

        if (h >= 12 && h < 15) {
          cls = "tcell charge";
          tooltip = `${label(h)}:00 – ${h + 1}:00 • Charge Window (Surplus energy – good to run equipment)`;
        } else if (h >= 19 && h < 21) {
          cls = "tcell discharge";
          tooltip = `${label(h)}:00 – ${h + 1}:00 • Risk Window (High grid draw – discharge battery / limit loads)`;
        }

        return (
         <div key={h} className={cls} data-tooltip={tooltip}>
  {label(h)}
</div>

        );
      })}
    </div>
  );
}



/* ---------- Forecast Chart (grouped bars) ---------- */
function ForecastChart({ items }) {
  if (!items?.length) return null;

  const data = items.map(d => ({
    time: d.ts.slice(11, 16),   // HH:MM from timestamp
    Load: d.load_kw,
    PV: d.pv_kw,
    Wind: d.wind_kw,
  }));

  return (
    <div className="card">
      {/*<div className="section-title">Next 24h Forecast (Load / PV / Wind)</div>*/}
      <ResponsiveContainer width="100%" height={320}>
        <BarChart data={data}>
          <XAxis dataKey="time" />
          <YAxis />
          <Tooltip formatter={(v, n) => [`${v} kW`, n]} />
          <Legend />
          <Bar dataKey="Load" fill="#8884d8" />
          <Bar dataKey="PV" fill="#82ca9d" />
          <Bar dataKey="Wind" fill="#61a5f8" />
        </BarChart>
      </ResponsiveContainer>
      <div className="small" style={{ marginTop: 6 }}></div>
    </div>
  );
}

/* ---------- Reports line chart ---------- */
function LineChart({ items, yKeys }) {
  if (!items?.length) return null;
  const data = items.map(d=>({ x:new Date(d.date), ...d }));
  const maxY = Math.max(...data.flatMap(d=> yKeys.map(k=> +d[k] || 0))) * 1.1 || 1;
  const W=940,H=260,P=36, innerW=W-2*P, innerH=H-2*P;
  const xMin=data[0].x.getTime(), xMax=data[data.length-1].x.getTime();
  const sx=(t)=> P + ( (t - xMin)/(xMax-xMin || 1) ) * innerW;
  const sy=(v)=> P + innerH - ( (v/maxY) * innerH );

  const paths = {};
  yKeys.forEach((k)=> paths[k]=[] );
  data.forEach((d,i)=>{
    const x=sx(d.x.getTime());
    yKeys.forEach(k=>{
      const y=sy(+d[k] || 0);
      paths[k].push(`${i===0?'M':'L'}${x},${y}`);
    });
  });

  return (
    <div className="chart">
      <svg width="100%" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Daily Summary">
        {/* grid */}
        {[0,0.25,0.5,0.75,1].map((t,i)=>{
          const y=P + innerH - t*innerH;
          return <line key={i} x1={P} y1={y} x2={P+innerW} y2={y} className="grid"/>;
        })}
        {/* axes */}
        <line x1={P} y1={P+innerH} x2={P+innerW} y2={P+innerH} className="axis"/>
        {/* x ticks */}
        {data.map((d,i)=> i%Math.ceil(data.length/10)===0 ? (
          <text key={i} x={sx(d.x.getTime())} y={P+innerH+16} className="tick" textAnchor="middle">{d.date.slice(5)}</text>
        ):null)}

        {/* lines */}
        {yKeys.map((k,i)=> <path key={k} d={paths[k].join(' ')} className={`line line-${i}`}/> )}
        {/* legend */}
        <g transform={`translate(${W-320},${P-10})`}>
          {yKeys.map((k,i)=>(
            <g key={k} transform={`translate(${i*100},0)`}>
              <line x1="0" y1="8" x2="18" y2="8" className={`line line-${i}`} />
              <text x="24" y="10" className="legend">{k}</text>
            </g>
          ))}
        </g>
      </svg>
    </div>
  );
}

function ColorMeaningCard() {
  return (
    <div className="legend-card detailed">
      <div className="legend-row">
        <span className="dot green"></span>
        <div>
          <strong>Green (Go / Safe Zone)</strong>
          <ul>
            <li>Renewable supply ≥ demand OR batteries have good charge.</li>
            <li>Safe to run energy-intensive equipment (HVAC, labs, workshops).</li>
            <li>Surplus can be stored/exported.</li>
          </ul>
        </div>
      </div>

      <div className="legend-row">
        <span className="dot yellow"></span>
        <div>
          <strong>Yellow (Caution / Watch Zone)</strong>
          <ul>
            <li>Supply and demand are nearly balanced.</li>
            <li>Weather forecast shows possible dip/rise in solar or wind soon.</li>
            <li>Non-critical loads should be scheduled carefully; monitor battery usage.</li>
          </ul>
        </div>
      </div>

      <div className="legend-row">
        <span className="dot red"></span>
        <div>
          <strong>Red (Stop / Risk Zone)</strong>
          <ul>
            <li>Supply &lt; demand, batteries low, or extended shortage forecasted.</li>
            <li>Only critical loads should be active.</li>
            <li>Grid fallback or load shedding advised.</li>
          </ul>
        </div>
      </div>
    </div>
  );
}

function PageOverview() {
  const overview = useFetch("/api/overview");
  const compliance = useFetch("/api/policy/compliance");

  return (
    <Section
      title="Today Overview"
      right={overview ? <span className="muted">Updated: {overview.updated_at}</span> : null}
    >
      {overview ? (
        <>
          <Status status={overview.status} />
          {compliance && (
            <div style={{marginTop:8}}>
              <span className={`badge ${compliance.is_compliant ? "green":"red"}`}>
                BESS Policy: {compliance.is_compliant ? "COMPLIANT" : "NON-COMPLIANT"}
              </span>
              {!compliance.is_compliant && (
                <span className="muted" style={{marginLeft:8}}>
                  Shortfall → {compliance.gap.power_mw_shortfall} MW / {compliance.gap.energy_mwh_shortfall} MWh
                </span>
              )}
            </div>
          )}
          <KPIs kpis={overview.kpis} />
          <div className="subhead">Quick Timeline</div>
          <Timeline />
          <ColorMeaningCard />
        </>
      ) : (
        <div className="skeleton h80" />
      )}
    </Section>
  );
}


function PagePolicies() {
  const pol = useFetch("/api/policies");
  const compliance = useFetch("/api/policy/compliance");
  const recs = useFetch("/api/recommendations");
  const devices = useFetch("/api/devices");

  const p = pol?.items?.[0];
  const items = recs?.items || [];
  const devList = devices?.items || [];

  // show only policy-relevant recs (upgrade_bess + ToD charge/discharge)
  const policyRecs = items.filter(r =>
    ["upgrade_bess", "charge", "discharge"].includes((r.action || "").toLowerCase())
  );

  const [acting, setActing] = React.useState(null);
  const schedule = async (r, device_id, command, params) => {
    setActing(r.id);
    await fetch("/api/actions/schedule_from_recs", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({ recommendation_id: r.id, device_id, command, params })
    });
    setActing(null);
    alert("Scheduled: action created from recommendation.");
  };

  return (
    <Section title="Rajasthan Policy (Live)">
      {!p || !compliance ? (
        <div className="skeleton h140"/>
      ) : (
        <>
          {/* Compliance badge */}
          <div style={{marginBottom:8}}>
            <span className={`badge ${compliance.is_compliant ? "green":"red"}`}>
              BESS Policy: {compliance.is_compliant ? "COMPLIANT" : "NON-COMPLIANT"}
            </span>
            {!compliance.is_compliant && (
              <span className="muted" style={{marginLeft:8}}>
                Shortfall → {compliance.gap.power_mw_shortfall} MW / {compliance.gap.energy_mwh_shortfall} MWh
              </span>
            )}
          </div>

          {/* Snapshot (driven from backend policy config) */}
          <div className="list" style={{marginBottom:10}}>
            <div className="card soft">
              <div className="title">BESS Requirement</div>
              <div className="muted">{p.bess_requirement.rule}</div>
              <div style={{marginTop:6}}>
                Needed: {p.bess_requirement.required_power_mw} MW • {p.bess_requirement.required_energy_mwh} MWh
              </div>
            </div>
            <div className="card soft">
              <div className="title">Time-of-Day (ToD)</div>
              <div>Solar: {p.tod.solar_hours[0]}–{p.tod.solar_hours[1]} @ ₹{p.tod.rates_inr_per_kwh.solar}</div>
              <div>Peak: {p.tod.peak_hours[0]}–{p.tod.peak_hours[1]} @ ₹{p.tod.rates_inr_per_kwh.peak}</div>
              <div>Normal: ₹{p.tod.rates_inr_per_kwh.normal}</div>
            </div>

            {/* Dynamic ₹ impact of compliance */}
            <div className="card soft">
              <div className="title">Wheeling / Transmission Relief (Dynamic)</div>
              {compliance.is_compliant ? (
                <div>You’re eligible for relief. Discount with BESS: {p.wheeling_transmission.discount_pct_with_bess}%.</div>
              ) : (
                <div>
                  Missing monthly relief ≈ <strong>₹{
                    Math.round(
                      (p.wheeling_transmission.base_monthly_inr || 0) *
                      ((p.wheeling_transmission.discount_pct_with_bess || 0) / 100)
                    )
                  }</strong> until you meet BESS 5%×2h.
                </div>
              )}
              <div className="note">Values update when you change Settings (rates, plant & battery).</div>
            </div>
          </div>

          {/* Policy-driven recommendations with scheduling */}
          <div className="subhead">Policy-Aware Recommendations</div>
          <div className="list">
            {policyRecs.map((r)=>(
              <div key={r.id} className="card soft">
                <div className="card-head">
                  <div className="pill">{(r.action||"").toUpperCase()}</div>
                  <div className="muted">{r.window_start} – {r.window_end}</div>
                </div>
                <div className="title">{r.target}</div>
                <div>{r.rationale}</div>
                <div className="pair">
                  <span>₹{Math.round(r.expected_saving_inr||0)}</span>
                  <span>CO₂ {Math.round(r.expected_co2_kg||0)} kg</span>
                </div>

                {/* quick schedule */}
                <div className="form-row" style={{marginTop:10}}>
                  <select className="input" defaultValue={devList[0]?.id||""} id={`pdev-${r.id}`}>
                    {devList.map(d=><option key={d.id} value={d.id}>#{d.id} {d.name} ({d.type})</option>)}
                  </select>
                  <select className="input" defaultValue={
                    r.action==="charge" ? "battery_charge_window" :
                    r.action==="discharge" ? "battery_discharge_window" :
                    "set_inverter_limit"
                  } id={`pcmd-${r.id}`}>
                    <option value="battery_charge_window">battery_charge_window</option>
                    <option value="battery_discharge_window">battery_discharge_window</option>
                    <option value="set_inverter_limit">set_inverter_limit</option>
                  </select>
                  <input className="input" id={`ppar-${r.id}`} placeholder='params JSON e.g. {"kw":60}'/>
                  <button className="btn" disabled={acting===r.id||!devList.length} onClick={()=>{
                    const device_id = Number(document.getElementById(`pdev-${r.id}`).value);
                    const command   = String(document.getElementById(`pcmd-${r.id}`).value);
                    let params={}; try{ params=JSON.parse(document.getElementById(`ppar-${r.id}`).value||"{}"); }catch{}
                    schedule(r, device_id, command, params);
                  }}>{acting===r.id?"Scheduling...":"Actuate → Schedule"}</button>
                </div>
              </div>
            ))}
            {!policyRecs.length && <div className="muted">No policy-driven recommendations right now.</div>}
          </div>
        </>
      )}

      <div className="note">This page is dynamic: it reads live policy settings, compliance, ToD rates, and forecast-based recommendations from the backend.</div>
    </Section>
  );
}




function PageForecast() {
  const data = useFetch("/api/forecasts");
  const rows = data?.items || [];
  return (
    <Section title="Next 24h Forecast">
      {!rows.length ? (<div className="skeleton h200"/>) : (
        <>
          <ForecastChart items={rows}/>
          <div className="table-wrap" style={{marginTop:12}}>
            <table className="table"><thead><tr><th>Time (UTC)</th><th>Load kW</th><th>PV kW</th><th>Wind kW</th></tr></thead>
              <tbody>{rows.map((x,i)=>(<tr key={i}><td>{x .ts}</td><td>{x.load_kw}</td><td>{x.pv_kw}</td><td>{x.wind_kw}</td></tr>))}</tbody>
            </table>
          </div>
        </>
      )}
      <div className="note">Visual bars + table for quick scanning. Swap in ML forecasts anytime.</div>
    </Section>
  );
}

function PageRecommendations() {
  const data = useFetch("/api/recommendations");
  const devices = useFetch("/api/devices");
  const [acting,setActing]=useState(null);
  const items=data?.items||[]; const devList=devices?.items||[];
  const schedule=async (r, device_id, command, params)=>{
    setActing(r.id);
    await fetch("/api/actions/schedule_from_recs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({recommendation_id:r.id,device_id,command,params})});
    setActing(null); alert("Scheduled: action created from recommendation.");
  };
  return (
    <Section title="Recommendations">
      <div className="list">
        {items.map((r)=>(
          <div key={r.id} className="card soft">
            <div className="card-head"><div className="pill">{(r.action||"").toUpperCase()}</div><div className="muted">{r.window_start} – {r.window_end}</div></div>
            <div className="title">{r.target}</div><div>{r.rationale}</div>
            <div className="pair"><span>₹{Math.round(r.expected_saving_inr||0)}</span><span>CO₂ {Math.round(r.expected_co2_kg||0)} kg</span></div>
            <div className="form-row" style={{marginTop:10}}>
              <select className="input" defaultValue={devList[0]?.id||""} id={`dev-${r.id}`}>{devList.map(d=><option key={d.id} value={d.id}>#{d.id} {d.name} ({d.type})</option>)}</select>
              <select className="input" defaultValue={r.action==="charge"?"battery_charge_window":r.action==="discharge"?"battery_discharge_window":"set_inverter_limit"} id={`cmd-${r.id}`}>
                <option value="battery_charge_window">battery_charge_window</option>
                <option value="battery_discharge_window">battery_discharge_window</option>
                <option value="set_inverter_limit">set_inverter_limit</option>
              </select>
              <input className="input" id={`param-${r.id}`} placeholder='params JSON e.g. {"kw":60}'/>
              <button className="btn" disabled={acting===r.id||!devList.length} onClick={()=>{
                const device_id=Number(document.getElementById(`dev-${r.id}`).value);
                const command=String(document.getElementById(`cmd-${r.id}`).value);
                let params={}; try{ params=JSON.parse(document.getElementById(`param-${r.id}`).value||"{}"); }catch{}
                schedule(r,device_id,command,params);
              }}>{acting===r.id?"Scheduling...":"Actuate → Schedule"}</button>
            </div>
          </div>
        ))}
        {!items.length && <div className="muted">No recommendations yet.</div>}
      </div>
    </Section>
  );
}

function PageActions() {
  const [list,setList]=useState(null);
  const refresh=()=> fetch("/api/actions").then(r=>r.json()).then(setList);
  useEffect(()=>{ refresh(); },[]);
  const dispatch=async(id)=>{ await fetch("/api/actions/dispatch",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action_id:id})}); await refresh(); };
  const items=list?.items||[];
  return (
    <Section title="Actions (Scheduling & Dispatch)">
      <div className="table-wrap"><table className="table">
        <thead><tr><th>ID</th><th>Device</th><th>Command</th><th>Params</th><th>Window</th><th>Status</th><th>Message</th><th></th></tr></thead>
        <tbody>
          {items.map(a=>(
            <tr key={a.id}>
              <td>{a.id}</td><td>{a.device_id}</td><td>{a.command}</td><td>{a.params}</td>
              <td>{a.window_start} → {a.window_end}</td><td>{a.status}</td><td>{a.message||""}</td>
              <td>{a.status==="scheduled"? <button className="btn" onClick={()=>dispatch(a.id)}>Dispatch</button> : <button className="btn ghost" onClick={refresh}>Refresh</button>}</td>
            </tr>
          ))}
          {!items.length && <tr><td colSpan="8" className="muted">No actions yet. Schedule from Recommendations.</td></tr>}
        </tbody>
      </table></div>
      <div className="note">Dispatch simulates a driver call and records ACK/FAILED.</div>
    </Section>
  );
}

function PageAlerts() {
  const data = useFetch("/api/alerts");
  const items = data?.items || [];
  return (
    <Section title="Alerts">
      <div className="list">
        {items.map((a,i)=>(
          <div key={i} className={`card alert ${a.severity||"info"}`}>
            <div className="title">{(a.severity||"").toUpperCase()} • {a.code}</div>
            <div className="muted">{a.ts}</div>
            <div style={{marginTop:6}}>{a.message}</div>
          </div>
        ))}
        {!items.length && <div className="muted">No alerts.</div>}
      </div>
    </Section>
  );
}

function PageLeaderboard() {
  const data = useFetch("/api/leaderboard");
  const items = data?.items || [];
  return (
    <Section title="Green Leaderboard (Gamified)">
      {!items.length ? (<div className="skeleton h140"/>) : (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Campus</th><th>Score</th><th>Green Tokens (kWh)</th></tr></thead>
          <tbody>{items.map(c=>(<tr key={c.id}><td>{c.name}</td><td>{Number(c.score).toFixed(1)}</td><td>{Number(c.tokens).toFixed(1)}</td></tr>))}</tbody>
        </table></div>
      )}
      <div className="note">Score = CO₂ avoided + surplus exports + reliability.</div>
    </Section>
  );
}

function PageTokens() {
  const [ledger,setLedger]=useState(null);
  const [form,setForm]=useState({ campus_from:1, campus_to:2, kwh:10, price_inr_per_kwh:3.0 });
  useEffect(()=>{ fetch("/api/tokens/ledger").then(r=>r.json()).then(setLedger); },[]);
  const trade=async()=>{ await fetch("/api/tokens/trade",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(form)}); const d=await fetch("/api/tokens/ledger").then(r=>r.json()); setLedger(d); };
  return (
    <Section title="Tokenized Green Credits (Demo)" right={<span className="muted">Simulated campus-to-campus kWh credits</span>}>
      <div className="form-row">
        <input className="input" type="number" value={form.campus_from} onChange={(e)=>setForm({...form, campus_from:+e.target.value})} placeholder="From ID"/>
        <input className="input" type="number" value={form.campus_to} onChange={(e)=>setForm({...form, campus_to:+e.target.value})} placeholder="To ID"/>
        <input className="input" type="number" value={form.kwh} onChange={(e)=>setForm({...form, kwh:+e.target.value})} placeholder="kWh"/>
        <input className="input" type="number" value={form.price_inr_per_kwh} onChange={(e)=>setForm({...form, price_inr_per_kwh:+e.target.value})} placeholder="₹/kWh" step="0.1"/>
        <button className="btn" onClick={trade}>Trade</button>
      </div>
      <div className="table-wrap"><table className="table">
        <thead><tr><th>Time</th><th>From</th><th>To</th><th>kWh</th><th>₹/kWh</th></tr></thead>
        <tbody>{(ledger?.items||[]).map((x,i)=>(<tr key={i}><td>{x.ts}</td><td>{x.campus_from}</td><td>{x.campus_to}</td><td>{x.kwh}</td><td>{x.price_inr_per_kwh}</td></tr>))}</tbody>
      </table></div>
    </Section>
  );
}

/* ---------- NEW: Reports page ---------- */
function PageReports() {
  const today = new Date();
  const thirtyAgo = new Date(today.getTime() - 29*24*3600*1000);
  const [from,setFrom]=useState(fmtDate(thirtyAgo));
  const [to,setTo]=useState(fmtDate(today));

  const url = useMemo(()=> `/api/analytics/daily?date_from=${from}&date_to=${to}`, [from,to]);
  const data = useFetch(url);
  const rows = data?.items || [];

  const csvBase = `/api/export/daily.csv?date_from=${from}&date_to=${to}`;

  return (
    <Section
      title="Historical Analytics & Reporting"
      right={<div className="form-row">
        <input type="date" className="input" value={from} onChange={e=>setFrom(e.target.value)}/>
        <input type="date" className="input" value={to} onChange={e=>setTo(e.target.value)}/>
        <a className="btn" href={csvBase}>Download Daily CSV</a>
      </div>}
    >
      {!rows.length ? (<div className="skeleton h200"/>) : (
        <>
          <LineChart items={rows} yKeys={["load_kwh","pv_kwh","wind_kwh"]}/>
          <div className="table-wrap" style={{marginTop:12}}>
            <table className="table">
              <thead>
                <tr>
                  <th>Date</th><th>Load (kWh)</th><th>PV (kWh)</th><th>Wind (kWh)</th>
                  <th>Grid Import (kWh)</th><th>Self-consumption (%)</th><th>CO₂ (kg)</th><th>Cost (₹)</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r)=>(
                  <tr key={r.date}>
                    <td>{r.date}</td>
                    <td>{r.load_kwh}</td>
                    <td>{r.pv_kwh}</td>
                    <td>{r.wind_kwh}</td>
                    <td>{r.grid_import_kwh}</td>
                    <td>{r.self_consumption_pct}</td>
                    <td>{r.co2_kg}</td>
                    <td>{r.cost_inr}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="subhead" style={{marginTop:16}}>Quick Exports</div>
          <div className="form-row" style={{marginTop:8}}>
            <a className="btn ghost" href="/api/export/recommendations.csv">Recommendations CSV</a>
            <a className="btn ghost" href="/api/export/actions.csv">Actions CSV</a>
            <a className="btn ghost" href="/api/export/alerts.csv">Alerts CSV</a>
            <a className="btn ghost" href="/api/export/token_ledger.csv">Token Ledger CSV</a>
          </div>
          <div className="note">CSV files are formatted for statutory reporting and further analysis in Excel.</div>
        </>
      )}
    </Section>
  );
}

function PageSettings() {
  const s = useFetch("/api/settings");
  const item = s?.item;
  const [form,setForm]=useState({ battery_reserve_floor:20, grid_peak_cap_kw:120, warn_color:"YELLOW" });
  useEffect(()=>{ if(item) setForm(item); },[item]);
  const save=async()=>{ await fetch("/api/settings",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(form)}); alert("Settings saved."); };
  return (
    <Section title="Settings">
      <div className="settings">
        <div className="setting"><label>Battery Reserve Floor (%)</label><input type="range" min={5} max={50} value={form.battery_reserve_floor} onChange={(e)=>setForm({...form,battery_reserve_floor:+e.target.value})}/><div className="muted">{form.battery_reserve_floor}%</div></div>
        <div className="setting"><label>Grid Cap During Peak (kW)</label><input type="number" className="input" value={form.grid_peak_cap_kw} onChange={(e)=>setForm({...form,grid_peak_cap_kw:+e.target.value})}/></div>
        <div className="setting"><label>Warning Color</label>
          <select className="input" value={form.warn_color} onChange={(e)=>setForm({...form,warn_color:e.target.value})}><option>YELLOW</option><option>Amber</option><option>Orange</option></select>
        </div>
      </div>
      <div className="form-row" style={{marginTop:12}}><button className="btn" onClick={save}>Save Settings</button></div>
      <div className="note">These are persisted in the backend for future recommendations/controls.</div>
    </Section>
  );
}

/* ---------- app shell ---------- */
export default function App() {
  const [page, setPage] = useState("overview");

  // Force light theme once at mount
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", "light");
  }, []);

  const Page = useMemo(() => {
    switch (page) {
      case "overview": return <PageOverview />;
      case "forecast": return <PageForecast />;
      case "recommendations": return <PageRecommendations />;
      case "policies": return <PagePolicies />;
      case "actions": return <PageActions />;
      case "alerts": return <PageAlerts />;
      case "leaderboard": return <PageLeaderboard />;
      case "tokens": return <PageTokens />;
      case "reports": return <PageReports />;
      case "settings": return <PageSettings />;
      

      default: return <PageOverview />;
    }
  }, [page]);

  return (

    <div className="app">
      <Nav active={page} onChange={setPage} />
      <main className="container">
        <div className="page-transition">{Page}</div>
      </main>
    </div>
  );
}

