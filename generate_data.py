import numpy as np
import pandas as pd

def generate_synthetic_mandi_data(days=90, seed=42):
    np.random.seed(seed)
    dates = pd.date_range(end=pd.Timestamp.today().normalize(), periods=days)
    
    cities = {
        "Bangalore": {"base_p": 32.0, "base_vol": 65.0, "freight": 0.5, "elasticity": -0.35},
        "Chennai":   {"base_p": 38.0, "base_vol": 45.0, "freight": 4.0, "elasticity": -0.40},
        "Hyderabad": {"base_p": 36.5, "base_vol": 40.0, "freight": 5.2, "elasticity": -0.38},
        "Mumbai":    {"base_p": 46.0, "base_vol": 80.0, "freight": 8.5, "elasticity": -0.30},
        "Delhi":     {"base_p": 52.0, "base_vol": 110.0, "freight": 12.0, "elasticity": -0.28},
    }
    
    south_shock = np.cumsum(np.random.normal(0, 0.04, days))
    north_shock = np.cumsum(np.random.normal(0, 0.05, days))
    
    records = []
    for i, d in enumerate(dates):
        seasonal = 1 + 0.15 * np.sin(2 * np.pi * i / 60)
        for city, cfg in cities.items():
            shock = south_shock[i] if city in ["Bangalore", "Chennai", "Hyderabad"] else north_shock[i]
            
            vol_noise = np.random.lognormal(0, 0.18)
            arrivals = round(cfg["base_vol"] * vol_noise * (1 - 0.3 * shock), 1)
            
            vol_ratio = arrivals / cfg["base_vol"]
            price = cfg["base_p"] * seasonal * (vol_ratio ** cfg["elasticity"]) * np.exp(shock)
            price = round(max(12.0, price + np.random.normal(0, 1.2)), 2)
            
            freight = round(cfg["freight"] * np.random.uniform(0.95, 1.10), 2)
            
            records.append({
                "Date": d.strftime("%Y-%m-%d"),
                "City": city,
                "Variety_Grade": "Green_A",
                "Modal_Price_Kg": price,
                "Arrivals_Tonnes": arrivals,
                "Freight_Quote_Kg": freight
            })
            
    return pd.DataFrame(records)

if __name__ == "__main__":
    df = generate_synthetic_mandi_data(90)
    df.to_csv("synthetic_bell_pepper_data.csv", index=False)
    print("Generated 90 days of mandi data:", df.shape)