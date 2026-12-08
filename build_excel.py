"""Build the Excel loan underwriting model from the AI model's results.

Usage: python build_excel.py results/ excel/Vancouver_CRE_Loan_Underwriting.xlsx
Every calculation in the workbook is a live Excel formula; blue cells are inputs.
"""
import json
import sys
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

RESULTS = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "excel/Vancouver_CRE_Loan_Underwriting.xlsx")
CONFIG = json.loads((Path(__file__).parent / "config" / "underwriting_inputs.json").read_text())

FONT = "Arial"
BLUE = Font(name=FONT, color="0000FF")
GREEN = Font(name=FONT, color="008000")
BLACK = Font(name=FONT, color="000000")
BOLD = Font(name=FONT, bold=True)
TITLE = Font(name=FONT, bold=True, size=14)
SUB = Font(name=FONT, italic=True, color="666666", size=9)
WHITE_BOLD = Font(name=FONT, bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
SECTION_FILL = PatternFill("solid", fgColor="D9E1F2")
YELLOW = PatternFill("solid", fgColor="FFFF00")
THIN = Side(style="thin", color="BFBFBF")
TOP_BORDER = Border(top=Side(style="thin", color="000000"))

USD = '$#,##0;($#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'
PCT2 = '0.00%;(0.00%);"-"'
MULT = '0.00"x"'
NUM = '#,##0;(#,##0);"-"'

metrics = json.loads((RESULTS / "metrics.json").read_text())
seg_file = sorted(RESULTS.glob("segment_risk_*.csv"))[-1]
seg = pd.read_csv(seg_file, dtype={"neighbourhood_code": str})
scored_year = metrics["scored_year"]

wb = Workbook()


def setup(ws, widths):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.sheet_view.showGridLines = False
    for row in ws.iter_rows(min_row=1, max_row=1):
        pass


def write(ws, ref, value, font=BLACK, fmt=None, fill=None, bold=False, align=None):
    c = ws[ref]
    c.value = value
    c.font = Font(name=FONT, color=font.color, bold=bold or font.bold, italic=font.italic, size=font.size)
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if align:
        c.alignment = Alignment(horizontal=align)
    return c


def header_row(ws, row, labels, start_col=1):
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=start_col + i, value=lab)
        c.font = WHITE_BOLD
        c.fill = HEAD_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def section(ws, row, text, ncols):
    for col in range(1, ncols + 1):
        ws.cell(row=row, column=col).fill = SECTION_FILL
    c = ws.cell(row=row, column=1, value=text)
    c.font = BOLD


# ---------------------------------------------------------------- Risk Lookup
rl = wb.active
rl.title = "Risk Lookup"
setup(rl, [38, 10, 28, 36, 11, 15, 15, 15, 15, 16])
write(rl, "A1", f"AI model output: relative value risk by Vancouver segment ({scored_year} assessments)", TITLE)
write(rl, "A2", "Source: City of Vancouver Open Data, property tax report (BC Assessment values); model in src/train.py. "
                "Predicted probability = chance a property's assessed value trails the Vancouver income property median by 5+ points next year. "
                "Universe: whole parcels in income zones. Segments with 30+ properties.", SUB)
cols = ["Segment", "Nbhd code", "Zoning class", "Example streets", "Properties",
        "Predicted chance of trailing market", "Historical rate of trailing market", "Historical 5th pct 1 yr change",
        "Worst year median change", "Median assessed value ($)"]
header_row(rl, 4, cols)
rl.row_dimensions[4].height = 60
seg_cols = ["segment", "neighbourhood_code", "zoning_classification", "example_streets", "properties",
            "predicted_underperform_prob", "hist_underperform_rate", "hist_p5_change", "worst_year_median_change",
            "median_value"]
fmts = [None, None, None, None, NUM, PCT, PCT, PCT, PCT, USD]
for r, rec in enumerate(seg[seg_cols].itertuples(index=False), start=5):
    for c, (val, fmt) in enumerate(zip(rec, fmts), start=1):
        if isinstance(val, float) and pd.isna(val):
            val = None
        cell = rl.cell(row=r, column=c, value=val)
        cell.font = BLUE if c > 4 else BLACK
        if fmt:
            cell.number_format = fmt
