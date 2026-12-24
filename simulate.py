"""Step 1: simulate the training days and store every snapshot and trade in one database file.

    python simulate.py            (about half a minute)
"""
from multiprocessing import Pool
from pathlib import Path

import duckdb
import pandas as pd

from market import COLUMNS, Day

HERE = Path(__file__).parent
TRAIN_DAYS, CHECK_DAYS = 60, 20                        # learn on the first, compare models on the second
FIRST_SEED = 1000
TRADERS = {1: "patient", 2: "impatient", 3: "informed", 4: "trend follower", 9: "our bot"}


def one_day(day):
    d = Day(FIRST_SEED + day).run()
    shots = pd.DataFrame(d.rows, columns=COLUMNS)
    shots.insert(0, "day", day)
    trades = pd.DataFrame(d.ex.trades, columns=["price", "shares", "taker_side", "maker", "taker", "step"])
    trades.insert(0, "day", day)
    return shots, trades


if __name__ == "__main__":
    with Pool() as pool:
        days = pool.map(one_day, range(TRAIN_DAYS + CHECK_DAYS))
    snapshots = pd.concat([d[0] for d in days])
    trades = pd.concat([d[1] for d in days])
    (HERE / "data").mkdir(exist_ok=True)
    db = duckdb.connect(str(HERE / "data" / "market.duckdb"))
    db.execute("CREATE OR REPLACE TABLE snapshots AS SELECT * FROM snapshots")
    db.execute("CREATE OR REPLACE TABLE trades AS SELECT * FROM trades")
    db.execute((HERE / "sql" / "01_features.sql").read_text())
    rows = db.execute("SELECT count(*) FROM features").fetchone()[0]
    print(f"{len(days)} days, {len(snapshots):,} snapshots, {len(trades):,} trades, {rows:,} rows to learn from")
    print(f"typical spread: {(snapshots.ask - snapshots.bid).mean():.2f} cents")
