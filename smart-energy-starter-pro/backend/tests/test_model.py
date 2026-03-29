"""
Test script to verify the ML model can make predictions
"""
import os
import joblib
import pandas as pd
from datetime import datetime

MODEL_PATH = os.path.join("models", "forecast_model.pkl")

def test_model():
    if not os.path.exists(MODEL_PATH):
        print(f"❌ Model not found at {MODEL_PATH}")
        return False
    
    print(f"✅ Model file exists ({os.path.getsize(MODEL_PATH) / 1024 / 1024:.1f} MB)")
    
    try:
        model = joblib.load(MODEL_PATH)
        print("✅ Model loaded successfully")
    except Exception as e:
        print(f"❌ Failed to load model: {e}")
        return False
    
    # Test prediction
    try:
        now = datetime.utcnow()
        test_features = pd.DataFrame([{
            "month": now.month,
            "day_of_week": now.weekday(),
            "hour": now.hour
        }])
        
        prediction = model.predict(test_features)
        load, pv, wind = prediction[0]
        
        print(f"✅ Prediction successful:")
        print(f"   Load: {load:.1f} kW")
        print(f"   PV:   {pv:.1f} kW")
        print(f"   Wind: {wind:.1f} kW")
        
        # Sanity checks
        if load < 0 or pv < 0 or wind < 0:
            print("⚠️  Warning: Negative values detected")
        if pv > 0 and (now.hour < 6 or now.hour > 19):
            print("⚠️  Warning: PV generation at night")
            
        return True
    except Exception as e:
        print(f"❌ Prediction failed: {e}")
        return False

if __name__ == "__main__":
    print("=" * 50)
    print("ML Model Verification Test")
    print("=" * 50)
    success = test_model()
    print("=" * 50)
    if success:
        print("✅ All tests passed!")
    else:
        print("❌ Tests failed")
