import pandas as pd
import math


def check_golden_crossover(stock_data_htf, pulse_check_start_date):
    is_pulse_positive = ""
    is_candle_green = ""
    is_trend_up = ""

    if stock_data_htf is None or stock_data_htf.empty:
        return "No data", "No data", "No data"

    try:
        htf = stock_data_htf.copy()
        htf['EMA20'] = htf['close'].ewm(span=20, adjust=False).mean().round(2)
        htf['EMA50'] = htf['close'].ewm(span=50, adjust=False).mean().round(2)
        htf.dropna(subset=['EMA20', 'EMA50'], inplace=True)

        crossover_up = htf['EMA20'] > htf['EMA50']
        crossover_down = htf['EMA20'] < htf['EMA50']

        last_index_before = htf.index[htf.index < pulse_check_start_date]

        if not last_index_before.empty:
            idx = last_index_before[-1]

            if crossover_up.loc[idx]:
                is_pulse_positive = "True"
                is_candle_green = "True" if htf['close'].loc[idx] > htf['open'].loc[idx] else "False"
            elif crossover_down.loc[idx]:
                is_pulse_positive = "False"
                is_candle_green = "True" if htf['close'].loc[idx] > htf['open'].loc[idx] else "False"
            else:
                is_pulse_positive = "invalid pulse"
                is_candle_green = "invalid closing"

            latest_close = htf['close'].iloc[-1]
            ema20 = htf['EMA20']
            latest_low = htf['low'].iloc[-1]
            latest_high = htf['high'].iloc[-1]

            if (latest_close == ema20.iloc[-1] or
                    (latest_low <= ema20.iloc[-1] and latest_high >= ema20.iloc[-1])):
                is_trend_up = "None"
            elif len(ema20) >= 8 and latest_close > ema20.iloc[-8] and latest_close > ema20.iloc[-1]:
                is_trend_up = "True"
            elif len(ema20) >= 8 and latest_close < ema20.iloc[-8] and latest_close < ema20.iloc[-1]:
                is_trend_up = "False"
        else:
            is_pulse_positive = "No data"
    except Exception as e:
        is_pulse_positive = f"({e})"

    return is_pulse_positive, is_candle_green, is_trend_up


def is_overlap_less_than_50(stock_data, legin_candle_index):
    legin_body = stock_data['Candle_Body'].iloc[legin_candle_index]
    prev_body = stock_data['Candle_Body'].iloc[legin_candle_index - 1]
    return prev_body < legin_body * 0.50


def check_legout_covered_demand(stock_data, i, entry_index, total_risk, reward_value, first_legout_range, entry_price):
    legout_limit = (total_risk * (reward_value if reward_value == 3 else 5)) + entry_price
    first_legout_half = first_legout_range * 0.50

    if entry_index is not None:
        highest = stock_data['high'].iloc[i:entry_index + 1].max()
        return highest > legout_limit
    else:
        crossed = False
        for n in range(i, len(stock_data)):
            if not crossed:
                if stock_data['low'].iloc[n] <= first_legout_half:
                    crossed = True
            else:
                if stock_data['high'].iloc[n] > legout_limit:
                    return True
        return False


def check_legout_covered_supply(stock_data, i, entry_index, total_risk, reward_value, first_legout_range, entry_price):
    legout_limit = entry_price - (total_risk * (reward_value if reward_value == 3 else 5))
    first_legout_half = first_legout_range * 0.50

    if entry_index is not None:
        lowest = stock_data['low'].iloc[i:entry_index + 1].min()
        return lowest < legout_limit
    else:
        crossed = False
        for n in range(i, len(stock_data)):
            if not crossed:
                if stock_data['high'].iloc[n] >= first_legout_half:
                    crossed = True
            else:
                if stock_data['low'].iloc[n] < legout_limit:
                    return True
        return False


def capture_ohlc_data(stock_data, exit_index, i):
    start = max(0, i - 12)
    end = min(len(stock_data), (exit_index + 12) if exit_index is not None else (i + 12))
    ohlc = stock_data.iloc[start:end].reset_index().to_dict(orient='records')
    for r in ohlc:
        if 'datetime' in r:
            r['datetime'] = r['datetime'].strftime('%Y-%m-%d %H:%M:%S')
    return ohlc


