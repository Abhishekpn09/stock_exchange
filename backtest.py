"""Step 3: the honest test.

Settings of the patient bots are chosen on 30 tuning days. The score comes from 100 test days that
nothing has seen before. Every bot gets the same days, the same spread and the same fee.
"""
import json
from multiprocessing import Pool
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import bot as bots
from market import COLUMNS, Day

HERE = Path(__file__).parent
TUNE = range(5000, 5030)
TEST = range(9000, 9100)
EDGES, LEANS = (0.5, 1.0, 1.5, 2.0, 2.5), (0.0, 0.005, 0.01, 0.02, 0.05)


def make(name, seed, settings):
    if name == "random":
        return bots.RandomBot(settings["rate"], seed + 1)
    return {"impatient": bots.ImpatientBot, "patient": bots.PatientBot,
            "trend": bots.TrendBot, "hold": bots.HoldBot}[name](**settings)


def play(job):
    name, seed, settings, world, keep = job
    world = dict(world)
    fee = world.pop("fee", bots.FEE)
    b = make(name, seed, settings)
    b.fee = fee
    day = Day(seed, b, **world).run()
    out = {"seed": seed, "profit": b.cash / 100, "fees": b.fees / 100, "trades": len(b.actions),
           "shares": sum(a[2] for a in b.actions)}
    if keep:
        out |= {"curve": b.curve, "actions": b.actions, "tape": day.ex.trades, "last": day.rows[-1], "rows": day.rows}
    return out


def run(pool, name, days, settings=None, world=None, keep=False):
    return pool.map(play, [(name, s, settings or {}, world or {}, keep) for s in days])


def summary(results):
    p = np.array([r["profit"] for r in results])
    return {"per_day": round(p.mean(), 2), "plus_minus": round(1.96 * p.std(ddof=1) / len(p) ** 0.5, 2),
            "worst_day": round(p.min(), 2), "best_day": round(p.max(), 2), "winning_days": int((p > 0).sum()),
            "days": len(p), "trades_per_day": round(float(np.mean([r["trades"] for r in results])), 1),
            "fees_per_day": round(float(np.mean([r["fees"] for r in results])), 2)}


def show(label, s):
    print(f"{label:34s} {s['per_day']:8.2f} ± {s['plus_minus']:5.2f} a day | worst {s['worst_day']:8.2f} | "
          f"winning days {s['winning_days']}/{s['days']} | {s['trades_per_day']:.0f} trades")


def anatomy(results):
    """The impatient bot, trade by trade: how far did the price go its way, and what did getting in and out cost?"""
    moved, cost = [], []
    for r in results:
        middle = lambda step: (r["rows"][step][1] + r["rows"][step][2]) / 2
        for (t0, side, _, paid), (t1, _, _, got) in zip(r["actions"][::2], r["actions"][1::2]):
            moved.append(side * (middle(t1) - middle(t0)))
            cost.append(side * (paid - middle(t0)) + side * (middle(t1) - got) + 2 * bots.FEE)
    return {"round_trips": len(moved), "right": round(float(np.mean(np.array(moved) > 0)), 3),
            "moved_cents": round(float(np.mean(moved)), 2), "cost_cents": round(float(np.mean(cost)), 2)}


