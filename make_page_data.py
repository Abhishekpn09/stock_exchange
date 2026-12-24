"""Step 4: put the results the web page shows into page/data.js."""
import csv
import json
from pathlib import Path

HERE = Path(__file__).parent
read = lambda name: list(csv.DictReader(open(HERE / "outputs" / name)))

model = json.loads((HERE / "outputs" / "model.json").read_text())
results = json.loads((HERE / "outputs" / "results.json").read_text())
days = {}
for r in read("days.csv"):
    days.setdefault(r["bot"], []).append(round(float(r["profit"]), 2))
data = {"model": {k: model[k] for k in ("features", "weights", "bias", "importance", "models")},
        "chosen": results["chosen"], "test": results["test"], "stress": results["stress"],
        "adds": results["forecast_adds"], "thresholds": results["thresholds"], "trips": results["impatient_trades"], "days": days,
        "who": [{"name": r["trader"], "profit": float(r["profit_per_day"])} for r in read("who_earns.csv")]}
(HERE / "page" / "data.js").write_text("window.DATA=" + json.dumps(data, separators=(",", ":")) + ";\n")
print("page/data.js written")