last_seg_row = 4 + len(seg)
rl.freeze_panes = "B5"
SEG_RANGE = f"'Risk Lookup'!$A$5:$A${last_seg_row}"


def seg_lookup(col_letter):
    return (f"INDEX('Risk Lookup'!${col_letter}$5:${col_letter}${last_seg_row},"
            f"MATCH(Inputs!$B$6,{SEG_RANGE},0))")


# ---------------------------------------------------------------- Inputs
inp = wb.create_sheet("Inputs", 0)
setup(inp, [40, 30, 14, 70])
write(inp, "A1", "Inputs and assumptions", TITLE)
write(inp, "A2", "Blue = input you can change. Yellow = key assumption. Black = formula. Green = link to another sheet.", SUB)
header_row(inp, 3, ["Item", "Value", "Unit", "Source / note"])

P = CONFIG["property"]
M = CONFIG["market"]
L = CONFIG["loan"]
POL = CONFIG["policy"]
S = CONFIG["stress"]

rows = [
    ("section", "Property"),
    ("Property", P["name"], "", "Illustrative building for this exercise, not a real loan", None, False),
    ("Location segment (pick from list)", P["segment"], "", "Neighbourhood code | zoning class, from the Risk Lookup sheet", None, True),
    ("Studio units", P["units"][0], "units", "Assumed unit mix", NUM, False),
    ("One bedroom units", P["units"][1], "units", "Assumed unit mix", NUM, False),
    ("Two bedroom units", P["units"][2], "units", "Assumed unit mix", NUM, False),
    ("Studio rent", M["rents"][0], "$/month", M["rent_source"], USD, True),
    ("One bedroom rent", M["rents"][1], "$/month", M["rent_source"], USD, True),
    ("Two bedroom rent", M["rents"][2], "$/month", M["rent_source"], USD, True),
    ("Other income (parking, laundry)", P["other_income"], "$/unit/month", "Assumption", USD, False),
    ("Vacancy", M["vacancy"], "% of revenue", M["vacancy_source"], PCT, True),
    ("Credit loss", P["credit_loss"], "% of revenue", "Assumption", PCT, False),
    ("Operating expense ratio", P["opex_ratio"], "% of EGI", "Assumption: typical range for older Vancouver rental buildings", PCT, True),
    ("Replacement reserve", P["reserve"], "$/unit/year", "Assumption: lender standard reserve", USD, False),
    ("section", "Valuation"),
    ("Going in cap rate", M["cap_rate"], "%", M["cap_source"], PCT2, True),
    ("Rent and other income growth", M["rent_growth"], "%/year", "Assumption", PCT, False),
    ("Expense growth", M["expense_growth"], "%/year", "Assumption", PCT, False),
    ("Discount rate (DCF)", M["discount_rate"], "%", "Assumption: cap rate plus long run growth plus risk premium", PCT2, False),
    ("Exit cap rate spread over going in", M["exit_spread"], "pts", "Assumption: conservative, older building at exit", PCT2, False),
    ("Selling costs at exit", M["selling_costs"], "% of value", "Assumption", PCT, False),
    ("section", "Loan request"),
    ("Requested loan amount", L["requested"], "$", "Borrower request (illustrative)", USD, True),
    ("Government of Canada 5 year yield", L["goc5"], "%", L["goc_source"], PCT2, True),
    ("Lender spread", L["spread"], "%", "Assumption: typical conventional apartment loan spread", PCT2, True),
    ("Loan interest rate", "=B27+B28", "%", "Formula: GoC 5 year yield plus spread", PCT2, False),
    ("Amortization", L["amort_years"], "years", "Assumption: conventional apartment loan", NUM, False),
    ("Term", L["term_years"], "years", "Assumption", NUM, False),
    ("Origination fee", L["fee"], "% of loan", "Assumption", PCT2, False),
    ("section", "Lender policy"),
    ("Maximum LTV", POL["max_ltv"], "%", "Assumed lender policy", PCT, True),
    ("Minimum DSCR", POL["min_dscr"], "x", "Assumed lender policy", MULT, True),
    ("Minimum debt yield", POL["min_debt_yield"], "%", "Assumed lender policy", PCT2, True),
    ("Stress test: minimum DSCR", POL["stress_min_dscr"], "x", "Income still covers debt payments", MULT, False),
    ("Stress test: maximum LTV", POL["stress_max_ltv"], "%", "Equity cushion still protects the loan", PCT, False),
    ("section", "Stress shocks"),
    ("Rent shock", S["rent"], "%", "Assumption", PCT, False),
    ("Vacancy shock", S["vacancy"], "pts", "Assumption", PCT, False),
    ("Cap rate shock", S["cap"], "pts", "Assumption", PCT2, False),
    ("Interest rate shock at refinance", S["rate"], "pts", "Assumption", PCT2, False),
]
ref = {}
r = 4
for item in rows:
    if item[0] == "section":
        section(inp, r, item[1], 4)
    else:
        label, val, unit, note, fmt, key = item
        write(inp, f"A{r}", label)
        is_formula = isinstance(val, str) and val.startswith("=")
        write(inp, f"B{r}", val, BLACK if is_formula else BLUE, fmt, YELLOW if key else None)
        write(inp, f"C{r}", unit, SUB)
        write(inp, f"D{r}", note, SUB)
        ref[label] = f"Inputs!$B${r}"
    r += 1
