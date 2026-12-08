"""Load City of Vancouver property tax report exports into one clean table.

The City publishes BC Assessment values for every property, split across several
datasets by year. Each export can be comma or semicolon separated, so we sniff
the delimiter and normalise column names before combining them.
"""
from pathlib import Path

import pandas as pd

KEEP = [
    "pid", "folio", "legal_type", "zoning_district", "zoning_classification",
    "neighbourhood_code", "current_land_value", "current_improvement_value",
    "previous_land_value", "previous_improvement_value", "tax_assessment_year",
    "year_built", "big_improvement_year", "tax_levy", "report_year", "street_name",
]
NUMERIC = [
    "current_land_value", "current_improvement_value", "previous_land_value",
    "previous_improvement_value", "tax_assessment_year", "year_built",
    "big_improvement_year", "tax_levy", "report_year",
]


def _read_one(path: Path) -> pd.DataFrame:
    read_kw = dict(dtype=str, low_memory=False, usecols=lambda c: c.strip().lower() in KEEP, encoding="utf-8-sig")
    if path.suffix.lower() == ".zip":
        import io
        import zipfile
        with zipfile.ZipFile(path) as zf:
            # Mac zips add hidden __MACOSX files; pick the real CSV.
            name = next(n for n in zf.namelist() if n.lower().endswith(".csv") and not n.startswith("__MACOSX"))
            with zf.open(name) as fh:
                header = io.TextIOWrapper(fh, encoding="utf-8-sig", errors="replace").readline()
            sep = ";" if header.count(";") > header.count(",") else ","
            with zf.open(name) as fh:
                df = pd.read_csv(fh, sep=sep, **read_kw)
    else:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            header = fh.readline()
        sep = ";" if header.count(";") > header.count(",") else ","
        df = pd.read_csv(path, sep=sep, **read_kw)
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    cols = [c for c in KEEP if c in df.columns]
    df = df[cols].copy()
    for c in NUMERIC:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def harmonize_zoning(df: pd.DataFrame) -> pd.Series:
    """Put pre and post 2023 zoning labels on one scale.

    In 2023 the City replaced 'Multiple Dwelling', 'One-Family Dwelling' and
    'Two-Family Dwelling' with 'Residential' and 'Residential Inclusive'. The
    zoning district code (RM-4, RT-5, R1-1...) still tells them apart, so we map
    the new labels back to the old groups using that code.
    """
    cls = df["zoning_classification"].copy()
    prefix = df["zoning_district"].fillna("").str.extract(r"^([A-Z]+[0-9]?)")[0].fillna("")
    residential = cls == "RESIDENTIAL"
    cls = cls.mask(residential & prefix.str.startswith("RT"), "TWO-FAMILY DWELLING")
    cls = cls.mask(residential & ~prefix.str.startswith("RT"), "MULTIPLE DWELLING")  # RM, FM, R3, R4, R5
    cls = cls.mask(cls == "RESIDENTIAL RENTAL", "MULTIPLE DWELLING")
    cls = cls.mask(cls == "RESIDENTIAL INCLUSIVE", "ONE-FAMILY DWELLING")  # R1-1, which replaced RS zones
    cls = cls.mask(cls == "OTHER", "COMPREHENSIVE DEVELOPMENT")
    return cls


def load_property_tax(raw_dir: str | Path) -> pd.DataFrame:
    """Read every property tax CSV in raw_dir and return one deduplicated table."""
    raw_dir = Path(raw_dir)
    files = sorted(p for p in raw_dir.iterdir()
                   if p.suffix.lower() in (".csv", ".zip") and "tax" in p.name.lower())
    if not files:
        raise FileNotFoundError(f"No property tax CSV files found in {raw_dir}")
    df = pd.concat([_read_one(p) for p in files], ignore_index=True)

    df = df.dropna(subset=["folio", "tax_assessment_year"])
    df["tax_assessment_year"] = df["tax_assessment_year"].astype(int)
    df["folio"] = df["folio"].str.strip()
    for c in ["legal_type", "zoning_classification", "zoning_district", "neighbourhood_code"]:
        if c in df.columns:
            df[c] = df[c].fillna("UNKNOWN").astype(str).str.strip().str.upper()

    df["zoning_classification"] = harmonize_zoning(df)

    # Keep the latest report for each property and assessment year.
    sort_cols = ["folio", "tax_assessment_year"] + (["report_year"] if "report_year" in df.columns else [])
    df = df.sort_values(sort_cols).drop_duplicates(["folio", "tax_assessment_year"], keep="last")
    df["total_value"] = df["current_land_value"].fillna(0) + df["current_improvement_value"].fillna(0)
    return df.reset_index(drop=True)


if __name__ == "__main__":
    import sys

    out = load_property_tax(sys.argv[1] if len(sys.argv) > 1 else "data/raw")
    print(out.shape)
    print(out.groupby("tax_assessment_year").size())
