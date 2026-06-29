import streamlit as st
import pandas as pd
from data_fetcher import fetch_stock_data, parse_symbol, INTERVAL_KEY_MAP
from zone_detector import find_zones
from chart_builder import build_zone_chart
from stock_lists import STOCK_LISTS, DEFAULT_CUSTOM_SYMBOLS

st.set_page_config(page_title="Demand & Supply Zone Scanner", layout="wide")

st.header("Demand-Supply Zone Scanner")
st.caption("Find high quality demand-supply zones in few minutes with this powerful zone scanner!")

# --- Script Type ---
script_type = st.radio(
    "Select Script Type",
    list(STOCK_LISTS.keys()),
    horizontal=True,
)

if script_type == "Custom Symbol":
    default_symbols = DEFAULT_CUSTOM_SYMBOLS
else:
    default_symbols = ", ".join(STOCK_LISTS[script_type])

symbols_input = st.text_area(
    "You can edit these symbols if needed (comma-separated):",
    value=default_symbols,
    height=80,
)

# --- Parameters ---
col1, col2 = st.columns(2)
with col1:
    max_base_candles = st.number_input("Select max_base_candles", min_value=1, max_value=10, value=1)
with col2:
    zone_distance_pct = st.number_input("Current price to zone entry price distance in %", min_value=1, max_value=100, value=10)

# --- Time Intervals ---
col_intervals, col_statuses = st.columns(2)

with col_intervals:
    with st.expander("Select Time Intervals"):
        st.caption("Choose the time intervals you want to scan:")
        all_intervals = ["1 Minute", "5 Minutes", "15 Minutes", "30 Minutes",
                         "1 Hour", "2 Hours", "1 Day", "1 Week", "1 Month"]
        select_all_intervals = st.checkbox("Select All Intervals", key="all_int")
        selected_intervals = []
        for interval in all_intervals:
            checked = st.checkbox(interval, value=select_all_intervals, key=f"int_{interval}")
            if checked:
                selected_intervals.append(interval)

with col_statuses:
    with st.expander("Select Zone Statuses"):
        st.caption("Choose the zone statuses you want to scan:")
        select_all_statuses = st.checkbox("Select All Statuses", key="all_stat")
        fresh = st.checkbox("Fresh Zone", value=True, key="fresh")
        target = st.checkbox("Target Zone", value=select_all_statuses, key="target")
        stoploss = st.checkbox("Stoploss Zone", value=select_all_statuses, key="stoploss")

# --- Zone Types & Validation ---
col_types, col_validation = st.columns(2)

with col_types:
    with st.expander("Select Zone Types"):
        st.caption("Choose the zone types you want to scan:")
        select_all_types = st.checkbox("Select All Types", value=True, key="all_types")
        scan_demand = st.checkbox("Scan Demand", value=True, key="demand")
        scan_supply = st.checkbox("Scan Supply", value=select_all_types, key="supply")

with col_validation:
    with st.expander("Select Validation Types"):
        st.caption("Choose the validation types you want to scan:")
        select_all_val = st.checkbox("Select All Validations", key="all_val")
        check_legin = st.checkbox("Check Candle Behind Legin Covered", value=select_all_val, key="v_legin")
        check_white = st.checkbox("Check White Area in Zone", value=select_all_val, key="v_white")
        check_legout_form = st.checkbox("Check Legout formation", value=select_all_val, key="v_legout_form")
        check_wick = st.checkbox("Check wick in legin", value=select_all_val, key="v_wick")
        check_time = st.checkbox("Include time validation", value=select_all_val, key="v_time")
        check_tr = st.checkbox("Include TR > ATR", value=select_all_val, key="v_tr")
        include_1_legout = st.checkbox("Include 1 legout only", value=False, key="v_1leg")
        include_3_legout = st.checkbox("Include 3 legout only", value=False, key="v_3leg")
        check_legout_cov = st.checkbox("Include legout covered check", value=select_all_val, key="v_legcov")
        check_124 = st.checkbox("Include one two ka four check", value=select_all_val, key="v_124")