assert ref["Location segment (pick from list)"] == "Inputs!$B$6"
assert ref["Loan interest rate"] == "Inputs!$B$29", ref["Loan interest rate"]

dv = DataValidation(type="list", formula1=SEG_RANGE, allow_blank=False)
inp.add_data_validation(dv)
dv.add("B6")


I = {k: v for k, v in ref.items()}
U, ST, ON, TW = I["Studio units"], I["One bedroom units"], I["Two bedroom units"], None
rate, amort, fee = I["Loan interest rate"], I["Amortization"], I["Origination fee"]

# ---------------------------------------------------------------- Underwriting
uw = wb.create_sheet("Underwriting", 1)
setup(uw, [56, 18, 52])
write(uw, "A1", "Loan underwriting summary", TITLE)
write(uw, "A2", "=Inputs!B5", GREEN)
uw_rows = [
    ("section", "Income (year 1, stabilized)"),
    ("Gross potential rent", f"=({I['Studio units']}*{I['Studio rent']}+{I['One bedroom units']}*{I['One bedroom rent']}"
                             f"+{I['Two bedroom units']}*{I['Two bedroom rent']})*12", USD, "Units x monthly rent x 12"),
    ("Other income", f"=({I['Studio units']}+{I['One bedroom units']}+{I['Two bedroom units']})*{I['Other income (parking, laundry)']}*12", USD, ""),
    ("Vacancy loss", f"=-(B4+B5)*{I['Vacancy']}", USD, ""),
    ("Credit loss", f"=-(B4+B5)*{I['Credit loss']}", USD, ""),
    ("Effective gross income (EGI)", "=SUM(B4:B7)", USD, ""),
    ("Operating expenses", f"=-B8*{I['Operating expense ratio']}", USD, ""),
    ("Replacement reserve", f"=-({I['Studio units']}+{I['One bedroom units']}+{I['Two bedroom units']})*{I['Replacement reserve']}", USD, ""),
    ("Net operating income (NOI)", "=SUM(B8:B10)", USD, "What the building earns before debt payments"),
    ("section", "Valuation"),
    ("Direct capitalization value", f"=B11/{I['Going in cap rate']}", USD, "NOI / cap rate"),
    ("DCF value (10 years)", "=DCF!B24", USD, "From DCF sheet"),
    ("Underwriting value (lower of the two)", "=MIN(B13:B14)", USD, "Lenders use the more conservative value"),
    ("Value per unit", f"=B15/({I['Studio units']}+{I['One bedroom units']}+{I['Two bedroom units']})", USD, ""),
    ("section", "Loan sizing: the smallest limit wins"),
    ("Annual loan constant", f"=PMT({rate}/12,{amort}*12,-1)*12", PCT2, "Yearly payment per $1 borrowed"),
    ("Maximum loan by LTV", f"=B15*{I['Maximum LTV']}", USD, "Value x max LTV"),
    ("Maximum loan by DSCR", f"=B11/({I['Minimum DSCR']}*B18)", USD, "NOI / (min DSCR x loan constant)"),
    ("Maximum loan by debt yield", f"=B11/{I['Minimum debt yield']}", USD, "NOI / min debt yield"),
    ("Maximum loan", "=MIN(B19:B21)", USD, ""),
    ("Binding constraint", '=INDEX({"LTV","DSCR","Debt yield"},MATCH(B22,B19:B21,0))', None, "Which rule limits the loan"),
    ("Requested loan", f"={I['Requested loan amount']}", USD, ""),
    ("Recommended loan", "=ROUNDDOWN(MIN(B22,B24),-4)", USD, "Rounded down to the nearest $10,000"),
    ("section", "Credit metrics at recommended loan"),
    ("Annual debt service", "=B25*B18", USD, ""),
    ("LTV", "=B25/B15", PCT, ""),
    ("DSCR", "=B11/B27", MULT, "NOI / debt service"),
    ("Debt yield", "=B11/B25", PCT2, "NOI / loan"),
    ("Lender IRR (with origination fee)", "=Amortization!H4", PCT2, "From Amortization sheet"),
    ("Balance at maturity", "=Amortization!H5", USD, "Must be refinanced at end of term"),
    ("section", "Refinance test at maturity"),
    ("NOI in year after maturity", f"=INDEX(DCF!B13:L13,1,{I['Term']}+1)", USD, "From DCF projection"),
    ("Refinance rate (rate + shock)", f"={rate}+{I['Interest rate shock at refinance']}", PCT2, ""),
    ("Refinance DSCR", f"=B34/(PMT(B35/12,({amort}-{I['Term']})*12,-B32)*12)", MULT, "Remaining amortization"),
    ("Refinance LTV", f"=B32/(B34/({I['Going in cap rate']}+{I['Cap rate shock']}))", PCT, "Value at shocked cap rate"),
    ("section", "Decision"),
    ("AI model: chance of trailing the market by 5+ pts next year", "=" + seg_lookup("F"), PCT, f"Chosen segment. Historical average across all properties: {metrics['gradient_boosting']['base_rate']:.1%}"),
    ("Stress scenarios passed", "=COUNTIF(Stress!L6:L12,\"Pass\")&\" of \"&COUNTA(Stress!L6:L12)", None, "From Stress sheet"),
    ("Recommendation", '=IF(B24<=B22,"Approve as requested","Counter offer at "&TEXT(B25,"$#,##0")&" ("&B23&" limited)")',
     None, ""),
]
r = 3
for item in uw_rows:
    if item[0] == "section":
        section(uw, r, item[1], 3)
    else:
        label, formula, fmt, note = item
        write(uw, f"A{r}", label, bold=label in ("Net operating income (NOI)", "Maximum loan", "Recommended loan", "Recommendation"))
        is_link = "!" in formula and formula.count("!") >= 1 and not any(k in formula for k in ["PMT", "MIN(", "ROUNDDOWN"])
        write(uw, f"B{r}", formula, GREEN if is_link else BLACK, fmt)
        write(uw, f"C{r}", note, SUB)
    r += 1
