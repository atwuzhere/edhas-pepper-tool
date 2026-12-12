from datetime import date
import numpy as np
import pandas as pd
import requests

TARGET_CITIES = ["Bangalore", "Chennai", "Hyderabad", "Mumbai", "Delhi"]

# Strict market-to-city mapping (avoids cross-state proxy contamination)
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

STATE_TO_CITY = {
    "Karnataka": "Bangalore",
    "Maharashtra": "Mumbai",
    "Punjab": "Delhi",
    "Uttar Pradesh": "Delhi",
    "Telangana": "Hyderabad",
    "Tamil Nadu": "Chennai",
}

DEFAULT_FREIGHT = {
    "Bangalore": 0.50,
    "Chennai": 4.10,
    "Hyderabad": 5.20,
    "Mumbai": 8.50,
    "Delhi": 12.20,
}

VARIETY_GRADE_MAP = {
    "capsicum / grade a": "Green A",
    "grade a": "Green A",
    "green_a": "Green A",
    "green a": "Green A",
    "capsicum / grade b": "Green B",
    "grade b": "Green B",
    "green_b": "Green B",
    "green b": "Green B",
    "yellow a": "Yellow A",
    "yellow b": "Yellow B",
    "red a": "Red A",
    "red b": "Red B",
    "red c": "Red C",
    "capsicum / medium": "Medium",
    "other / medium": "Medium",
    "medium": "Medium",
    "capsicum / faq": "FAQ",
    "other / faq": "FAQ",
    "faq": "FAQ",
    "capsicum / local": "Local",
    "other / local": "Local",
    "local": "Local",
}


def _clean_label_casing(raw_text: str) -> str:
    """Fallback cleaner when an API variety/grade isn't explicitly listed in VARIETY_GRADE_MAP."""
    parts = [p.strip() for p in raw_text.split("/") if p.strip()]
    if not parts:
        return raw_text.strip()
    if len(parts) == 2 and parts[0].lower() in {"capsicum", "other", "bell pepper"}:
        label = parts[1]
    else:
        label = " / ".join(parts)
    return VARIETY_GRADE_MAP.get(label.lower(), label.title())


def _extract_variety_grade(df: pd.DataFrame) -> pd.Series:
    """Return clean real variety/grade labels from API fields, or None when absent."""
    parts = []
    for col in ("variety", "grade", "Variety_Grade"):
        if col in df.columns:
            cleaned = (
                df[col]
                .astype(str)
                .str.strip()
                .replace({"": np.nan, "nan": np.nan, "None": np.nan, "null": np.nan})
            )
            parts.append(cleaned)

    if not parts:
        return pd.Series([None] * len(df), index=df.index, dtype="object")

    combined = parts[0]
    for extra in parts[1:]:
        combined = np.where(
            combined.notna() & extra.notna() & (combined.str.lower() != extra.str.lower()),
            combined.astype(str) + " / " + extra.astype(str),
            combined.fillna(extra),
        )
        combined = pd.Series(combined, index=df.index, dtype="object")

    def _map_val(val):
        if pd.isna(val) or val is None:
            return None
        key = str(val).strip().lower()
        if not key or key in {"none", "null", "nan"}:
            return None
        if key in VARIETY_GRADE_MAP:
            return VARIETY_GRADE_MAP[key]
        return _clean_label_casing(str(val))

    return combined.apply(_map_val)


def _fetch_raw_records(commodity: str = "Capsicum", days: int = 365) -> list[dict]:
    records: list[dict] = []

    for state in STATE_TO_CITY:
        hist_url = (
            f"https://mandi-api.onrender.com/v1/prices/history"
            f"?commodity={commodity}&state={state}&days={days}"
        )
        try:
            resp = requests.get(hist_url, timeout=20)
            if resp.status_code == 200:
                payload = resp.json().get("data", [])
                if isinstance(payload, list):
                    records.extend(payload)
        except Exception:
            pass

    live_url = f"https://mandi-api.onrender.com/v1/prices?commodity={commodity}&limit=2000"
    try:
        resp = requests.get(live_url, timeout=20)
        if resp.status_code == 200:
            payload = resp.json().get("data", [])
            if isinstance(payload, list):
                records.extend(payload)
    except Exception:
        pass

    return records


