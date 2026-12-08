"""Pull the numbers the memo needs from the recalculated workbook."""
import json
import sys

from openpyxl import load_workbook

wb = load_workbook(sys.argv[1], data_only=True)
uw, st, inp = wb["Underwriting"], wb["Stress"], wb["Inputs"]
ms = wb["AI Model"]

out = {k: uw[c].value for k, c in {
    "noi": "B11", "direct_cap": "B13", "dcf": "B14", "uw_value": "B15", "value_per_unit": "B16",
    "max_ltv_loan": "B19", "max_dscr_loan": "B20", "max_dy_loan": "B21", "binding": "B23",
    "requested": "B24", "loan": "B25", "debt_service": "B27", "ltv": "B28", "dscr": "B29",
    "debt_yield": "B30", "lender_irr": "B31", "balance": "B32", "refi_dscr": "B36", "refi_ltv": "B37",
    "ai_prob": "B39", "stress_passed": "B40", "recommendation": "B41",
}.items()}
out.update({k: inp[c].value for k, c in {
    "property": "B5", "segment": "B6", "rate": "B29", "amort": "B30", "term": "B31", "cap_rate": "B19",
    "vacancy": "B14", "min_dscr": "B35", "max_ltv": "B34", "min_dy": "B36",
}.items()})
out["stress"] = [
    {"name": st[f"A{r}"].value, "dscr": st[f"J{r}"].value, "ltv": st[f"K{r}"].value, "result": st[f"L{r}"].value,
     "value_shock": st[f"E{r}"].value}
    for r in range(6, 13)
]
out["model"] = {"test_years": ms["A4"].value, "mean_auc": ms["B5"].value, "pooled_auc": ms["B6"].value,
                "base_rate": ms["B7"].value, "top_rate": ms["B8"].value, "lift": ms["B9"].value,
                "logit_mean_auc": ms["C5"].value, "rule_mean_auc": ms["D5"].value}
print(json.dumps(out, indent=2, default=str))