# --- Scan Period ---
scan_period = st.slider("Select Scan period days", min_value=1, max_value=5000, value=365)

# --- Include chart ---
include_chart = st.checkbox("Include chart", value=True)

# --- Scan button ---
if st.button("Scan Now", type="primary", use_container_width=True):
    if not selected_intervals:
        st.warning("Please select at least one time interval.")
    elif not (fresh or target or stoploss):
        st.warning("Please select at least one zone status.")
    elif not (scan_demand or scan_supply):
        st.warning("Please select at least one zone type (Demand or Supply).")
    else:
        symbols = [s.strip() for s in symbols_input.split(",") if s.strip()]

        if not symbols:
            st.warning("Please enter at least one symbol.")
        else:
            filters = {
                'check_legin_covered': check_legin,
                'check_white_area': check_white,
                'check_legout_formation': check_legout_form,
                'check_wick_in_legin': check_wick,
                'check_tr_gt_atr': check_tr,
                'include_1_legout_only': include_1_legout,
                'include_3_legout_only': include_3_legout,
                'check_legout_covered': check_legout_cov,
                'check_one_two_ka_four': check_124,
            }

            n_bars = min(scan_period * 10, 5000)

            all_zones = []
            total = len(symbols) * len(selected_intervals)
            progress = st.progress(0, text="Scanning...")
            count = 0

            for sym_str in symbols:
                symbol, exchange = parse_symbol(sym_str)

                for interval_label in selected_intervals:
                    count += 1
                    progress.progress(
                        count / total,
                        text=f"Scanning {symbol} ({exchange}) - {interval_label}... ({count}/{total})"
                    )

                    try:
                        stock_data, htf_data = fetch_stock_data(
                            symbol, exchange, interval_label, n_bars=n_bars
                        )

                        if stock_data is None or stock_data.empty:
                            continue

                        interval_key = INTERVAL_KEY_MAP[interval_label]

                        zones = find_zones(
                            ticker=symbol,
                            exchange=exchange,
                            stock_data=stock_data,
                            stock_data_htf=htf_data,
                            interval_key=interval_key,
                            max_base_candles=max_base_candles,
                            reward_value=3,
                            zone_distance_pct=zone_distance_pct,
                            scan_demand=scan_demand,
                            scan_supply=scan_supply,
                            fresh_allowed=fresh,
                            target_allowed=target,
                            stoploss_allowed=stoploss,
                            filters=filters,
                        )
                        all_zones.extend(zones)

                    except Exception as e:
                        st.warning(f"Error scanning {symbol} ({interval_label}): {e}")

            progress.empty()

            if not all_zones:
                st.info("No zones found with the selected criteria. Try adjusting your filters.")
            else:
                st.success(f"Found {len(all_zones)} zone(s)!")

                display_cols = [
                    'symbol', 'exchange', 'timeframe', 'zone_status', 'zone_type',
                    'entry_price', 'stop_loss', 'target', 'latest_close', 'zone_distance',
                    'legin_date', 'legout_date', 'entry_date', 'exit_date',
                    'base_count', 'legout_count',
                    'is_pulse_positive', 'is_trend_up',
                    'is_white_area', 'legin_not_covered', 'is_legout_formation',
                    'is_wick_in_legin', 'is_legin_tr_pass', 'is_legout_covered',
                    'is_one_two_ka_four',
                ]

                df = pd.DataFrame(all_zones)
                available_cols = [c for c in display_cols if c in df.columns]
                st.dataframe(df[available_cols], use_container_width=True, hide_index=True)

                if include_chart:
                    st.subheader("Zone Charts")
                    for idx, zone in enumerate(all_zones):
                        fig = build_zone_chart(zone)
                        if fig:
                            st.plotly_chart(fig, use_container_width=True, key=f"chart_{idx}")