if __name__ == "__main__":
    out = {}
    with Pool() as pool:
        print("Tuning the patient bots on 30 days ...")
        chosen = {}
        for label, blind in (("without", True), ("with", False)):
            grid = [(summary(run(pool, "patient", TUNE, {"blind": blind, "edge": e, "lean": k}))["per_day"], e, k)
                    for e in EDGES for k in LEANS]
            _, e, k = max(grid)
            chosen[label] = {"blind": blind, "edge": e, "lean": k}
            out["grid_" + label] = grid
            print(f"  {label} forecast: edge {e}, lean {k}")
        out["chosen"] = chosen

        print("\nImpatient bot, tuning days: how sure must it be before it trades?")
        out["thresholds"] = []
        for t in (1.5, 2, 2.5, 3, 3.5):
            s = summary(run(pool, "impatient", TUNE, {"threshold": t}))
            out["thresholds"].append([t, s["per_day"], s["trades_per_day"]])
            show(f"  predicted move over {t} cents", s)

        print("\n100 test days (nothing was tuned on these)")
        impatient = run(pool, "impatient", TEST, keep=True)
        # as many round trips as the impatient bot makes
        rate = float(np.mean([r["trades"] for r in impatient])) / 2 / 9900
        table = {
            "hold": run(pool, "hold", TEST), "trend": run(pool, "trend", TEST),
            "random": run(pool, "random", TEST, {"rate": rate}), "impatient": impatient,
            "patient_blind": run(pool, "patient", TEST, chosen["without"]),
            "patient_ai": run(pool, "patient", TEST, chosen["with"], keep=True)}
        out["test"] = {k: summary(v) for k, v in table.items()}
        for k, v in out["test"].items():
            show(k, v)
        out["impatient_trades"] = anatomy(impatient)
        print("impatient bot, trade by trade:", out["impatient_trades"])
        diff = np.array([a["profit"] - b["profit"] for a, b in zip(table["patient_ai"], table["patient_blind"])])
        out["forecast_adds"] = {"per_day": round(diff.mean(), 2), "better_days": int((diff > 0).sum()),
                                "plus_minus": round(1.96 * diff.std(ddof=1) / len(diff) ** 0.5, 2)}
        print("the forecast adds", out["forecast_adds"])

        print("\nWhat if the market were different? (same bots, no new tuning, 100 test days)")
        out["stress"] = {}
        for label, world, extra in (
                ("fees five times higher", {"fee": 5 * bots.FEE}, {}),
                ("no informed traders", {"informed": 0.0}, {}),
                ("three times as many informed", {"informed": 0.36}, {}),
                ("forecast arrives 5 steps late", {}, {"delay": 5}),
                ("forecast arrives 20 steps late", {}, {"delay": 20})):
            ai = summary(run(pool, "patient", TEST, chosen["with"] | extra, world))
            blind = summary(run(pool, "patient", TEST, chosen["without"], world))
            out["stress"][label] = {"with": ai, "without": blind}
            show(label + ", with", ai)
            show(label + ", without", blind)

    # ------------------------------------------------------------ store the test days and ask SQL about them
    ai = table["patient_ai"]
    tape = pd.concat([pd.DataFrame(r["tape"], columns=["price", "shares", "taker_side", "maker", "taker", "step"])
                     .assign(day=i) for i, r in enumerate(ai)])
    curve = pd.concat([pd.DataFrame(r["curve"], columns=["step", "profit"]).assign(day=i) for i, r in enumerate(ai)])
    closing = pd.DataFrame([(i, (r["last"][1] + r["last"][2]) / 2) for i, r in enumerate(ai)], columns=["day", "mid"])
    fees = pd.DataFrame([(i, r["fees"]) for i, r in enumerate(ai)], columns=["day", "fees"])
    results = pd.DataFrame([(k, i, r["profit"], r["trades"], r["fees"]) for k, v in table.items()
                            for i, r in enumerate(v)], columns=["bot", "day", "profit", "trades", "fees"])
    first = pd.DataFrame(ai[0]["rows"], columns=COLUMNS)
    (HERE / "data" / "market.duckdb").parent.mkdir(exist_ok=True)
    db = duckdb.connect(str(HERE / "data" / "market.duckdb"))
    for name in ("tape", "curve", "closing", "fees", "results"):
        db.execute(f"CREATE OR REPLACE TABLE test_{name} AS SELECT * FROM {name}")
    db.execute((HERE / "sql" / "02_analysis.sql").read_text())
    for name in ("who_earns", "bot_table", "worst_moments", "profit_by_time", "candles", "bot_customers"):
        db.sql(f"SELECT * FROM {name}").write_csv(str(HERE / "outputs" / f"{name}.csv"))
    db.execute(f"COPY test_tape TO '{HERE / 'data' / 'test_trades.parquet'}' (FORMAT parquet, COMPRESSION zstd)")
    print("\nWho earns and who pays? (cents per share traded, 100 days)\n", db.sql("SELECT * FROM who_earns"))
    print("The bot's worst moments\n", db.sql("SELECT * FROM worst_moments"))
    results.to_csv(HERE / "outputs" / "days.csv", index=False)
    (HERE / "outputs" / "results.json").write_text(json.dumps(out, indent=1))
