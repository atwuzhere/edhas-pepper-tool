from datetime import date
import pandas as pd
import streamlit as st

from analytics import (
    TARGET_CITIES,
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

st.markdown(
    """
    <style>
        .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
        div[data-testid="stMetric"] {
            border: 1px solid rgba(128, 128, 128, 0.22);
            border-radius: 10px;
            padding: 12px 16px;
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

# Sidebar controls
st.sidebar.header("Filters & Assumptions")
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

varieties = (
    sorted([v for v in raw_db_df["Variety_Grade"].dropna().unique().tolist() if v is not None])
    if not raw_db_df.empty
    else []
)
has_none_variety = (not raw_db_df.empty) and raw_db_df["Variety_Grade"].isna().any()
variety_options = ["All"] + varieties + (["None"] if has_none_variety else [])
selected_variety = st.sidebar.selectbox("Variety / Grade", options=variety_options, index=0)

# Resolve per-city latest real records up to active_date
resolved_df, stale_alerts = resolve_latest_city_prices(raw_db_df, active_date)
if not resolved_df.empty and selected_variety != "All":
    if selected_variety == "None":
        resolved_df = resolved_df[resolved_df["Variety_Grade"].isna()].copy()
    else:
        resolved_df = resolved_df[resolved_df["Variety_Grade"] == selected_variety].copy()

arb_df = calculate_spatial_arbitrage(resolved_df, freight_multiplier=freight_multiplier)

# Header banner
st.title("🫑 Bell Pepper Spatial Arbitrage")
st.caption(f"Automatic daily API sync ({today_str}) • Active Date: **{active_date}** • Variety/Grade: **{selected_variety}**")
st.divider()

tab_overall, tab_cities, tab_storage, tab_history = st.tabs(
    ["📊 Overall Decision", "🚚 City Views", "❄️ Cold Storage", "📈 Historical & Forecasts"]
)

with tab_overall:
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
        best_row = arb_df.sort_values("Net_Margin_Kg", ascending=False).iloc[0]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Best Target City", str(best_row["City"]), f"₹{best_row['Net_Margin_Kg']:.2f}/kg net")
        m2.metric("Modal Price", f"₹{best_row['Modal_Price_Kg']:.2f}/kg", f"Source: {best_row['Source_Date']}")
        m3.metric("Spread vs Bangalore", f"₹{best_row['Spread_vs_Bangalore']:.2f}/kg")
        m4.metric("Active Rows", str(len(arb_df)), f"{len(stale_alerts)} stale/missing alert(s)")

        st.subheader("Multi-Location Arbitrage Ledger")
        st.dataframe(arb_df, use_container_width=True, hide_index=True)

with tab_cities:
    if arb_df.empty:
        st.info("No city records available for this filter.")
    else:
        city_tabs = st.tabs(TARGET_CITIES)
        for idx, city_name in enumerate(TARGET_CITIES):
            with city_tabs[idx]:
                c_df = arb_df[arb_df["City"] == city_name]
                if c_df.empty:
                    st.warning(f"No available prices yet for **{city_name}** on **{active_date}**.")
                else:
                    top_c = c_df.iloc[0]
                    cc1, cc2, cc3 = st.columns(3)
                    cc1.metric("Modal Price", f"₹{top_c['Modal_Price_Kg']:.2f}/kg", str(top_c["Price_Status"]))
                    cc2.metric("Net Margin", f"₹{top_c['Net_Margin_Kg']:.2f}/kg")
                    cc3.metric("Effective Freight", f"₹{top_c['Effective_Freight']:.2f}/kg")
                    st.dataframe(c_df, use_container_width=True, hide_index=True)

with tab_storage:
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

with tab_history:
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
            st.subheader("Modal Price Trend by City (₹/kg)")
            st.line_chart(pivot_prices)

        st.subheader("Historical & Forecast Ledger")
        st.dataframe(hist_view, use_container_width=True, hide_index=True)
