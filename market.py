"""One simulated trading day: many small traders with different habits, and optionally our bot.

The company has a "true value" that wanders randomly. Nobody sees it except the informed traders,
who see it with errors. A day has 10,000 steps (think of one step as about two seconds).
"""
import math

from exchange import BUY, SELL, Exchange

STEPS = 10_000
START = 10_000                 # 100.00
HISTORY = 100                  # steps a feature may look back
COLUMNS = ("step", "bid", "ask", "bid_shares", "ask_shares", "bid_depth5", "ask_depth5", "net_flow", "volume")


class Dice:
    """A tiny random number generator (mulberry32). page/market.js has the same one, so both make the same day."""
    def __init__(self, seed):
        self.a = seed & 0xFFFFFFFF

    def random(self):
        self.a = (self.a + 0x6D2B79F5) & 0xFFFFFFFF
        t = self.a
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + ((t ^ (t >> 7)) * (t | 61))) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296

    def expovariate(self, rate):
        return -math.log(1 - self.random()) / rate

    def gauss(self, mean, sd):
        return mean + sd * math.sqrt(-2 * math.log(1 - self.random())) * math.cos(2 * math.pi * self.random())


class Day:
    def __init__(self, seed, bot=None, informed=0.12):
        self.rng = Dice(seed)
        self.informed = informed                       # how often an informed trader looks at the market
        self.ex = Exchange()
        self.value = START
        self.waiting = []                              # ids of orders that may be cancelled
        self.bot = bot
        self.rows = []                                 # one snapshot per step, see COLUMNS
        for _ in range(400):                           # the opening book
            self.patient_trader()

    # ---------------------------------------------------------------- the traders
    def size(self):
        return 1 + int(self.rng.expovariate(0.25))     # mostly small orders, now and then a big one

    def patient_trader(self):
        """Puts a limit order near the best price and waits. Patient traders make the market."""
        r = self.rng
        side = BUY if r.random() < 0.5 else SELL
        away = min(40, int(r.expovariate(0.12)))
        ex = self.ex
        have = ex.depth[-side][ex.best[-side]]
        anchor = ex.best[-side] - side if have else START - side
        i = ex.limit(side, anchor - side * away, self.size(), owner=1)
        if i:
            self.waiting.append(i)

    def impatient_trader(self):
        """Buys or sells right away for reasons of their own."""
        self.ex.market(BUY if self.rng.random() < 0.5 else SELL, self.size(), owner=2)

    def informed_trader(self):
        """Has a rough idea of the true value and trades when the price looks wrong."""
        belief = self.value + self.rng.gauss(0, 3)
        if belief > self.ex.ask + 1:
            self.ex.market(BUY, self.size(), owner=3)
        elif belief < self.ex.bid - 1:
            self.ex.market(SELL, self.size(), owner=3)

    def trend_follower(self):
        """Buys what went up and sells what went down."""
        if len(self.rows) > 50:
            before = self.rows[-50]
            move = self.ex.mid - (before[1] + before[2]) / 2
            if abs(move) >= 3:
                self.ex.market(BUY if move > 0 else SELL, self.size(), owner=4)

    def someone_cancels(self):
        w = self.waiting
        i = int(self.rng.random() * len(w))
        w[i], w[-1] = w[-1], w[i]
        self.ex.cancel(w.pop())

    # ---------------------------------------------------------------- the day
    def step(self, n):
        r, ex = self.rng, self.ex
        self.value += r.gauss(0, 0.5)
        first = len(ex.trades)
        ex.clock = n
        for _ in range(2):
            if r.random() < 0.60:
                self.patient_trader()
        if r.random() < 0.30:
            self.impatient_trader()
        if r.random() < self.informed:
            self.informed_trader()
        if r.random() < 0.04:
            self.trend_follower()
        for _ in range(3):                             # keeps the book at a steady size
            if self.waiting and r.random() < len(self.waiting) / 400:
                self.someone_cancels()
        flow = volume = 0
        for t in ex.trades[first:]:
            flow += t[1] * t[2]
            volume += t[1]
        self.rows.append((n, ex.bid, ex.ask, ex.depth[BUY][ex.bid], ex.depth[SELL][ex.ask],
                          ex.waiting(BUY, 5), ex.waiting(SELL, 5), flow, volume))
        if self.bot and n >= HISTORY:
            self.bot.act(self, n)                      # acts after everybody else, on what it can see

    def run(self, steps=STEPS):
        self.steps = steps
        for n in range(steps):
            self.step(n)
        if self.bot:
            self.bot.close(self)
        return self
