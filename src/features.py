"""Turn yearly assessments into a property-by-year panel with features and a target.

Target: next year, the property's assessed value does at least 5 percentage
points worse than the median income property in Vancouver. Market wide moves
swing from +30% to -9% a year and can't be forecast from a decade of data, so
the model ranks RELATIVE risk (which buildings and locations underperform) and
the Excel stress test handles market wide drops.

Every feature uses only information known in the current year, and market
features are measured relative to the city, so the model can't lean on
guessing the direction of the whole market.
"""
import numpy as np
import pandas as pd

UNDERPERFORM_BY = -0.05     # 5 points or more below the city median next year
REDEVELOPMENT_DROP = -0.90  # building value wiped out: treat as demolition, not market risk
MIN_VALUE = 50_000          # ignore placeholder or near-zero assessments

# Lender universe: whole parcels (not strata units) in income property zones.
INCOME_ZONES = ["MULTIPLE DWELLING", "COMMERCIAL", "INDUSTRIAL", "COMPREHENSIVE DEVELOPMENT", "HISTORICAL AREA"]

CATEGORICAL = ["zoning_classification", "neighbourhood_code"]
NUMERIC_FEATURES = [
    "value_pct", "land_share", "chg_1y_rel", "chg_3y_rel", "nbhd_rel_1y", "nbhd_rel_3y",
    "zone_rel_1y", "building_age", "years_since_improvement", "vacant_land", "value_vs_nbhd",
]


def lender_universe(df: pd.DataFrame) -> pd.DataFrame:
    return df[(df["legal_type"] == "LAND") & df["zoning_classification"].isin(INCOME_ZONES)].copy()


def build_panel(df: pd.DataFrame) -> pd.DataFrame:
    df = df[df["total_value"] >= MIN_VALUE].copy()
    df = df.sort_values(["folio", "tax_assessment_year"])
    g = df.groupby("folio", sort=False)
    year = df["tax_assessment_year"]

    def lagged(col, k):
        prev = g[col].shift(k)
        return prev.where(g["tax_assessment_year"].shift(k) == year - k)

    def lead(col, k=1):
        nxt = g[col].shift(-k)
        return nxt.where(g["tax_assessment_year"].shift(-k) == year + k)

    # Property history
    df["chg_1y"] = df["total_value"] / lagged("total_value", 1) - 1
    df["chg_3y"] = df["total_value"] / lagged("total_value", 3) - 1
    df["log_value"] = np.log(df["total_value"])
    df["value_pct"] = df.groupby("tax_assessment_year")["total_value"].rank(pct=True)
    df["land_share"] = df["current_land_value"] / df["total_value"]
    df["vacant_land"] = (df["current_improvement_value"].fillna(0) <= 1_000).astype(int)
    df["building_age"] = (year - df["year_built"]).where(df["year_built"].between(1850, 2100))
    df["years_since_improvement"] = (year - df["big_improvement_year"]).where(
        df["big_improvement_year"].between(1850, 2100))

    # Market context, measured against the whole city in the same year
    by_year = df.groupby("tax_assessment_year")
    df["city_chg_1y"] = by_year["chg_1y"].transform("median")
    df["city_chg_3y"] = by_year["chg_3y"].transform("median")
    df["chg_1y_rel"] = df["chg_1y"] - df["city_chg_1y"]
    df["chg_3y_rel"] = df["chg_3y"] - df["city_chg_3y"]
    nb = df.groupby(["neighbourhood_code", "tax_assessment_year"])
    df["nbhd_chg_1y"] = nb["chg_1y"].transform("median")
    df["nbhd_rel_1y"] = df["nbhd_chg_1y"] - df["city_chg_1y"]
    df["nbhd_rel_3y"] = nb["chg_3y"].transform("median") - df["city_chg_3y"]
    df["zone_rel_1y"] = (df.groupby(["zoning_classification", "tax_assessment_year"])["chg_1y"]
                         .transform("median") - df["city_chg_1y"])
    df["value_vs_nbhd"] = df["log_value"] - nb["log_value"].transform("median")

    # Target: next year's change relative to the city
    df["next_chg"] = lead("total_value") / df["total_value"] - 1
    improvement_change = lead("current_improvement_value") / df["current_improvement_value"].replace(0, np.nan) - 1
    df["redeveloped"] = improvement_change <= REDEVELOPMENT_DROP
    valid = df["next_chg"].notna() & ~df["redeveloped"]
    df["city_next_chg"] = df["next_chg"].where(valid).groupby(df["tax_assessment_year"]).transform("median")
    df["next_rel"] = df["next_chg"] - df["city_next_chg"]
    df["target"] = (df["next_rel"] <= UNDERPERFORM_BY).astype(float)
    df.loc[~valid, "target"] = np.nan
    df["abs_decline"] = (df["next_chg"] <= -0.05).astype(float).where(valid)

    for c in CATEGORICAL:
        df[c] = df[c].astype("category")
    return df.reset_index(drop=True)