for rr in (11, 22, 25):
    uw[f"B{rr}"].border = TOP_BORDER
    uw[f"B{rr}"].font = Font(name=FONT, bold=True)
uw["B41"].alignment = Alignment(wrap_text=True)
for rr in (23, 40):
    uw[f"B{rr}"].alignment = Alignment(horizontal="right")
uw.column_dimensions["B"].width = 30

# ---------------------------------------------------------------- DCF
dcf = wb.create_sheet("DCF", 2)
setup(dcf, [34] + [14] * 11)
write(dcf, "A1", "10 year discounted cash flow valuation", TITLE)
write(dcf, "A2", "Year 11 NOI sets the exit value at the end of year 10.", SUB)
header_row(dcf, 4, ["$ per year"] + [f"Year {y}" for y in range(1, 12)])
labels = ["Revenue (rent + other)", "Vacancy and credit loss", "Effective gross income", "Operating expenses",
          "Replacement reserve"]
for i, y in enumerate(range(1, 12)):
    col = get_column_letter(2 + i)
    write(dcf, f"{col}5", f"=(Underwriting!$B$4+Underwriting!$B$5)*(1+{I['Rent and other income growth']})^({y}-1)", fmt=USD)
    write(dcf, f"{col}6", f"=-{col}5*({I['Vacancy']}+{I['Credit loss']})", fmt=USD)
    write(dcf, f"{col}7", f"={col}5+{col}6", fmt=USD)
    write(dcf, f"{col}8", f"=Underwriting!$B$9*(1+{I['Expense growth']})^({y}-1)", fmt=USD)
    write(dcf, f"{col}9", f"=Underwriting!$B$10*(1+{I['Expense growth']})^({y}-1)", fmt=USD)
    write(dcf, f"{col}13", f"={col}7+{col}8+{col}9", fmt=USD, bold=True)
