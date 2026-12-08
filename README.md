# Vancouver CRE Loan Underwriting with an AI Value Risk Model

Should a lender make this loan, and how much should it lend? This project answers that for an illustrative 48 unit rental apartment building in Vancouver's West End. It combines a lender style Excel underwriting model with a machine learning model trained on 11 years of City of Vancouver property assessments.

**Result:** counter offer at **$8.35 million** (54.6% LTV, 1.20x DSCR) against a $9.0 million request. The loan is limited by debt service coverage, not loan to value. It passes 5 of 7 stress scenarios, including the AI model's downside value case for the location.

## What's inside

| Part | What it does |
|---|---|
| **AI value risk model** (`src/`) | Predicts which Vancouver income properties will trail the market by 5+ points next year, using 2.3 million assessment records (2016 to 2026). |
| **Excel underwriting model** (`excel/`) | NOI, direct cap and 10 year DCF valuation, loan sizing by LTV, DSCR and debt yield, monthly amortization, lender IRR, refinance test, sensitivity tables and stress tests. 1,015 live formulas. Pick a location from a dropdown and the stress test pulls that segment's AI risk score and historical downside. |
| **Credit memo** (`deliverables/`) | One page investment committee memo generated from the workbook's numbers. |

## AI model results

The model is tested **walk forward**: each year is predicted by a model trained only on earlier years, the way a lender would actually use it.

| Test year | Properties | Trailed market | Market change next year | ROC AUC: AI model | ROC AUC: neighbourhood rule |
|---|---|---|---|---|---|
| 2020 | 11,540 | 26.7% | -2.5% | 0.496 | 0.366 |
| 2021 | 12,814 | 26.6% | +7.7% | 0.569 | 0.553 |
| 2022 | 12,870 | 14.0% | +3.8% | 0.605 | 0.707 |
| 2023 | 12,994 | 27.6% | +1.3% | 0.593 | 0.655 |
| 2024 | 12,878 | 23.7% | -0.9% | 0.630 | 0.644 |
| 2025 | 14,434 | 26.1% | -6.6% | 0.680 | 0.496 |
| **Mean** | | | | **0.596** | **0.570** |

Logistic regression averaged 0.578. Pooled across all test years, the riskiest 10% of properties trailed the market 30.6% of the time against a 24.1% average (1.27x lift). The lowest risk 10% trailed 15.4% of the time.

![Walk forward AUC](results/charts/auc_by_year.png)
![Risk deciles](results/charts/risk_deciles.png)

## What I learned

1. **Market wide moves can't be predicted from this data.** The share of income properties losing 5%+ in a year swung from 0.4% (2016) to 66% (2019). My first model tried to predict absolute declines and scored below random (AUC 0.45), because it was really guessing the market's direction from fewer than 10 data points. So I split the risk the way lenders do: the model ranks **relative** risk, and the **stress test** covers market wide drops.
2. **Land heavy buildings fell hardest when land prices turned.** Land share of value is the strongest driver. In 2025, 78% of parcels in the highest land share group trailed the market. For a lender, that argues for sizing loans on income, not land value.
3. **In Vancouver, debt service coverage limits the loan, not LTV.** At a 4.25% cap rate and a 5.33% loan rate, the loan constant (6.69%) exceeds the property yield, so DSCR caps the loan at about 55% LTV, well under the 65% policy limit.
4. **Simple rules are hard to beat.** A neighbourhood trend rule beat the model from 2022 to 2024. The model's edge is that it holds up across years: the rule collapsed to 0.50 in 2025, while the model reached 0.68.

![Feature importance](results/charts/feature_importance.png)
![Market history](results/charts/market_history.png)

## Method

- **Data:** City of Vancouver Open Data property tax report, 2016 to 2026 (BC Assessment land and building values), 2,344,978 rows.
- **Lender universe:** whole parcels (not strata units) zoned Multiple Dwelling, Commercial, Industrial, Comprehensive Development or Historical Area: 18,462 properties.
- **Zoning harmonization:** in 2023 the City replaced "Multiple Dwelling", "One-Family" and "Two-Family" labels with "Residential" and "Residential Inclusive". I mapped them back using zoning district codes (RM, RT, R1 and so on) so all 11 years line up.
- **Target:** next year's assessed value change is 5+ points below the median income property's change. Demolitions (building value down 90%+) are excluded.
- **Features (known at prediction time):** value rank, land share of value, own 1 and 3 year change vs the city, neighbourhood and zoning group momentum vs the city, value vs neighbourhood median, building age, years since major improvement, vacant land flag.
- **Model:** scikit-learn HistGradientBoostingClassifier, recent years weighted more (2 year half life). I compared 5 variants on the same test years and kept the one without the neighbourhood ID, which memorized past winners. That choice was made on the test years, so the reported AUC may be slightly optimistic.
- **Market inputs:** CMHC Rental Market Survey 2026 (Vancouver CMA, October 2026): vacancy 3.6%, sitting tenant rents of $1,583 studio, $1,784 one bedroom and $2,333 two bedroom. Bank of Canada 5 year Government of Canada yield of 3.53% (December 4, 2026). Cap rate of 4.25%, within the 3.4% to 5.1% range of 2026 City of Vancouver apartment sales.

## Limitations

- Assessed values are mass appraisals that lag market sales; they are a proxy for value, not transaction prices.
- Accuracy is modest (mean AUC 0.60). The model is one input alongside the stress test, not a decision rule.
- The building, unit mix, operating expense ratio, loan request and lender policy limits are illustrative assumptions, labelled as such in the workbook.

## Repository

```
run_all.py                 Full pipeline: load, build features, walk forward test, score 2026
build_excel.py             Builds the Excel model from model results and config
config/underwriting_inputs.json   Market inputs with sources, loan terms, policy limits
src/load_data.py           Reads the City CSV or zip exports, harmonizes zoning
src/features.py            Lender universe, features and target
src/train.py               Models, walk forward test, charts, segment risk table
memo/                      Credit memo generator (numbers pulled from the workbook)
results/                   metrics.json, charts, segment and property risk scores
excel/                     Vancouver_CRE_Loan_Underwriting.xlsx
deliverables/              Credit memo (.docx)
tests/make_fake_data.py    Fake data used only to test that the code runs
```

## How to run

1. Download from [opendata.vancouver.ca](https://opendata.vancouver.ca) the "Property tax report" and "Property tax report 2016-2019" datasets (CSV, or zipped CSV) into `data/raw/`.
2. Install: `pip install -r requirements.txt`
3. Run the model: `python run_all.py data/raw results`
4. Build the workbook: `python build_excel.py results excel/Vancouver_CRE_Loan_Underwriting.xlsx`, then open it in Excel to calculate.

The raw data (about 670 MB) is not included in the repository.

*Inal Ali, December 2026. Illustrative exercise; not investment advice.*
