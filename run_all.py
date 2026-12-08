"""Run the full pipeline: load data, build features, train, test and score.

Usage:
    python run_all.py               # reads data/raw, writes results/
    python run_all.py data/raw results
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from features import build_panel, lender_universe  # noqa: E402
from load_data import load_property_tax  # noqa: E402
from train import run  # noqa: E402

raw = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/raw")
out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("results")

df = load_property_tax(raw)
print(f"Loaded {len(df):,} property-year rows, years "
      f"{df['tax_assessment_year'].min()}-{df['tax_assessment_year'].max()}")
df = lender_universe(df)
print(f"Lender universe (whole parcels in income zones): {len(df):,} rows, "
      f"{df['folio'].nunique():,} properties")
panel = build_panel(df)
results = run(panel, out)
print(json.dumps({k: results[k] for k in
                  ["test_years", "mean_auc", "gradient_boosting", "logistic_regression", "neighbourhood_trend_rule"]},
                 indent=2))
