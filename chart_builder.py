import plotly.graph_objects as go
import pandas as pd


def build_zone_chart(zone_data):
    ohlc = zone_data.get('ohlc_data', [])
    if not ohlc:
        return None

    df = pd.DataFrame(ohlc)
    if 'datetime' not in df.columns:
        return None

    df['datetime'] = pd.to_datetime(df['datetime'])

    is_demand = zone_data['zone_type'].startswith('DZ')

    fig = go.Figure()

    fig.add_trace(go.Candlestick(
        x=df['datetime'],
        open=df['open'],
        high=df['high'],
        low=df['low'],
        close=df['close'],
        name='Price',
        increasing_line_color='#26a69a',
        decreasing_line_color='#ef5350',
    ))

    entry_price = zone_data['entry_price']
    stop_loss = zone_data['stop_loss']
    target = zone_data['target']

    zone_color = 'rgba(76, 175, 80, 0.15)' if is_demand else 'rgba(244, 67, 54, 0.15)'
    zone_border = 'rgba(76, 175, 80, 0.6)' if is_demand else 'rgba(244, 67, 54, 0.6)'

    if is_demand:
        zone_top = entry_price
        zone_bottom = stop_loss
    else:
        zone_top = stop_loss
        zone_bottom = entry_price

    fig.add_hrect(
        y0=zone_bottom, y1=zone_top,
        fillcolor=zone_color,
        line=dict(color=zone_border, width=1),
        annotation_text=f"{'Demand' if is_demand else 'Supply'} Zone",
        annotation_position="top left",
    )

    fig.add_hline(
        y=entry_price, line_dash="dash",
        line_color="#2196F3", line_width=1,
        annotation_text=f"Entry: {entry_price}",
        annotation_position="bottom right",
    )
    fig.add_hline(
        y=stop_loss, line_dash="dash",
        line_color="#F44336", line_width=1,
        annotation_text=f"SL: {stop_loss}",
        annotation_position="bottom right",
    )
    fig.add_hline(
        y=target, line_dash="dash",
        line_color="#4CAF50", line_width=1,
        annotation_text=f"Target: {target}",
        annotation_position="bottom right",
    )

    status_colors = {
        'Fresh': '#4CAF50',
        'Target': '#2196F3',
        'Stop loss': '#F44336',
    }
    status = zone_data.get('zone_status', '')
    status_color = status_colors.get(status, '#999')

    fig.update_layout(
        title=dict(
            text=f"{zone_data['symbol']} | {zone_data['timeframe']} | {zone_data['zone_type']} | "
                 f"<span style='color:{status_color}'>{status}</span>",
            x=0.5,
        ),
        xaxis_title="Date",
        yaxis_title="Price",
        template="plotly_dark",
        xaxis_rangeslider_visible=False,
        height=450,
        margin=dict(l=60, r=60, t=60, b=40),
        showlegend=False,
    )

    return fig
