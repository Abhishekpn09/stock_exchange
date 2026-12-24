"""Run:  python -m pytest tests       (needs outputs/model.json, so run train.py once before)"""
import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bot import BOT, FEATURES, FEE, ImpatientBot, PatientBot, features
from market import COLUMNS, Day


def test_same_seed_gives_the_same_day():
    assert Day(7).run(1500).ex.trades == Day(7).run(1500).ex.trades


def test_python_and_sql_features_agree():
    """The bot computes its inputs in Python while trading, the model learned from SQL. They must match."""
    rows = Day(3).run(1200).rows
    snapshots = pd.DataFrame(rows, columns=COLUMNS).assign(day=0)
    db = duckdb.connect()
    db.execute("CREATE TABLE snapshots AS SELECT * FROM snapshots")
    db.execute((ROOT / "sql" / "01_features.sql").read_text())
    table = db.sql(f"SELECT step, {', '.join(FEATURES)} FROM features ORDER BY step").df()
    for r in table.itertuples(index=False):
        assert features(rows[:int(r.step) + 1]) == pytest.approx(tuple(r)[1:])


@pytest.mark.parametrize("make", [ImpatientBot, lambda: PatientBot(edge=1.5, lean=0.02)])
def test_the_books_balance(make):
    """Profit counted by the bot = profit counted from the public list of trades. Nothing left over at the end."""
    b = make()
    day = Day(11, b).run(4000)
    cash = shares = own = 0
    for price, q, taker_side, maker, taker, _ in day.ex.trades:
        side = taker_side if taker == BOT else -taker_side if maker == BOT else 0
        cash -= side * price * q
        own += side * q
        shares += abs(side) * q
        assert not (maker == BOT and taker == BOT)     # never trades with itself
    assert own == b.position == 0
    assert b.cash == pytest.approx(cash - FEE * shares)
    assert shares > 0


def test_patient_bot_respects_its_limit():
    b = PatientBot(edge=0.5, lean=0.0)
    day = Day(5)
    day.bot, day.steps = b, 3000
    for n in range(3000):
        day.step(n)
        assert abs(b.position) <= b.limit + 10         # at most one more order of 10
