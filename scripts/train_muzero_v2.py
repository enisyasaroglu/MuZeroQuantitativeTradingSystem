"""
Train the MuZero version two models the service trades: one per year, each on
data up to the end of the year before.

    python -m scripts.train_muzero_v2            # 2020 to this year, those not trained yet
    python -m scripts.train_muzero_v2 2027       # one year, each January
"""

import hashlib
import os
import sys
from datetime import date

from src.agents.muzero_v2 import Agent
from src.service.alternative import fred_fetcher
from src.service.config import Settings
from src.service.muzero_strategy import V2_MODEL_DIR, MuZeroV2, excess_returns
from src.service.store import Store


def main():
    years = [int(a) for a in sys.argv[1:]] or [y for y in range(2020, date.today().year + 1)
                                               if y not in MuZeroV2.available_years()]
    os.makedirs(V2_MODEL_DIR, exist_ok=True)
    store, rates = Store(Settings.from_env().database_url), fred_fetcher()
    rate = rates("DTB3", "2000-01-01", date.today().isoformat()).dropna()
    for year in years:
        prices, _ = store.load_prices(MuZeroV2.required_tickers, "2004-11-18", f"{year - 1}-12-31")
        prices = prices.dropna()
        returns = excess_returns(prices, rate)
        agent = Agent().fit(returns, len(returns) - 1)
        first, last = (day.date().isoformat() for day in (prices.index[0], prices.index[-1]))
        agent.record = {"trained_from": first, "trained_to": last,
                        "data_sha256": hashlib.sha256(returns.tobytes()).hexdigest()}
        agent.save(os.path.join(V2_MODEL_DIR, f"{year}.pth"))
        print(f"{year}: trained on {first} to {last}, trust {agent.trust:.2f}",
              flush=True)


if __name__ == "__main__":
    main()
