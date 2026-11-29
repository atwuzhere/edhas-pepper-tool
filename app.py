import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import os

from analytics import (
    calculate_spatial_arbitrage,
    detect_volatility_anomalies,
    calculate_price_elasticity,
    calculate_cold_storage_curve
)

st.set_page_config(page_title="Edhas Farm Pricing & Storage Tool", layout="wide")

@st.cache_data
def load_data():
    if os.path.exists("synthetic_bell_pepper_data.csv"):
        return pd.read_csv("synthetic_bell_pepper_data.csv")
    else:
        return pd.DataFrame(columns=["Date", "City", "Variety_Grade", "Modal_Price_Kg", "Arrivals_Tonnes", "Freight_Quote_Kg"])

df = load_data()

route_params = pd.DataFrame([
    {"City": "Bangalore", "Mandi_Cess_Pct": 2.0, "Transit_Loss_Pct": 0.5, "Extra_Pack_Cost_Kg": 0.5},
    {"City": "Chennai", "Mandi_Cess_Pct": 3.5, "Transit_Loss_Pct": 1.5, "Extra_Pack_Cost_Kg": 1.2},
    {"City": "Hyderabad", "Mandi_Cess_Pct": 3.0, "Transit_Loss_Pct": 1.2, "Extra_Pack_Cost_Kg": 1.0},
    {"City": "Mumbai", "Mandi_Cess_Pct": 4.0, "Transit_Loss_Pct": 2.5, "Extra_Pack_Cost_Kg": 1.5},
    {"City": "Delhi", "Mandi_Cess_Pct": 5.0, "Transit_Loss_Pct": 4.0, "Extra_Pack_Cost_Kg": 2.0},
])

st.sidebar.header("🛠️ Packhouse Control Panel")
batch_size_kg = st.sidebar.number_input("Harvest Batch Size (kg)", min_value=100, max_value=20000, value=2000, step=500)
freight_mult = st.sidebar.slider("Freight Rate Multiplier", 0.8, 1.5, 1.0, 0.05)

st.sidebar.subheader("❄️ Cold Storage Parameters")
holding_days = st.sidebar.slider("Target Holding Days", 1, 10, 4, 1)
daily_rent = st.sidebar.number_input("Daily Cold-Room Rent (₹/kg/day)", 0.1, 2.0, 0.45, 0.05)
energy_cost = st.sidebar.number_input("Energy & Precooling Cost (₹/kg/day)", 0.0, 1.0, 0.15, 0.05)
in_out_cost = st.sidebar.number_input("In/Out Handling Fee (₹/kg)", 0.2, 3.0, 1.20, 0.10)
daily_loss_pct = st.sidebar.slider("Daily Dehydration / Grade Loss (%)", 0.2, 3.0, 1.1, 0.1)

st.title("🌶️ Edhas Farm: Bell Pepper Market Pricing & Cold Storage Tool")
st.markdown("Real-time spatial arbitrage, anomaly detection, and inventory holding optimization for the Bangalore packhouse team.")

latest_date = df["Date"].max()
df_today = df[df["Date"] == latest_date].copy()

arbitrage_results = calculate_spatial_arbitrage(df_today, route_params, freight_mult)
best_row = arbitrage_results.iloc[0]
best_city = best_row["City"]
best_net = best_row["Net_Margin_Kg"]
bl_net = arbitrage_results[arbitrage_results["City"] == "Bangalore"]["Net_Margin_Kg"].values[0]
spread_advantage = best_net - bl_net

df_anomalies = detect_volatility_anomalies(df)
bl_latest_anomaly = df_anomalies[(df_anomalies["City"] == "Bangalore") & (df_anomalies["Date"] == latest_date)]
bl_zscore = bl_latest_anomaly["Z_Score"].values[0] if not bl_latest_anomaly.empty else 0.0
bl_signal = bl_latest_anomaly["Market_Signal"].values[0] if not bl_latest_anomaly.empty else "Normal"