def find_zones(ticker, exchange, stock_data, stock_data_htf, interval_key,
               max_base_candles=1, reward_value=3, zone_distance_pct=10,
               scan_demand=True, scan_supply=True,
               fresh_allowed=True, target_allowed=False, stoploss_allowed=False,
               filters=None):

    if filters is None:
        filters = {}

    patterns = []

    if stock_data is None or len(stock_data) < 3:
        return []

    for i in range(len(stock_data) - 1, 2, -1):
        # ===== DEMAND ZONE DETECTION =====
        if scan_demand and _is_demand_legout(stock_data, i):
            zones = _detect_demand_zone(
                ticker, exchange, stock_data, stock_data_htf, interval_key,
                i, max_base_candles, reward_value, zone_distance_pct,
                fresh_allowed, target_allowed, stoploss_allowed, filters
            )
            patterns.extend(zones)

        # ===== SUPPLY ZONE DETECTION =====
        if scan_supply and _is_supply_legout(stock_data, i):
            zones = _detect_supply_zone(
                ticker, exchange, stock_data, stock_data_htf, interval_key,
                i, max_base_candles, reward_value, zone_distance_pct,
                fresh_allowed, target_allowed, stoploss_allowed, filters
            )
            patterns.extend(zones)

    return patterns


def _is_demand_legout(data, i):
    return (data['close'].iloc[i] > data['open'].iloc[i] and
            data['TR'].iloc[i] > data['ATR'].iloc[i] and
            data['open'].iloc[i] >= data['close'].iloc[i - 1])


def _is_supply_legout(data, i):
    return (data['open'].iloc[i] > data['close'].iloc[i] and
            data['TR'].iloc[i] > data['ATR'].iloc[i] and
            data['open'].iloc[i] <= data['close'].iloc[i - 1])


