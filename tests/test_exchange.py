"""Run:  python -m pytest tests"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from exchange import BUY, SELL, Exchange


def test_best_price_goes_first():
    ex = Exchange()
    ex.limit(SELL, 102, 5, "expensive")
    ex.limit(SELL, 101, 5, "cheap")
    assert ex.market(BUY, 7) == (7, 5 * 101 + 2 * 102)
    assert [t[3] for t in ex.trades] == ["cheap", "expensive"]


def test_first_come_first_served_at_the_same_price():
    ex = Exchange()
    ex.limit(BUY, 100, 5, "first")
    ex.limit(BUY, 100, 5, "second")
    ex.market(SELL, 6)
    assert [(t[3], t[1]) for t in ex.trades] == [("first", 5), ("second", 1)]


def test_limit_order_never_pays_more_than_its_limit():
    ex = Exchange()
    ex.limit(SELL, 101, 3)
    ex.limit(SELL, 103, 3)
    ex.limit(BUY, 102, 10)
    assert ex.trades == [(101, 3, BUY, 0, 0, 0)]
    assert ex.bid == 102 and ex.depth[BUY][102] == 7 and ex.ask == 103


def test_cancelled_order_does_not_trade():
    ex = Exchange()
    a = ex.limit(SELL, 101, 5, "gone")
    ex.limit(SELL, 101, 5, "stays")
    assert ex.cancel(a) and not ex.cancel(a)
    ex.market(BUY, 5)
    assert [t[3] for t in ex.trades] == ["stays"]


def test_market_order_stops_when_the_book_is_empty():
    ex = Exchange()
    ex.limit(SELL, 101, 5)
    assert ex.market(BUY, 50) == (5, 505)


def test_random_orders_against_a_slow_but_simple_book():
    """100,000 random actions must give exactly the same trades as a sorted list."""
    r, ex, slow, trades, ids = random.Random(1), Exchange(300), [], [], []
    for n in range(100_000):
        kind, side, q = r.random(), r.choice((BUY, SELL)), r.randint(1, 9)
        if kind < 0.35 and ids:
            i = ids.pop(r.randrange(len(ids)))
            assert ex.cancel(i) == any(o[0] == i for o in slow)
            slow = [o for o in slow if o[0] != i]
            continue
        price = r.randint(130, 170) if kind < 0.85 else None
        left = q
        others = sorted((o for o in slow if o[1] == -side), key=lambda o: (o[2] * side, o[0]))
        for o in others:
            if not left or (price is not None and (o[2] - price) * side > 0):
                break
            t = min(left, o[3])
            o[3] -= t
            left -= t
            trades.append((o[2], t))
        slow = [o for o in slow if o[3]]
        if price is None:
            ex.market(side, q)
        else:
            i = ex.limit(side, price, q)
            if left:
                slow.append([i, side, price, left])
                ids.append(i)
        if len(slow) > 60:
            i = slow.pop(0)[0]
            assert ex.cancel(i)
        if ex.depth[BUY][ex.bid] and ex.depth[SELL][ex.ask]:
            assert ex.bid < ex.ask
    assert [(t[0], t[1]) for t in ex.trades] == trades
    assert sum(ex.depth[BUY]) == sum(o[3] for o in slow if o[1] == BUY)