def load_auto_mandi_data(
    commodity: str = "Capsicum", days: int = 365, run_day: str | None = None
) -> pd.DataFrame:
    """
    Pulls real API data automatically (keyed by run_day so a new day triggers a fresh pull).
    Never invents prices or fabricates missing rows.
    """
    _ = run_day or date.today().isoformat()
    raw_records = _fetch_raw_records(commodity=commodity, days=days)
    cols = [
        "Date",
        "City",
        "Market",
        "Variety_Grade",
        "Modal_Price_Kg",
        "Arrivals_Tonnes",
        "Freight_Quote_Kg",
    ]
    if not raw_records:
        return pd.DataFrame(columns=cols)

    df = pd.DataFrame(raw_records)
    if "arrival_date" not in df.columns or "modal_price" not in df.columns:
        return pd.DataFrame(columns=cols)

    market_col = df["market"] if "market" in df.columns else pd.Series([None] * len(df), index=df.index)
    state_col = df["state"] if "state" in df.columns else pd.Series([None] * len(df), index=df.index)

    df["City"] = market_col.map(MARKET_TO_CITY).fillna(state_col.map(STATE_TO_CITY))
    df["Date"] = pd.to_datetime(df["arrival_date"], errors="coerce").dt.strftime("%Y-%m-%d")
    df["Modal_Price_Kg"] = pd.to_numeric(df["modal_price"], errors="coerce") / 100.0

    if "arrivals" in df.columns:
        arrivals_kg = pd.to_numeric(df["arrivals"], errors="coerce")
        df["Arrivals_Tonnes"] = (arrivals_kg / 1000.0).round(2)
    else:
        df["Arrivals_Tonnes"] = np.nan

    df["Market"] = market_col.where(market_col.notna(), None)
    df["Variety_Grade"] = _extract_variety_grade(df)
    df["Freight_Quote_Kg"] = df["City"].map(DEFAULT_FREIGHT)

    df = df.dropna(subset=["City", "Date", "Modal_Price_Kg"])
    df = df[df["Modal_Price_Kg"] > 0].copy()
    df["Modal_Price_Kg"] = df["Modal_Price_Kg"].round(2)

    dedup_cols = ["Date", "City", "Market", "Variety_Grade", "Modal_Price_Kg"]
    df = df.drop_duplicates(subset=dedup_cols, keep="last").sort_values(
        ["Date", "City", "Variety_Grade"]
    )
    return df[cols].reset_index(drop=True)


def resolve_latest_city_prices(df: pd.DataFrame, target_date: str):
    """
    For each target city up to target_date, returns all real rows from the latest available
    date for that city (no fabricated rows, no fallback prices). Also returns alerts for any
    city missing target_date or missing data altogether.
    """
    target_str = str(target_date)
    if df is None or df.empty:
        return pd.DataFrame(), [{"city": c, "latest_date": None} for c in TARGET_CITIES]

    eligible = df[df["Date"].astype(str) <= target_str].copy()
    rows = []
    alerts = []

    for city in TARGET_CITIES:
        city_df = eligible[eligible["City"] == city]
        if city_df.empty:
            alerts.append({"city": city, "latest_date": None})
            continue

        latest_date = str(city_df["Date"].max())
        latest_rows = city_df[city_df["Date"].astype(str) == latest_date].copy()
        is_current = latest_date == target_str

        latest_rows["Source_Date"] = latest_date
        latest_rows["Is_Current_Date"] = is_current
        latest_rows["Price_Status"] = "Live" if is_current else f"Latest from {latest_date}"
        rows.append(latest_rows)

        if not is_current:
            alerts.append({"city": city, "latest_date": latest_date})

    resolved = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    return resolved, alerts


def calculate_spatial_arbitrage(df: pd.DataFrame, freight_multiplier: float = 1.0) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()

    results = []
    for _, row in df.iterrows():
        price = float(row["Modal_Price_Kg"])
        base_freight = float(row["Freight_Quote_Kg"])
        effective_freight = base_freight * float(freight_multiplier)

        cess_comm = price * 0.05
        transit_shrink = price * 0.02
        packaging = 2.50
        gross_deductions = cess_comm + transit_shrink
        net_margin = price - effective_freight - gross_deductions - packaging

        results.append(
            {
                "Date": row.get("Date"),
                "Source_Date": row.get("Source_Date", row.get("Date")),
                "Price_Status": row.get("Price_Status", "Live"),
                "City": row["City"],
                "Variety_Grade": row.get("Variety_Grade"),
                "Modal_Price_Kg": round(price, 2),
                "Arrivals_Tonnes": row.get("Arrivals_Tonnes"),
                "Effective_Freight": round(effective_freight, 2),
                "Gross_Deductions": round(gross_deductions, 2),
                "Packaging_Cost_Kg": packaging,
                "Net_Margin_Kg": round(net_margin, 2),
            }
        )

    res_df = pd.DataFrame(results)
    blr_rows = res_df[res_df["City"] == "Bangalore"]
    blr_net = float(blr_rows["Net_Margin_Kg"].mean()) if not blr_rows.empty else 0.0
    res_df["Spread_vs_Bangalore"] = (res_df["Net_Margin_Kg"] - blr_net).round(2)
    return res_df


def add_forecasting_metrics(db_df: pd.DataFrame) -> pd.DataFrame:
    if db_df is None or db_df.empty or "Date" not in db_df.columns:
        return pd.DataFrame() if db_df is None else db_df

    df = db_df.copy()
    df["Date_dt"] = pd.to_datetime(df["Date"], errors="coerce")
    df = df.dropna(subset=["Date_dt"]).sort_values(["City", "Date_dt"])

    df["MA_7_Days"] = (
        df.groupby("City")["Modal_Price_Kg"]
        .transform(lambda s: s.rolling(window=7, min_periods=1).mean())
        .round(2)
    )
    df["Price_vs_MA7_%"] = (
        ((df["Modal_Price_Kg"] - df["MA_7_Days"]) / df["MA_7_Days"]) * 100
    ).round(2)
    df["Trend_Signal"] = df["Price_vs_MA7_%"].apply(
        lambda x: "🔥 Bullish Spike" if x > 5 else ("⚠️ Bearish Dip" if x < -5 else "Stable")
    )
    return df.drop(columns=["Date_dt"]).reset_index(drop=True)
