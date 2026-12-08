"""Train and test the relative value risk model, then score the latest year.

Walk forward testing: for each test year, train only on earlier years, then
predict that year. This mimics how a lender would actually use the model and
never lets future information leak into training.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from features import NUMERIC_FEATURES

# Neighbourhood ID is left out on purpose: it memorizes past winners and hurt walk forward accuracy.
MODEL_CATEGORICAL = ["zoning_classification"]
FEATURES = NUMERIC_FEATURES + MODEL_CATEGORICAL
HALF_LIFE_YEARS = 2  # recent years count more: a year 2 years older gets half the weight
BLUE, ORANGE, GREEN, GREY, INK, INK2 = "#257de0", "#f47230", "#00a37a", "#9c9c9c", "#191919", "#666666"
SEED = 7
MIN_TRAIN_YEARS = 4


def _style(ax, title, xlabel="", ylabel=""):
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=10)
    ax.set_xlabel(xlabel, color=INK2)
    ax.set_ylabel(ylabel, color=INK2)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    for s in ["left", "bottom"]:
        ax.spines[s].set_color("#cccccc")
    ax.tick_params(colors=INK2)
    ax.grid(axis="y", color="#eeeeee", linewidth=0.8)
    ax.set_axisbelow(True)


def gbm():
    return HistGradientBoostingClassifier(
        max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=300,
        l2_regularization=2.0, categorical_features="from_dtype",
        early_stopping=True, validation_fraction=0.15, random_state=SEED,
    )


def logit():
    num = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
    cat = OneHotEncoder(handle_unknown="ignore", min_frequency=50)
    pre = ColumnTransformer([("num", num, NUMERIC_FEATURES), ("cat", cat, MODEL_CATEGORICAL)])
    return make_pipeline(pre, LogisticRegression(max_iter=3000, C=0.5))


def recency_weights(years, ref_year):
    return 0.5 ** ((ref_year - 1 - years) / HALF_LIFE_YEARS)


def rule_score(df):
    """Simple lender heuristic: neighbourhoods that lagged the city last year keep lagging."""
    return -df["nbhd_rel_1y"].fillna(0).values


def _metrics(y, p):
    order = np.argsort(-p)
    top = order[: max(1, len(p) // 10)]
    base = float(y.mean())
    top_rate = float(y[top].mean())
    return {
        "roc_auc": round(float(roc_auc_score(y, p)), 3),
        "pr_auc": round(float(average_precision_score(y, p)), 3),
        "base_rate": round(base, 4),
        "top_decile_rate": round(top_rate, 4),
        "top_decile_lift": round(top_rate / base, 2) if base > 0 else None,
    }


def run(panel: pd.DataFrame, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    charts = out_dir / "charts"
    charts.mkdir(exist_ok=True)

    labelled = panel.dropna(subset=["target"]).copy()
    years = sorted(labelled["tax_assessment_year"].unique())
    test_years = [y for y in years if sum(t < y for t in years) >= MIN_TRAIN_YEARS]

    oos, per_year = [], []
    for ty in test_years:
        tr = labelled[labelled["tax_assessment_year"] < ty]
        te = labelled[labelled["tax_assessment_year"] == ty].copy()
        y_tr = tr["target"].astype(int).values
        y_te = te["target"].astype(int).values
        w = recency_weights(tr["tax_assessment_year"].values, ty)
        te["p_gbm"] = gbm().fit(tr[FEATURES], y_tr, sample_weight=w).predict_proba(te[FEATURES])[:, 1]
        te["p_log"] = logit().fit(tr[FEATURES], y_tr, logisticregression__sample_weight=w) \
            .predict_proba(te[FEATURES])[:, 1]
        te["p_rule"] = rule_score(te)
        oos.append(te)
        per_year.append({
            "test_year": int(ty), "n": int(len(te)), "underperform_rate": round(float(y_te.mean()), 3),
            "market_median_change_next_year": round(float(te["city_next_chg"].iloc[0]), 3),
            "auc_ai_model": round(float(roc_auc_score(y_te, te["p_gbm"])), 3),
            "auc_logistic": round(float(roc_auc_score(y_te, te["p_log"])), 3),
            "auc_rule": round(float(roc_auc_score(y_te, te["p_rule"])), 3),
        })
        print(per_year[-1])
    oos = pd.concat(oos)
    y = oos["target"].astype(int).values

    results = {
        "target": "next year, assessed value does 5+ points worse than the median Vancouver income property",
        "universe": "whole parcels (not strata units) in multiple dwelling, commercial, industrial, "
                    "comprehensive development and historical area zones",
        "test_years": [int(t) for t in test_years],
        "n_test_total": int(len(oos)),
        "n_properties": int(panel["folio"].nunique()),
        "years_in_data": [int(years[0]), int(panel["tax_assessment_year"].max())],
        "gradient_boosting": _metrics(y, oos["p_gbm"].values),
        "logistic_regression": _metrics(y, oos["p_log"].values),
        "neighbourhood_trend_rule": _metrics(y, oos["p_rule"].values),
        "per_year": per_year,
        "mean_auc": {
            "ai_model": round(float(np.mean([r["auc_ai_model"] for r in per_year])), 3),
            "logistic": round(float(np.mean([r["auc_logistic"] for r in per_year])), 3),
            "rule": round(float(np.mean([r["auc_rule"] for r in per_year])), 3),
        },
        "model_choice": ("Compared 5 variants on the same walk forward years (base, recency weights, "
                         "no neighbourhood ID, and combinations); kept no neighbourhood ID plus 2 year half life "
                         "recency weights"),
        "brier_ai_model": round(float(brier_score_loss(y, oos["p_gbm"])), 4),
        "absolute_decline_rate_by_year": {
            int(k): round(float(v), 3) for k, v in labelled.groupby("tax_assessment_year")["abs_decline"].mean().items()
        },
    }

    # Final model on every labelled year; importance measured on the latest held out year
    final = gbm().fit(labelled[FEATURES], labelled["target"].astype(int).values,
                      sample_weight=recency_weights(labelled["tax_assessment_year"].values, years[-1] + 1))
    last_ty = test_years[-1]
    tr_last = labelled[labelled["tax_assessment_year"] < last_ty]
    te_last = labelled[labelled["tax_assessment_year"] == last_ty]
    m_last = gbm().fit(tr_last[FEATURES], tr_last["target"].astype(int).values,
                       sample_weight=recency_weights(tr_last["tax_assessment_year"].values, last_ty))
    imp = permutation_importance(m_last, te_last[FEATURES], te_last["target"].astype(int), scoring="roc_auc",
                                 n_repeats=5, random_state=SEED)
    importance = pd.Series(imp.importances_mean, index=FEATURES).sort_values(ascending=False).round(4)
    results["feature_importance_auc_drop"] = importance.to_dict()

    # Chart 1: AUC by test year
    py = pd.DataFrame(per_year).set_index("test_year")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for col, c, lab in [("auc_ai_model", BLUE, "AI model"), ("auc_logistic", GREEN, "Logistic regression"),
                        ("auc_rule", ORANGE, "Neighbourhood trend rule")]:
        ax.plot(py.index, py[col], color=c, linewidth=2, marker="o", markersize=6, label=lab)
    ax.axhline(0.5, color=GREY, linestyle="--", linewidth=1.2)
    ax.text(py.index.max() + 0.08, 0.5, "random\nguessing", color=INK2, fontsize=9, va="center")
    lo = min(0.4, py[["auc_ai_model", "auc_logistic", "auc_rule"]].values.min() - 0.03)
    ax.set_ylim(lo, max(0.8, py[["auc_ai_model", "auc_logistic", "auc_rule"]].values.max() + 0.03))
    ax.set_xlim(py.index.min() - 0.3, py.index.max() + 0.6)
    ax.set_xticks(py.index)
    ax.legend(frameon=False, loc="upper left", ncol=3, fontsize=9)
    _style(ax, "Walk forward test: ROC AUC in each year the model never saw", "Assessment year predicted from",
           "ROC AUC")
    fig.tight_layout()
    fig.savefig(charts / "auc_by_year.png", dpi=160)
    plt.close(fig)

    # Chart 2: risk deciles, all out of sample years pooled
    dec = pd.DataFrame({"p": oos["p_gbm"].values, "y": y})
    dec["decile"] = pd.qcut(dec["p"].rank(method="first"), 10, labels=range(1, 11))
    by_dec = dec.groupby("decile", observed=True)["y"].mean() * 100
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(by_dec.index.astype(int), by_dec.values, color=[ORANGE if d == 10 else BLUE for d in by_dec.index],
           width=0.7)
    ax.axhline(y.mean() * 100, color=GREY, linestyle="--", linewidth=1.5)
    ax.text(0.55, y.mean() * 100, f" average {y.mean()*100:.1f}%", color=INK2, va="bottom", fontsize=9)
    ax.set_xticks(range(1, 11))
    _style(ax, f"Share that underperformed the market by 5+ points, by AI risk decile "
               f"({test_years[0]}-{test_years[-1]})", "AI model risk decile (10 = highest risk)", "% underperformed")
    fig.tight_layout()
    fig.savefig(charts / "risk_deciles.png", dpi=160)
    plt.close(fig)

    # Chart 3: feature importance
    names = {"value_pct": "Value rank in city", "land_share": "Land share of value", "chg_1y_rel": "Own 1 yr change vs city",
             "chg_3y_rel": "Own 3 yr change vs city", "nbhd_rel_1y": "Neighbourhood 1 yr vs city",
             "nbhd_rel_3y": "Neighbourhood 3 yr vs city", "zone_rel_1y": "Zoning group 1 yr vs city",
             "building_age": "Building age", "years_since_improvement": "Years since major improvement",
             "vacant_land": "Vacant land", "value_vs_nbhd": "Value vs neighbourhood median",
             "zoning_classification": "Zoning group", "neighbourhood_code": "Neighbourhood"}
    top = importance.head(10)[::-1]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh([names.get(i, i) for i in top.index], top.values, color=BLUE, height=0.6)
    _style(ax, f"What drives the prediction (drop in ROC AUC when shuffled, {last_ty})")
    ax.grid(axis="x", color="#eeeeee")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(charts / "feature_importance.png", dpi=160)
    plt.close(fig)

    # Chart 4: market history by zoning group (why market drops go in the stress test)
    hist = (panel.dropna(subset=["chg_1y"])
            .groupby(["tax_assessment_year", "zoning_classification"], observed=True)["chg_1y"]
            .median().unstack() * 100)
    keep = [c for c in ["MULTIPLE DWELLING", "COMMERCIAL", "INDUSTRIAL"] if c in hist.columns]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ends = []
    for col, c in zip(keep, [BLUE, ORANGE, GREEN]):
        ser = hist[col].dropna()
        ax.plot(ser.index, ser.values, color=c, linewidth=2)
        ends.append([ser.values[-1], col.title(), ser.index[-1]])
    ends.sort(key=lambda e: -e[0])
    for i in range(1, len(ends)):  # keep end labels at least 2.5 points apart
        ends[i][0] = min(ends[i][0], ends[i - 1][0] - 2.5)
    for yv, lab, xv in ends:
        ax.text(xv + 0.15, yv, lab, color=INK2, va="center", fontsize=9)
    ax.axhline(0, color=GREY, linewidth=1)
    ax.set_xticks(list(hist.index))
    ax.set_xlim(hist.index.min() - 0.3, hist.index.max() + 1.6)
    _style(ax, "Median yearly change in assessed value, Vancouver income properties", "Assessment year",
           "% change from prior year")
    fig.tight_layout()
    fig.savefig(charts / "market_history.png", dpi=160)
    plt.close(fig)

    # Score the newest year
    latest_year = int(panel["tax_assessment_year"].max())
    latest = panel[panel["tax_assessment_year"] == latest_year].copy()
    latest["p_under"] = final.predict_proba(latest[FEATURES])[:, 1]

    keys = ["neighbourhood_code", "zoning_classification"]
    hist_stats = labelled.groupby(keys, observed=True).agg(
        hist_underperform_rate=("target", "mean"),
        hist_p5_change=("next_chg", lambda s: s.quantile(0.05)))
    worst_year = (labelled.groupby(keys + ["tax_assessment_year"], observed=True)["next_chg"].median()
                  .groupby(level=[0, 1], observed=True).min().rename("worst_year_median_change"))
    seg = (latest.groupby(keys, observed=True)
           .agg(properties=("folio", "size"), predicted_underperform_prob=("p_under", "mean"),
                median_value=("total_value", "median"))
           .join(hist_stats).join(worst_year))
    streets = (latest.groupby("neighbourhood_code", observed=True)["street_name"]
               .agg(lambda s: ", ".join(s.dropna().value_counts().head(3).index.str.title())))
    seg = seg.join(streets.rename("example_streets"), on="neighbourhood_code")
    seg = seg[seg["properties"] >= 30].reset_index()
    seg.insert(0, "segment", seg["neighbourhood_code"].astype(str) + " | " + seg["zoning_classification"].astype(str))
    seg = seg.sort_values("predicted_underperform_prob", ascending=False)
    seg.to_csv(out_dir / f"segment_risk_{latest_year}.csv", index=False)
    latest[["folio", "neighbourhood_code", "zoning_classification", "street_name", "total_value", "p_under"]] \
        .sort_values("p_under", ascending=False).to_csv(out_dir / f"property_scores_{latest_year}.csv", index=False)

    results["scored_year"] = latest_year
    results["segments_scored"] = int(len(seg))
    (out_dir / "metrics.json").write_text(json.dumps(results, indent=2))
    return results
