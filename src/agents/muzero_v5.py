"""
MuZero version five: decide each week how much of the market to hold, from 50% to 150%.

Rules and checks: docs/evaluations/muzero_v5.md. A network turns what is known at the close into a
hidden state; a learned model steps that state forward a week at a time and predicts what the next
eight weeks' rewards depend on: the market's return above cash and its variance. The planner then
searches every path of the five holdings over those weeks, after costs and a charge for risk.
"""

import numpy as np
import torch

HOLDINGS = np.array([0.5, 0.75, 1.0, 1.25, 1.5])
WEEKS = 8                            # planned ahead
COST, SPREAD = 0.0012, 0.015         # of what is traded; a year above cash on borrowed money
YEAR = 252
COPIES, FOLDS = 10, 5                # each copy leaves out one fifth of the training years
HIDDEN, EPOCHS, LEARNING_RATE, WEIGHT_DECAY = 16, 45, 0.01, 1.0  # chosen on practice markets only
DRIFT = 0.125                        # a holding this far from its choice is put back


def _sum(x, n):
    """Sum of the last n values, not a number for the first n - 1."""
    total = np.cumsum(np.r_[0.0, x])
    out = np.full(len(x), np.nan)
    out[n - 1:] = total[n:] - total[:-n]
    return out


def inputs(returns, cash):
    """(days, 10) known at each close: four volatilities, three returns, distance from the 200-day
    average and from the five-year peak, and the Treasury bill rate."""
    logs = np.log1p(returns)
    level = np.cumsum(logs)
    wild = [np.log(_sum(returns ** 2, n) / n + 1e-8) / 2 for n in (5, 15, 63, YEAR)]
    year = np.exp(wild[3])
    moves = [_sum(logs, n) / (year * n ** 0.5) for n in (21, 126, YEAR)]
    average = (level - _sum(level, 200) / 200) / (year * 200 ** 0.5)
    peak = np.array([level[max(0, i - 5 * YEAR + 1):i + 1].max() for i in range(len(level))])
    return np.column_stack([*wild, *moves, average, level - peak, cash * YEAR])


def outcomes(returns, cash, weeks):
    """(checks, WEEKS) the market's return above cash and its variance in each week after a check,
    counted from the close at which the check's order fills. Not a number once the data ends."""
    excess, square = np.r_[0.0, np.cumsum(returns - cash)], np.r_[0.0, np.cumsum(returns ** 2)]
    fills = np.array(weeks) + 1
    gain, risk = (np.full((len(weeks), WEEKS), np.nan) for _ in range(2))
    for k in range(WEEKS):
        rows = np.arange(len(weeks) - k - 1)
        a, b = fills[rows + k] + 1, fills[rows + k + 1] + 1
        inside = b <= len(returns)
        gain[rows[inside], k] = excess[b[inside]] - excess[a[inside]]
        risk[rows[inside], k] = square[b[inside]] - square[a[inside]]
    return gain, risk


class Network(torch.nn.Module):
    """Ten copies side by side: hidden state, one learned step a week, and two forecasts from each state."""

    def __init__(self, features, copies=COPIES, seed=0):
        super().__init__()
        make = torch.Generator().manual_seed(seed)

        def weight(a, b, scale=1.0):
            return torch.nn.Parameter(torch.randn(copies, a, b, generator=make) * scale / a ** 0.5)

        self.see, self.see0 = weight(features, HIDDEN), torch.nn.Parameter(torch.zeros(copies, 1, HIDDEN))
        self.step, self.step0 = weight(HIDDEN, HIDDEN, 0.1), torch.nn.Parameter(torch.zeros(copies, 1, HIDDEN))
        self.tell, self.tell0 = weight(HIDDEN, 2, 0.1), torch.nn.Parameter(torch.zeros(copies, 1, 2))

    def forward(self, x):
        """x: (rows, features) -> (copies, rows, WEEKS, 2)"""
        state = torch.tanh(x @ self.see + self.see0)
        said = []
        for _ in range(WEEKS):
            said.append(state @ self.tell + self.tell0)
            state = torch.tanh(state + state @ self.step + self.step0)
        return torch.stack(said, dim=2)


