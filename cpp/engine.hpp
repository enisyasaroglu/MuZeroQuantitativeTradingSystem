// The day-by-day loop of a backtest, for many portfolios at once.
//
// The same calculation as `simulate` in src/service/industry_swing.py, which stays the reference.
// Plain C++: nothing here knows about Python.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <vector>

namespace backtest {

struct Market {
    const double* returns;  // days x assets
    const double* cash;     // days: what idle money earns
    std::size_t assets;
};

struct Order {
    std::size_t fill_day;
    const double* weights;  // portfolios x assets, negative when sold short
};

struct Rates {
    double trade;   // of the money traded
    double borrow;  // a day, of the money sold short
};

struct Results {  // each days x portfolios
    double* total;
    double* short_side;
    double* traded;
};

// `orders` must be sorted by fill day, without repeats. The first fill is the first day of the results.
inline void simulate(const Market& market, const std::vector<Order>& orders, std::size_t portfolios,
                     std::size_t last, const Rates& rates, const Results& out) {
    const std::size_t assets = market.assets, first = orders.front().fill_day;
    std::vector<double> wealth(portfolios, 1.0);
    std::vector<double> held(portfolios * assets, 0.0);  // money in each asset, one portfolio after another
    auto order = orders.begin();

    for (std::size_t day = first; day <= last; ++day) {
        const double* returns = market.returns + day * assets;
        const bool filling = order != orders.end() && order->fill_day == day;

        for (std::size_t p = 0; p < portfolios; ++p) {
            double* position = held.data() + p * assets;
            const double before = wealth[p];
            double now = before, short_gain = 0.0, traded = 0.0;

            if (day > first) {
                double bought = 0.0, sold_short = 0.0, long_gain = 0.0;
                for (std::size_t a = 0; a < assets; ++a) {
                    const double money = position[a], moved = money * returns[a];
                    bought += std::max(money, 0.0);
                    sold_short -= std::min(money, 0.0);
                    long_gain += money > 0.0 ? moved : 0.0;
                    short_gain += money < 0.0 ? moved : 0.0;
                    position[a] = money + moved;
                }
                short_gain -= sold_short * rates.borrow;
                now += long_gain + short_gain + std::max(before - bought, 0.0) * market.cash[day];
            }

            if (filling) {
                const double* weights = order->weights + p * assets;
                double long_trades = 0.0, short_trades = 0.0;
                for (std::size_t a = 0; a < assets; ++a) {
                    const double target = weights[a] * now, money = position[a];
                    long_trades += std::abs(std::max(target, 0.0) - std::max(money, 0.0));
                    short_trades += std::abs(std::min(target, 0.0) - std::min(money, 0.0));
                    position[a] = target;
                }
                traded = (long_trades + short_trades) / now;
                now -= rates.trade * (long_trades + short_trades);
                short_gain -= rates.trade * short_trades;
            }

            const std::size_t cell = (day - first) * portfolios + p;
            out.total[cell] = now / before - 1.0;
            out.short_side[cell] = short_gain / before;
            out.traded[cell] = traded;
            wealth[p] = now;
        }
        if (filling) ++order;
    }
}

}  // namespace backtest