for rr, lab in zip(range(5, 10), labels):
    write(dcf, f"A{rr}", lab)
write(dcf, "A13", "Net operating income", bold=True)
write(dcf, "A15", "Exit cap rate")
write(dcf, "B15", f"={I['Going in cap rate']}+{I['Exit cap rate spread over going in']}", fmt=PCT2)
write(dcf, "A16", "Exit value (end of year 10, net of selling costs)")
write(dcf, "B16", f"=L13/B15*(1-{I['Selling costs at exit']})", fmt=USD)
write(dcf, "A18", "Discount factor")
write(dcf, "A19", "Present value of NOI")
for i, y in enumerate(range(1, 11)):
    col = get_column_letter(2 + i)
    write(dcf, f"{col}18", f"=1/(1+{I['Discount rate (DCF)']})^{y}", fmt="0.0000")
    write(dcf, f"{col}19", f"={col}13*{col}18", fmt=USD)
write(dcf, "A21", "Sum of PV of NOI (years 1 to 10)")
write(dcf, "B21", "=SUM(B19:K19)", fmt=USD)
write(dcf, "A22", "PV of exit value")
write(dcf, "B22", "=B16*K18", fmt=USD)
write(dcf, "A24", "DCF value", bold=True)
write(dcf, "B24", "=B21+B22", fmt=USD, bold=True)
dcf["B24"].border = TOP_BORDER

# ---------------------------------------------------------------- Amortization
am = wb.create_sheet("Amortization", 3)
setup(am, [10, 16, 14, 14, 14, 16, 18, 18])
write(am, "A1", "Monthly amortization and lender cash flows", TITLE)
write(am, "G3", "Monthly payment", bold=True)
write(am, "H3", f"=PMT({rate}/12,{amort}*12,-Underwriting!B25)", GREEN, USD)
write(am, "G4", "Lender IRR (annual)", bold=True)
write(am, "G5", "Balance at maturity", bold=True)
header_row(am, 7, ["Month", "Opening balance", "Payment", "Interest", "Principal", "Closing balance",
                   "Lender cash flow"])
write(am, "A8", 0, fmt=NUM)
write(am, "G8", f"=-Underwriting!B25*(1-{fee})", GREEN, USD)
n_months = 120  # enough for terms up to 10 years
for m in range(1, n_months + 1):
    rr = 8 + m
    write(am, f"A{rr}", m, fmt=NUM)
    write(am, f"B{rr}", "=Underwriting!B25" if m == 1 else f"=F{rr-1}", GREEN if m == 1 else BLACK, USD)
    write(am, f"C{rr}", f"=IF(A{rr}<={I['Term']}*12,$H$3,0)", fmt=USD)
    write(am, f"D{rr}", f"=IF(A{rr}<={I['Term']}*12,B{rr}*{rate}/12,0)", fmt=USD)
    write(am, f"E{rr}", f"=C{rr}-D{rr}", fmt=USD)
    write(am, f"F{rr}", f"=B{rr}-E{rr}", fmt=USD)
    write(am, f"G{rr}", f"=IF(A{rr}<{I['Term']}*12,C{rr},IF(A{rr}={I['Term']}*12,C{rr}+F{rr},0))", fmt=USD)
last_am = 8 + n_months
write(am, "H4", f"=(1+IRR(G8:G{last_am},0.004))^12-1", fmt=PCT2)
write(am, "H5", f"=INDEX(F9:F{last_am},{I['Term']}*12)", fmt=USD)
am.freeze_panes = "A8"

