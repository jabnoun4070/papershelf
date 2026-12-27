"""Writes the invented shop files of the public demo: orders, a script, a notebook, two versions of a report.

python tools/demo_sheets/shop.py FOLDER
"""
import csv
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

PLOT = '''"""Draws the monthly sales of the lamp shop."""
import csv
from collections import defaultdict


def load(path="orders.csv"):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def by_month(rows):
    total = defaultdict(float)
    for r in rows:
        total[r["day"][:7]] += float(r["amount"])
    return dict(sorted(total.items()))


def bar(value, top, width=40):
    return "#" * round(value / top * width)


def draw(months):
    top = max(months.values())
    for m, v in months.items():
        print(m, bar(v, top), round(v))


def main():
    draw(by_month(load()))


if __name__ == "__main__":
    main()
'''
REPORT = """# The lamp shop in 2025

This shop does not exist. The report was written for the Papershelf demo.

The shop sells three kinds of lamps in three towns. Orders are kept in `orders.csv`, and `monthly_sales.py` draws them.

{0}

## Next year

{1}
"""


def main(folder):
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    random.seed(8)
    with open(out / "orders.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["order_id", "day", "town", "lamp", "quantity", "amount", "delivery_days"])
        for i in range(640):
            day = date(2025, 1, 1) + timedelta(days=int(random.triangular(0, 364, 330)))
            lamp, price = random.choices([("Desk", 34), ("Wall", 48), ("Garden", 71)], [5, 3, 2])[0]
            town = random.choices(["Northport", "Milltown", "Lakeside"], [5, 3, 2])[0]
            n = random.choices([1, 2, 3, 4, 6], [50, 25, 12, 8, 5])[0]
            w.writerow([5000 + i, day, town, lamp, n, round(n * price * random.uniform(.92, 1.05), 2) if i % 90 else "", max(1, round(random.gauss(3 + 4 * (town == "Lakeside"), 1.2)))])
    (out / "monthly_sales.py").write_text(PLOT)
    (out / "Lamp shop report v1.md").write_text(REPORT.format("Desk lamps sell best. Deliveries to Lakeside are slow.", "The shop will look for another carrier."))
    (out / "Lamp shop report final.md").write_text(REPORT.format("Desk lamps sell best. Deliveries to Lakeside take about four days longer than the others.", "The shop will look for another carrier.\n\nGarden lamps will be ordered before March."))
    cells = [("markdown", "# Do more expensive orders arrive later?\n\nA short test on the invented orders of the lamp shop."), ("code", "import pandas as pd\norders = pd.read_csv('orders.csv').dropna()\norders.groupby('town').delivery_days.mean()"),
             ("code", "orders[['amount', 'delivery_days']].corr()")]
    (out / "delivery_test.ipynb").write_text(json.dumps({"nbformat": 4, "nbformat_minor": 5, "metadata": {"kernelspec": {"name": "python3", "language": "python", "display_name": "Python 3"}},
                                                         "cells": [{"cell_type": k, "id": f"c{i}", "metadata": {}, "source": t, **({"outputs": [], "execution_count": None} if k == "code" else {})} for i, (k, t) in enumerate(cells)]}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
