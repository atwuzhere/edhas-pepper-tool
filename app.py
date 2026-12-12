from datetime import date
import pandas as pd
import streamlit as st

from analytics import (
    TARGET_CITIES,
    VARIETY_GRADE_OPTIONS,
    add_forecasting_metrics,
    calculate_spatial_arbitrage,
    load_auto_mandi_data,
    resolve_latest_city_prices,
)

st.set_page_config(
    page_title="Bell Pepper Spatial Arbitrage",
    page_icon="🫑",
    layout="wide",
)

# Pastel sage-green & soft yellow theme + full-width sidebar tab buttons
st.markdown(
    """
    <style>
        .stApp {
            background: linear-gradient(160deg, #eef6ec 0%, #f7f8e8 55%, #fcf9e3 100%);
            color: #1f2d21;
        }
        section[data-testid="stSidebar"] {
            background-color: #e3efe0;
            border-right: 1px solid #c9dec4;
        }
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2rem;
        }
        div[data-testid="stMetric"] {
            background-color: rgba(255, 255, 255, 0.78);
            border: 1px solid #c6dcc1;
            border-radius: 12px;
            padding: 14px 16px;
            box-shadow: 0 2px 6px rgba(45, 75, 48, 0.06);
        }
        div[data-testid="stDataFrame"] {
            background-color: rgba(255, 255, 255, 0.85);
            border-radius: 10px;
            padding: 4px;
        }

        /* Full-width clickable tab buttons in the sidebar */
        section[data-testid="stSidebar"] button[kind="secondary"] {
            width: 100%;
            justify-content: flex-start;
            background-color: rgba(255, 255, 255, 0.72);
            color: #1f2d21;
            border: 1px solid #c4dac0;
            border-radius: 10px;
            padding: 0.65rem 0.9rem;
            font-weight: 500;
            text-align: left;
        }
        section[data-testid="stSidebar"] button[kind="secondary"]:hover {
            background-color: #f6f8de;
            border-color: #9ebc98;
            color: #1f2d21;
        }
        section[data-testid="stSidebar"] button[kind="primary"] {
            width: 100%;
            justify-content: flex-start;
            background-color: #5e8c5a;
            color: #ffffff;
            border: 1.5px solid #4a7347;
            border-radius: 10px;
            padding: 0.65rem 0.9rem;
            font-weight: 700;
            text-align: left;
            box-shadow: 0 2px 5px rgba(45, 75, 48, 0.14);
        }
        section[data-testid="stSidebar"] button[kind="primary"]:hover {
            background-color: #527d4e;
            border-color: #436940;
            color: #ffffff;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=900, show_spinner=False)
def get_auto_mandi_df(run_day: str, commodity: str = "Capsicum", days: int = 365) -> pd.DataFrame:
    return load_auto_mandi_data(commodity=commodity, days=days, run_day=run_day)


def calculate_cold_storage_curve(
    current_price: float,
    max_days: int = 14,
    rent_per_day: float = 0.45,
    energy_per_day: float = 0.15,
    handling_fee: float = 1.20,
    daily_shrink_pct: float = 1.1,
) -> pd.DataFrame:
    rows = []
    for day in range(1, max_days + 1):
        rem_weight = max(100.0 - (day * daily_shrink_pct), 0.0)
        cum_cost = day * (rent_per_day + energy_per_day) + handling_fee
        ratio = max(rem_weight / 100.0, 0.1)
        req_price = (current_price + cum_cost) / ratio
        rows.append(
            {
                "Hold_Days": day,
                "Remaining_Weight_Pct": round(rem_weight, 2),
                "Cumulative_Storage_Cost_Kg": round(cum_cost, 2),
                "Required_Market_Price_Kg": round(req_price, 2),
            }
        )
    return pd.DataFrame(rows)


today_str = date.today().isoformat()
raw_db_df = get_auto_mandi_df(run_day=today_str, commodity="Capsicum", days=365)
forecast_db_df = add_forecasting_metrics(raw_db_df)

# 1. SIDEBAR CONTROLS & SLIDERS AT THE TOP
st.sidebar.title("🫑 Market Controls")
freight_multiplier = st.sidebar.slider(
    "Freight Multiplier", min_value=0.5, max_value=2.5, value=1.0, step=0.05
)

available_dates = (
    sorted(raw_db_df["Date"].dropna().unique().tolist()) if not raw_db_df.empty else [today_str]
)
selected_date_obj = st.sidebar.date_input(
    "Active Date",
    value=date.fromisoformat(available_dates[-1]) if available_dates else date.today(),
)
active_date = selected_date_obj.isoformat()

has_none_variety = (not raw_db_df.empty) and raw_db_df["Variety_Grade"].isna().any()
variety_options = ["All"] + VARIETY_GRADE_OPTIONS + (["None"] if has_none_variety else [])
selected_variety = st.sidebar.selectbox("Variety / Grade", options=variety_options, index=0)

st.sidebar.divider()

# 2. FULL-WIDTH CLICKABLE TAB BUTTONS UNDER THE SLIDERS
st.sidebar.subheader("Views")
nav_options = [
    "📊 Overall Decision",
    "🚚 Bangalore",
    "🚚 Chennai",
    "🚚 Hyderabad",
    "🚚 Mumbai",
    "🚚 Delhi",
    "❄️ Cold Storage",
    "📈 Historical & Forecasts",
]

if "active_page" not in st.session_state or st.session_state.active_page not in nav_options:
    st.session_state.active_page = nav_options[0]

for option in nav_options:
    is_active = st.session_state.active_page == option
    if st.sidebar.button(
        option,
        key=f"nav_{option}",
        use_container_width=True,
        type="primary" if is_active else "secondary",
    ):
        st.session_state.active_page = option
        st.rerun()

active_page = st.session_state.active_page

# Resolve per-city latest real records up to active_date
resolved_df, stale_alerts = resolve_latest_city_prices(raw_db_df, active_date)
if not resolved_df.empty and selected_variety != "All":
    if selected_variety == "None":
        resolved_df = resolved_df[resolved_df["Variety_Grade"].isna()].copy()
    else:
        resolved_df = resolved_df[resolved_df["Variety_Grade"] == selected_variety].copy()

arb_df = calculate_spatial_arbitrage(resolved_df, freight_multiplier=freight_multiplier)

# Top banner
st.title("🫑 Bell Pepper Spatial Arbitrage")
st.caption(
    f"Auto-synced daily ({today_str}) • Active Date: **{active_date}** • Variety/Grade: **{selected_variety}**"
)
st.divider()

# OVERALL DECISION PAGE
if active_page == "📊 Overall Decision":
    st.subheader(f"📊 Overall Decision — Who Profits Where ({active_date})")

    for alert in stale_alerts:
        city_name = alert["city"]
        latest_dt = alert["latest_date"]
        if latest_dt:
            st.warning(
                f"No available prices yet for **{city_name}** on **{active_date}** — showing latest real price from **{latest_dt}**."
            )
        else:
            st.warning(f"No available prices yet for **{city_name}** on **{active_date}**.")

    if arb_df.empty:
        st.info("No real API records match the selected date and variety/grade filter.")
    else:
        ranked_df = arb_df.sort_values("Net_Margin_Kg", ascending=False).reset_index(drop=True)
        best_row = ranked_df.iloc[0]

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Highest Profit City", str(best_row["City"]), f"₹{best_row['Net_Margin_Kg']:.2f}/kg net")
        m2.metric("Modal Price", f"₹{best_row['Modal_Price_Kg']:.2f}/kg", f"Source: {best_row['Source_Date']}")
        m3.metric("Spread vs Bangalore", f"₹{best_row['Spread_vs_Bangalore']:.2f}/kg")
        m4.metric("Active Markets", str(len(ranked_df)), f"{len(stale_alerts)} alert(s)")

        st.markdown("#### Net Profit Comparison by City (₹/kg)")
        profit_chart = ranked_df.groupby("City", as_index=True)["Net_Margin_Kg"].median()
        st.bar_chart(profit_chart)

        st.markdown("#### Complete Multi-Location Profit Ledger")
        st.dataframe(ranked_df, use_container_width=True, hide_index=True)

# INDIVIDUAL CITY PAGES
elif active_page.startswith("🚚 "):
    city_name = active_page.replace("🚚 ", "").strip()
    st.subheader(f"🚚 {city_name} — Market & Profit Breakdown ({active_date})")

    city_alert = next((a for a in stale_alerts if a["city"] == city_name), None)
    if city_alert:
        if city_alert["latest_date"]:
            st.warning(
                f"No available prices yet for **{city_name}** on **{active_date}** — showing latest real price from **{city_alert['latest_date']}**."
            )
        else:
            st.warning(f"No available prices yet for **{city_name}** on **{active_date}**.")

    c_df = arb_df[arb_df["City"] == city_name] if not arb_df.empty else pd.DataFrame()
    if c_df.empty:
        st.info(f"No matching records available for **{city_name}** under the current filter.")
    else:
        top_c = c_df.sort_values("Net_Margin_Kg", ascending=False).iloc[0]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Modal Price", f"₹{top_c['Modal_Price_Kg']:.2f}/kg", str(top_c["Price_Status"]))
        c2.metric("Net Margin", f"₹{top_c['Net_Margin_Kg']:.2f}/kg")
        c3.metric("Effective Freight", f"₹{top_c['Effective_Freight']:.2f}/kg")
        c4.metric("Spread vs Bangalore", f"₹{top_c['Spread_vs_Bangalore']:.2f}/kg")

        st.markdown(f"#### {city_name} Variety & Grade Ledger")
        st.dataframe(c_df, use_container_width=True, hide_index=True)

        if not forecast_db_df.empty:
            city_hist = forecast_db_df[forecast_db_df["City"] == city_name].copy()
            if selected_variety == "None":
                city_hist = city_hist[city_hist["Variety_Grade"].isna()]
            elif selected_variety != "All":
                city_hist = city_hist[city_hist["Variety_Grade"] == selected_variety]

            if not city_hist.empty:
                st.markdown(f"#### {city_name} Historical Price vs 7-Day Moving Average")
                chart_df = city_hist.groupby("Date")[["Modal_Price_Kg", "MA_7_Days"]].median()
                st.line_chart(chart_df)

# COLD STORAGE PAGE
elif active_page == "❄️ Cold Storage":
    st.subheader("❄️ Cold Storage Break-Even Simulator")
    if resolved_df.empty:
        st.info("No base price available to compute the cold storage curve.")
    else:
        s1, s2 = st.columns(2)
        base_city = s1.selectbox(
            "Reference City",
            options=resolved_df["City"].dropna().unique().tolist(),
            key="storage_city",
        )
        hold_days = s2.slider("Hold Window (Days)", min_value=1, max_value=30, value=14)

        city_subset = resolved_df[resolved_df["City"] == base_city]
        base_price = float(city_subset["Modal_Price_Kg"].median())
        curve_df = calculate_cold_storage_curve(current_price=base_price, max_days=hold_days)

        st.metric("Starting Price", f"₹{base_price:.2f}/kg", f"City: {base_city}")
        st.line_chart(curve_df.set_index("Hold_Days")["Required_Market_Price_Kg"])
        st.dataframe(curve_df, use_container_width=True, hide_index=True)

# HISTORICAL & FORECASTS PAGE
elif active_page == "📈 Historical & Forecasts":
    st.subheader("📈 Historical Database & Forecasts")
    if forecast_db_df.empty:
        st.info("No historical records returned by the API.")
    else:
        hist_view = forecast_db_df.copy()
        if selected_variety == "None":
            hist_view = hist_view[hist_view["Variety_Grade"].isna()]
        elif selected_variety != "All":
            hist_view = hist_view[hist_view["Variety_Grade"] == selected_variety]

        pivot_prices = hist_view.pivot_table(
            index="Date", columns="City", values="Modal_Price_Kg", aggfunc="median"
        )
        if not pivot_prices.empty:
            st.markdown("#### Modal Price Trend by City (₹/kg)")
            st.line_chart(pivot_prices)

        st.markdown("#### Complete Historical & Forecast Ledger")
        st.dataframe(hist_view, use_container_width=True, hide_index=True)
# TEMPORARY RAW API CHECK (delete once inspected)
with st.expander("🔍 Debug: Raw API Check (Mumbai / Hyderabad / Chennai)"):
    import requests
    from analytics import MARKET_TO_CITY, STATE_TO_CITY, _extract_variety_grade

    raw_rows = []
    for state in STATE_TO_CITY:
        try:
            r = requests.get(
                f"https://mandi-api.onrender.com/v1/prices/history?commodity=Capsicum&state={state}&days=30",
                timeout=15,
            )
            if r.status_code == 200:
                raw_rows.extend(r.json().get("data", []))
        except Exception:
            pass
    try:
        r = requests.get("https://mandi-api.onrender.com/v1/prices?commodity=Capsicum&limit=2000", timeout=15)
        if r.status_code == 200:
            raw_rows.extend(r.json().get("data", []))
    except Exception:
        pass

    dbg = pd.DataFrame(raw_rows)
    if dbg.empty:
        st.write("API returned 0 rows total.")
    else:
        m_col = dbg["market"] if "market" in dbg.columns else pd.Series([None] * len(dbg))
        s_col = dbg["state"] if "state" in dbg.columns else pd.Series([None] * len(dbg))
        dbg["Mapped_City"] = m_col.map(MARKET_TO_CITY).fillna(s_col.map(STATE_TO_CITY))
        dbg["Clean_Date"] = pd.to_datetime(dbg.get("arrival_date"), errors="coerce").dt.strftime("%Y-%m-%d")
        dbg["Price_Kg"] = pd.to_numeric(dbg.get("modal_price"), errors="coerce") / 100.0
        dbg["Norm_Grade"] = _extract_variety_grade(dbg)

        for city in ["Mumbai", "Hyderabad", "Chennai"]:
            sub = dbg[dbg["Mapped_City"] == city]
            st.write(f"**{city}** — {len(sub)} raw rows | Latest dates: {sorted(sub['Clean_Date'].dropna().unique())[-5:]}")
            if not sub.empty:
                st.dataframe(sub.tail(10), use_container_width=True, hide_index=True)

        unmapped = dbg[dbg["Mapped_City"].isna()]
        st.write(f"**Unmapped rows:** {len(unmapped)}")
        if not unmapped.empty:
            st.dataframe(unmapped.tail(15), use_container_width=True, hide_index=True)