# ---------------------------------------------------------------- Sensitivity
se = wb.create_sheet("Sensitivity", 4)
setup(se, [26] + [13] * 7)
write(se, "A1", "Sensitivity tables at the recommended loan", TITLE)
write(se, "A2", "Red cells break the lender's policy limit.", SUB)
write(se, "A4", "DSCR: interest rate (rows) vs change in NOI (columns)", BOLD)
noi_chg = [-0.20, -0.15, -0.10, -0.05, 0.0, 0.05, 0.10]
rate_chg = [-0.01, -0.005, 0.0, 0.005, 0.01, 0.015, 0.02]
write(se, "A5", "Rate \\ NOI change", WHITE_BOLD, fill=HEAD_FILL)
for j, c in enumerate(noi_chg):
    col = get_column_letter(2 + j)
    write(se, f"{col}5", c, Font(name=FONT, color="FFFFFF", bold=True), "0.0%;(0.0%);0.0%", HEAD_FILL, align="center")
for i, d in enumerate(rate_chg):
    rr = 6 + i
    write(se, f"A{rr}", f"={rate}+{d}", fmt=PCT2, bold=True)
    for j in range(len(noi_chg)):
        col = get_column_letter(2 + j)
        write(se, f"{col}{rr}",
              f"=Underwriting!$B$11*(1+{col}$5)/(PMT($A{rr}/12,{amort}*12,-Underwriting!$B$25)*12)", fmt=MULT)
se.conditional_formatting.add("B6:H12", CellIsRule(operator="lessThan", formula=[I["Minimum DSCR"]],
                                                   fill=PatternFill("solid", fgColor="F8CBAD")))
write(se, "A15", "LTV: cap rate (rows) vs change in NOI (columns)", BOLD)
cap_chg = [-0.005, -0.0025, 0.0, 0.0025, 0.005, 0.0075, 0.01]
write(se, "A16", "Cap rate \\ NOI change", WHITE_BOLD, fill=HEAD_FILL)
for j, c in enumerate(noi_chg):
    col = get_column_letter(2 + j)
    write(se, f"{col}16", c, Font(name=FONT, color="FFFFFF", bold=True), "0.0%;(0.0%);0.0%", HEAD_FILL, align="center")
for i, d in enumerate(cap_chg):
    rr = 17 + i
    write(se, f"A{rr}", f"={I['Going in cap rate']}+{d}", fmt=PCT2, bold=True)
    for j in range(len(noi_chg)):
        col = get_column_letter(2 + j)
        write(se, f"{col}{rr}", f"=Underwriting!$B$25/(Underwriting!$B$11*(1+{col}$16)/$A{rr})", fmt=PCT)
se.conditional_formatting.add("B17:H23", CellIsRule(operator="greaterThan", formula=[I["Maximum LTV"]],
                                                    fill=PatternFill("solid", fgColor="F8CBAD")))
write(se, "A25", "Note: LTV here uses direct capitalization value at each cap rate.", SUB)

# ---------------------------------------------------------------- Stress
stw = wb.create_sheet("Stress", 5)
setup(stw, [48, 11, 11, 11, 12, 11, 15, 15, 13, 11, 11, 9])
write(stw, "A1", "Stress test, including the AI model's downside for this location", TITLE)
write(stw, "A2", "=\"Segment: \"&Inputs!B6&\"   |   AI model: chance of trailing the market by 5+ pts next year:\"&TEXT(" + seg_lookup("F") + ",\"0.0%\")",
      GREEN)
write(stw, "A3", "Opex and reserves stay fixed in dollars when rents fall. Rate shock means the loan reprices at the higher rate.", SUB)
header_row(stw, 5, ["Scenario", "Rent shock", "Vacancy shock (pts)", "Cap rate shock (pts)", "Value shock",
                    "Rate shock (pts)", "Stressed NOI", "Stressed value", "Stressed rate", "DSCR", "LTV", "Result"])
