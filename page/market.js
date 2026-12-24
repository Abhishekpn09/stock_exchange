// The same exchange, traders and bots as exchange.py, market.py and bot.py, for the browser.
// tests/test_page.py checks that both versions make exactly the same trades.
const BUY = 1, SELL = -1, MAX = 20000, START = 10000, HISTORY = 100, STEPS = 10000;
const BOT = 9, YOU = 8, SHARES = 10, FEE = 0.2, HORIZON = 50;

class Exchange {
  constructor() {
    this.levels = {1: new Map(), '-1': new Map()};
    this.depth = {1: new Int32Array(MAX), '-1': new Int32Array(MAX)};
    this.best = {1: 0, '-1': MAX - 1};
    this.orders = new Map(); this.nextId = 1; this.trades = []; this.clock = 0;
  }
  limit(side, price, shares, owner = 0) {
    const left = this.match(side, shares, owner, price);
    if (!left) return null;
    const o = {id: this.nextId++, side, price, shares: left, owner};
    this.orders.set(o.id, o);
    if (!this.levels[side].has(price)) this.levels[side].set(price, []);
    this.levels[side].get(price).push(o);
    this.depth[side][price] += left;
    if ((price - this.best[side]) * side > 0) this.best[side] = price;
    return o.id;
  }
  market(side, shares, owner = 0) {
    const n = this.trades.length; this.match(side, shares, owner, null);
    let done = 0, paid = 0;
    for (let i = n; i < this.trades.length; i++) { done += this.trades[i][1]; paid += this.trades[i][0] * this.trades[i][1]; }
    return [done, paid];
  }
  cancel(id) {
    const o = this.orders.get(id); if (!o) return false;
    this.orders.delete(id); this.depth[o.side][o.price] -= o.shares; o.shares = 0;
    if (o.price === this.best[o.side] && !this.depth[o.side][o.price]) this.moveBest(o.side);
    return true;
  }
  match(side, shares, owner, limitPrice) {
    const other = -side;
    while (shares) {
      const price = this.best[other];
      if (!this.depth[other][price]) break;
      if (limitPrice !== null && (price - limitPrice) * side > 0) break;
      const q = this.levels[other].get(price);
      while (shares && q.length) {
        const first = q[0];
        if (!first.shares) { q.shift(); continue; }
        const t = Math.min(shares, first.shares);
        first.shares -= t; shares -= t; this.depth[other][price] -= t;
        this.trades.push([price, t, side, first.owner, owner, this.clock]);
        if (!first.shares) { q.shift(); this.orders.delete(first.id); }
      }
      if (!this.depth[other][price]) this.moveBest(other);
    }
    return shares;
  }
  moveBest(side) {
    let p = this.best[side]; const d = this.depth[side], end = side === BUY ? 0 : MAX - 1;
    while (p !== end && !d[p]) p -= side;
    this.best[side] = p;
  }
  get bid() { return this.best[1]; }
  get ask() { return this.best[-1]; }
  get mid() { return (this.best[1] + this.best[-1]) / 2; }
  waiting(side, levels) {
    let s = 0; for (let i = 0; i < levels; i++) s += this.depth[side][this.best[side] - side * i] || 0;
    return s;
  }
}