def _detect_demand_zone(ticker, exchange, stock_data, stock_data_htf, interval_key,
                        i, max_base_candles, reward_value, zone_distance_pct,
                        fresh_allowed, target_allowed, stoploss_allowed, filters):
    results = []
    first_legout_open = stock_data['open'].iloc[i]
    first_legout_body = abs(stock_data['close'].iloc[i] - stock_data['open'].iloc[i])
    first_legout_range = stock_data['high'].iloc[i] - stock_data['low'].iloc[i]

    if first_legout_body < 0.5 * first_legout_range:
        return results

    for base_count in range(1, max_base_candles + 1):
        high_prices = []
        low_prices = []
        base_found = 0

        legin_idx = i - (base_count + 1)
        if legin_idx < 0:
            continue

        legin_body = stock_data['Candle_Body'].iloc[legin_idx]
        legin_range = stock_data['Candle_Range'].iloc[legin_idx]

        for k in range(1, base_count + 1):
            base_idx = i - k
            if base_idx < 0:
                continue
            if (stock_data['ATR'].iloc[base_idx] > stock_data['TR'].iloc[base_idx] and
                    legin_body >= 0.50 * legin_range and
                    stock_data['TR'].iloc[legin_idx] > 0.8 * stock_data['ATR'].iloc[legin_idx]):
                base_found += 1
                high_prices.append(stock_data['high'].iloc[base_idx])
                low_prices.append(stock_data['low'].iloc[base_idx])

        if base_found != base_count or not high_prices:
            continue

        max_high = max(high_prices)
        min_low = min(low_prices)
        base_range = max_high - min_low
        legout_range_124 = stock_data['high'].iloc[i] - stock_data['close'].iloc[i - 1]

        condition_met = False
        legout_count = 0
        actual_legout_range = None

        if (legin_range >= 1.5 * base_range and
                legout_range_124 >= 2 * legin_range and
                stock_data['low'].iloc[i] >= stock_data['low'].iloc[legin_idx]):
            legout_count = 1
            condition_met = True
        else:
            last_legout_high = []
            j = i + 1
            while j < min(i + 3, len(stock_data)):
                if stock_data['close'].iloc[j] <= stock_data['open'].iloc[j]:
                    break
                if j == i + 1:
                    if (stock_data['open'].iloc[j] >= 0.10 * stock_data['close'].iloc[i] and
                            stock_data['low'].iloc[j] >= 0.50 * stock_data['Candle_Range'].iloc[i]):
                        last_legout_high.append(stock_data['high'].iloc[j])
                elif j == i + 2:
                    if stock_data['low'].iloc[j] >= stock_data['low'].iloc[i + 1]:
                        last_legout_high.append(stock_data['high'].iloc[j])
                j += 1

            if last_legout_high:
                actual_legout_range = max(last_legout_high) - stock_data['close'].iloc[i - 1]
                if (legin_range >= 1.5 * base_range and
                        actual_legout_range >= 2 * legin_range and
                        stock_data['low'].iloc[i] >= stock_data['low'].iloc[legin_idx]):
                    legout_count = (j - i) + 1
                    condition_met = True

        if not condition_met:
            continue

        is_daily = interval_key in ('1D', '1W', '1M')
        fmt = '%Y-%m-%d' if is_daily else '%Y-%m-%d %H:%M:%S'
        legin_date = stock_data.index[legin_idx].strftime(fmt)
        legout_date = stock_data.index[i].strftime(fmt)

        legout_candle_range = actual_legout_range if actual_legout_range else legout_range_124

        total_risk = max_high - min_low
        minimum_target = (total_risk * reward_value) + max_high
        start_idx = (j + 1 if actual_legout_range else i + 1) if 'j' in dir() else i + 1

        entry_occurred = False
        entry_date = None
        entry_index = None
        exit_date = None
        exit_index = None
        zone_status = None

        for m in range(start_idx, len(stock_data)):
            if not entry_occurred:
                if stock_data['low'].iloc[m] <= max_high:
                    entry_occurred = True
                    entry_index = m
                    entry_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                    if stock_data['low'].iloc[m] < min_low:
                        exit_index = m
                        exit_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                        zone_status = 'Stop loss'
                        break
                    elif stock_data['high'].iloc[m] >= minimum_target:
                        exit_index = m
                        exit_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                        zone_status = 'Target'
                        break
                elif min(stock_data['low'].iloc[start_idx:]) > max_high:
                    zone_status = 'Fresh'
                    break
            else:
                if stock_data['low'].iloc[m] < min_low:
                    exit_index = m
                    exit_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                    zone_status = 'Stop loss'
                    break
                elif stock_data['high'].iloc[m] >= minimum_target:
                    exit_index = m
                    exit_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                    zone_status = 'Target'
                    break

        if zone_status is None:
            zone_status = 'Fresh'

        if not ((fresh_allowed and zone_status == 'Fresh') or
                (target_allowed and zone_status == 'Target') or
                (stoploss_allowed and zone_status == 'Stop loss')):
            continue

        latest_close = round(stock_data['close'].iloc[-1], 2)
        zone_distance = (math.floor(latest_close) - max_high) / max_high * 100 if max_high > 0 else 0

        if abs(zone_distance) > zone_distance_pct:
            continue

        pattern_name = 'DZ(DBR)' if stock_data['open'].iloc[legin_idx] > stock_data['close'].iloc[legin_idx] else 'DZ(RBR)'

        white_area = _check_white_area_demand(stock_data, i)
        legin_not_covered = _check_legin_covered(stock_data, legin_idx)
        legout_formation = 'True' if first_legout_open <= stock_data['close'].iloc[legin_idx] + legin_body else 'False'
        wick_in_legin = _check_wick_demand(stock_data, legin_idx)
        legin_tr_check = 'True' if stock_data['TR'].iloc[legin_idx] > stock_data['ATR'].iloc[legin_idx] else 'False'
        legout_covered = 'True' if check_legout_covered_demand(stock_data, i, entry_index, total_risk, reward_value, first_legout_range, max_high) else 'False'
        one_two_ka_four = 'True' if legin_range >= 2 * base_range else 'False'

        pulse_date = entry_date if entry_date else pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')
        is_pulse, is_green, is_trend = check_golden_crossover(stock_data_htf, pulse_date)

        ohlc_data = capture_ohlc_data(stock_data, exit_index, i)

        if _passes_filters(filters, white_area, legin_not_covered, legout_formation,
                           wick_in_legin, legin_tr_check, legout_covered, one_two_ka_four,
                           legout_count):
            results.append({
                'symbol': ticker,
                'exchange': exchange,
                'timeframe': interval_key,
                'zone_status': zone_status,
                'zone_type': pattern_name,
                'entry_price': max_high,
                'stop_loss': min_low,
                'target': round(minimum_target, 2),
                'legin_date': legin_date,
                'base_count': base_found,
                'legout_count': legout_count,
                'legout_date': legout_date,
                'entry_date': entry_date,
                'exit_date': exit_date,
                'zone_distance': round(zone_distance, 2),
                'is_pulse_positive': is_pulse,
                'is_candle_green': is_green,
                'is_trend_up': is_trend,
                'is_white_area': white_area,
                'legin_not_covered': legin_not_covered,
                'is_legout_formation': legout_formation,
                'is_wick_in_legin': wick_in_legin,
                'is_legin_tr_pass': legin_tr_check,
                'is_legout_covered': legout_covered,
                'is_one_two_ka_four': one_two_ka_four,
                'latest_close': latest_close,
                'ohlc_data': ohlc_data,
            })

    return results


