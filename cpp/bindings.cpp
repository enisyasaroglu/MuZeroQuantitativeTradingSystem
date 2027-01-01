// Makes the engine callable from Python, and checks everything Python hands over: C++ would otherwise
// read past the end of an array without an error.

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <utility>
#include <vector>

#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "engine.hpp"

namespace py = pybind11;
using Array = py::array_t<double, py::array::c_style | py::array::forcecast>;

namespace {

void require(bool ok, const char* message) {
    if (!ok) throw std::invalid_argument(message);
}

bool finite(const double* from, std::size_t count) {
    return std::all_of(from, from + count, [](double x) { return std::isfinite(x); });
}

py::tuple simulate(const Array& returns, const Array& cash, const std::vector<std::pair<py::ssize_t, Array>>& orders,
                   py::ssize_t last, double year, double cost, double borrow) {
    require(returns.ndim() == 2 && returns.shape(1) > 0, "returns must be days x assets");
    require(cash.ndim() == 1 && cash.shape(0) == returns.shape(0), "cash needs one value for each day");
    require(!orders.empty(), "there are no orders");
    require(year > 0, "year must be above zero");
    const py::ssize_t assets = returns.shape(1), first = orders.front().first + 1;
    require(first >= 0 && first <= last && last < returns.shape(0), "the first fill or the last day is outside the data");

    const auto rows = [](const Array& w) { return w.ndim() == 1 ? py::ssize_t{1} : w.shape(0); };
    const py::ssize_t portfolios = rows(orders.front().second);
    std::vector<backtest::Order> fills;
    fills.reserve(orders.size());
    py::ssize_t previous = first - 1;
    for (const auto& [check_day, weights] : orders) {
        require(weights.ndim() == 1 || weights.ndim() == 2, "weights must be portfolios x assets");
        require(rows(weights) == portfolios && weights.shape(weights.ndim() - 1) == assets,
                "every order needs the same portfolios and assets");
        require(check_day + 1 > previous, "orders must be in date order, one a day");
        require(finite(weights.data(), weights.size()), "weights must be finite");
        previous = check_day + 1;
        fills.push_back({static_cast<std::size_t>(previous), weights.data()});  // filled at the next close
    }
    require(finite(returns.data(first, 0), (last + 1 - first) * assets) && finite(cash.data(first), last + 1 - first),
            "returns and cash must be finite");

    const std::vector<py::ssize_t> shape{last + 1 - first, portfolios};
    Array total(shape), side(shape), traded(shape);
    const backtest::Market market{returns.data(), cash.data(), static_cast<std::size_t>(assets)};
    const backtest::Results results{total.mutable_data(), side.mutable_data(), traded.mutable_data()};
    {
        py::gil_scoped_release release;  // no Python objects are touched here, so other Python threads can run
        backtest::simulate(market, fills, portfolios, last, {cost, borrow / year}, results);
    }
    return py::make_tuple(total, side, traded);
}

}  // namespace

PYBIND11_MODULE(backtest_engine, m) {
    m.doc() = "The backtest loop of src/service/industry_swing.py in C++";
    m.def("simulate", &simulate, py::arg("returns"), py::arg("cash"), py::arg("orders"), py::arg("last"),
          py::arg("year"), py::arg("cost") = 0.0012, py::arg("borrow") = 0.005,
          "Same arguments and results as src.service.industry_swing.simulate.");
}
