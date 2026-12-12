import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import os
from datetime import date

from analytics import (
    calculate_spatial_arbitrage,
    calculate_cold_storage_curve,
    add_forecasting_metrics,
    fetch_live_mandi_prices,
    fetch_historical_mandi_data,
    MARKET_TO_CITY,
    DEFAULT_FREIGHT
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
    if not st.session_state.db_df.empty:
        latest_db_date = st.session_state.db_df["Date"].max()
        latest_slice = st.session_state.db_df[st.session_state.db_df["Date"] == latest_db_date].copy()
        if len(latest_slice) >= 1:
            base_cities = ["Bangalore", "Chennai", "Hyderabad", "Mumbai", "Delhi"]
            rows = []
            for c in base_cities:
                match = latest_slice[latest_slice["City"] == c]
                if not match.empty:
                    rows.append(match.iloc[0].to_dict())
                else:
                    rows.append({
                        "City": c, "Variety_Grade": "Green_A", "Modal_Price_Kg": 40.0,
                        "Arrivals_Tonnes": 50.0, "Freight_Quote_Kg": DEFAULT_FREIGHT.get(c, 5.0)
                    })
            st.session_state.today_df = pd.DataFrame(rows)
    
    if "today_df" not in st.session_state:
        st.session_state.today_df = pd.DataFrame([
            {"City": "Bangalore", "Variety_Grade": "Green_A", "Modal_Price_Kg": 35.0, "Arrivals_Tonnes": 60.0, "Freight_Quote_Kg": 0.50},
            {"City": "Chennai",   "Variety_Grade": "Green_A", "Modal_Price_Kg": 44.0, "Arrivals_Tonnes": 42.0, "Freight_Quote_Kg": 4.10},
            {"City": "Hyderabad", "Variety_Grade": "Green_A", "Modal_Price_Kg": 40.0, "Arrivals_Tonnes": 45.0, "Freight_Quote_Kg": 5.20},
            {"City": "Mumbai",    "Variety_Grade": "Green_A", "Modal_Price_Kg": 54.0, "Arrivals_Tonnes": 75.0, "Freight_Quote_Kg": 8.50},
            {"City": "Delhi",     "Variety_Grade": "Green_A", "Modal_Price_Kg": 60.0, "Arrivals_Tonnes": 100.0, "Freight_Quote_Kg": 12.20},
        ])

if "selected_view" not in st.session_state:
    st.session_state.selected_view = "📊 Overall Decision"

# --- SIDEBAR: PACKHOUSE CONTROLS ---
st.sidebar.header("🛠️ Packhouse Controls")
input_date = st.sidebar.date_input("Active Pricing Date", value=date.today())
batch_kg = st.sidebar.number_input("Harvest Batch Size (kg)", min_value=100, max_value=50000, value=2000, step=100)
freight_mult = st.sidebar.slider("Freight Rate Multiplier", min_value=0.70, max_value=1.50, value=1.00, step=0.05)

st.sidebar.divider()

# --- SIDEBAR: NAVIGATION BUTTONS ---
st.sidebar.header("📍 Navigation")
views = [
    "📊 Overall Decision",
    "✏️ Daily Price Input",
    "📍 Bangalore (Local)",
    "🚚 Chennai",
    "🚚 Hyderabad",
    "🚚 Mumbai",
    "🚚 Delhi",
    "❄️ Cold Storage",
    "🗄️ Historical Database & Forecasts"
]

for view in views:
    is_active = st.session_state.selected_view == view
    btn_type = "primary" if is_active else "secondary"
    if st.sidebar.button(view, use_container_width=True, type=btn_type):
        st.session_state.selected_view = view
        st.rerun()

selected_view = st.session_state.selected_view

# --- CALCULATE LIVE RESULTS ---
active_df = st.session_state.today_df.copy()
active_df["Date"] = str(input_date)

try:
    arb_df = calculate_spatial_arbitrage(active_df, freight_multiplier=freight_mult)
except TypeError:
    arb_df = calculate_spatial_arbitrage(active_df)

arb_df["Total_Batch_Profit"] = arb_df["Net_Margin_Kg"] * batch_kg
arb_df = arb_df.sort_values(by="Net_Margin_Kg", ascending=False).reset_index(drop=True)

best_row = arb_df.iloc[0]
blr_row = arb_df[arb_df["City"] == "Bangalore"].iloc[0]

# --- HEADER ---
st.title("🌶️ Edhas Farm: Bell Pepper Market Pricing & Cold Storage Tool")
st.caption(f"Live Packhouse Decision Engine for **{input_date}** | Batch Size: **{batch_kg:,} kg**")
st.divider()

# ==========================================
# VIEW 1: OVERALL DECISION
# ==========================================
if selected_view == "📊 Overall Decision":
    st.subheader(f"Today's Recommended Move ({input_date})")
    c1, c2, c3 = st.columns(3)
    action_label = "Sell Locally (BLR)" if best_row["City"] == "Bangalore" else f"Ship to {best_row['City']}"
    c1.metric("Best Action Today", action_label, f"+₹{best_row['Spread_vs_Bangalore']:.2f}/kg vs BLR")
    c2.metric("Expected Batch Net Profit", f"₹{best_row['Total_Batch_Profit']:,.0f}", f"₹{best_row['Net_Margin_Kg']:.2f}/kg net")
    c3.metric("Bangalore Local Net", f"₹{blr_row['Total_Batch_Profit']:,.0f}", f"₹{blr_row['Net_Margin_Kg']:.2f}/kg net")

    st.divider()
    st.subheader("Net Profit Comparison Across All Destinations")
    fig = px.bar(
        arb_df, x="City", y="Total_Batch_Profit",
        text=arb_df["Total_Batch_Profit"].apply(lambda x: f"₹{x:,.0f}"),
        color="Net_Margin_Kg", color_continuous_scale="Greens"
    )
    fig.update_traces(textposition="outside")
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(
        arb_df[["City", "Modal_Price_Kg", "Effective_Freight", "Gross_Deductions", "Net_Margin_Kg", "Total_Batch_Profit", "Spread_vs_Bangalore"]],
        use_container_width=True, hide_index=True
    )

# ==========================================
# VIEW 2: DAILY PRICE INPUT
# ==========================================
elif selected_view == "✏️ Daily Price Input":
    st.subheader("Enter Today's Mandi Prices & Freight Quotes")

    col_live, col_b1, col_b2 = st.columns([2, 2, 2])
    with col_live:
        if st.button("🌐 Pull Live Market Prices"):
            raw_data = fetch_live_mandi_prices("Capsicum", limit=500)
            if raw_data:
                api_df = pd.DataFrame(raw_data)
                latest_date = api_df["arrival_date"].max()
                filtered_api = api_df[api_df["arrival_date"] == latest_date]

                if not filtered_api.empty:
                    parsed_rows = []
                    for city in ["Bangalore", "Chennai", "Hyderabad", "Mumbai", "Delhi"]:
                        matched_markets = [k for k, v in MARKET_TO_CITY.items() if v == city]
                        city_records = filtered_api[filtered_api["market"].isin(matched_markets)]

                        if not city_records.empty:
                            price_per_kg = city_records["modal_price"].median() / 100.0
                        else:
                            all_city_records = api_df[api_df["market"].isin(matched_markets)]
                            if not all_city_records.empty:
                                price_per_kg = all_city_records.iloc[0]["modal_price"] / 100.0
                            else:
                                price_per_kg = 40.0

                        parsed_rows.append({
                            "City": city,
                            "Variety_Grade": "Green_A",
                            "Modal_Price_Kg": round(price_per_kg, 2),
                            "Arrivals_Tonnes": 50.0,
                            "Freight_Quote_Kg": DEFAULT_FREIGHT.get(city, 5.0)
                        })

                    st.session_state.today_df = pd.DataFrame(parsed_rows)
                    st.success(f"Successfully loaded live prices for date: {latest_date}!")
                    st.rerun()
                else:
                    st.warning("No records found for the latest date.")
            else:
                st.warning("Could not reach live API endpoint.")
    with col_b1:
        if st.button("🎲 Load Dummy Scenario (BLR Wins)"):
            st.session_state.today_df = pd.DataFrame([
                {"City": "Bangalore", "Variety_Grade": "Green_A", "Modal_Price_Kg": 48.0, "Arrivals_Tonnes": 45.0, "Freight_Quote_Kg": 0.50},
                {"City": "Chennai",   "Variety_Grade": "Green_A", "Modal_Price_Kg": 44.0, "Arrivals_Tonnes": 55.0, "Freight_Quote_Kg": 4.20},
                {"City": "Hyderabad", "Variety_Grade": "Green_A", "Modal_Price_Kg": 42.0, "Arrivals_Tonnes": 50.0, "Freight_Quote_Kg": 5.20},
                {"City": "Mumbai",    "Variety_Grade": "Green_A", "Modal_Price_Kg": 49.0, "Arrivals_Tonnes": 85.0, "Freight_Quote_Kg": 8.60},
                {"City": "Delhi",     "Variety_Grade": "Green_A", "Modal_Price_Kg": 51.0, "Arrivals_Tonnes": 115.0, "Freight_Quote_Kg": 12.50},
            ])
            st.rerun()
    with col_b2:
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
        new_records["Date"] = str(input_date)
        st.session_state.db_df = st.session_state.db_df[st.session_state.db_df["Date"] != str(input_date)]
        st.session_state.db_df = pd.concat([st.session_state.db_df, new_records], ignore_index=True)
        st.session_state.db_df.to_csv("synthetic_bell_pepper_data.csv", index=False)
        st.success(f"Saved {input_date} prices to database!")

# ==========================================
# VIEWS 3 TO 7: INDIVIDUAL CITIES
# ==========================================
elif selected_view in ["📍 Bangalore (Local)", "🚚 Chennai", "🚚 Hyderabad", "🚚 Mumbai", "🚚 Delhi"]:
    city_map = {
        "📍 Bangalore (Local)": "Bangalore",
        "🚚 Chennai": "Chennai",
        "🚚 Hyderabad": "Hyderabad",
        "🚚 Mumbai": "Mumbai",
        "🚚 Delhi": "Delhi"
    }
    city_name = city_map[selected_view]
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

# ==========================================
# VIEW 8: COLD STORAGE
# ==========================================
elif selected_view == "❄️ Cold Storage":
    st.subheader("❄️ Cold Storage Decision & Parameter Controls")
    st.write("Adjust storage conditions directly below for this batch:")

    col_cs1, col_cs2, col_cs3, col_cs4, col_cs5 = st.columns(5)
    with col_cs1:
        hold_days = st.slider("Target Days", 1, 14, 4)
    with col_cs2:
        rent_per_day = st.number_input("Rent (₹/kg/d)", 0.10, 5.00, 0.45, 0.05)
    with col_cs3:
        energy_per_day = st.number_input("Energy (₹/kg/d)", 0.05, 3.00, 0.15, 0.05)
    with col_cs4:
        handling_fee = st.number_input("Handling (₹/kg)", 0.00, 10.00, 1.20, 0.10)
    with col_cs5:
        shrink_pct = st.slider("Shrink/Day (%)", 0.2, 3.0, 1.1, 0.1)

    storage_df = calculate_cold_storage_curve(
        current_price=blr_row["Modal_Price_Kg"],
        max_days=14,
        rent_per_day=rent_per_day,
        energy_per_day=energy_per_day,
        handling_fee=handling_fee,
        daily_shrink_pct=shrink_pct
    )
    target_storage = storage_df[storage_df["Hold_Days"] == hold_days].iloc[0]
    sellable_kg = batch_kg * (target_storage["Remaining_Weight_Pct"] / 100.0)
    total_storage_cost = target_storage["Cumulative_Storage_Cost_Kg"] * batch_kg

    st.divider()
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Break-Even Price Needed", f"₹{target_storage['Required_Market_Price_Kg']:.2f}/kg")
    s2.metric("Sellable Weight", f"{sellable_kg:,.0f} kg")
    s3.metric("Storage Cost", f"₹{total_storage_cost:,.0f}")
    s4.metric("Net Value (Flat Price)", f"₹{(sellable_kg * blr_row['Modal_Price_Kg'] - total_storage_cost):,.0f}")

    fig_store = px.line(storage_df, x="Hold_Days", y="Required_Market_Price_Kg", markers=True, title="Break-Even Price Required")
    fig_store.add_hline(y=blr_row["Modal_Price_Kg"], line_dash="dash", line_color="green", annotation_text="Today's BLR Price")
    st.plotly_chart(fig_store, use_container_width=True)
    st.dataframe(storage_df, use_container_width=True, hide_index=True)

# ==========================================
# VIEW 9: HISTORICAL DATABASE & FORECASTS
# ==========================================
elif selected_view == "🗄️ Historical Database & Forecasts":
    st.subheader("🗄️ Historical Database & 7-Day Price Trends")

    col_sync, col_info = st.columns([2, 4])
    with col_sync:
        if st.button("📥 Pull Real Historical Data (Up to 1 Year)", type="primary", use_container_width=True):
            with st.spinner("Fetching real Agmarknet mandi history from API..."):
                real_hist_df = fetch_historical_mandi_data(commodity="Capsicum", days=365)
                if not real_hist_df.empty:
                    combined = pd.concat([st.session_state.db_df, real_hist_df], ignore_index=True)
                    combined = combined.drop_duplicates(subset=["Date", "City"], keep="last")
                    st.session_state.db_df = combined.sort_values(by=["Date", "City"], ascending=[False, True]).reset_index(drop=True)
                    st.session_state.db_df.to_csv("synthetic_bell_pepper_data.csv", index=False)

                    newest_date = st.session_state.db_df["Date"].max()
                    newest_rows = st.session_state.db_df[st.session_state.db_df["Date"] == newest_date]
                    if not newest_rows.empty:
                        updated_today = st.session_state.today_df.copy()
                        for _, r in newest_rows.iterrows():
                            updated_today.loc[updated_today["City"] == r["City"], "Modal_Price_Kg"] = r["Modal_Price_Kg"]
                            updated_today.loc[updated_today["City"] == r["City"], "Arrivals_Tonnes"] = r["Arrivals_Tonnes"]
                        st.session_state.today_df = updated_today

                    st.success(f"Loaded {len(real_hist_df)} real market records and synced today's views!")
                    st.rerun()
                else:
                    st.warning("Could not fetch historical records from the API right now. Please try again.")
    with col_info:
        st.caption(
            "Pulls all available Agmarknet records from `mandi-api.onrender.com` (converted from ₹/quintal to ₹/kg) "
            "and updates both your historical database and live city views automatically."
        )

    forecast_df = add_forecasting_metrics(st.session_state.db_df)

    if forecast_df.empty:
        st.info("No historical records loaded yet. Click **📥 Pull Real Historical Data** above to populate your database.")
    else:
        tab_overall, tab_blr, tab_chn, tab_hyd, tab_mum, tab_del = st.tabs([
            "🌐 Overall (All Places)",
            "📍 Bangalore",
            "🚚 Chennai",
            "🚚 Hyderabad",
            "🚚 Mumbai",
            "🚚 Delhi"
        ])

        # --- TAB 1: OVERALL (Trend Chart + Active Day's Ledger) ---
        with tab_overall:
            st.markdown("#### Cross-Market Historical Price Comparison (Trend)")
            overall_sorted = forecast_df.sort_values(by=["Date", "City"], ascending=[False, True])

            cities_list = ["Bangalore", "Chennai", "Hyderabad", "Mumbai", "Delhi"]
            metric_cols = st.columns(5)
            for idx, c_name in enumerate(cities_list):
                c_sub = overall_sorted[overall_sorted["City"] == c_name]
                if not c_sub.empty:
                    latest_p = c_sub.iloc[0]["Modal_Price_Kg"]
                    avg_p = c_sub["Modal_Price_Kg"].mean()
                    metric_cols[idx].metric(
                        label=c_name,
                        value=f"₹{latest_p:.2f}/kg",
                        delta=f"Avg: ₹{avg_p:.2f}/kg"
                    )
                else:
                    metric_cols[idx].metric(label=c_name, value="No data")

            fig_all = px.line(
                overall_sorted.sort_values("Date"),
                x="Date",
                y="Modal_Price_Kg",
                color="City",
                markers=True,
                title="All Markets — Modal Price (₹/kg) Over Time"
            )
            st.plotly_chart(fig_all, use_container_width=True)

            st.markdown(f"#### Complete Multi-Location Ledger for Active Date ({input_date})")
            
            # Filter ledger to show ONLY records matching the active input_date
            daily_ledger = forecast_df[forecast_df["Date"] == str(input_date)].sort_values(by="City")
            if daily_ledger.empty:
                st.info(f"No records found for {input_date}. Showing latest available date instead.")
                latest_d = forecast_df["Date"].max()
                daily_ledger = forecast_df[forecast_df["Date"] == latest_d].sort_values(by="City")
                
            st.dataframe(daily_ledger, use_container_width=True, hide_index=True)

        # --- TABS 2 TO 6: INDIVIDUAL LOCATIONS ---
        location_tabs = [
            (tab_blr, "Bangalore"),
            (tab_chn, "Chennai"),
            (tab_hyd, "Hyderabad"),
            (tab_mum, "Mumbai"),
            (tab_del, "Delhi"),
        ]

        for tab_obj, city_name in location_tabs:
            with tab_obj:
                city_hist = forecast_df[forecast_df["City"] == city_name].sort_values(by="Date", ascending=False)

                if city_hist.empty:
                    st.warning(f"No historical records available for **{city_name}** yet.")
                else:
                    latest_row = city_hist.iloc[0]
                    k1, k2, k3, k4 = st.columns(4)
                    k1.metric("Latest Modal Price", f"₹{latest_row['Modal_Price_Kg']:.2f}/kg", f"Date: {latest_row['Date']}")
                    k2.metric("7-Day Moving Avg", f"₹{latest_row['MA_7_Days']:.2f}/kg", latest_row["Trend_Signal"])
                    k3.metric("Period High", f"₹{city_hist['Modal_Price_Kg'].max():.2f}/kg")
                    k4.metric("Period Low", f"₹{city_hist['Modal_Price_Kg'].min():.2f}/kg")

                    fig_city = px.line(
                        city_hist.sort_values("Date"),
                        x="Date",
                        y=["Modal_Price_Kg", "MA_7_Days"],
                        markers=True,
                        title=f"{city_name} — Modal Price vs. 7-Day Moving Average (₹/kg)"
                    )
                    st.plotly_chart(fig_city, use_container_width=True)

                    st.markdown(f"#### {city_name} Historical Records ({len(city_hist)} days)")
                    st.dataframe(city_hist, use_container_width=True, hide_index=True)
                    
if st.button("🗑️ Wipe Old CSV & Reset DB"):
    if os.path.exists("synthetic_bell_pepper_data.csv"):
        os.remove("synthetic_bell_pepper_data.csv")
    st.session_state.db_df = pd.DataFrame(
        columns=["Date", "City", "Variety_Grade", "Modal_Price_Kg", "Arrivals_Tonnes", "Freight_Quote_Kg"]
    )
    st.rerun()
resolved_df, stale_alerts = resolve_latest_city_prices(db_df, active_date)

for alert in stale_alerts:
    city = alert["city"]
    latest_dt = alert["latest_date"]
    if latest_dt:
        st.warning(f"No available prices yet for {city} on {active_date} — using latest real data from {latest_dt}.")
    else:
        st.warning(f"No available prices yet for {city} on {active_date}.")

if not resolved_df.empty:
    arb_df = calculate_spatial_arbitrage(resolved_df, freight_multiplier=freight_multiplier)
    arb_df = arb_df.merge(
        resolved_df[["City", "Source_Date", "Price_Status"]],
        on="City",
        how="left",
    )
    st.dataframe(arb_df, use_container_width=True)