def _detect_supply_zone(ticker, exchange, stock_data, stock_data_htf, interval_key,
                        i, max_base_candles, reward_value, zone_distance_pct,
                        fresh_allowed, target_allowed, stoploss_allowed, filters):
    results = []
    first_legout_open = stock_data['open'].iloc[i]
    first_legout_body = abs(stock_data['close'].iloc[i] - stock_data['open'].iloc[i])
    first_legout_range = stock_data['high'].iloc[i] - stock_data['low'].iloc[i]

    if first_legout_body < 0.5 * first_legout_range:
        return results

    for base_count in range(1, max_base_candles + 1):
        high_prices = []
        low_prices = []
        base_found = 0

        legin_idx = i - (base_count + 1)
        if legin_idx < 0:
            continue

        legin_body = stock_data['Candle_Body'].iloc[legin_idx]
        legin_range = stock_data['Candle_Range'].iloc[legin_idx]

        for k in range(1, base_count + 1):
            base_idx = i - k
            if base_idx < 0:
                continue
            if (stock_data['ATR'].iloc[base_idx] > stock_data['TR'].iloc[base_idx] and
                    legin_body >= 0.50 * legin_range and
                    stock_data['TR'].iloc[legin_idx] > 0.8 * stock_data['ATR'].iloc[legin_idx]):
                base_found += 1
                high_prices.append(stock_data['high'].iloc[base_idx])
                low_prices.append(stock_data['low'].iloc[base_idx])

        if base_found != base_count or not low_prices:
            continue

        max_high = max(high_prices)
        min_low = min(low_prices)
        base_range = max_high - min_low
        legout_range_124 = stock_data['close'].iloc[i - 1] - stock_data['low'].iloc[i]

        condition_met = False
        legout_count = 0
        actual_legout_range = None

        if (legin_range >= 1.5 * base_range and
                legout_range_124 >= 2 * legin_range and
                stock_data['high'].iloc[i] <= stock_data['high'].iloc[legin_idx]):
            legout_count = 1
            condition_met = True
        else:
            last_legout_low = []
            j = i + 1
            while j < min(i + 3, len(stock_data)):
                if stock_data['open'].iloc[j] <= stock_data['close'].iloc[j]:
                    break
                if j == i + 1:
                    if (stock_data['open'].iloc[j] <= 0.10 * stock_data['close'].iloc[i] and
                            stock_data['high'].iloc[j] <= 0.50 * stock_data['Candle_Range'].iloc[i]):
                        last_legout_low.append(stock_data['low'].iloc[j])
                elif j == i + 2:
                    if stock_data['high'].iloc[j] <= stock_data['high'].iloc[i + 1]:
                        last_legout_low.append(stock_data['low'].iloc[j])
                j += 1

            if last_legout_low:
                actual_legout_range = abs(min(last_legout_low) - stock_data['close'].iloc[i - 1])
                if (legin_range >= 1.5 * base_range and
                        actual_legout_range >= 2 * legin_range and
                        stock_data['high'].iloc[i] <= stock_data['high'].iloc[legin_idx]):
                    legout_count = (j - i) + 1
                    condition_met = True

        if not condition_met:
            continue

        is_daily = interval_key in ('1D', '1W', '1M')
        fmt = '%Y-%m-%d' if is_daily else '%Y-%m-%d %H:%M:%S'
        legin_date = stock_data.index[legin_idx].strftime(fmt)
        legout_date = stock_data.index[i].strftime(fmt)

        legout_candle_range = actual_legout_range if actual_legout_range else legout_range_124

        total_risk = max_high - min_low
        minimum_target = min_low - (total_risk * reward_value)
        start_idx = (j + 1 if actual_legout_range else i + 1) if 'j' in dir() else i + 1

        entry_occurred = False
        entry_date = None
        entry_index = None
        exit_date = None
        exit_index = None
        zone_status = None

        for m in range(start_idx, len(stock_data)):
            if not entry_occurred:
                if stock_data['high'].iloc[m] >= min_low:
                    entry_occurred = True
                    entry_index = m
                    entry_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                    if stock_data['high'].iloc[m] > max_high:
                        exit_index = m
                        exit_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                        zone_status = 'Stop loss'
                        break
                    elif stock_data['low'].iloc[m] <= minimum_target:
                        exit_index = m
                        exit_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                        zone_status = 'Target'
                        break
                elif max(stock_data['high'].iloc[start_idx:]) < min_low:
                    zone_status = 'Fresh'
                    break
            else:
                if stock_data['high'].iloc[m] > max_high:
                    exit_index = m
                    exit_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                    zone_status = 'Stop loss'
                    break
                elif stock_data['low'].iloc[m] <= minimum_target:
                    exit_index = m
                    exit_date = stock_data.index[m].strftime('%Y-%m-%d %H:%M:%S')
                    zone_status = 'Target'
                    break

        if zone_status is None:
            zone_status = 'Fresh'

        if not ((fresh_allowed and zone_status == 'Fresh') or
                (target_allowed and zone_status == 'Target') or
                (stoploss_allowed and zone_status == 'Stop loss')):
            continue

        latest_close = round(stock_data['close'].iloc[-1], 2)
        zone_distance = (min_low - math.floor(latest_close)) / min_low * 100 if min_low > 0 else 0

        if abs(zone_distance) > zone_distance_pct:
            continue

        pattern_name = 'SZ(DBD)' if stock_data['open'].iloc[legin_idx] < stock_data['close'].iloc[legin_idx] else 'SZ(RBD)'

        white_area = _check_white_area_supply(stock_data, i)
        legin_not_covered = _check_legin_covered(stock_data, legin_idx)
        legout_formation = 'True' if first_legout_open >= stock_data['close'].iloc[legin_idx] - legin_body else 'False'
        wick_in_legin = _check_wick_supply(stock_data, legin_idx)
        legin_tr_check = 'True' if stock_data['TR'].iloc[legin_idx] > stock_data['ATR'].iloc[legin_idx] else 'False'
        legout_covered = 'True' if check_legout_covered_supply(stock_data, i, entry_index, total_risk, reward_value, first_legout_range, min_low) else 'False'
        one_two_ka_four = 'True' if legin_range >= 2 * base_range else 'False'

        pulse_date = entry_date if entry_date else pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')
        is_pulse, is_green, is_trend = check_golden_crossover(stock_data_htf, pulse_date)

        ohlc_data = capture_ohlc_data(stock_data, exit_index, i)

        if _passes_filters(filters, white_area, legin_not_covered, legout_formation,
                           wick_in_legin, legin_tr_check, legout_covered, one_two_ka_four,
                           legout_count):
            results.append({
                'symbol': ticker,
                'exchange': exchange,
                'timeframe': interval_key,
                'zone_status': zone_status,
                'zone_type': pattern_name,
                'entry_price': min_low,
                'stop_loss': max_high,
                'target': round(minimum_target, 2),
                'legin_date': legin_date,
                'base_count': base_found,
                'legout_count': legout_count,
                'legout_date': legout_date,
                'entry_date': entry_date,
                'exit_date': exit_date,
                'zone_distance': round(zone_distance, 2),
                'is_pulse_positive': is_pulse,
                'is_candle_green': is_green,
                'is_trend_up': is_trend,
                'is_white_area': white_area,
                'legin_not_covered': legin_not_covered,
                'is_legout_formation': legout_formation,
                'is_wick_in_legin': wick_in_legin,
                'is_legin_tr_pass': legin_tr_check,
                'is_legout_covered': legout_covered,
                'is_one_two_ka_four': one_two_ka_four,
                'latest_close': latest_close,
                'ohlc_data': ohlc_data,
            })

    return results


