import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import os
from datetime import date

from analytics import (
    calculate_spatial_arbitrage,
    calculate_cold_storage_curve
)

st.set_page_config(page_title="Edhas Farm Pricing & Storage Tool", layout="wide")

# --- INITIALIZE SESSION STATE ---
if "db_df" not in st.session_state:
    if os.path.exists("synthetic_bell_pepper_data.csv"):
        st.session_state.db_df = pd.read_csv("synthetic_bell_pepper_data.csv")
    else:
        st.session_state.db_df = pd.DataFrame(
            columns=["Date", "City", "Variety_Grade", "Modal_Price_Kg", "Arrivals_Tonnes", "Freight_Quote_Kg"]
        )

if "today_df" not in st.session_state:
    st.session_state.today_df = pd.DataFrame([
        {"City": "Bangalore", "Variety_Grade": "Green_A", "Modal_Price_Kg": 35.0, "Arrivals_Tonnes": 60.0, "Freight_Quote_Kg": 0.50},
        {"City": "Chennai",   "Variety_Grade": "Green_A", "Modal_Price_Kg": 44.0, "Arrivals_Tonnes": 42.0, "Freight_Quote_Kg": 4.10},
        {"City": "Hyderabad", "Variety_Grade": "Green_A", "Modal_Price_Kg": 40.0, "Arrivals_Tonnes": 45.0, "Freight_Quote_Kg": 5.20},
        {"City": "Mumbai",    "Variety_Grade": "Green_A", "Modal_Price_Kg": 54.0, "Arrivals_Tonnes": 75.0, "Freight_Quote_Kg": 8.50},
        {"City": "Delhi",     "Variety_Grade": "Green_A", "Modal_Price_Kg": 60.0, "Arrivals_Tonnes": 100.0, "Freight_Quote_Kg": 12.20},
    ])

# --- SIDEBAR CONTROLS ---
st.sidebar.header("🛠️ Packhouse Control Panel")
input_date = st.sidebar.date_input("Active Pricing Date", value=date.today())
batch_kg = st.sidebar.number_input("Harvest Batch Size (kg)", min_value=100, max_value=50000, value=2000, step=100)

st.sidebar.divider()
st.sidebar.header("❄️ Cold Storage Parameters")
hold_days = st.sidebar.slider("Target Holding Days", min_value=1, max_value=14, value=4)
rent_per_day = st.sidebar.number_input("Daily Cold-Room Rent (₹/kg/day)", min_value=0.10, max_value=5.00, value=0.45, step=0.05)
energy_per_day = st.sidebar.number_input("Energy & Precooling Cost (₹/kg/day)", min_value=0.05, max_value=3.00, value=0.15, step=0.05)
handling_fee = st.sidebar.number_input("In/Out Handling Fee (₹/kg)", min_value=0.00, max_value=10.00, value=1.20, step=0.10)
shrink_pct = st.sidebar.slider("Daily Dehydration / Grade Loss (%)", min_value=0.2, max_value=3.0, value=1.1, step=0.1)

# --- CALCULATE LIVE RESULTS ---
active_df = st.session_state.today_df.copy()
active_df["Date"] = str(input_date)

arb_df = calculate_spatial_arbitrage(active_df)
arb_df["Total_Batch_Profit"] = arb_df["Net_Margin_Kg"] * batch_kg
arb_df = arb_df.sort_values(by="Net_Margin_Kg", ascending=False).reset_index(drop=True)

best_row = arb_df.iloc[0]
blr_row = arb_df[arb_df["City"] == "Bangalore"].iloc[0]

storage_df = calculate_cold_storage_curve(
    current_price=blr_row["Modal_Price_Kg"],
    max_days=14,
    rent_per_day=rent_per_day,
    energy_per_day=energy_per_day,
    handling_fee=handling_fee,
    daily_shrink_pct=shrink_pct
)
target_storage = storage_df[storage_df["Hold_Days"] == hold_days].iloc[0]

# --- HEADER ---
st.title("🌶️ Edhas Farm: Bell Pepper Market Pricing & Cold Storage Tool")
st.caption(f"Live Packhouse Decision Engine for **{input_date}** | Batch Size: **{batch_kg:,} kg**")

# --- TABS ---
tabs = st.tabs([
    "📊 Overall Decision",
    "✏️ Daily Price Input",
    "📍 Bangalore (Local)",
    "🚚 Chennai",
    "🚚 Hyderabad",
    "🚚 Mumbai",
    "🚚 Delhi",
    "❄️ Cold Storage",
    "🗄️ Historical Database"
])

