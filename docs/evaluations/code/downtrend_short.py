# Downtrend Short: hold SH (it rises when the S&P 500 falls) only in a confirmed
# downtrend: SPY below its 200-day average, and its 50-day average below that too.
# Otherwise stay in cash. Needs SPY and SH. Pre-registered test:
# docs/evaluations/four_strategies_2026_12.md
def initialize(context):
    context.lookback = 200

def target_weights(context, data):
    spy = data.history()["SPY"]
    slow = spy.iloc[-200:].mean()
    fast = spy.iloc[-50:].mean()
    downtrend = spy.iloc[-1] < slow and fast < slow
    return {"SH": 1.0} if downtrend else {}