def _check_white_area_demand(data, i):
    if data['close'].iloc[i - 1] > data['open'].iloc[i - 1]:
        return 'True' if data['open'].iloc[i] >= data['close'].iloc[i - 1] else 'False'
    else:
        return 'True' if data['open'].iloc[i] >= data['open'].iloc[i - 1] else 'False'


def _check_white_area_supply(data, i):
    if data['close'].iloc[i - 1] < data['open'].iloc[i - 1]:
        return 'True' if data['open'].iloc[i] <= data['close'].iloc[i - 1] else 'False'
    else:
        return 'True' if data['open'].iloc[i] <= data['open'].iloc[i - 1] else 'False'


def _check_legin_covered(data, legin_idx):
    if legin_idx < 1:
        return 'True'
    opposite = ((data['close'].iloc[legin_idx] > data['open'].iloc[legin_idx] and
                 data['close'].iloc[legin_idx - 1] < data['open'].iloc[legin_idx - 1]) or
                (data['close'].iloc[legin_idx] < data['open'].iloc[legin_idx] and
                 data['close'].iloc[legin_idx - 1] > data['open'].iloc[legin_idx - 1]))
    if opposite:
        return 'True' if is_overlap_less_than_50(data, legin_idx) else 'False'
    return 'True'


def _check_wick_demand(data, legin_idx):
    if ((data['close'].iloc[legin_idx] > data['open'].iloc[legin_idx] and
         data['high'].iloc[legin_idx] > data['close'].iloc[legin_idx]) or
            (data['open'].iloc[legin_idx] > data['close'].iloc[legin_idx] and
             data['low'].iloc[legin_idx] < data['close'].iloc[legin_idx])):
        return 'True'
    return 'False'