stw.row_dimensions[5].height = 42
zero = 0
scen = [
    ("Base case", zero, zero, zero, zero, zero),
    ("Rents fall and vacancy rises", f"={I['Rent shock']}", f"={I['Vacancy shock']}", zero, zero, zero),
    ("Cap rates rise", zero, zero, f"={I['Cap rate shock']}", zero, zero),
    ("Rates rise at refinance", zero, zero, zero, zero, f"={I['Interest rate shock at refinance']}"),
    ("AI model: 5th percentile value drop for segment", zero, zero, zero, "=MIN(0," + seg_lookup("H") + ")", zero),
    ("AI model: segment's worst historical year", zero, zero, zero, "=MIN(0," + seg_lookup("I") + ")", zero),
    ("Combined severe", f"={I['Rent shock']}", f"={I['Vacancy shock']}", f"={I['Cap rate shock']}", zero,
     f"={I['Interest rate shock at refinance']}"),
]
for i, (name, rs, vs, cs, vals, rts) in enumerate(scen):
    rr = 6 + i
    write(stw, f"A{rr}", name)
    for col, v, fmt in zip("BCDEF", [rs, vs, cs, vals, rts], [PCT, PCT, PCT2, PCT, PCT2]):
        is_f = isinstance(v, str)
        write(stw, f"{col}{rr}", v, GREEN if (is_f and "Risk Lookup" in v) else (BLACK if is_f else BLUE), fmt)
    gpr, oth = "Underwriting!$B$4", "Underwriting!$B$5"
    write(stw, f"G{rr}", f"=({gpr}*(1+B{rr})+{oth})*(1-{I['Vacancy']}-C{rr}-{I['Credit loss']})"
                         f"+Underwriting!$B$9+Underwriting!$B$10", fmt=USD)
    write(stw, f"H{rr}", f"=MIN(Underwriting!$B$15*G{rr}/Underwriting!$B$11,G{rr}/({I['Going in cap rate']}+D{rr}))*(1+E{rr})",
          fmt=USD)
    write(stw, f"I{rr}", f"={rate}+F{rr}", fmt=PCT2)
    write(stw, f"J{rr}", f"=G{rr}/(PMT(I{rr}/12,{amort}*12,-Underwriting!$B$25)*12)", fmt=MULT)
    write(stw, f"K{rr}", f"=Underwriting!$B$25/H{rr}", fmt=PCT)
    write(stw, f"L{rr}", f"=IF(AND(J{rr}>={I['Stress test: minimum DSCR']},K{rr}<={I['Stress test: maximum LTV']}),\"Pass\",\"Fail\")",
          bold=True)
stw.conditional_formatting.add("L6:L12", CellIsRule(operator="equal", formula=['"Fail"'],
                                                    fill=PatternFill("solid", fgColor="F8CBAD")))
stw.conditional_formatting.add("L6:L12", CellIsRule(operator="equal", formula=['"Pass"'],
                                                    fill=PatternFill("solid", fgColor="C6EFCE")))
write(stw, "A14", "Stressed value uses the lower of (underwriting value scaled by NOI) and (NOI / stressed cap rate), then applies any direct value shock.", SUB)

# ---------------------------------------------------------------- Model Summary
ms = wb.create_sheet("AI Model", 6)
setup(ms, [46, 16, 16, 18, 16, 16])
write(ms, "A1", "AI model: which Vancouver income properties trail the market?", TITLE)
write(ms, "A2", "Target: next year, assessed value does 5+ points worse than the median income property. "
                "Gradient boosting, recent years weighted more. Walk forward test: each year is predicted by a model "
                "trained only on earlier years.", SUB)
header_row(ms, 4, ["Pooled test years " + f"{metrics['test_years'][0]}-{metrics['test_years'][-1]}",
                   "AI model", "Logistic regression", "Neighbourhood trend rule"])
gb, lr_, rule = metrics["gradient_boosting"], metrics["logistic_regression"], metrics["neighbourhood_trend_rule"]
mrows = [("Mean ROC AUC across test years (0.5 = guessing)", metrics["mean_auc"]["ai_model"], metrics["mean_auc"]["logistic"],
          metrics["mean_auc"]["rule"], "0.000"),
         ("Pooled ROC AUC", gb["roc_auc"], lr_["roc_auc"], rule["roc_auc"], "0.000"),
         ("Base rate: share that trailed the market", gb["base_rate"], lr_["base_rate"], rule["base_rate"], PCT),
         ("Rate in top 10% riskiest", gb["top_decile_rate"], lr_["top_decile_rate"], rule["top_decile_rate"], PCT),
         ("Lift in top 10% riskiest", gb["top_decile_lift"], lr_["top_decile_lift"], rule["top_decile_lift"], '0.00"x"')]
