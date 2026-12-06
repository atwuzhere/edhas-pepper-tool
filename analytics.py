import pandas as pd
import numpy as np

def calculate_spatial_arbitrage(df, freight_multiplier=1.0):
    results = []
    for _, row in df.iterrows():
        city = row["City"]
        price = row["Modal_Price_Kg"]
        freight = row["Freight_Quote_Kg"] * freight_multiplier
        
        cess_comm = price * 0.05
        transit_shrink = price * 0.02
        packaging = 2.50
        
        gross_deductions = cess_comm + transit_shrink
        effective_freight = freight
        
        net_margin = price - effective_freight - gross_deductions - packaging
        results.append({
            "City": city,
            "Variety_Grade": row["Variety_Grade"],
            "Modal_Price_Kg": price,
            "Arrivals_Tonnes": row["Arrivals_Tonnes"],
            "Effective_Freight": effective_freight,
            "Gross_Deductions": gross_deductions,
            "Packaging_Cost_Kg": packaging,
            "Net_Margin_Kg": net_margin
        })
    res_df = pd.DataFrame(results)
    blr_margin = res_df.loc[res_df["City"] == "Bangalore", "Net_Margin_Kg"].values
    blr_net = blr_margin[0] if len(blr_margin) > 0 else 0
    res_df["Spread_vs_Bangalore"] = res_df["Net_Margin_Kg"] - blr_net
    return res_df

def calculate_cold_storage_curve(current_price, max_days=14, rent_per_day=0.45, energy_per_day=0.15, handling_fee=1.20, daily_shrink_pct=1.1):
    data = []
    for day in range(1, max_days + 1):
        remaining_weight = 100.0 - (day * daily_shrink_pct)
        cum_rent = day * rent_per_day
        cum_energy = day * energy_per_day
        cum_storage_cost = cum_rent + cum_energy + handling_fee
        remaining_ratio = max(remaining_weight / 100.0, 0.1)
        required_price = (current_price + cum_storage_cost) / remaining_ratio
        data.append({
            "Hold_Days": day,
            "Remaining_Weight_Pct": max(remaining_weight, 0.0),
            "Cumulative_Storage_Cost_Kg": cum_storage_cost,
            "Required_Market_Price_Kg": required_price
        })
    return pd.DataFrame(data)

def add_forecasting_metrics(db_df):
    if db_df.empty or "Date" not in db_df.columns:
        return db_df
    df = db_df.sort_values(by=["City", "Date"]).copy()
    df["Date"] = pd.to_datetime(df["Date"])
    
    # Calculate 7-day moving average per city
    df["MA_7_Days"] = df.groupby("City")["Modal_Price_Kg"].transform(lambda x: x.rolling(window=7, min_periods=1).mean())
    
    # Volatility / Trend Flag
    df["Price_vs_MA7_%"] = ((df["Modal_Price_Kg"] - df["MA_7_Days"]) / df["MA_7_Days"]) * 100
    df["Trend_Signal"] = df["Price_vs_MA7_%"].apply(lambda x: "🔥 Bullish Spike" if x > 5 else ("⚠️ Bearish Dip" if x < -5 else "Stable"))
    return df
import requests

def fetch_live_mandi_prices(commodity="Capsicum"):
    url = f"https://mandi-api.onrender.com/v1/prices?commodity={commodity}"
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json().get("data", [])
        return data
    except Exception as e:
        return []
