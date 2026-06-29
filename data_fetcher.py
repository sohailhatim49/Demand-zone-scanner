import pandas as pd
import pytz
from tvDatafeed import TvDatafeed, Interval

pd.set_option('future.no_silent_downcasting', True)

INTERVAL_MAP = {
    "1 Minute": Interval.in_1_minute,
    "3 Minutes": Interval.in_3_minute,
    "5 Minutes": Interval.in_5_minute,
    "10 Minutes": Interval.in_5_minute,
    "15 Minutes": Interval.in_15_minute,
    "30 Minutes": Interval.in_30_minute,
    "1 Hour": Interval.in_1_hour,
    "75 Minutes": Interval.in_15_minute,
    "2 Hours": Interval.in_2_hour,
    "125 Minutes": Interval.in_5_minute,
    "1 Day": Interval.in_daily,
    "1 Week": Interval.in_weekly,
    "1 Month": Interval.in_monthly,
}

HTF_INTERVAL_MAP = {
    "1 Minute": Interval.in_15_minute,
    "3 Minutes": Interval.in_1_hour,
    "5 Minutes": Interval.in_1_hour,
    "10 Minutes": Interval.in_daily,
    "15 Minutes": Interval.in_daily,
    "30 Minutes": Interval.in_daily,
    "1 Hour": Interval.in_weekly,
    "75 Minutes": Interval.in_weekly,
    "2 Hours": Interval.in_weekly,
    "125 Minutes": Interval.in_weekly,
    "1 Day": Interval.in_monthly,
    "1 Week": Interval.in_monthly,
    "1 Month": Interval.in_monthly,
}

RESAMPLE_RULES = {
    "10 Minutes": "10min",
    "75 Minutes": "75min",
    "125 Minutes": "125min",
}

NEEDS_RESAMPLE = set(RESAMPLE_RULES.keys())

INTERVAL_KEY_MAP = {
    "1 Minute": "1m",
    "3 Minutes": "3m",
    "5 Minutes": "5m",
    "10 Minutes": "10m",
    "15 Minutes": "15m",
    "30 Minutes": "30m",
    "1 Hour": "1h",
    "75 Minutes": "75m",
    "2 Hours": "2h",
    "125 Minutes": "125m",
    "1 Day": "1D",
    "1 Week": "1W",
    "1 Month": "1M",
}


def calculate_atr(stock_data, length=14):
    stock_data = stock_data.copy()
    stock_data['previous_close'] = stock_data['close'].shift(1)
    stock_data['tr1'] = abs(stock_data['high'] - stock_data['low'])
    stock_data['tr2'] = abs(stock_data['high'] - stock_data['previous_close'])
    stock_data['tr3'] = abs(stock_data['low'] - stock_data['previous_close'])
    stock_data['TR'] = stock_data[['tr1', 'tr2', 'tr3']].max(axis=1)

    alpha = 1 / length
    stock_data['ATR'] = stock_data['TR'].ewm(alpha=alpha, adjust=False).mean()
    stock_data['Candle_Range'] = stock_data['high'] - stock_data['low']
    stock_data['Candle_Body'] = abs(stock_data['close'] - stock_data['open'])

    stock_data.drop(columns=['tr1', 'tr2', 'tr3', 'previous_close'], inplace=True)
    return stock_data.round(2)


def _fetch_raw(tv, symbol, exchange, interval, n_bars, fut_contract=None):
    try:
        if fut_contract:
            data = tv.get_hist(
                symbol=symbol, exchange=exchange,
                interval=interval, n_bars=n_bars,
                fut_contract=fut_contract,
            )
        else:
            data = tv.get_hist(
                symbol=symbol, exchange=exchange,
                interval=interval, n_bars=n_bars,
            )
        if data is not None and not data.empty:
            if data.index.tz is None:
                data.index = data.index.tz_localize('UTC').tz_convert('Asia/Kolkata')
            return data.round(2)
    except Exception as e:
        print(f"Error fetching {symbol}: {e}")
    return None


def fetch_stock_data(symbol, exchange, interval_label, n_bars=5000, fut_contract=None):
    tv = TvDatafeed()
    interval_enum = INTERVAL_MAP[interval_label]
    htf_enum = HTF_INTERVAL_MAP[interval_label]

    if interval_label in NEEDS_RESAMPLE:
        raw = _fetch_raw(tv, symbol, exchange, interval_enum, n_bars, fut_contract)
        if raw is None or raw.empty:
            return None, None

        rule = RESAMPLE_RULES[interval_label]
        stock_data = raw.resample(
            rule=rule, closed='left', label='left', origin=raw.index.min()
        ).agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum',
        }).dropna().round(2)
    else:
        stock_data = _fetch_raw(tv, symbol, exchange, interval_enum, n_bars, fut_contract)

    if stock_data is None or stock_data.empty:
        return None, None

    stock_data = calculate_atr(stock_data)

    htf_data = _fetch_raw(tv, symbol, exchange, htf_enum, n_bars, fut_contract)

    return stock_data, htf_data


def parse_symbol(symbol_str):
    symbol_str = symbol_str.strip()
    if ':' in symbol_str:
        exchange, symbol = symbol_str.split(':', 1)
        return symbol, exchange
    return symbol_str, 'NSE'
