"""A small stock exchange: one order book with price-time priority.

Prices are whole numbers of cents (1 = 0.01), so there are no rounding errors.
Best price goes first. At the same price, whoever came first is served first.
"""
from collections import deque

BUY, SELL = 1, -1


class Exchange:
    def __init__(self, max_price=20_000):
        self.levels = {BUY: [None] * max_price, SELL: [None] * max_price}   # price -> queue of orders
        self.depth = {BUY: [0] * max_price, SELL: [0] * max_price}          # price -> shares waiting
        self.best = {BUY: 0, SELL: max_price - 1}                           # highest bid, lowest ask
        self.orders = {}                                                    # id -> [id, side, price, shares, owner]
        self.next_id = 1
        self.trades = []                                                    # (price, shares, taker side, maker, taker, step)
        self.clock = 0
        self.max_price = max_price

    # ---------------------------------------------------------------- the three things a trader can do
    def limit(self, side, price, shares, owner=0):
        """Buy or sell at this price or better. What can't trade now waits in the book."""
        left = self._match(side, shares, owner, price)
        if not left:
            return None
        order = [self.next_id, side, price, left, owner]
        self.next_id += 1
        self.orders[order[0]] = order
        if self.levels[side][price] is None:
            self.levels[side][price] = deque()
        self.levels[side][price].append(order)
        self.depth[side][price] += left
        if (price - self.best[side]) * side > 0:
            self.best[side] = price
        return order[0]

    def market(self, side, shares, owner=0):
        """Trade right now at the best prices available. Returns (shares traded, total paid or received)."""
        n = len(self.trades)
        self._match(side, shares, owner, None)
        done = self.trades[n:]
        return sum(t[1] for t in done), sum(t[0] * t[1] for t in done)

    def cancel(self, order_id):
        """Take a waiting order out of the book."""
        order = self.orders.pop(order_id, None)
        if order is None:
            return False
        _, side, price, shares, _ = order
        self.depth[side][price] -= shares
        order[3] = 0                                   # its place in the queue is skipped later
        if price == self.best[side] and not self.depth[side][price]:
            self._move_best(side)
        return True

    # ---------------------------------------------------------------- matching
    def _match(self, side, shares, owner, limit_price):
        other = -side
        while shares:
            price = self.best[other]
            if not self.depth[other][price]:
                break                                  # nobody left on the other side
            if limit_price is not None and (price - limit_price) * side > 0:
                break                                  # too expensive (or too cheap to sell)
            queue = self.levels[other][price]
            while shares and queue:
                first = queue[0]
                if first[3] == 0:                      # cancelled earlier
                    queue.popleft()
                    continue
                traded = min(shares, first[3])
                first[3] -= traded
                shares -= traded
                self.depth[other][price] -= traded
                self.trades.append((price, traded, side, first[4], owner, self.clock))
                if first[3] == 0:
                    queue.popleft()
                    del self.orders[first[0]]
            if not self.depth[other][price]:
                self._move_best(other)
        return shares

    def _move_best(self, side):
        p, depth, step = self.best[side], self.depth[side], -side
        end = 0 if side == BUY else self.max_price - 1
        while p != end and not depth[p]:
            p += step
        self.best[side] = p

    # ---------------------------------------------------------------- looking at the book
    @property
    def bid(self):
        return self.best[BUY]

    @property
    def ask(self):
        return self.best[SELL]

    @property
    def mid(self):
        return (self.best[BUY] + self.best[SELL]) / 2

    def waiting(self, side, levels):
        """Shares waiting within this many cents of the best price."""
        b, d = self.best[side], self.depth[side]
        return sum(d[b - side * i] for i in range(levels) if 0 <= b - side * i < self.max_price)