bl_price_today = df_today[df_today["City"] == "Bangalore"]["Modal_Price_Kg"].values[0]
storage_curve = calculate_cold_storage_curve(bl_price_today, in_out_cost, daily_rent, energy_cost, daily_loss_pct, max_days=10)
target_breakeven = storage_curve[storage_curve["Day"] == holding_days]["Breakeven_Price_Kg"].values[0]

st.markdown("---")
kpi1, kpi2, kpi3, kpi4 = st.columns(4)
kpi1.metric("Recommended Action", f"Ship to {best_city}" if best_city != "Bangalore" else "Sell Locally (BLR)", f"+₹{spread_advantage:.2f}/kg net" if best_city != "Bangalore" else "Baseline Local")
kpi2.metric("Potential Batch Profit", f"₹{best_net * batch_size_kg:,.0f}", f"Net Margin: ₹{best_net:.2f}/kg")
kpi3.metric("Bangalore Market Z-Score", f"{bl_zscore:+.2f}σ", bl_signal)
kpi4.metric(f"Hold {holding_days} Days Break-Even", f"₹{target_breakeven:.2f}/kg", f"Today: ₹{bl_price_today:.2f}/kg")
st.markdown("---")

tab1, tab2, tab3, tab4 = st.tabs(["🌐 Spatial Arbitrage", "❄️ Cold Storage Break-Even", "⚡ Volatility & Shocks", "📉 Price-Volume Elasticity"])

with tab1:
    st.subheader(f"Net Arbitrage Breakdown ({latest_date})")
    fig_arb = px.bar(
        arbitrage_results, x="City", y="Net_Margin_Kg",
        text="Net_Margin_Kg", color="Net_Margin_Kg",
        color_continuous_scale="Greens",
        labels={"Net_Margin_Kg": "Net Margin (₹/kg)", "City": "Target Mandi"}
    )
    fig_arb.update_traces(texttemplate='₹%{text:.2f}', textposition='outside')
    st.plotly_chart(fig_arb, use_container_width=True)
    st.dataframe(arbitrage_results[["City", "Modal_Price_Kg", "Effective_Freight", "Gross_Deductions", "Net_Margin_Kg", "Spread_vs_Bangalore"]], use_container_width=True)

with tab2:
    st.subheader("Cold Storage Holding Curve & Break-Even Analysis")
    fig_store = px.line(
        storage_curve, x="Day", y=["Breakeven_Price_Kg", "Cumulative_Cost_Kg"],
        markers=True, labels={"value": "₹ / kg", "Day": "Days in Cold Storage", "variable": "Metric"}
    )
    fig_store.add_hline(y=bl_price_today, line_dash="dash", line_color="orange", annotation_text=f"Today's Bangalore Price (₹{bl_price_today})")
    st.plotly_chart(fig_store, use_container_width=True)
    st.dataframe(storage_curve, use_container_width=True)

with tab3:
    st.subheader("Market Volatility & Anomaly Detection (14-Day Rolling Z-Scores)")
    selected_city_vol = st.selectbox("Select City for Z-Score Chart", df["City"].unique(), index=0)
    city_vol_df = df_anomalies[df_anomalies["City"] == selected_city_vol]
    fig_vol = px.line(city_vol_df, x="Date", y="Modal_Price_Kg", title=f"{selected_city_vol} Modal Prices with Rolling Mean")
    fig_vol.add_scatter(x=city_vol_df["Date"], y=city_vol_df["Rolling_Mean"], mode="lines", name="14d Rolling Mean", line=dict(dash="dash", color="gray"))
    st.plotly_chart(fig_vol, use_container_width=True)

with tab4:
    st.subheader("Price-Volume Elasticity Regression")
    selected_city_el = st.selectbox("Select City for Elasticity", df["City"].unique(), index=1)
    slope, r2, p_val = calculate_price_elasticity(df, selected_city_el)
    city_el_df = df[(df["City"] == selected_city_el) & (df["Arrivals_Tonnes"] > 0)]
    fig_el = px.scatter(city_el_df, x="Arrivals_Tonnes", y="Modal_Price_Kg", trendline="ols", title=f"{selected_city_el} Elasticity (Beta: {slope:.2f}, R²: {r2:.2f})")
    st.plotly_chart(fig_el, use_container_width=True)