# 60/40: 60% US stocks (SPY), 40% US bonds (AGG), rebalanced monthly.
# The standard professional benchmark for a balanced portfolio. It makes no forecasts.
def initialize(context):
    context.lookback = 1

def target_weights(context, data):
    return {"SPY": 0.60, "AGG": 0.40}
