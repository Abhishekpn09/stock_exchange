"""The trading bot, and the simple bots it has to beat.

Every bot trades with market orders of 10 shares, pays the spread like everybody else, plus a fee,
and must own nothing at the end of the day.
"""
import json
import math
from pathlib import Path

from exchange import BUY, SELL

SHARES = 10
FEE = 0.2                      # cents per share, per trade
HORIZON = 50                   # steps the model looks ahead, and how long a position is kept
BOT = 9                        # owner number in the trade list
FEATURES = ("imbalance", "imbalance_deep", "spread", "move_10", "move_50", "flow_10", "flow_50")


def features(rows):
    """The same numbers as sql/01_features.sql, from the last rows of a running day."""
    now, r10, r50 = rows[-1], rows[-11], rows[-51]
    mid = (now[1] + now[2]) / 2
    flow_50 = flow_10 = 0
    for r in rows[-50:-10]:
        flow_50 += r[7]
    for r in rows[-10:]:
        flow_10 += r[7]
    return (
        (now[3] - now[4]) / (now[3] + now[4]) if now[3] + now[4] else 0.0,
        (now[5] - now[6]) / (now[5] + now[6]) if now[5] + now[6] else 0.0,
        now[2] - now[1],
        mid - (r10[1] + r10[2]) / 2,
        mid - (r50[1] + r50[2]) / 2,
        flow_10,
        flow_10 + flow_50,
    )


class Bot:
    """Shared bookkeeping. A bot only has to say how much it expects the price to move."""
    threshold = 0.0
    fee = FEE

    def __init__(self):
        self.position = 0
        self.cash = 0.0                                # cents
        self.fees = 0.0
        self.left = 0
        self.actions = []                              # (step, side, shares, average price)
        self.curve = []                                # (step, profit in cents if sold now)

    def expect(self, day, n):
        raise NotImplementedError

    def trade(self, day, n, side, shares):
        done, paid = day.ex.market(side, shares, owner=BOT)
        if done:
            self.position += side * done
            self.cash -= side * paid + self.fee * done
            self.fees += self.fee * done
            self.actions.append((n, side, done, paid / done))

    def act(self, day, n):
        guess = self.expect(day, n)
        want = 0 if abs(guess) <= self.threshold else (BUY if guess > 0 else SELL)
        if self.position:
            here = BUY if self.position > 0 else SELL
            self.left -= 1
            if want == here:
                self.left = HORIZON                    # still convinced: keep it
            elif self.left <= 0 or want == -here:
                self.trade(day, n, -here, abs(self.position))
        if not self.position and want and n < day.steps - HORIZON:
            self.trade(day, n, want, SHARES)
            self.left = HORIZON
        if n % 10 == 0:
            self.curve.append((n, self.profit(day)))

    def close(self, day):
        if self.position:
            self.trade(day, day.steps - 1, SELL if self.position > 0 else BUY, abs(self.position))
        self.curve.append((day.steps, self.cash))

    def profit(self, day):
        price = day.ex.bid if self.position > 0 else day.ex.ask
        return self.cash + self.position * price


class ImpatientBot(Bot):
    """Acts at once when the predicted move is bigger than the threshold, and pays the spread for it."""
    def __init__(self, model=None, threshold=None):
        super().__init__()
        m = model or json.loads((Path(__file__).parent / "outputs" / "model.json").read_text())
        self.weights, self.bias = m["weights"], m["bias"]
        self.threshold = 2.5 if threshold is None else threshold

    def expect(self, day, n):
        return self.bias + sum(w * x for w, x in zip(self.weights, features(day.rows)))


class RandomBot(Bot):
    """Flips a coin, about as often as the impatient bot trades."""
    threshold = 0.5

    def __init__(self, rate, seed):
        super().__init__()
        from market import Dice
        self.rate, self.dice = rate, Dice(seed)

    def expect(self, day, n):
        if self.position or self.dice.random() >= self.rate:
            return 0
        return 1 if self.dice.random() < 0.5 else -1


class TrendBot(Bot):
    """Classic rule of thumb: buy what went up, sell what went down."""
    def __init__(self, threshold=4):
        super().__init__()
        self.threshold = threshold

    def expect(self, day, n):
        a, b = day.rows[-51], day.rows[-1]
        return (b[1] + b[2]) / 2 - (a[1] + a[2]) / 2


class HoldBot(Bot):
    """Buys in the morning, sells in the evening."""
    def expect(self, day, n):
        return 1


class PatientBot(Bot):
    """Never chases a price. It keeps one offer to buy and one offer to sell in the book and lets
    the impatient traders come to it, so it earns the spread instead of paying it.

    The danger: somebody who knows more than you takes your offer just before the price moves.
    The model's forecast shifts both offers out of the way. With blind=True it works without the forecast.
    """
    def __init__(self, model=None, edge=0.5, lean=0.1, blind=False, limit=50, delay=0):
        super().__init__()
        m = model or json.loads((Path(__file__).parent / "outputs" / "model.json").read_text())
        self.weights, self.bias, self.blind = m["weights"], m["bias"], blind
        self.edge, self.lean, self.limit = edge, lean, limit
        self.delay = delay                             # steps the forecast is late (0 = on time)
        self.quotes = {BUY: None, SELL: None}          # side -> (order id, price)
        self.seen = 0                                  # trades already in the books

    def collect(self, day):
        """Book the trades in which somebody took one of our offers."""
        trades = day.ex.trades
        for price, shares, taker_side, maker, _, step in trades[self.seen:]:
            if maker == BOT:
                self.position -= taker_side * shares
                self.cash += taker_side * price * shares - self.fee * shares
                self.fees += self.fee * shares
                self.actions.append((step, -taker_side, shares, price))
        self.seen = len(trades)

    def act(self, day, n):
        self.collect(day)
        ex = day.ex
        guess = 0.0
        if not self.blind:
            rows = day.rows[-80:-self.delay] if self.delay else day.rows
            guess = self.bias + sum(w * x for w, x in zip(self.weights, features(rows)))
        fair = ex.mid + guess - self.lean * self.position          # own a lot already? then rather sell
        for side in (BUY, SELL):
            price = math.floor(fair - self.edge) if side == BUY else math.ceil(fair + self.edge)
            best = ex.best[side]
            inside = best + side if ex.ask - ex.bid > 1 else best  # never better than needed
            price = min(price, inside) if side == BUY else max(price, inside)
            if abs(price - best) > 8 or side * self.position >= self.limit:
                price = None                                       # too far away, or full
            old = self.quotes[side]
            if old and old[0] in ex.orders:
                if old[1] == price:
                    continue                                       # keep the place in the queue
                ex.cancel(old[0])
            self.quotes[side] = (ex.limit(side, price, SHARES, owner=BOT), price) if price else None
        if n % 10 == 0:
            self.curve.append((n, self.profit(day)))

    def close(self, day):
        self.collect(day)
        for q in self.quotes.values():
            if q:
                day.ex.cancel(q[0])
        super().close(day)
