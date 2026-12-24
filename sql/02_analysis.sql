-- Questions about the 100 test days, answered from the raw list of trades.

-- 1. Who earns and who pays? Every trade has two sides: the maker was waiting, the taker was in a hurry.
CREATE OR REPLACE VIEW who_earns AS
WITH sides AS (
    SELECT day, maker AS trader, -taker_side * shares AS bought, shares, price FROM test_tape
    UNION ALL
    SELECT day, taker,            taker_side * shares,           shares, price FROM test_tape
), per_day AS (
    SELECT s.day, s.trader,
           sum(s.shares)                                              AS shares,
           -sum(s.bought * s.price) + sum(s.bought) * any_value(c.mid) AS cents      -- cash plus what is left, at the closing price
    FROM sides s JOIN test_closing c USING (day)
    GROUP BY ALL
)
SELECT CASE trader WHEN 1 THEN 'patient traders' WHEN 2 THEN 'impatient traders' WHEN 3 THEN 'informed traders'
                   WHEN 4 THEN 'trend followers' WHEN 9 THEN 'our bot' END AS trader,
       round(sum(cents) / 100 / count(*), 2)  AS profit_per_day,               -- before fees
       round(sum(cents) / sum(shares), 3)     AS cents_per_share,
       round(sum(shares) / count(*))::INT     AS shares_per_day
FROM per_day
GROUP BY trader
ORDER BY profit_per_day DESC;

-- 2. All bots side by side.
CREATE OR REPLACE VIEW bot_table AS
SELECT bot,
       round(avg(profit), 2)                              AS profit_per_day,
       round(median(profit), 2)                           AS middle_day,
       round(min(profit), 2)                              AS worst_day,
       count(*) FILTER (profit > 0)                       AS winning_days,
       round(avg(fees), 2)                                AS fees_per_day,
       round(avg(profit) / nullif(stddev(profit), 0), 2)  AS profit_per_unit_of_risk
FROM test_results GROUP BY bot ORDER BY profit_per_day DESC;

-- 3. The deepest falls of the bot's account within a day (drawdown = distance from the best point so far).
CREATE OR REPLACE VIEW worst_moments AS
WITH falls AS (
    SELECT day, step, profit / 100 AS profit,
           max(profit) OVER (PARTITION BY day ORDER BY step) / 100 - profit / 100 AS fall
    FROM test_curve
)
SELECT day, arg_max(step, fall) AS step, round(max(fall), 2) AS fall, round(arg_max(profit, step), 2) AS end_of_day
FROM falls GROUP BY day ORDER BY fall DESC LIMIT 5;

-- 4. Does the bot earn all day long, or only at certain times?
CREATE OR REPLACE VIEW profit_by_time AS
WITH marks AS (
    SELECT day, step // 1000 AS part, arg_max(profit, step) AS profit FROM test_curve WHERE step < 10000 GROUP BY ALL
)
SELECT part + 1 AS tenth_of_day,
       round(avg(gain) / 100, 2)                             AS profit,
       round(100 * avg((gain > 0)::INT))::INT                AS percent_of_days_positive
FROM (SELECT day, part, profit - lag(profit, 1, 0) OVER (PARTITION BY day ORDER BY part) AS gain FROM marks)
GROUP BY part ORDER BY part;

-- 5. Candles of the first test day: open, high, low, close and volume every 100 steps.
CREATE OR REPLACE VIEW candles AS
SELECT step // 100 AS candle, arg_min(price, rn) AS open, max(price) AS high, min(price) AS low,
       arg_max(price, rn) AS close, sum(shares)::INT AS volume
FROM (SELECT *, row_number() OVER () AS rn FROM test_tape WHERE day = 0)
GROUP BY candle ORDER BY candle;

-- 6. Whose orders fill the bot's offers, and does it earn on them? (before fees, at the closing price)
CREATE OR REPLACE VIEW bot_customers AS
SELECT CASE taker WHEN 2 THEN 'impatient traders' WHEN 3 THEN 'informed traders' WHEN 4 THEN 'trend followers' ELSE 'other' END AS customer,
       round(sum(shares) / 100)::INT                                    AS shares_per_day,
       round(sum(-taker_side * shares * (mid - price)) / 100 / 100, 2)  AS bot_profit_per_day
FROM test_tape JOIN test_closing USING (day)
WHERE maker = 9
GROUP BY ALL ORDER BY bot_profit_per_day DESC;
