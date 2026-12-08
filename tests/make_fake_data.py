"""Generate a small FAKE dataset in the City of Vancouver export format.

Used only to test that the code runs. Never used for any result.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(0)
out = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/fake_raw")
out.mkdir(parents=True, exist_ok=True)

n, years = 4000, list(range(2016, 2027))
nbhd = rng.choice([f"{i:03d}" for i in range(1, 15)], n)
zone = rng.choice(["MULTIPLE DWELLING", "COMMERCIAL", "INDUSTRIAL", "ONE FAMILY DWELLING"], n)
legal = rng.choice(["STRATA", "LAND"], n)
land0 = rng.lognormal(13.5, 0.6, n)
imp0 = rng.lognormal(12.5, 0.8, n)
built = rng.integers(1910, 2020, n)
market = {y: rng.normal(0.03, 0.06) for y in years}
nb_shock = {(b, y): rng.normal(0, 0.04) for b in set(nbhd) for y in years}

rows = []
land, imp = land0.copy(), imp0.copy()
for y in years:
    for i in range(n):
        g = market[y] + nb_shock[(nbhd[i], y)] + rng.normal(0, 0.05)
        land[i] *= 1 + g
        imp[i] *= 1 + g * 0.5
        rows.append({
            "PID": f"{i:09d}", "FOLIO": f"{i:012d}", "LEGAL_TYPE": legal[i],
            "ZONING_CLASSIFICATION": zone[i], "ZONING_DISTRICT": "X",
            "NEIGHBOURHOOD_CODE": nbhd[i], "CURRENT_LAND_VALUE": round(land[i]),
            "CURRENT_IMPROVEMENT_VALUE": round(imp[i]), "TAX_ASSESSMENT_YEAR": y,
            "YEAR_BUILT": built[i], "BIG_IMPROVEMENT_YEAR": built[i], "REPORT_YEAR": y,
            "STREET_NAME": f"STREET {nbhd[i]}",
        })
df = pd.DataFrame(rows)
df[df.TAX_ASSESSMENT_YEAR < 2020].to_csv(out / "property-tax-report-2016-2019.csv", sep=";", index=False)
df[df.TAX_ASSESSMENT_YEAR >= 2020].to_csv(out / "property-tax-report.csv", sep=";", index=False)
print("fake rows:", len(df))