class Dice {
  constructor(seed) { this.a = seed >>> 0; }
  random() {
    this.a = (this.a + 0x6D2B79F5) >>> 0;
    let t = this.a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  expovariate(rate) { return -Math.log(1 - this.random()) / rate; }
  gauss(mean, sd) { const r = Math.sqrt(-2 * Math.log(1 - this.random())); return mean + sd * r * Math.cos(2 * Math.PI * this.random()); }
}

class Day {
  constructor(seed, bots = [], steps = STEPS) {
    this.rng = new Dice(seed); this.ex = new Exchange(); this.value = START;
    this.waiting = []; this.bots = bots; this.rows = []; this.steps = steps; this.n = 0;
    for (let i = 0; i < 400; i++) this.patient();
  }
  size() { return 1 + Math.trunc(this.rng.expovariate(0.25)); }
  patient() {
    const r = this.rng, ex = this.ex, side = r.random() < 0.5 ? BUY : SELL;
    const away = Math.min(40, Math.trunc(r.expovariate(0.12)));
    const anchor = ex.depth[-side][ex.best[-side]] ? ex.best[-side] - side : START - side;
    const id = ex.limit(side, anchor - side * away, this.size(), 1);
    if (id) this.waiting.push(id);
  }
  informed() {
    const belief = this.value + this.rng.gauss(0, 3);
    if (belief > this.ex.ask + 1) this.ex.market(BUY, this.size(), 3);
    else if (belief < this.ex.bid - 1) this.ex.market(SELL, this.size(), 3);
  }
  trend() {
    if (this.rows.length > 50) {
      const b = this.rows[this.rows.length - 50], move = this.ex.mid - (b[1] + b[2]) / 2;
      if (Math.abs(move) >= 3) this.ex.market(move > 0 ? BUY : SELL, this.size(), 4);
    }
  }
  someoneCancels() {
    const w = this.waiting, i = Math.trunc(this.rng.random() * w.length), id = w[i];
    w[i] = w[w.length - 1]; w.pop(); this.ex.cancel(id);
  }
  step() {
    const n = this.n++, r = this.rng, ex = this.ex;
    this.value += r.gauss(0, 0.5);
    const first = ex.trades.length; ex.clock = n;
    for (let i = 0; i < 2; i++) if (r.random() < 0.60) this.patient();
    if (r.random() < 0.30) { const side = r.random() < 0.5 ? BUY : SELL; ex.market(side, this.size(), 2); }
    if (r.random() < 0.12) this.informed();
    if (r.random() < 0.04) this.trend();
    for (let i = 0; i < 3; i++) if (this.waiting.length && r.random() < this.waiting.length / 400) this.someoneCancels();
    let flow = 0, volume = 0;
    for (let i = first; i < ex.trades.length; i++) { const t = ex.trades[i]; flow += t[1] * t[2]; volume += t[1]; }
    this.rows.push([n, ex.bid, ex.ask, ex.depth[1][ex.bid], ex.depth[-1][ex.ask], ex.waiting(1, 5), ex.waiting(-1, 5), flow, volume]);
    if (n >= HISTORY) for (const b of this.bots) b.act(this, n);
  }
  run() { while (this.n < this.steps) this.step(); for (const b of this.bots) b.close(this); return this; }
}

function features(rows) {
  const L = rows.length, now = rows[L - 1], a = rows[L - 11], b = rows[L - 51], mid = (now[1] + now[2]) / 2;
  let f10 = 0, f50 = 0;
  for (let i = L - 50; i < L; i++) { f50 += rows[i][7]; if (i >= L - 10) f10 += rows[i][7]; }
  const s1 = now[3] + now[4], s5 = now[5] + now[6];
  return [s1 ? (now[3] - now[4]) / s1 : 0, s5 ? (now[5] - now[6]) / s5 : 0, now[2] - now[1],
          mid - (a[1] + a[2]) / 2, mid - (b[1] + b[2]) / 2, f10, f50];
}
const forecast = (m, rows) => features(rows).reduce((s, x, i) => s + m.weights[i] * x, 0) + m.bias;

class Bot {
  constructor(owner = BOT) {
    this.owner = owner; this.threshold = 0; this.position = 0; this.cash = 0; this.fees = 0;
    this.left = 0; this.actions = []; this.curve = []; this.guess = 0;
  }
  trade(day, n, side, shares) {
    const [done, paid] = day.ex.market(side, shares, this.owner);
    if (done) {
      this.position += side * done; this.cash -= side * paid + FEE * done; this.fees += FEE * done;
      this.actions.push([n, side, done, paid / done]);
    }
  }
  close(day) {
    if (this.position) this.trade(day, day.steps - 1, this.position > 0 ? SELL : BUY, Math.abs(this.position));
    this.curve.push([day.steps, this.cash]);
  }
  profit(day) { return this.cash + this.position * (this.position > 0 ? day.ex.bid : day.ex.ask); }
}

class ImpatientBot extends Bot {
  constructor(model, owner = BOT) { super(owner); this.model = model; this.threshold = 2.5; }
  act(day, n) {
    const g = this.guess = forecast(this.model, day.rows), want = Math.abs(g) <= this.threshold ? 0 : g > 0 ? BUY : SELL;
    if (this.position) {
      const here = this.position > 0 ? BUY : SELL; this.left--;
      if (want === here) this.left = HORIZON;
      else if (this.left <= 0 || want === -here) this.trade(day, n, -here, Math.abs(this.position));
    }
    if (!this.position && want && n < day.steps - HORIZON) { this.trade(day, n, want, SHARES); this.left = HORIZON; }
    if (n % 10 === 0) this.curve.push([n, this.profit(day)]);
  }
}

class PatientBot extends Bot {
  constructor(model, {edge, lean, blind = false}, owner = BOT) {
    super(owner); Object.assign(this, {model, edge, lean, blind, max: 50, quotes: {1: null, '-1': null}, seen: 0});
  }
  collect(day) {
    const tr = day.ex.trades;
    for (; this.seen < tr.length; this.seen++) {
      const [price, shares, taker, maker, , step] = tr[this.seen];
      if (maker !== this.owner) continue;
      this.position -= taker * shares; this.cash += taker * price * shares - FEE * shares; this.fees += FEE * shares;
      this.actions.push([step, -taker, shares, price]);
    }
  }
  act(day, n) {
    this.collect(day);
    const ex = day.ex; this.guess = this.blind ? 0 : forecast(this.model, day.rows);
    const fair = this.fair = ex.mid + this.guess - this.lean * this.position;
    for (const side of [BUY, SELL]) {
      let price = side === BUY ? Math.floor(fair - this.edge) : Math.ceil(fair + this.edge);
      const best = ex.best[side], inside = ex.ask - ex.bid > 1 ? best + side : best;
      price = side === BUY ? Math.min(price, inside) : Math.max(price, inside);
      if (Math.abs(price - best) > 8 || side * this.position >= this.max) price = null;
      const old = this.quotes[side];
      if (old && ex.orders.has(old[0])) { if (old[1] === price) continue; ex.cancel(old[0]); }
      this.quotes[side] = price ? [ex.limit(side, price, SHARES, this.owner), price] : null;
    }
    if (n % 10 === 0) this.curve.push([n, this.profit(day)]);
  }
  close(day) { this.collect(day); for (const s of [1, -1]) if (this.quotes[s]) day.ex.cancel(this.quotes[s][0]); super.close(day); }
}
if (typeof module !== 'undefined') module.exports = {Exchange, Day, Bot, ImpatientBot, PatientBot, forecast, BUY, SELL, YOU, FEE};
