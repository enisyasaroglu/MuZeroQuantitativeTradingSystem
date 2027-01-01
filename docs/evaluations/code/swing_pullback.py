# Swing Pullback: buy a short dip inside a longer uptrend, sell the recovery.
# Buy:  above the 200-day average and 5-day RSI below 30.
# Sell: 5-day RSI above 60, or below the 200-day average, or after 20 trading days.
# 20% in each open trade, scaled to 100% if more than five are open; the rest is cash.
# A strategy sees prices, not its positions, so it replays the rule over the last
# 120 days to know which trades are open. Pre-registered test:
# docs/evaluations/four_strategies_2026_12.md
REPLAY = 120

def initialize(context):
    context.lookback = 200 + REPLAY

def target_weights(context, data):
    prices = data.history()
    change = prices.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / 5, adjust=False).mean()
    loss = (-change.clip(upper=0)).ewm(alpha=1 / 5, adjust=False).mean()
    rsi5 = (100 * gain / (gain + loss)).fillna(50)
    uptrend = prices > prices.rolling(200).mean()

    open_trades = []
    for asset in data.assets:
        ups = uptrend[asset].to_numpy()[-REPLAY:]
        levels = rsi5[asset].to_numpy()[-REPLAY:]
        held = 0   # days since the purchase; 0 = no trade open
        for up, level in zip(ups, levels):
            if held:
                held += 1
                if level > 60 or not up or held > 20:
                    held = 0
            elif up and level < 30:
                held = 1
        if held:
            open_trades.append(asset)
    size = min(0.20, 1 / len(open_trades)) if open_trades else 0
    return {asset: size for asset in open_trades}