for i, (lab, a, b, c, fmt) in enumerate(mrows):
    rr = 5 + i
    write(ms, f"A{rr}", lab)
    for col, v in zip("BCD", [a, b, c]):
        write(ms, f"{col}{rr}", v, BLUE, fmt)
header_row(ms, 11, ["Test year", "Properties", "Trailed market", "Market change next yr", "AUC: AI model",
                    "AUC: rule"])
ms.row_dimensions[11].height = 30
for i, py in enumerate(metrics["per_year"]):
    rr = 12 + i
    vals = [str(py["test_year"]), py["n"], py["underperform_rate"], py["market_median_change_next_year"],
            py["auc_ai_model"], py["auc_rule"]]
    for col, v, fmt in zip("ABCDEF", vals, [None, NUM, PCT, PCT, "0.000", "0.000"]):
        write(ms, f"{col}{rr}", v, BLUE if col != "A" else BLACK, fmt)
note_row = 13 + len(metrics["per_year"])
write(ms, f"A{note_row}", f"{metrics['n_properties']:,} properties, {metrics['n_test_total']:,} test predictions. "
                          "Market wide drops are not predicted; they are covered by the Stress sheet.", SUB)
charts_dir = RESULTS / "charts"
anchor_row = note_row + 2
for name in ["auc_by_year.png", "risk_deciles.png", "feature_importance.png", "market_history.png"]:
    p = charts_dir / name
    if p.exists():
        img = XLImage(str(p))
        img.width, img.height = 640, 360
        ms.add_image(img, f"A{anchor_row}")
        anchor_row += 20

# ---------------------------------------------------------------- Cover
cv = wb.create_sheet("Cover", 0)
setup(cv, [100])
lines = [
    ("Vancouver CRE Loan Underwriting with an AI Value Risk Model", TITLE),
    ("Inal Ali | Portfolio project", SUB),
    ("", None),
    ("What this workbook does", BOLD),
    ("1. Underwrites a loan on an illustrative Vancouver rental apartment building: NOI, value, loan size.", None),
    ("2. Sizes the loan three ways (LTV, DSCR, debt yield) and lends the smallest amount that passes all three.", None),
    ("3. Scores the location with an AI model trained on 11 years of City of Vancouver assessments (2016 to 2026), "
     "then stress tests the loan with that location's historical downside.", None),
    ("", None),
    ("How to use it", BOLD),
    ("Change blue cells on the Inputs sheet. Yellow cells are the key assumptions. Pick a location segment in Inputs!B6.", None),
    ("Everything else recalculates. Results are on Underwriting and Stress.", None),
    ("", None),
    ("Sheets", BOLD),
    ("Inputs | Underwriting | DCF | Amortization | Sensitivity | Stress | AI Model | Risk Lookup", None),
    ("", None),
    ("Data sources", BOLD),
    ("City of Vancouver Open Data, property tax report (BC Assessment land and building values).", None),
    (M["rent_source"], None),
    (M["cap_source"], None),
    (L["goc_source"], None),
    ("", None),
    ("Color legend: blue = input, black = formula, green = link to another sheet, yellow fill = key assumption.", SUB),
    ("Illustrative exercise only. The building and loan request are hypothetical.", SUB),
]
for i, (text, font) in enumerate(lines, start=1):
    c = cv.cell(row=i, column=1, value=text)
    c.font = font if font else Font(name=FONT)
    c.alignment = Alignment(wrap_text=True)

for ws in wb.worksheets:
    for row in ws.iter_rows():
        for c in row:
            if c.value is not None and (c.font is None or c.font.name != FONT):
                c.font = Font(name=FONT, bold=c.font.bold, italic=c.font.italic, color=c.font.color, size=c.font.size)

for ws in wb.worksheets:
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0

OUT.parent.mkdir(parents=True, exist_ok=True)
wb.save(OUT)
print("saved", OUT, "segments:", len(seg))
