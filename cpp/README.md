# The C++ backtest engine

The day-by-day loop of a backtest, rewritten in C++ and callable from Python. It gives the same answers as the Python version (`simulate` in `src/service/industry_swing.py`), faster.

The platform does not use it, and nothing breaks if it isn't compiled. The Python version stays the reference.

## Build and run

From the project root, with a C++17 compiler and CMake installed:

```bash
cmake -S cpp -B cpp/build -DPython_EXECUTABLE="$PWD/.venv/bin/python"
```

```bash
cmake --build cpp/build
```

```bash
.venv/bin/python -m pytest -q tests/test_cpp_engine.py
```

```bash
.venv/bin/python -m cpp.benchmark
```

Nothing extra is downloaded: PyTorch already ships the `pybind11` headers.

## How much faster

30 years of daily made-up prices, 12 assets, orders every week, one processor core of an Apple silicon Mac, best of 5 runs:

| Portfolios at once | Python | C++ | Faster |
|---:|---:|---:|---:|
| 1 | 112.6 ms | 0.68 ms | 166x |
| 10 | 132.9 ms | 1.58 ms | 84x |
| 100 | 182.4 ms | 12.1 ms | 15x |
| 1,000 | 798.3 ms | 118.8 ms | 6.7x |

On the real Industry Swing data (every strategy, control and 1,000 random portfolios, in every period), the loop took 1.4 seconds instead of 10.9. The largest difference in any daily result was 0.000000000000002.

**Why the gap shrinks.** Every NumPy call has a fixed cost of about a microsecond, however little work it does. With one portfolio, that is nearly all the time. With 1,000, the cost is shared and NumPy's own compiled loops do the work, so C++ has less to win.

## The files

| File | What it does |
|---|---|
| `engine.hpp` | The calculation. Plain C++ that knows nothing about Python |
| `bindings.cpp` | Lets Python call it, and checks the input |
| `CMakeLists.txt` | How to compile it |
| `benchmark.py` | Times it against Python |
| `../tests/test_cpp_engine.py` | Checks that it matches Python |

## The decisions, and why

- **Only the slow part was rewritten.** I measured first: this loop was about half of the test's running time. The rest stays in Python, where it is easier to change.
- **The arrays are not copied.** `pybind11` gives C++ the address of NumPy's data. An array in another layout is converted once.
- **Memory is read in order.** One portfolio's positions sit next to each other, so the processor finds the next number already in its cache. The loop itself reserves no memory; that is done once, before it starts.
- **Input is checked at the border.** NumPy reports a wrong index; C++ would silently read whatever is there. `bindings.cpp` checks shapes, dates and missing values first, and Python gets an ordinary `ValueError`. The loop can then run without checks.
- **Python's lock (the GIL) is released** during the calculation, so other Python threads can run.
- **The answers match to 12 decimal places, not exactly.** Adding decimals in a different order rounds differently. `-ffast-math` is not used, because it lets the compiler change that order freely.

## Questions to expect in an interview

- *Why not Numba?* It would probably get close with far less work, and would be my first choice at work. C++ was a way to learn how to do it.
- *How do you know it's right?* The Python version is the answer key: random portfolios, different sizes and costs, and the real data.
- *How would you make it faster?* Portfolios don't depend on each other, so they can be split across processor cores. The next step is a memory layout that lets one instruction update several portfolios (SIMD).
- *Did it improve the strategy?* No. The strategy failed its test. Speed gives more tests in the same time, not better ideas.