# TAB 1: OVERALL DECISION
with tabs[0]:
    st.subheader(f"Today's Recommended Move ({input_date})")
    c1, c2, c3, c4 = st.columns(4)
    action_label = "Sell Locally (BLR)" if best_row["City"] == "Bangalore" else f"Ship to {best_row['City']}"
    c1.metric("Best Action Today", action_label, f"+₹{best_row['Spread_vs_Bangalore']:.2f}/kg vs BLR")
    c2.metric("Expected Batch Net Profit", f"₹{best_row['Total_Batch_Profit']:,.0f}", f"₹{best_row['Net_Margin_Kg']:.2f}/kg net")
    c3.metric("Bangalore Local Net", f"₹{blr_row['Total_Batch_Profit']:,.0f}", f"₹{blr_row['Net_Margin_Kg']:.2f}/kg net")
    c4.metric(f"Cold Storage ({hold_days}d Break-Even)", f"₹{target_storage['Required_Market_Price_Kg']:.2f}/kg", f"Today BLR: ₹{blr_row['Modal_Price_Kg']:.2f}/kg")

    st.divider()
    st.subheader("Net Profit Comparison Across All Destinations")
    fig = px.bar(
        arb_df, x="City", y="Total_Batch_Profit",
        text=arb_df["Total_Batch_Profit"].apply(lambda x: f"₹{x:,.0f}"),
        color="Net_Margin_Kg", color_continuous_scale="Greens"
    )
    fig.update_traces(textposition="outside")
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(arb_df[["City", "Modal_Price_Kg", "Effective_Freight", "Gross_Deductions", "Net_Margin_Kg", "Total_Batch_Profit", "Spread_vs_Bangalore"]], use_container_width=True, hide_index=True)

# TAB 2: DAILY PRICE INPUT
with tabs[1]:
    st.subheader("Enter Today's Mandi Prices & Freight Quotes")
    col_btn1, col_btn2, _ = st.columns([1.5, 1.5, 4])
    with col_btn1:
        if st.button("🎲 Load Dummy Scenario (BLR Wins)"):
            st.session_state.today_df = pd.DataFrame([
                {"City": "Bangalore", "Variety_Grade": "Green_A", "Modal_Price_Kg": 48.0, "Arrivals_Tonnes": 45.0, "Freight_Quote_Kg": 0.50},
                {"City": "Chennai",   "Variety_Grade": "Green_A", "Modal_Price_Kg": 44.0, "Arrivals_Tonnes": 55.0, "Freight_Quote_Kg": 4.20},
                {"City": "Hyderabad", "Variety_Grade": "Green_A", "Modal_Price_Kg": 42.0, "Arrivals_Tonnes": 50.0, "Freight_Quote_Kg": 5.20},
                {"City": "Mumbai",    "Variety_Grade": "Green_A", "Modal_Price_Kg": 49.0, "Arrivals_Tonnes": 85.0, "Freight_Quote_Kg": 8.60},
                {"City": "Delhi",     "Variety_Grade": "Green_A", "Modal_Price_Kg": 51.0, "Arrivals_Tonnes": 115.0, "Freight_Quote_Kg": 12.50},
            ])
            st.rerun()
    with col_btn2:
        if st.button("🎲 Load Dummy Scenario (Delhi Wins)"):
            st.session_state.today_df = pd.DataFrame([
                {"City": "Bangalore", "Variety_Grade": "Green_A", "Modal_Price_Kg": 31.0, "Arrivals_Tonnes": 70.0, "Freight_Quote_Kg": 0.50},
                {"City": "Chennai",   "Variety_Grade": "Green_A", "Modal_Price_Kg": 43.5, "Arrivals_Tonnes": 39.0, "Freight_Quote_Kg": 4.20},
                {"City": "Hyderabad", "Variety_Grade": "Green_A", "Modal_Price_Kg": 37.5, "Arrivals_Tonnes": 44.0, "Freight_Quote_Kg": 5.20},
                {"City": "Mumbai",    "Variety_Grade": "Green_A", "Modal_Price_Kg": 55.0, "Arrivals_Tonnes": 71.0, "Freight_Quote_Kg": 8.60},
                {"City": "Delhi",     "Variety_Grade": "Green_A", "Modal_Price_Kg": 61.0, "Arrivals_Tonnes": 98.0, "Freight_Quote_Kg": 12.50},
            ])
            st.rerun()

    edited_df = st.data_editor(
        st.session_state.today_df, num_rows="fixed", use_container_width=True, hide_index=True,
        column_config={
            "City": st.column_config.TextColumn("City", disabled=True),
            "Variety_Grade": st.column_config.SelectboxColumn("Grade", options=["Green_A", "Green_B", "Colored"]),
            "Modal_Price_Kg": st.column_config.NumberColumn("Mandi Price (₹/kg)", min_value=1.0, max_value=300.0, step=0.5, format="₹%.2f"),
            "Arrivals_Tonnes": st.column_config.NumberColumn("Arrivals (Tonnes)", min_value=0.0, max_value=1000.0, step=1.0),
            "Freight_Quote_Kg": st.column_config.NumberColumn("Freight (₹/kg)", min_value=0.0, max_value=50.0, step=0.1, format="₹%.2f"),
        }
    )
    if not edited_df.equals(st.session_state.today_df):
        st.session_state.today_df = edited_df
        st.rerun()

    st.divider()
    if st.button("💾 Save Today's Prices to Historical Database", type="primary"):
        new_records = edited_df.copy()
        new_records.insert(0, "Date", str(input_date))
        st.session_state.db_df = st.session_state.db_df[st.session_state.db_df["Date"] != str(input_date)]
        st.session_state.db_df = pd.concat([st.session_state.db_df, new_records], ignore_index=True)
        st.session_state.db_df.to_csv("synthetic_bell_pepper_data.csv", index=False)
        st.success(f"Saved {input_date} prices to database!")

