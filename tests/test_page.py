"""The web page has its own copy of the market in JavaScript. Same seed, same trades?  (needs Node.js)"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bot import ImpatientBot, PatientBot
from market import Day

JS = """
const m = require(process.argv[1]), model = JSON.parse(process.argv[2]), seed = +process.argv[3];
const bot = process.argv[4] === 'patient' ? new m.PatientBot(model, {edge: 1.5, lean: 0.02}) : new m.ImpatientBot(model);
const day = new m.Day(seed, [bot]).run();
console.log(JSON.stringify([day.ex.trades, bot.cash]));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
@pytest.mark.parametrize("kind", ["patient", "impatient"])
@pytest.mark.parametrize("seed", [9000, 9017])
def test_browser_and_python_make_the_same_trades(kind, seed):
    model = (ROOT / "outputs" / "model.json").read_text()
    out = subprocess.run(["node", "-e", JS, str(ROOT / "page" / "market.js"), model, str(seed), kind],
                         capture_output=True, text=True, check=True).stdout
    trades, cash = json.loads(out)
    b = PatientBot(edge=1.5, lean=0.02) if kind == "patient" else ImpatientBot()
    day = Day(seed, b).run()
    assert [tuple(t) for t in trades] == day.ex.trades
    assert cash == pytest.approx(b.cash)