class Agent:
    def __init__(self, charge=None):
        self.charge = charge  # for risk; found by `calibrate` when None

    def fit(self, x, gain, risk, seed=0):
        """Learn from checks whose eight weeks have all ended. `x`: inputs at each check."""
        ready = np.isfinite(x).all(axis=1) & np.isfinite(gain).all(axis=1)
        x, gain, risk = x[ready], gain[ready], np.log(risk[ready] + 1e-7)
        self.mean, self.std = x.mean(axis=0), x.std(axis=0) + 1e-9
        self.usual, self.wild = (gain.mean(), gain.std()), (risk.mean(), risk.std())
        target = torch.tensor(np.stack([(gain - self.usual[0]) / self.usual[1],
                                        (risk - self.wild[0]) / self.wild[1]], axis=2), dtype=torch.float32)
        rows = self._scaled(x)
        fold = np.minimum(np.arange(len(x)) * FOLDS // len(x), FOLDS - 1)
        out = np.stack([fold == c % FOLDS for c in range(COPIES)])
        near = np.stack([np.convolve(o, np.ones(2 * WEEKS + 1), "same") > 0 for o in out])
        use = torch.tensor(~near, dtype=torch.float32)[..., None, None]
        self.network = Network(x.shape[1], seed=seed)
        optimiser = torch.optim.AdamW(self.network.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
        for _ in range(EPOCHS):
            loss = ((self.network(rows) - target) ** 2 * use).sum() / use.sum()
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
        # What the copies say about the years they did not see: how far to trust them.
        with torch.no_grad():
            said = self.network(rows).numpy()
        said = (said * out[..., None, None]).sum(axis=0) / out.sum(axis=0)[:, None, None]
        happened = target.numpy()
        self.trust = float(np.clip((said[..., 0] * happened[..., 0]).sum() / (said[..., 0] ** 2).sum(), 0, 1))
        self.level = 1.0
        self.level = np.exp(risk).mean(axis=0) / self._forecast(said)[1].mean(axis=0)
        self.unseen = self._forecast(said)  # forecasts of years left out, for setting the charge
        return self

    def _scaled(self, x):
        return torch.tensor(np.clip((x - self.mean) / self.std, -3, 3), dtype=torch.float32)

    def _forecast(self, said):
        gain = self.usual[0] + self.trust * said[..., 0] * self.usual[1]
        return gain, np.exp(self.wild[0] + said[..., 1] * self.wild[1]) * self.level

    def forecast(self, x):
        """(checks, WEEKS) expected return above cash and expected variance."""
        with torch.no_grad():
            return self._forecast(self.network(self._scaled(x)).mean(dim=0).numpy())

    def calibrate(self):
        """The charge for risk that makes the average holding 100% on the years left out of training."""
        self.charge = calibrate(*self.unseen)
        return self


def calibrate(gain, risk):
    low, high = 0.1, 100.0
    for _ in range(30):
        middle = (low * high) ** 0.5
        low, high = (middle, high) if choose(gain, risk, middle).mean() > 1 else (low, middle)
    return (low * high) ** 0.5


def values(gain, risk, charge, cost=COST, weeks=WEEKS):
    """(checks, holdings) worth of holding each amount for the first week and then following the best
    of all paths. Costs are kept out of the first step, as they depend on what is held."""
    worth = (gain[..., None] * HOLDINGS - charge / 2 * risk[..., None] * HOLDINGS ** 2
             - SPREAD / 52 * np.maximum(HOLDINGS - 1, 0))
    switching = cost * np.abs(HOLDINGS[:, None] - HOLDINGS)
    ahead = np.zeros((len(gain), len(HOLDINGS)))
    for week in range(weeks - 1, 0, -1):
        ahead = ((worth[:, week] + ahead)[:, None, :] - switching).max(axis=2)
    return worth[:, 0] + ahead


def choose(gain, risk, charge, cost=COST, weeks=WEEKS, held=1.0):
    """The holding chosen at each check, one after another, as changing it costs money."""
    out = []
    for row in values(gain, risk, charge, cost, weeks):
        held = HOLDINGS[int(np.argmax(row - cost * np.abs(HOLDINGS - held)))]
        out.append(held)
    return np.array(out)


def simple_rule(returns, weeks, setting):
    """Hold setting / last month's volatility, to the nearest of the five holdings."""
    vol = np.sqrt(_sum(returns ** 2, 21)[weeks] / 21)
    return HOLDINGS[np.abs(np.clip(setting / vol, 0.5, 1.5)[:, None] - HOLDINGS).argmin(axis=1)]


def play(returns, cash, weeks, holdings, last, cost=COST):
    """Daily returns after costs from the first fill to day `last`, and the share held each day.
    A holding is filled at the close after its check and left alone until the choice changes or it
    has drifted by more than DRIFT."""
    orders = {week + 1: h for week, h in zip(weeks, holdings)}
    first, wealth, stock, aim = weeks[0] + 1, 1.0, 0.0, None
    daily, share = [], []
    for day in range(first, last + 1):
        before = wealth
        if day > first:
            idle = wealth - stock
            idle *= 1 + cash[day] + (SPREAD / YEAR if idle < 0 else 0)
            stock *= 1 + returns[day]
            wealth = stock + idle
        if day in orders and (orders[day] != aim or abs(stock / wealth - aim) > DRIFT):
            aim = orders[day]
            traded = abs(aim * wealth - stock)
            wealth -= cost * traded
            stock = aim * wealth
        daily.append(wealth / before - 1)
        share.append(stock / wealth)
    return np.array(daily), np.array(share)