def _check_wick_supply(data, legin_idx):
    if ((data['open'].iloc[legin_idx] > data['close'].iloc[legin_idx] and
         data['low'].iloc[legin_idx] < data['close'].iloc[legin_idx]) or
            (data['close'].iloc[legin_idx] > data['open'].iloc[legin_idx] and
             data['high'].iloc[legin_idx] > data['close'].iloc[legin_idx])):
        return 'True'
    return 'False'


def _passes_filters(filters, white_area, legin_covered, legout_formation,
                    wick_in_legin, legin_tr, legout_covered, one_two_ka_four,
                    legout_count):
    if filters.get('check_white_area') and white_area != 'True':
        return False
    if filters.get('check_legin_covered') and legin_covered != 'True':
        return False
    if filters.get('check_legout_formation') and legout_formation != 'True':
        return False
    if filters.get('check_wick_in_legin') and wick_in_legin != 'True':
        return False
    if filters.get('check_tr_gt_atr') and legin_tr != 'True':
        return False
    if filters.get('check_legout_covered') and legout_covered != 'True':
        return False
    if filters.get('check_one_two_ka_four') and one_two_ka_four != 'True':
        return False
    if filters.get('include_1_legout_only') and legout_count != 1:
        return False
    if filters.get('include_3_legout_only') and legout_count < 3:
        return False
    return True
