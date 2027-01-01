# Order book: the design

**Status:** draft, 2027-01-01. Nothing is built yet.

**Goal:** a small, correct limit order book in C++ that one person wrote and can explain line by line. It uses made-up orders, and the trading platform does not use it.

## The rules

1. A **limit order** says: buy (or sell) this many, at this price or better.
2. The **best bid** is the highest buy price waiting. The **best ask** is the lowest sell price waiting.
3. A new order trades at once if its price reaches the other side. Whatever is left waits in the book.
4. **Best price first, then first come, first served.**
5. A trade happens at the price of the order that was **already waiting**.

## A worked example

Waiting to sell, in order of arrival: #1 sells 5 at 101, #2 sells 3 at 101, #3 sells 4 at 102. Waiting to buy: #4 buys 10 at 100.

| New order | Trades | Afterwards |
|---|---|---|
| #5 buys 6 at 101 | 5 with #1 at 101, then 1 with #2 at 101 | #2 has 2 left. Best bid 100, best ask 101 |
| #6 buys 7 at 102 | 2 with #2 at 101, then 4 with #3 at 102 | 1 of #6 waits. Best bid 102, nothing for sale |

## The data structures

| What | Structure | Why |
|---|---|---|
| Each side's prices | `std::map`, buys sorted high to low | The best price is always first |
| Orders at one price | `std::list`, oldest first | Joining the back and leaving from the middle are both quick, and the other orders don't move |
| Finding an order by number | `std::unordered_map` from id to its place in the list | Cancel without searching the book |

With P different prices: adding takes O(log P), reading the best price O(1), and cancelling O(1) on average, plus O(log P) to find its price level.

**Prices are whole numbers of cents,** never decimals. 0.1 + 0.2 is not exactly 0.3 in a `double`, and two orders at the same price must really be equal.

## The interface

```cpp
enum class Side { buy, sell };

struct Order {
    std::uint64_t id;
    Side side;
    std::int64_t price;  // cents
    std::int64_t quantity;
};

struct Trade {
    std::uint64_t waiting_id, new_id;
    std::int64_t price, quantity;
};

class OrderBook {
public:
    std::vector<Trade> add(Order order);  // throws std::invalid_argument for a bad order
    bool cancel(std::uint64_t id);        // false if it isn't waiting
    std::optional<std::int64_t> best_bid() const;
    std::optional<std::int64_t> best_ask() const;
    std::int64_t quantity_at(Side side, std::int64_t price) const;
};
```

A bad order has a quantity or price of zero or less, or the id of an order that is still waiting.

## The steps

| Step | What is built | Done when |
|---:|---|---|
| 1 | `add` without trading, `best_bid`, `best_ask`, `quantity_at` | The step 1 tests below pass |
| 2 | `cancel` | Cancelling the only order at a price also removes that price |
| 3 | Trading inside `add` | The worked example gives exactly those trades |
| 4 | A check against a slow, simple version | Both agree on 100,000 random orders and cancels |
| 5 | A speed measurement | Orders a second, and the slowest 1%, are written down |

**Step 1 tests.** Until step 3, no test uses prices that would trade.

1. An empty book has no best bid and no best ask.
2. After buys at 100 and then 99, the best bid is 100.
3. After sells at 102 and then 101, the best ask is 101.
4. Two buys at 100, of 5 and 3, give a quantity of 8 at 100.
5. A quantity of 0, a price of 0 and a repeated id are each refused, and the book does not change.

## Left out on purpose

Market orders, changing an order, several shares in one book, threads, and links to Python. A market making simulator could come later, on top of this.

## Files

`cpp/order_book.hpp` for the code and `cpp/order_book_test.cpp` for the tests. They need only the compiler:

```bash
c++ -std=c++17 -Wall -Wextra -g -fsanitize=undefined cpp/order_book_test.cpp -o cpp/build/order_book_test && cpp/build/order_book_test
```

`-fsanitize=undefined` reports mistakes such as numbers that overflow. The stronger memory check, `-fsanitize=address`, finds the usual mistake with lists: using an order after it has been removed. It crashes on this Mac even with an empty program (macOS 26 with Apple clang 15), so it has to run on Linux, or after updating Apple's command line tools if that fixes it. It should run before step 2 is called done.