# TABS 3 TO 7: INDIVIDUAL CITIES
city_list = ["Bangalore", "Chennai", "Hyderabad", "Mumbai", "Delhi"]
for idx, city_name in enumerate(city_list):
    with tabs[idx + 2]:
        city_data = arb_df[arb_df["City"] == city_name].iloc[0]
        gross_rev = city_data["Modal_Price_Kg"] * batch_kg
        total_freight = city_data["Effective_Freight"] * batch_kg
        total_deductions = city_data["Gross_Deductions"] * batch_kg
        total_pack = city_data["Packaging_Cost_Kg"] * batch_kg
        net_profit = city_data["Total_Batch_Profit"]

        st.subheader(f"{city_name} — Batch Profit & Cost Breakdown ({batch_kg:,} kg)")
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Gross Revenue", f"₹{gross_rev:,.0f}", f"₹{city_data['Modal_Price_Kg']:.2f}/kg")
        m2.metric("Total Costs & Losses", f"-₹{(total_freight + total_deductions + total_pack):,.0f}")
        m3.metric("Net Batch Profit", f"₹{net_profit:,.0f}", f"₹{city_data['Net_Margin_Kg']:.2f}/kg")
        m4.metric("vs. Bangalore", f"{city_data['Spread_vs_Bangalore']:+.2f}/kg")

        st.divider()
        breakdown_table = pd.DataFrame([
            {"Line Item": "Gross Mandi Sale Value", "Per Kg (₹)": city_data["Modal_Price_Kg"], "Total Batch (₹)": gross_rev},
            {"Line Item": "Freight & Transport", "Per Kg (₹)": -city_data["Effective_Freight"], "Total Batch (₹)": -total_freight},
            {"Line Item": "Mandi Cess, Commission & Shrink", "Per Kg (₹)": -city_data["Gross_Deductions"], "Total Batch (₹)": -total_deductions},
            {"Line Item": "Grading & Packaging", "Per Kg (₹)": -city_data["Packaging_Cost_Kg"], "Total Batch (₹)": -total_pack},
            {"Line Item": "NET TAKE-HOME PROFIT", "Per Kg (₹)": city_data["Net_Margin_Kg"], "Total Batch (₹)": net_profit},
        ])
        st.dataframe(breakdown_table, use_container_width=True, hide_index=True)

# TAB 8: COLD STORAGE
with tabs[7]:
    st.subheader(f"Cold Storage Holding Analysis ({hold_days} Days)")
    sellable_kg = batch_kg * (target_storage["Remaining_Weight_Pct"] / 100.0)
    total_storage_cost = target_storage["Cumulative_Storage_Cost_Kg"] * batch_kg
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Break-Even Price Needed", f"₹{target_storage['Required_Market_Price_Kg']:.2f}/kg")
    s2.metric("Sellable Weight", f"{sellable_kg:,.0f} kg")
    s3.metric("Storage Cost", f"₹{total_storage_cost:,.0f}")
    s4.metric("Net Value (Flat Price)", f"₹{(sellable_kg * blr_row['Modal_Price_Kg'] - total_storage_cost):,.0f}")

    st.divider()
    fig_store = px.line(storage_df, x="Hold_Days", y="Required_Market_Price_Kg", markers=True, title="Break-Even Price Required")
    fig_store.add_hline(y=blr_row["Modal_Price_Kg"], line_dash="dash", line_color="green", annotation_text="Today's BLR Price")
    st.plotly_chart(fig_store, use_container_width=True)
    st.dataframe(storage_df, use_container_width=True, hide_index=True)

# TAB 9: HISTORICAL DATABASE
with tabs[8]:
    st.subheader("Historical Price & Arrivals Database")
    selected_cities = st.multiselect("Filter by City", options=city_list, default=city_list)
    filtered_db = st.session_state.db_df[st.session_state.db_df["City"].isin(selected_cities)].sort_values(by=["Date", "City"], ascending=[False, True])
    st.dataframe(filtered_db, use_container_width=True, hide_index=True)
