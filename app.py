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

# --- INITIALIZE SESSION STATE (IN-APP DATA & DATABASE) ---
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

# --- SIDEBAR: PACKHOUSE & COLD STORAGE CONTROLS ---
st.sidebar.header("🛠️ Packhouse Control Panel")
input_date = st.sidebar.date_input("Active Pricing Date", value=date.today())
batch_kg = st.sidebar.number_input("Harvest Batch Size (kg)", min_value=100, max_value=50000, value=2000, step=100)
freight_mult = st.sidebar.slider("Freight Rate Multiplier", min_value=0.70, max_value=1.50, value=1.00, step=0.05)

st.sidebar.divider()
st.sidebar.header("❄️ Cold Storage Parameters")
hold_days = st.sidebar.slider("Target Holding Days", min_value=1, max_value=14, value=4)
rent_per_day = st.sidebar.number_input("Daily Cold-Room Rent (₹/kg/day)", min_value=0.10, max_value=5.00, value=0.45, step=0.05)
energy_per_day = st.sidebar.number_input("Energy & Precooling Cost (₹/kg/day)", min_value=0.05, max_value=3.00, value=0.15, step=0.05)
handling_fee = st.sidebar.number_input("In/Out Handling Fee (₹/kg)", min_value=0.00, max_value=10.00, value=1.20, step=0.10)
shrink_pct = st.sidebar.slider("Daily Dehydration / Grade Loss (%)", min_value=0.2, max_value=3.0, value=1.1, step=