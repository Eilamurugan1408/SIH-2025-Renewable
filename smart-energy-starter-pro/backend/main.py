from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Dict, Optional
import sqlite3, os, datetime as dt, math, random, json, csv, io

try:
    import joblib
    import pandas as pd
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False
    print("ML modules not found (joblib, pandas). Falling back to mock forecasting.")

MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "forecast_model.pkl")
FORECAST_MODEL = None

def load_ml_model():
    global FORECAST_MODEL
    if ML_AVAILABLE and os.path.exists(MODEL_PATH):
        try:
            FORECAST_MODEL = joblib.load(MODEL_PATH)
            print(f"ML Model loaded from {MODEL_PATH}")
        except Exception as e:
            print(f"Error loading ML model: {e}")



DB_PATH = os.path.join(os.path.dirname(__file__), "app.db")
app = FastAPI(title="Smart Energy Orchestrator API (Pro)", version="0.4.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def now_iso(): return dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"

def init_db():
    con = sqlite3.connect(DB_PATH); cur = con.cursor()

    # --- core tables (unchanged) ---
    cur.execute("CREATE TABLE IF NOT EXISTS timeseries_power (ts TEXT, device_id INT, metric TEXT, value REAL, PRIMARY KEY(ts,device_id,metric))")
    cur.execute("CREATE TABLE IF NOT EXISTS recommendation (id INTEGER PRIMARY KEY AUTOINCREMENT, campus_id INT, window_start TEXT, window_end TEXT, action TEXT, target TEXT, rationale TEXT, expected_saving_inr REAL, expected_co2_kg REAL, status TEXT DEFAULT 'open')")
    cur.execute("CREATE TABLE IF NOT EXISTS alert (id INTEGER PRIMARY KEY AUTOINCREMENT, campus_id INT, ts TEXT, severity TEXT, code TEXT, message TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS forecast (ts TEXT, campus_id INT, series TEXT, horizon_minutes INT, value REAL, PRIMARY KEY(ts,campus_id,series,horizon_minutes))")
    cur.execute("CREATE TABLE IF NOT EXISTS campus (id INTEGER PRIMARY KEY, name TEXT, tokens REAL DEFAULT 0, score REAL DEFAULT 0)")
    cur.execute("CREATE TABLE IF NOT EXISTS token_ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, campus_from INT, campus_to INT, kwh REAL, price_inr_per_kwh REAL)")
    cur.execute("CREATE TABLE IF NOT EXISTS carbon_credits (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, campus_id INT, kg_co2 REAL, note TEXT)")
    cur.execute("CREATE TABLE IF NOT EXISTS device (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, type TEXT, driver TEXT, address TEXT, meta TEXT)")

    # --- settings + policy knobs ---
    cur.execute("""
      CREATE TABLE IF NOT EXISTS settings (
        id INTEGER PRIMARY KEY CHECK (id=1),
        battery_reserve_floor INT DEFAULT 20,
        grid_peak_cap_kw REAL DEFAULT 120,
        warn_color TEXT DEFAULT 'YELLOW',

        -- NEW policy fields
        plant_capacity_mw REAL DEFAULT 10.0,
        battery_power_mw REAL DEFAULT 1.0,
        battery_energy_mwh REAL DEFAULT 2.0,
        tod_solar_rate_inr REAL DEFAULT 6.0,
        tod_normal_rate_inr REAL DEFAULT 8.0,
        tod_peak_rate_inr REAL DEFAULT 9.6,
        tod_solar_start_h INT DEFAULT 9,
        tod_solar_end_h INT DEFAULT 17,
        tod_peak_start_h INT DEFAULT 18,
        tod_peak_end_h INT DEFAULT 22,
        wheeling_monthly_inr REAL DEFAULT 50000.0,
        wheeling_discount_pct REAL DEFAULT 75.0,
        banking_loss_pct REAL DEFAULT 8.0
      )
    """)

    # ensure columns exist for older DBs
    def ensure(col, ddl_type, default=None):
        cols = {r[1] for r in cur.execute("PRAGMA table_info(settings)").fetchall()}
        if col not in cols:
            cur.execute(f"ALTER TABLE settings ADD COLUMN {col} {ddl_type}")
            if default is not None:
                cur.execute(f"UPDATE settings SET {col}=?", (default,))

    ensure("plant_capacity_mw", "REAL", 10.0)
    ensure("battery_power_mw", "REAL", 1.0)
    ensure("battery_energy_mwh", "REAL", 2.0)
    ensure("tod_solar_rate_inr", "REAL", 6.0)
    ensure("tod_normal_rate_inr", "REAL", 8.0)
    ensure("tod_peak_rate_inr", "REAL", 9.6)
    ensure("tod_solar_start_h", "INT", 9)
    ensure("tod_solar_end_h", "INT", 17)
    ensure("tod_peak_start_h", "INT", 18)
    ensure("tod_peak_end_h", "INT", 22)
    ensure("wheeling_monthly_inr", "REAL", 50000.0)
    ensure("wheeling_discount_pct", "REAL", 75.0)
    ensure("banking_loss_pct", "REAL", 8.0)

    if cur.execute("SELECT COUNT(1) FROM campus").fetchone()[0]==0:
        cur.executemany("INSERT INTO campus(id,name,tokens,score) VALUES (?,?,?,?)", [(1,'Campus A',100,72),(2,'Campus B',40,65.5),(3,'Campus C',20,60.2)])

    if cur.execute("SELECT COUNT(1) FROM settings").fetchone()[0]==0:
        cur.execute("""INSERT INTO settings(
            id,battery_reserve_floor,grid_peak_cap_kw,warn_color,
            plant_capacity_mw,battery_power_mw,battery_energy_mwh,
            tod_solar_rate_inr,tod_normal_rate_inr,tod_peak_rate_inr,
            tod_solar_start_h,tod_solar_end_h,tod_peak_start_h,tod_peak_end_h,
            wheeling_monthly_inr,wheeling_discount_pct,banking_loss_pct
        ) VALUES (1,20,120,'YELLOW',10.0,1.0,2.0,6.0,8.0,9.6,9,17,18,22,50000.0,75.0,8.0)""")

    con.commit(); con.close()

init_db()
load_ml_model()

# ---------- Models ----------
class TelemetryIn(BaseModel):
    device_id:int; timestamp:str; metrics:Dict[str,float]

class TokenTradeIn(BaseModel):
    campus_from:int; campus_to:int; kwh:float; price_inr_per_kwh:float

class DeviceIn(BaseModel):
    name:str; type:str; driver:str='mock'; address:str=''; meta:Optional[str]=None

class SettingsIn(BaseModel):
    battery_reserve_floor:int
    grid_peak_cap_kw:float
    warn_color:str
    plant_capacity_mw: float
    battery_power_mw: float
    battery_energy_mwh: float
    tod_solar_rate_inr: float
    tod_normal_rate_inr: float
    tod_peak_rate_inr: float
    tod_solar_start_h: int
    tod_solar_end_h: int
    tod_peak_start_h: int
    tod_peak_end_h: int
    wheeling_monthly_inr: float
    wheeling_discount_pct: float
    banking_loss_pct: float


class ScheduleFromRecIn(BaseModel):
    recommendation_id:int
    device_id:int
    command:str
    params:Dict[str, float]

class DispatchIn(BaseModel):
    action_id:int

def _get_settings():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    row=con.execute("SELECT * FROM settings WHERE id=1").fetchone()
    con.close()
    return dict(row)

def _policy_summary():
    s=_get_settings()
    bess_req_power_mw = max(0.05 * s["plant_capacity_mw"], 0.0)
    bess_req_energy_mwh = max(0.05 * s["plant_capacity_mw"] * 2.0, 0.0)  # 5% for 2 hours
    return {
        "bess_requirement": {
            "rule": "≥5% of plant capacity, ≥2 hours storage (projects >5 MW)",
            "required_power_mw": round(bess_req_power_mw,3),
            "required_energy_mwh": round(bess_req_energy_mwh,3),
            "sources": [
                "Mercom India, Sep 26, 2025",
                "RERC GEOA 2025 explainer",
            ]
        },
        "tod": {
            "solar_hours": [s["tod_solar_start_h"], s["tod_solar_end_h"]],
            "peak_hours": [s["tod_peak_start_h"], s["tod_peak_end_h"]],
            "rates_inr_per_kwh": {
                "solar": s["tod_solar_rate_inr"],
                "normal": s["tod_normal_rate_inr"],
                "peak": s["tod_peak_rate_inr"],
            }
        },
        "wheeling_transmission": {
            "base_monthly_inr": s["wheeling_monthly_inr"],
            "discount_pct_with_bess": s["wheeling_discount_pct"]
        },
        "banking": {
            "annual_loss_pct": s["banking_loss_pct"]
        }
    }

@app.get("/api/policies")
def api_policies():
    return {"items":[_policy_summary()]}

@app.get("/api/policy/compliance")
def api_policy_compliance():
    s=_get_settings()
    req=_policy_summary()["bess_requirement"]
    ok_power = s["battery_power_mw"] >= req["required_power_mw"]
    ok_energy = s["battery_energy_mwh"] >= req["required_energy_mwh"]
    is_compliant = bool(ok_power and ok_energy and s["plant_capacity_mw"]>5.0)
    gap = {
        "power_mw_shortfall": round(max(0.0, req["required_power_mw"]-s["battery_power_mw"]),3),
        "energy_mwh_shortfall": round(max(0.0, req["required_energy_mwh"]-s["battery_energy_mwh"]),3)
    }
    return {"bess_requirement": req, "is_compliant": is_compliant, "gap": gap}

# ---------- Helpers ----------
def _date(s:Optional[str], default:Optional[dt.date]=None)->dt.date:
    if not s: return default or dt.date.today()
    return dt.datetime.strptime(s, "%Y-%m-%d").date()

def _csv(headers, rows, filename)->Response:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    data = buf.getvalue().encode("utf-8")
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

# ---------- Overview & Analytics ----------
@app.get('/api/overview')
def overview():
    return {'status':'yellow','kpis':{'grid_kw':142.5,'pv_kw':180.2,'wind_kw':12.3,'battery_soc_pct':62.0,'cost_today_inr':3180.0,'co2_avoided_kg':86.4,'renewable_self_cons_pct':68.0},'updated_at':now_iso()}

@app.get('/api/recommendations')
def recs():
    # settings + policy
    s=_get_settings()
    pol=_policy_summary()
    # fetch 24h forecast
    f = forecasts()["items"]

    # Identify solar window and peak window
    solar_start, solar_end = pol["tod"]["solar_hours"]
    peak_start, peak_end   = pol["tod"]["peak_hours"]
    r_solar = pol["tod"]["rates_inr_per_kwh"]["solar"]
    r_normal= pol["tod"]["rates_inr_per_kwh"]["normal"]
    r_peak  = pol["tod"]["rates_inr_per_kwh"]["peak"]

    # Simple surplus test: PV+Wind - Load
    surplus_hours = []
    peak_hours = []
    for row in f:
        hh = int(row["ts"][11:13])
        surplus_kw = (row["pv_kw"] + row["wind_kw"]) - row["load_kw"]
        if solar_start <= hh < solar_end and surplus_kw > 10:  # tune threshold
            surplus_hours.append(row)
        if peak_start <= hh < peak_end:
            peak_hours.append(row)

    items=[]
    # 1) Charge window in solar surplus
    if surplus_hours:
        ws = surplus_hours[0]["ts"]; we = surplus_hours[-1]["ts"]
        # estimate: charge up to battery_power over the window
        hours = max(1, len(surplus_hours))
        charge_kwh = min(s["battery_energy_mwh"]*1000, s["battery_power_mw"]*1000 * hours)
        # ToD saving vs normal
        expected_saving = (r_normal - r_solar) * charge_kwh
        items.append({
            "id": 1001, "campus_id":1,
            "window_start": ws, "window_end": we,
            "action":"charge", "target":"battery",
            "rationale": f"Solar-hour surplus expected; charge battery to shift energy to peak window",
            "expected_saving_inr": round(expected_saving,0),
            "expected_co2_kg": round(charge_kwh*0.82,1),  # grid factor demo
            "status":"open"
        })

    # 2) Discharge window in evening peak
    if peak_hours:
        ws = peak_hours[0]["ts"]; we = peak_hours[-1]["ts"]
        hours = max(1, len(peak_hours))
        discharge_kwh = min(s["battery_energy_mwh"]*1000, s["battery_power_mw"]*1000 * hours)
        expected_saving = (r_peak - r_normal) * discharge_kwh
        items.append({
            "id": 1002, "campus_id":1,
            "window_start": ws, "window_end": we,
            "action":"discharge", "target":"battery",
            "rationale": "Peak tariff hours; discharge battery to clip grid draw",
            "expected_saving_inr": round(expected_saving,0),
            "expected_co2_kg": round(discharge_kwh*0.82,1),
            "status":"open"
        })

    # 3) BESS compliance remediation if non-compliant
    comp = api_policy_compliance()
    if not comp["is_compliant"] and s["plant_capacity_mw"]>5.0:
        gapP = comp["gap"]["power_mw_shortfall"]
        gapE = comp["gap"]["energy_mwh_shortfall"]
        # wheeling discount loss if no BESS
        waived = s["wheeling_monthly_inr"] * (s["wheeling_discount_pct"]/100.0)
        items.append({
            "id": 1003, "campus_id":1,
            "window_start": f[0]["ts"], "window_end": f[-1]["ts"],
            "action":"upgrade_bess", "target":"battery",
            "rationale": f"Add ~{gapP:.2f} MW / {gapE:.2f} MWh to meet 5%×2h BESS mandate; enables ~₹{waived:.0f}/month wheeling relief",
            "expected_saving_inr": round(waived,0),
            "expected_co2_kg": 0.0,
            "status":"open"
        })

    # 4) Optional load-shift rec in mid-day if still surplus after charging
    if surplus_hours:
        items.append({
            "id": 1004, "campus_id":1,
            "window_start": surplus_hours[0]["ts"], "window_end": surplus_hours[-1]["ts"],
            "action":"shift_load", "target":"HVAC/Non-critical",
            "rationale":"Run chillers/labs during solar hours to raise self-consumption",
            "expected_saving_inr": 800.0, "expected_co2_kg": 10.0, "status":"open"
        })

    return {"items": items}

@app.get('/api/alerts')
def alerts():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row; cur=con.cursor()
    rows=cur.execute("SELECT * FROM alert ORDER BY ts DESC").fetchall()
    if not rows:
        cur.execute("INSERT INTO alert(campus_id,ts,severity,code,message) VALUES (1,?,'warning','GRID_PEAK','Grid draw above threshold for 10 min')",(now_iso(),)); con.commit()
        rows=cur.execute("SELECT * FROM alert ORDER BY ts DESC").fetchall()
    items=[dict(r) for r in rows]; con.close(); return {'items':items}

@app.post('/api/ingest/telemetry')
def ingest(body:TelemetryIn):
    con=sqlite3.connect(DB_PATH); cur=con.cursor()
    for k,v in body.metrics.items():
        cur.execute("INSERT OR REPLACE INTO timeseries_power(ts,device_id,metric,value) VALUES (?,?,?,?)",(body.timestamp,body.device_id,k,float(v)))
    con.commit(); con.close(); return {'ok':True}

@app.get('/api/forecasts')
def forecasts():
    items=[]; now=dt.datetime.utcnow().replace(minute=0,second=0,microsecond=0)
    
    # ML Prediction Path
    if FORECAST_MODEL:
        # Generate features for next 24h
        future_dates = [now + dt.timedelta(hours=i) for i in range(24)]
        features = []
        for t in future_dates:
            features.append({
                "month": t.month,
                "day_of_week": t.weekday(),
                "hour": t.hour
            })
        
        try:
            X_pred = pd.DataFrame(features)
            # Predict
            predictions = FORECAST_MODEL.predict(X_pred)
            # predictions is (24, 3) array: [load, pv, wind]
            
            for i, t in enumerate(future_dates):
                row = predictions[i]
                items.append({
                    'ts': t.isoformat() + "Z",
                    'load_kw': round(max(0, row[0]), 1),
                    'pv_kw': round(max(0, row[1]), 1),
                    'wind_kw': round(max(0, row[2]), 1),
                    'source': 'ml'
                })
            return {'items': items}
        except Exception as e:
            print(f"Prediction error: {e}. Falling back to mock.")
            # Fall through to mock

    # Mock Path (Fallback)
    for i in range(24):
        t=now+dt.timedelta(hours=i); h=t.hour
        pv=max(0.0, 220*math.exp(-((h-13)**2)/(2*3.0**2)) - random.uniform(0,10))
        wind=10 + (5 if h in (6,7,20,21) else 0) + random.uniform(-2,2)
        load=110 + (25 if 9<=h<=17 else 40) + random.uniform(-5,5)
        items.append({'ts':t.isoformat()+'Z','load_kw':round(load,1),'pv_kw':round(pv,1),'wind_kw':round(wind,1), 'source': 'mock'})
    return {'items':items}

# ---------- Leaderboard & Tokens ----------
@app.get('/api/leaderboard')
def leaderboard():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    rows=con.execute("SELECT id,name,tokens,score FROM campus ORDER BY score DESC").fetchall()
    items=[dict(r) for r in rows]; con.close(); return {'items':items}

@app.get('/api/tokens/ledger')
def ledger():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    rows=con.execute("SELECT * FROM token_ledger ORDER BY ts DESC LIMIT 50").fetchall()
    items=[dict(r) for r in rows]; con.close(); return {'items':items}

@app.post('/api/tokens/trade')
def trade(p:TokenTradeIn):
    if p.kwh<=0 or p.price_inr_per_kwh<=0: raise HTTPException(400,"kWh and price must be positive")
    con=sqlite3.connect(DB_PATH); cur=con.cursor()
    cur.execute("UPDATE campus SET tokens=tokens-? WHERE id=?", (p.kwh, p.campus_from))
    cur.execute("UPDATE campus SET tokens=tokens+? WHERE id=?", (p.kwh, p.campus_to))
    cur.execute("INSERT INTO token_ledger(ts,campus_from,campus_to,kwh,price_inr_per_kwh) VALUES (?,?,?,?,?)",
                (now_iso(), p.campus_from, p.campus_to, p.kwh, p.price_inr_per_kwh))
    cur.execute("UPDATE campus SET score=score+? WHERE id=?", (min(5.0, p.kwh*0.02), p.campus_from))
    con.commit(); con.close(); return {'ok':True}

# ---------- Devices & Settings ----------
@app.get("/api/devices")
def get_devices():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    rows=con.execute("SELECT * FROM device ORDER BY id").fetchall()
    con.close(); return {"items":[dict(r) for r in rows]}

@app.post("/api/devices")
def add_device(d:DeviceIn):
    con=sqlite3.connect(DB_PATH); cur=con.cursor()
    cur.execute("INSERT INTO device(name,type,driver,address,meta) VALUES (?,?,?,?,?)",(d.name,d.type,d.driver,d.address,d.meta))
    con.commit(); con.close(); return {"ok":True}

@app.get("/api/settings")
def get_settings():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    row=con.execute("SELECT * FROM settings WHERE id=1").fetchone()
    con.close(); return {"item":dict(row)}

@app.put("/api/settings")
def put_settings(s:SettingsIn):
    con=sqlite3.connect(DB_PATH); cur=con.cursor()
    cur.execute("""UPDATE settings SET
        battery_reserve_floor=?, grid_peak_cap_kw=?, warn_color=?,
        plant_capacity_mw=?, battery_power_mw=?, battery_energy_mwh=?,
        tod_solar_rate_inr=?, tod_normal_rate_inr=?, tod_peak_rate_inr=?,
        tod_solar_start_h=?, tod_solar_end_h=?, tod_peak_start_h=?, tod_peak_end_h=?,
        wheeling_monthly_inr=?, wheeling_discount_pct=?, banking_loss_pct=?
        WHERE id=1""",
        (s.battery_reserve_floor, s.grid_peak_cap_kw, s.warn_color,
         s.plant_capacity_mw, s.battery_power_mw, s.battery_energy_mwh,
         s.tod_solar_rate_inr, s.tod_normal_rate_inr, s.tod_peak_rate_inr,
         s.tod_solar_start_h, s.tod_solar_end_h, s.tod_peak_start_h, s.tod_peak_end_h,
         s.wheeling_monthly_inr, s.wheeling_discount_pct, s.banking_loss_pct))
    con.commit(); con.close()
    return {"ok":True}


# ---------- Scheduling & Actuation ----------
def _mock_driver_send(driver:str, address:str, command:str, params:Dict[str,float])->[bool,str]: # type: ignore
    ok = random.random() > 0.03
    msg = f"{'OK' if ok else 'ERR'}: {command} -> {address} {params}"
    return ok, msg

@app.get("/api/actions")
def list_actions(status:Optional[str]=None):
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    if status:
        rows=con.execute("SELECT * FROM action WHERE status=? ORDER BY created_ts DESC",(status,)).fetchall()
    else:
        rows=con.execute("SELECT * FROM action ORDER BY created_ts DESC").fetchall()
    con.close(); return {"items":[dict(r) for r in rows]}

@app.post("/api/actions/schedule_from_recs")
def schedule_from_rec(body:ScheduleFromRecIn):
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row; cur=con.cursor()
    rec = cur.execute("SELECT * FROM recommendation WHERE id=?", (body.recommendation_id,)).fetchone()
    if not rec: 
        con.close(); raise HTTPException(404,"Recommendation not found")
    created = now_iso()
    cur.execute("""INSERT INTO action(created_ts,campus_id,device_id,command,params,window_start,window_end,source,source_id,status,last_update_ts,message)
                   VALUES (?,?,?,?,?,?,?,?,?,'scheduled',?,?)""",
                (created, rec["campus_id"], body.device_id, body.command, json.dumps(body.params),
                 rec["window_start"], rec["window_end"], "recommendation", rec["id"], created, "scheduled from recommendation"))
    cur.execute("UPDATE recommendation SET status='scheduled' WHERE id=?", (rec["id"],))
    con.commit(); con.close()
    return {"ok":True}

@app.post("/api/actions/dispatch")
def dispatch(d:DispatchIn):
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row; cur=con.cursor()
    act = cur.execute("SELECT * FROM action WHERE id=?", (d.action_id,)).fetchone()
    if not act:
        con.close(); raise HTTPException(404,"Action not found")
    dev = cur.execute("SELECT * FROM device WHERE id=?", (act["device_id"],)).fetchone()
    if not dev:
        con.close(); raise HTTPException(400,"Device missing")

    params = {}
    try:
        params = json.loads(act["params"] or "{}")
    except Exception:
        pass

    ok,msg = _mock_driver_send(dev["driver"], dev["address"], act["command"], params)
    status = "ack" if ok else "failed"
    cur.execute("UPDATE action SET status=?, last_update_ts=?, message=? WHERE id=?",(status, now_iso(), msg, d.action_id))
    con.commit(); con.close()
    return {"ok":ok, "message":msg}

# ---------- NEW: Historical Analytics (daily aggregates) ----------
def _demo_daily(seed_date:dt.date)->Dict[str,float]:
    """Deterministic pseudo-history for demo; replace with real SQL aggregation from timeseries_power."""
    # Make PV strong in clear days, lower on some; Wind moderate; Load steady with weekday bumps
    rnd = random.Random(int(seed_date.strftime("%Y%m%d")))
    pv = max(80, 240 + rnd.uniform(-60, 40))        # kWh
    wind = max(30, 90 + rnd.uniform(-20, 25))       # kWh
    load = max(260, 420 + rnd.uniform(-40, 60))     # kWh
    self = min(100.0, (pv + wind) / max(load,1) * 100.0)
    grid = max(0.0, load - (pv + wind))
    co2 = grid * 0.82                                # kg CO2/kWh (grid factor demo)
    cost = grid * 8.5                                # ₹ per kWh (demo tariff)
    return {
        "pv_kwh": round(pv,1),
        "wind_kwh": round(wind,1),
        "load_kwh": round(load,1),
        "grid_import_kwh": round(grid,1),
        "self_consumption_pct": round(self,1),
        "co2_kg": round(co2,1),
        "cost_inr": round(cost,0)
    }

@app.get("/api/analytics/daily")
def analytics_daily(
    date_from: Optional[str] = Query(None, description="YYYY-MM-DD"),
    date_to: Optional[str] = Query(None, description="YYYY-MM-DD"),
):
    end = _date(date_to, dt.date.today())
    start = _date(date_from, end - dt.timedelta(days=29))
    days = (end - start).days + 1
    items = []
    for i in range(days):
        d = start + dt.timedelta(days=i)
        row = {"date": d.isoformat()}
        row.update(_demo_daily(d))
        items.append(row)
    return {"items": items, "date_from": start.isoformat(), "date_to": end.isoformat()}

# ---------- NEW: Reporting Exports (CSV) ----------
@app.get("/api/export/daily.csv")
def export_daily_csv(date_from: Optional[str] = None, date_to: Optional[str] = None):
    end = _date(date_to, dt.date.today())
    start = _date(date_from, end - dt.timedelta(days=29))
    rows = []
    d = start
    while d <= end:
        m = _demo_daily(d)
        rows.append([d.isoformat(), m["load_kwh"], m["pv_kwh"], m["wind_kwh"], m["grid_import_kwh"], m["self_consumption_pct"], m["co2_kg"], m["cost_inr"]])
        d += dt.timedelta(days=1)
    headers = ["date","load_kwh","pv_kwh","wind_kwh","grid_import_kwh","self_consumption_pct","co2_kg","cost_inr"]
    return _csv(headers, rows, f"daily_summary_{start}_{end}.csv")

@app.get("/api/export/recommendations.csv")
def export_recs_csv():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    rows=con.execute("SELECT id,campus_id,window_start,window_end,action,target,rationale,expected_saving_inr,expected_co2_kg,status FROM recommendation ORDER BY window_start").fetchall()
    data=[[r["id"],r["campus_id"],r["window_start"],r["window_end"],r["action"],r["target"],r["rationale"],r["expected_saving_inr"],r["expected_co2_kg"],r["status"]] for r in rows]
    con.close()
    headers=["id","campus_id","window_start","window_end","action","target","rationale","expected_saving_inr","expected_co2_kg","status"]
    return _csv(headers, data, "recommendations.csv")

@app.get("/api/export/alerts.csv")
def export_alerts_csv():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    rows=con.execute("SELECT id,campus_id,ts,severity,code,message FROM alert ORDER BY ts DESC").fetchall()
    data=[[r["id"],r["campus_id"],r["ts"],r["severity"],r["code"],r["message"]] for r in rows]
    con.close()
    headers=["id","campus_id","ts","severity","code","message"]
    return _csv(headers, data, "alerts.csv")

@app.get("/api/export/actions.csv")
def export_actions_csv():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    rows=con.execute("SELECT id,created_ts,campus_id,device_id,command,params,window_start,window_end,source,source_id,status,last_update_ts,message FROM action ORDER BY created_ts DESC").fetchall()
    data=[[r["id"],r["created_ts"],r["campus_id"],r["device_id"],r["command"],r["params"],r["window_start"],r["window_end"],r["source"],r["source_id"],r["status"],r["last_update_ts"],r["message"]] for r in rows]
    con.close()
    headers=["id","created_ts","campus_id","device_id","command","params","window_start","window_end","source","source_id","status","last_update_ts","message"]
    return _csv(headers, data, "actions.csv")

@app.get("/api/export/token_ledger.csv")
def export_ledger_csv():
    con=sqlite3.connect(DB_PATH); con.row_factory=sqlite3.Row
    rows=con.execute("SELECT id,ts,campus_from,campus_to,kwh,price_inr_per_kwh FROM token_ledger ORDER BY ts DESC").fetchall()
    data=[[r["id"],r["ts"],r["campus_from"],r["campus_to"],r["kwh"],r["price_inr_per_kwh"]] for r in rows]
    con.close()
    headers=["id","ts","campus_from","campus_to","kwh","price_inr_per_kwh"]
    return _csv(headers, data, "token_ledger.csv")
