import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error
import joblib
import os

def train():
    data_path = os.path.join("data", "history.csv")
    model_path = os.path.join("models", "forecast_model.pkl")
    
    if not os.path.exists(data_path):
        print("Data file not found. Run generate_data.py first.")
        return

    print("Loading data...")
    df = pd.read_csv(data_path)
    
    # Feature Engineering
    # We want to predict Load, PV, Wind based on time features
    # Inputs: Month, DayOfWeek, Hour
    X = df[["month", "day_of_week", "hour"]]
    
    # Targets: Multi-output regression
    y = df[["load_kw", "pv_kw", "wind_kw"]]
    
    # Split
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
    
    print("Training Random Forest Regressor...")
    model = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)
    model.fit(X_train, y_train)
    
    # Evaluate
    score = model.score(X_test, y_test)
    print(f"R^2 Score: {score:.4f}")
    
    preds = model.predict(X_test)
    mae = mean_absolute_error(y_test, preds)
    print(f"MAE (average across targets): {mae:.4f}")
    
    # Save
    os.makedirs(os.path.dirname(model_path), exist_ok=True)
    joblib.dump(model, model_path)
    print(f"Model saved to {model_path}")

if __name__ == "__main__":
    train()
