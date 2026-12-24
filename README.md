# A stock exchange with an AI trading bot

**My first bot was right on 83% of its trades and still lost money. The second one uses the same forecast and earns.** This project shows why.

I built a small stock exchange from scratch, filled it with simulated traders, trained a model to guess the next price move, and tested two bots on 100 days they had never seen, with every cost included. You can also trade against the bot yourself in the browser.

![You against the bot](images/page.png)

**Video (2 minutes, with sound):** [download stock_exchange_bot_explained.mp4](https://github.com/Abhishekpn09/stock_exchange/raw/main/video/stock_exchange_bot_explained.mp4)

> The traders are simulated. The results say nothing about real shares, and this is not investment advice.

## Results

Average profit per day in dollars over 100 test days, after the spread and fees. Each bot trades 10 shares at a time.

| Bot | Profit per day | 95% range | Worst day | Winning days |
|---|---:|---:|---:|---:|
| **Patient, with forecast** | **+36.92** | ± 2.09 | +8.39 | 100 of 100 |
| Patient, no forecast | +11.09 | ± 0.47 | +6.64 | 100 of 100 |
| Buy in the morning, sell in the evening | +0.16 | ± 0.94 | −13.84 | 50 of 100 |
| Impatient, with forecast | −3.25 | ± 0.40 | −8.92 | 2 of 100 |
| Coin flip | −3.70 | ± 0.27 | −6.94 | 0 of 100 |
| Follow the trend | −31.36 | ± 1.24 | −49.24 | 0 of 100 |

The forecast adds 25.83 dollars a day (± 2.13) and helped on 99 of 100 days.

![Results on 100 test days](images/results.png)

## How it works, in plain words

**1. An exchange is two queues.** Some people offer to buy, others offer to sell. Between the best offer to buy and the best offer to sell there is a gap, called the *spread*. If you want to trade right now, you pay for that gap.

![The gap between buyers and sellers](images/the_gap.png)

**2. Different traders, different habits.** Nobody sets the price. It comes out of what these four groups do:

| Trader | What they do |
|---|---|
| Patient | Offer a price near the best one and wait |
| Impatient | Trade right away, for reasons of their own |
| Informed | Have a rough idea of what the share is worth and trade when the price looks wrong |
| Trend followers | Buy what went up, sell what went down |

![The traders and the price they make](images/traders.png)

**3. The first bot jumps in.** When its forecast is strong, it trades at once. The price then moves 4.1 cents its way on average, but getting in and out costs 7.0 cents. So it is right, and still loses.

![One trade on average](images/one_trade.png)

**4. The second bot waits.** It has the same forecast, but it puts its own offers in the queue and lets people in a hurry come to it. Now it *earns* the gap instead of paying it. The forecast tells it when to move its offers out of the way.

![The patient bot at work](images/live_market.gif)

Purple bars are the bot's offers. Triangles are its trades.

## Who pays for the profit?

Before fees, one trader's gain is exactly another's loss. SQL adds it up from the list of trades:

![Who earns and who pays](images/who_pays.png)

The bot earns from the impatient traders and loses to the informed ones ([outputs/bot_customers.csv](outputs/bot_customers.csv)). That is the central problem of every market maker: you don't know who is taking your offer.

## Trying to break it

Same bots, same 100 days, changed market, no new tuning.

| Change | With forecast | Without |
|---|---:|---:|
| None | +36.92 | +11.09 |
| Fees five times higher | +15.92 | −8.82 |
| No informed traders | +9.65 | +6.54 |
| Three times as many informed traders | +61.95 | +18.45 |
| Forecast arrives 5 steps late | +22.34 | +11.09 |
| Forecast arrives 20 steps late | +12.12 | +11.09 |

Speed matters most: 20 steps late, almost all of the advantage is gone.

![What happens when the forecast is late](images/late_forecast.png)

## Under the hood

![Technical overview](images/under_the_hood.png)

```mermaid
flowchart LR
  A[exchange.py<br>order book] --> B[market.py<br>simulated traders]
  B --> C[simulate.py<br>80 days into DuckDB]
  C --> D[01_features.sql<br>window functions]
  D --> E[train.py<br>3 models compared]
  E --> F[backtest.py<br>30 tuning + 100 test days]
  F --> G[02_analysis.sql<br>who earns, drawdowns, candles]
  F --> H[page/<br>play against the bot]
```

**Exchange.** A limit order book with price-time priority: limit orders, market orders and cancellations. Prices are whole cents, so there are no rounding errors.

**Market.** One day has 10,000 steps. A hidden "true value" wanders randomly. The informed traders see it with errors, nobody else sees it, and neither do the bots. The typical spread is 2.15 cents.

**Features (SQL).** Seven inputs, all from the present and the past: imbalance at the best price and within 5 cents, spread, price move over 10 and 50 steps, and signed trade volume over 10 and 50 steps.

```sql
SELECT day, step,
  (bid_shares - ask_shares) / (bid_shares + ask_shares)::DOUBLE    AS imbalance,
  mid - lag(mid, 50)  OVER w                                       AS move_50,
  sum(net_flow) OVER (w ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS flow_50,
  lead(mid, 50) OVER w - mid                                       AS target
FROM mids
WINDOW w AS (PARTITION BY day ORDER BY step)
```

**Model.** Trained on 60 days, compared on 20 others. The target is the price move over the next 50 steps.

| Model | Correlation | Right direction |
|---|---:|---:|
| Ridge regression (used) | 0.332 | 59.6% |
| Boosted trees | 0.332 | 59.8% |
| Neural network (16 neurons) | 0.332 | 59.8% |
| Rule: follow recent trade volume | 0.112 | 55.6% |

The simple model is as good as the others, so the bot uses it. It is right about 60% of the time over all moments. The impatient bot only acts on the strongest forecasts, which is why 83% of its trades go the right way.

**Bots.** Both pay the same fee, 0.2 cents per share. The impatient bot trades when the forecast is above 2.5 cents and holds for about 50 steps. The patient bot quotes both sides around `mid + forecast − lean × position` and keeps to a limit of about 50 shares.

**Test.** The patient bots' settings are chosen on 30 tuning days, separately for the version with and without forecast. The 100 test days are used once. The same seeds are used for every bot. No threshold saved the impatient bot on the tuning days: the more it traded, the more it lost.

## Is it correct?

`python -m pytest tests` runs 15 tests, among them:

- 100,000 random orders give exactly the same trades as a second, slower and simpler order book
- the features computed in SQL and the ones the bot computes while trading are the same
- the bot's own bookkeeping matches the public list of trades, and it owns nothing at the end of the day
- the browser version (JavaScript) makes exactly the same trades as the Python version

## Run it yourself

You need Python 3.11 or newer.

```bash
git clone https://github.com/Abhishekpn09/stock_exchange.git
cd stock_exchange
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

**Just play:** open `page/index.html` in your browser. Nothing else is needed.

**Rebuild everything:**

```bash
python simulate.py         # 1. simulate 80 days, build the features with SQL   (seconds)
python train.py            # 2. compare three models, save the best simple one  (under a minute)
python backtest.py         # 3. tuning, 100 test days, stress tests, SQL        (about 6 minutes on 2 cores)
python make_page_data.py   # 4. put the results into the page
python -m pytest tests     # 5. run the tests (one group needs Node.js, otherwise it is skipped)
```

Everything uses fixed seeds, so you should get the same numbers.

## What is in here

| Path | What it is |
|---|---|
| `exchange.py` | The order book |
| `market.py` | The simulated traders and one trading day |
| `bot.py` | The two AI bots and the simple ones they have to beat |
| `simulate.py`, `train.py`, `backtest.py` | The three steps of the experiment |
| `sql/01_features.sql` | Order book to model inputs |
| `sql/02_analysis.sql` | Who earns, drawdowns, profit over the day, candles, the bot's customers |
| `data/test_trades.parquet` | Every trade of the 100 test days with the patient bot |
| `outputs/` | Model weights and all results as JSON and CSV |
| `page/` | The interactive page, with the whole market in `market.js` |
| `tests/` | 15 tests |
| `video/`, `images/` | The explanation video and the pictures above |

## Limits

- The traders follow fixed habits. Real ones learn and react to a bot like this.
- The bot is the only professional in this market. In reality it would compete with faster ones for the same small profits, and most of this one would disappear.
- The model learned from the same kind of market it was tested in. The stress tests change the market, but only a little.
- Real exchanges have delays, minimum price steps, taxes and rules that are not modelled here.

## Author

Abhishek PN · [LinkedIn](https://www.linkedin.com/in/abhishek-pn) · [GitHub](https://github.com/Abhishekpn09)
