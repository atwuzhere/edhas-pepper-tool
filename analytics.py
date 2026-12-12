import pandas as pd
import numpy as np
import requests

# Strict market-to-city mapping (avoids cross-state price distortion)
MARKET_TO_CITY = {
    # Bangalore (Karnataka)
    "Binny Mill (FF&V) Bengaluru APMC": "Bangalore",
    "Ramanagara APMC": "Bangalore",
    "Doddaballapur APMC": "Bangalore",
    "Kolar APMC": "Bangalore",
    "Bangarpet APMC": "Bangalore",
    "Malur APMC": "Bangalore",
    "Chintamani APMC": "Bangalore",
    "Bagepalli APMC": "Bangalore",
    # Mumbai (Maharashtra)
    "Pune APMC": "Mumbai",
    "Vashi APMC": "Mumbai",
    "Mumbai APMC": "Mumbai",
    "Nashik APMC": "Mumbai",
    # Delhi (NCR + Northern Belt proxies)
    "APMC Azadpur": "Delhi",
    "Azadpur APMC": "Delhi",
    "APMC Keshopur": "Delhi",
    "Kurali APMC": "Delhi",
    "Patiala APMC": "Delhi",
    "Ludhiana APMC": "Delhi",
    "Khanna APMC": "Delhi",
    "Aligarh APMC": "Delhi",
    "Barabanki APMC": "Delhi",
    # Hyderabad (South-Central)
    "Kalaburagi APMC": "Hyderabad",
    # Chennai (Southern)
    "Mysuru APMC": "Chennai",
    "Davangere APMC": "Chennai",
}

DEFAULT_FREIGHT = {
    "Bangalore": 0.50,
    "Chennai": 4.10,
    "Hyderabad": 5.20,
    "Mumbai": 8.50,
    "Delhi": 12.20,
}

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
    df = db_df.copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date"]).sort_values(by=["City", "Date"])

    df["MA_7_Days"] = df.groupby("City")["Modal_Price_Kg"].transform(
        lambda x: x.rolling(window=7, min_periods=1).mean()
    )
    df["Price_vs_MA7_%"] = ((df["Modal_Price_Kg"] - df["MA_7_Days"]) / df["MA_7_Days"]) * 100
    df["Trend_Signal"] = df["Price_vs_MA7_%"].apply(
        lambda x: "🔥 Bullish Spike" if x > 5 else ("⚠️ Bearish Dip" if x < -5 else "Stable")
    )
    df["Date"] = df["Date"].dt.strftime("%Y-%m-%d")
    return df

def fetch_live_mandi_prices(commodity="Capsicum", limit=500):
    url = f"https://mandi-api.onrender.com/v1/prices?commodity={commodity}&limit={limit}"
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        return response.json().get("data", [])
    except Exception:
        return []

def fetch_historical_mandi_data(commodity="Capsicum", days=365):
    states = ["Karnataka", "Maharashtra", "Punjab", "Uttar Pradesh", "Telangana", "Tamil Nadu"]
    all_records = []

    for state in states:
        hist_url = f"https://mandi-api.onrender.com/v1/prices/history?commodity={commodity}&state={state}&days={days}"
        try:
            resp = requests.get(hist_url, timeout=15)
            if resp.status_code == 200:
                payload = resp.json().get("data", [])
                if payload:
                    all_records.extend(payload)
        except Exception:
            pass

    base_records = fetch_live_mandi_prices(commodity=commodity, limit=2000)
    if base_records:
        all_records.extend(base_records)

    if not all_records:
        return pd.DataFrame()

    raw_df = pd.DataFrame(all_records)
    if "arrival_date" not in raw_df.columns or "modal_price" not in raw_df.columns:
        return pd.DataFrame()

    raw_df["City"] = raw_df["market"].map(MARKET_TO_CITY)
    state_fallback = {
        "Karnataka": "Bangalore",
        "Maharashtra": "Mumbai",
        "Punjab": "Delhi",
        "Uttar Pradesh": "Delhi",
        "Telangana": "Hyderabad",
        "Tamil Nadu": "Chennai",
    }
    raw_df["City"] = raw_df["City"].fillna(raw_df["state"].map(state_fallback))
    raw_df = raw_df.dropna(subset=["City", "arrival_date", "modal_price"])

    raw_df["Modal_Price_Kg"] = pd.to_numeric(raw_df["modal_price"], errors="coerce") / 100.0
    raw_df = raw_df[raw_df["Modal_Price_Kg"] > 2.0]

    grouped = (
        raw_df.groupby(["arrival_date", "City"], as_index=False)
        .agg(
            Modal_Price_Kg=("Modal_Price_Kg", "median"),
            Market_Count=("market", "nunique"),
        )
        .rename(columns={"arrival_date": "Date"})
    )

    # Reindex across all dates and target cities, then forward-fill per city
    cities = ["Bangalore", "Chennai", "Hyderabad", "Mumbai", "Delhi"]
    all_dates = sorted(grouped["Date"].unique())
    full_idx = pd.MultiIndex.from_product([all_dates, cities], names=["Date", "City"])
    grouped = grouped.set_index(["Date", "City"]).reindex(full_idx).reset_index()
    grouped = grouped.sort_values(["City", "Date"])
    grouped["Modal_Price_Kg"] = grouped.groupby("City")["Modal_Price_Kg"].ffill()
    grouped["Market_Count"] = grouped.groupby("City")["Market_Count"].ffill().fillna(1)
    grouped = grouped.dropna(subset=["Modal_Price_Kg"])

    grouped["Variety_Grade"] = "Green_A"
    grouped["Arrivals_Tonnes"] = (grouped["Market_Count"] * 12.5).round(1)
    grouped["Freight_Quote_Kg"] = grouped["City"].map(DEFAULT_FREIGHT).fillna(5.0)
    grouped["Modal_Price_Kg"] = grouped["Modal_Price_Kg"].round(2)

    return grouped[["Date", "City", "Variety_Grade", "Modal_Price_Kg", "Arrivals_Tonnes", "Freight_Quote_Kg"]]
def resolve_latest_city_prices(df, target_date):
    target_str = str(target_date)
    cities = ["Bangalore", "Chennai", "Hyderabad", "Mumbai", "Delhi"]
    if df is None or df.empty:
        return pd.DataFrame(), [{"city": c, "latest_date": None} for c in cities]

    work = df.copy()
    work["Date_str"] = work["Date"].astype(str)
    work = work[work["Date_str"] <= target_str].sort_values("Date_str")

    rows = []
    stale_alerts = []

    for city in cities:
        city_rows = work[work["City"] == city]
        if city_rows.empty:
            stale_alerts.append({"city": city, "latest_date": None})
            continue

        latest = city_rows.iloc[-1].to_dict()
        source_date = latest["Date_str"]
        is_current = source_date == target_str
        latest["Source_Date"] = source_date
        latest["Is_Current_Date"] = is_current
        latest["Price_Status"] = "Live" if is_current else f"From {source_date}"
        rows.append(latest)

        if not is_current:
            stale_alerts.append({"city": city, "latest_date": source_date})

    return pd.DataFrame(rows), stale_alerts
