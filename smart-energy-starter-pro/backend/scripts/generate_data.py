import pandas as pd
import numpy as np
import math
import random
import datetime as dt
import os

def generate_year_data(output_path):
    print("Generating synthetic data...")
    
    # Settings matching the current "pro" project logic but with more variety
    base_load = 110.0
    base_pv_peak = 220.0
    base_wind = 10.0
    
    start_date = dt.datetime(2025, 1, 1) # Future date to align with "Pro" theme
    hours = 365 * 24
    
    data = []
    
    for i in range(hours):
        t = start_date + dt.timedelta(hours=i)
        h = t.hour
        month = t.month
        day_of_week = t.weekday() # 0=Mon, 6=Sun
        
        # Seasonality factors
        is_summer = 4 <= month <= 9
        season_factor = 1.2 if is_summer else 0.8
        
        # 1. Load Profile
        # Day pattern: High 9-17, Evening peak 18-22
        hour_load_add = 0
        if 9 <= h <= 17: hour_load_add = 25
        elif 18 <= h <= 22: hour_load_add = 40
        else: hour_load_add = 0
        
        # Weekend lower load
        weekend_factor = 0.8 if day_of_week >= 5 else 1.0
        
        load_kw = (base_load + hour_load_add) * season_factor * weekend_factor
        # Add random noise
        load_kw += random.uniform(-10, 10)
        
        # 2. PV Profile (Solar)
        # Simple Gaussian curve shifted by hour
        # Peak around 13:00
        if 6 <= h <= 19:
            # spread=3.0
            pv_raw = base_pv_peak * math.exp(-((h-13)**2)/(2*3.0**2))
            # Cloud cover factor (random days are cloudy)
            # Simple randomness: 10% chance of cloudy day? 
            # Let's just do hourly noise for now to keep it simple but usable
            pv_kw = max(0.0, pv_raw * season_factor + random.uniform(-20, 20))
        else:
            pv_kw = 0.0
            
        # 3. Wind Profile
        # Windy mornings and nights
        wind_add = 5 if h in (6,7,20,21) else 0
        wind_kw = base_wind + wind_add + random.uniform(-5, 10)
        # Seasonal wind (higher in non-summer? arbitrary)
        wind_kw *= (1.5 if not is_summer else 0.8)
        
        data.append({
            "ts": t.isoformat() + "Z",
            "month": month,
            "day_of_week": day_of_week,
            "hour": h,
            "load_kw": round(max(0, load_kw), 2),
            "pv_kw": round(max(0, pv_kw), 2),
            "wind_kw": round(max(0, wind_kw), 2)
        })
        
    df = pd.DataFrame(data)
    
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"Data saved to {output_path} ({len(df)} rows)")

if __name__ == "__main__":
    generate_year_data(os.path.join("data", "history.csv"))
