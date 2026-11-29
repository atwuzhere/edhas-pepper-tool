import numpy as np
import pandas as pd
from scipy import stats

def calculate_spatial_arbitrage(df_today, route_params_df, freight_mult=1.0):
    merged = pd.merge(df_today, route_params_df, on="City", how="left")
    
    merged["Mandi_Cess_Pct"] = merged["Mandi_Cess_Pct"].fillna(3.0) / 100.0
    merged["Transit_Loss_Pct"] = merged["Transit_Loss_Pct"].fillna(2.0) / 100.0
    merged["Extra_Pack_Cost_Kg"] = merged["Extra_Pack_Cost_Kg"].fillna(1.0)
    
    merged["Effective_Freight"] = merged["Freight_Quote_Kg"] * freight_mult
    merged["Gross_Deductions"] = (
        merged["Modal_Price_Kg"] * (merged["Mandi_Cess_Pct"] + merged["Transit_Loss_Pct"])
    )
    merged["Net_Margin_Kg"] = (
        merged["Modal_Price_Kg"] - merged["Gross_Deductions"] - merged["Effective_Freight"] - merged["Extra_Pack_Cost_Kg"]
    )
    
    bl_row = merged[merged["City"] == "Bangalore"]
    bl_net = bl_row["Net_Margin_Kg"].values[0] if not bl_row.empty else 0.0
    
    merged["Spread_vs_Bangalore"] = merged["Net_Margin_Kg"] - bl_net
    return merged.sort_values(by="Net_Margin_Kg", ascending=False)

def detect_volatility_anomalies(df, window=14):
    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.sort_values(by=["City", "Date"])
    
    df["Rolling_Mean"] = df.groupby("City")["Modal_Price_Kg"].transform(lambda x: x.rolling(window, min_periods=3).mean())
    df["Rolling_Std"] = df.groupby("City")["Modal_Price_Kg"].transform(lambda x: x.rolling(window, min_periods=3).std())
    
    df["Z_Score"] = (df["Modal_Price_Kg"] - df["Rolling_Mean"]) / df["Rolling_Std"]
    df["Z_Score"] = df["Z_Score"].fillna(0.0)
    
    def tag_anomaly(z):
        if z > 1.5: return "Supply Spike (Ship)"
        elif z < -1.5: return "Market Glut (Avoid)"
        else: return "Normal"
        
    df["Market_Signal"] = df["Z_Score"].apply(tag_anomaly)
    return df

def calculate_price_elasticity(df, target_city):
    city_df = df[(df["City"] == target_city) & (df["Arrivals_Tonnes"] > 0) & (df["Modal_Price_Kg"] > 0)].dropna()
    if len(city_df) < 5:
        return -0.35, 0.0, 1.0
        
    log_p = np.log(city_df["Modal_Price_Kg"])
    log_q = np.log(city_df["Arrivals_Tonnes"])
    
    slope, intercept, r_value, p_value, std_err = stats.linregress(log_q, log_p)
    return float(slope), float(r_value ** 2), float(p_value)

def calculate_cold_storage_curve(current_price, in_out_cost, daily_rent, energy_cost, daily_loss_pct, max_days=10):
    days = list(range(1, max_days + 1))
    records = []
    
    for d in days:
        rem_weight = (1 - (daily_loss_pct / 100.0)) ** d
        cum_cost = in_out_cost + (d * (daily_rent + energy_cost))
        breakeven_price = (current_price + cum_cost) / rem_weight
        
        records.append({
            "Day": d,
            "Remaining_Weight_Pct": round(rem_weight * 100, 2),
            "Cumulative_Cost_Kg": round(cum_cost, 2),
            "Breakeven_Price_Kg": round(breakeven_price, 2)
        })
        
    return pd.DataFrame(records)