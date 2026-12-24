-- What the bot may know at each step (only the present and the past), and what it should predict.
CREATE OR REPLACE TABLE features AS
WITH mids AS (
    SELECT *, (bid + ask) / 2.0 AS mid FROM snapshots
)
SELECT
    day, step, bid, ask, mid,
    (bid_shares - ask_shares) / (bid_shares + ask_shares)::DOUBLE     AS imbalance,        -- who is waiting at the best price?
    (bid_depth5 - ask_depth5) / (bid_depth5 + ask_depth5)::DOUBLE     AS imbalance_deep,   -- and within 5 cents?
    ask - bid                                                         AS spread,
    mid - lag(mid, 10)  OVER w                                        AS move_10,
    mid - lag(mid, 50)  OVER w                                        AS move_50,
    sum(net_flow) OVER (w ROWS BETWEEN  9 PRECEDING AND CURRENT ROW)  AS flow_10,          -- bought minus sold
    sum(net_flow) OVER (w ROWS BETWEEN 49 PRECEDING AND CURRENT ROW)  AS flow_50,
    lead(mid, 50) OVER w - mid                                        AS target            -- price move over the next 50 steps
FROM mids
WINDOW w AS (PARTITION BY day ORDER BY step)
QUALIFY step >= 100 AND target IS NOT NULL
ORDER BY day, step;
