"""Tract income vs. refuse-list coverage: scatter data, fitted lines and a regression write-up.

Inputs:
  refuseServiceMap/refuseServiceMap.csv                    both coverage measures per tract (built by build_tracts.py)
  data/raw/acs2024_b19013_cook.json                        ACS 2020-2024 5-year median household income (B19013), Cook tracts
  Garbage Fee/gabriela-output/tract_assessed_values.csv    median AV, % single-family buildings (private, git-ignored)
  Garbage Fee/gabriela-output/tract_acs_features.csv       race and age shares, ACS 2019-2023 (private, git-ignored)

Outputs:
  incomeScatter/incomeScatter.csv   public: one row per tract, income and both measures
  incomeScatter/fit.json            public: fitted curve per measure for the chart
  analysis/income_regression.md     private (git-ignored): model results

Download the ACS file with:
  curl -G https://api.census.gov/data/2024/acs/acs5 --data-urlencode "get=NAME,B19013_001E,B19013_001M" \
       --data-urlencode "for=tract:*" --data-urlencode "in=state:17 county:031" \
       --data-urlencode "key=$(cat census_api_key.txt)" -o data/raw/acs2024_b19013_cook.json

Run with: .venv/bin/python scripts/income_analysis.py
"""

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

# get_margeff averages over tracts unweighted (each tract counts once); the model itself is weighted.
warnings.filterwarnings("ignore", message="weights are not taken into account by margeff")

ROOT = Path(__file__).resolve().parent.parent
PRIVATE = ROOT / "Garbage Fee" / "gabriela-output"
OUT = ROOT / "incomeScatter"
NOTES = ROOT / "analysis"
OUT.mkdir(exist_ok=True)
NOTES.mkdir(exist_ok=True)

TOP_CODE = 250001          # ACS reports "250,000+" as 250001
MAX_CV = 0.30              # robustness check drops tracts whose income estimate is less reliable than this

MEASURES = {
    "all": dict(label="All residences", n="residences", miss="residences_not_on_list",
                pct="pct_residences_not_on_list", few="too_few_residences"),
    "sf": dict(label="Single-family homes", n="single_family_homes", miss="single_family_not_on_list",
               pct="pct_single_family_not_on_list", few="too_few_single_family"),
}

# ---------------------------------------------------------------- data
rows = json.load(open(ROOT / "data" / "raw" / "acs2024_b19013_cook.json"))
acs = pd.DataFrame(rows[1:], columns=rows[0])
acs["GEOID"] = acs.state + acs.county + acs.tract
acs["income"] = pd.to_numeric(acs.B19013_001E, errors="coerce")
acs["income_moe"] = pd.to_numeric(acs.B19013_001M, errors="coerce")
acs.loc[acs.income < 0, "income"] = np.nan            # -666666666 = no estimate (too few households)
acs.loc[acs.income_moe < 0, "income_moe"] = np.nan    # -333333333 etc. = MOE not computable (top-coded)
acs["income_cv"] = (acs.income_moe / 1.645) / acs.income
acs = acs[["GEOID", "income", "income_moe", "income_cv"]]

tr = pd.read_csv(ROOT / "refuseServiceMap" / "refuseServiceMap.csv", dtype={"GEOID": str})
av = pd.read_csv(PRIVATE / "tract_assessed_values.csv", dtype={"GEOID": str})[["GEOID", "median_av", "pct_single_family"]]
demo = pd.read_csv(PRIVATE / "tract_acs_features.csv", dtype={"GEOID": str})[
    ["GEOID", "pct_black", "pct_hispanic", "pct_asian", "pct_65plus"]]

df = tr.merge(acs, on="GEOID", how="left").merge(av, on="GEOID", how="left").merge(demo, on="GEOID", how="left")
df["log2_income"] = np.log2(df.income)
df["log2_av"] = np.log2(df.median_av)
df["top_coded"] = df.income >= TOP_CODE

# ---------------------------------------------------------------- public scatter CSV
pub = df[["GEOID", "tract_name", "community_area", "income", "income_moe",
          "residences", "residences_not_on_list", "pct_residences_not_on_list",
          "single_family_homes", "single_family_not_on_list", "pct_single_family_not_on_list"]].copy()
pub = pub.rename(columns={"income": "median_household_income", "income_moe": "median_household_income_moe"})
pub["median_household_income"] = pub.median_household_income.astype("Int64")
pub["median_household_income_moe"] = pub.median_household_income_moe.astype("Int64")
pub.sort_values("GEOID").to_csv(OUT / "incomeScatter.csv", index=False)


# ---------------------------------------------------------------- models
def frac_logit(d, m, xcols):
    """Fractional logit: binomial GLM on the share, weighted by building count, overdispersion via Pearson X2."""
    y = d[m["miss"]] / d[m["n"]]
    X = sm.add_constant(d[xcols])
    res = sm.GLM(y, X, family=sm.families.Binomial(), var_weights=d[m["n"]]).fit(scale="X2", cov_type="HC1")
    # Average marginal effect of a doubling of income, in percentage points.
    me = res.get_margeff(at="overall").summary_frame()
    row = me.loc["log2_income"]
    return res, 100 * row["dy/dx"], 100 * row["Conf. Int. Low"], 100 * row["Cont. Int. Hi."], row["Pr(>|z|)"]


SPECS = [
    ("Income only", ["log2_income"]),
    ("+ building mix", ["log2_income", "pct_single_family"]),
    ("+ home value, race, age", ["log2_income", "pct_single_family", "log2_av",
                                 "pct_black", "pct_hispanic", "pct_asian", "pct_65plus"]),
]

lines = ["# Tract income vs. refuse service list coverage", "",
         "Private working notes, not for publication. Built by `scripts/income_analysis.py`.", "",
         "Income: ACS 2020-2024 5-year median household income (B19013) by 2020 census tract. "
         "Controls: % single-family buildings and median assessed value (2024, Gabriela's tract_assessed_values.csv); "
         "race and age shares (ACS 2019-2023, Gabriela's tract_acs_features.csv).", "",
         "Model: fractional logit (binomial GLM on the share not on the list, weighted by the number of buildings, "
         "Pearson-scaled for overdispersion, HC1 robust errors). Effect = average marginal effect of a **doubling of "
         "median household income**, in percentage points of the share not on the list, averaged across tracts "
         "(each tract counts once).", ""]

fit = {}
for key, m in MEASURES.items():
    base = df[(df[m["n"]] > 0) & df.income.notna()].copy()
    n_no_income = ((df[m["n"]] > 0) & df.income.isna()).sum()
    lines += [f"## {m['label']}", "",
              f"{len(base)} tracts with at least one building and an income estimate "
              f"({n_no_income} dropped for no income estimate; {int(base.top_coded.sum())} top-coded at $250,000+).", ""]

    # Simple correlation on the raw scatter (unweighted, all tracts plotted)
    r = np.corrcoef(base.log2_income, base[m["pct"]])[0, 1]
    lines += [f"Unweighted correlation of log income with the share not on the list: r = {r:+.2f}.", "",
              "| Model | Tracts | Effect of doubling income (pts) | 95% CI | p |", "|---|---|---|---|---|"]
    for name, xcols in SPECS:
        d = base.dropna(subset=xcols)
        res, eff, lo, hi, p = frac_logit(d, m, xcols)
        lines.append(f"| {name} | {len(d)} | {eff:+.2f} | {lo:+.2f} to {hi:+.2f} | {p:.3g} |")
        if name == "Income only":
            # Fitted curve for the chart: the income-only model's prediction across the income range.
            xs = np.linspace(np.log2(base.income.quantile(0.01)), np.log2(TOP_CODE), 40)
            pred = res.predict(sm.add_constant(pd.DataFrame({"log2_income": xs}), has_constant="add"))
            fit[key] = [{"income": round(float(2 ** x)), "pct": round(float(100 * p_), 2)} for x, p_ in zip(xs, pred)]
    # Robustness: drop unreliable income estimates
    d = base[(base.income_cv <= MAX_CV) | base.top_coded].dropna(subset=SPECS[-1][1])
    res, eff, lo, hi, p = frac_logit(d, m, SPECS[-1][1])
    lines.append(f"| Full model, income CV <= {MAX_CV:.0%} only | {len(d)} | {eff:+.2f} | {lo:+.2f} to {hi:+.2f} | {p:.3g} |")
    # Full-model coefficients for reference
    d = base.dropna(subset=SPECS[-1][1])
    res, *_ = frac_logit(d, m, SPECS[-1][1])
    me = res.get_margeff(at="overall").summary_frame()
    lines += ["", "Full model, all average marginal effects (pts per unit; log2 terms are per doubling):", "",
              "| Term | Effect | 95% CI | p |", "|---|---|---|---|"]
    for term, row in me.iterrows():
        lines.append(f"| {term} | {100 * row['dy/dx']:+.3f} | {100 * row['Conf. Int. Low']:+.3f} to "
                     f"{100 * row['Cont. Int. Hi.']:+.3f} | {row['Pr(>|z|)']:.3g} |")
    lines.append("")

# ---------------------------------------------------------------- plain linear models (OLS)
df["income_10k"] = df.income / 10000
df["av_10k"] = df.median_av / 10000
OLS_SPECS = [
    ("Income only", ["income_10k"]),
    ("+ building mix", ["income_10k", "pct_single_family"]),
    ("+ home value, race, age", ["income_10k", "pct_single_family", "av_10k",
                                 "pct_black", "pct_hispanic", "pct_asian", "pct_65plus"]),
]
lines += ["## Plain linear models (OLS)", "",
          "Ordinary least squares, one point per tract, unweighted, HC1 robust errors. Outcome: the share not on the "
          "list in percentage points. Income in $10,000s and home value (median AV) in $10,000s, so the income "
          "coefficient reads as \"each additional $10,000 of tract median household income goes with X more (or fewer) "
          "points.\" R-squared is the share of tract-to-tract variation the model accounts for. Main sample: tracts with "
          "at least 25 buildings of the kind counted (smaller tracts swing wildly); the last row uses every tract.", ""]
for key, m in MEASURES.items():
    lines += [f"### {m['label']}", "",
              "| Model | Tracts | Income coef. (pts per $10k) | 95% CI | p | R-squared |", "|---|---|---|---|---|---|"]
    base = df[(df[m["n"]] > 0) & df.income.notna()]
    samples = [(name, base[~base[m["few"]]], x) for name, x in OLS_SPECS]
    samples.append(("Full model, every tract", base, OLS_SPECS[-1][1]))
    for name, d, xcols in samples:
        d = d.dropna(subset=xcols)
        res = sm.OLS(d[m["pct"]], sm.add_constant(d[xcols])).fit(cov_type="HC1")
        lo, hi = res.conf_int().loc["income_10k"]
        lines.append(f"| {name} | {len(d)} | {res.params['income_10k']:+.2f} | {lo:+.2f} to {hi:+.2f} | "
                     f"{res.pvalues['income_10k']:.3g} | {res.rsquared:.2f} |")
    # R-squared of each block on its own, for "how much does income explain" vs. home value
    d = base[~base[m["few"]]].dropna(subset=OLS_SPECS[-1][1])
    r2 = {lab: sm.OLS(d[m["pct"]], sm.add_constant(d[cols])).fit().rsquared
          for lab, cols in [("income alone", ["income_10k"]), ("home value alone", ["av_10k"]),
                            ("building mix alone", ["pct_single_family"])]}
    lines += ["", "R-squared on the same tracts: " + "; ".join(f"{k} {v:.2f}" for k, v in r2.items()) + ".", ""]

# ---------------------------------------------------------------- which variables matter (full OLS)
IMP_X = ["income_10k", "av_10k", "pct_single_family", "pct_black", "pct_hispanic", "pct_asian", "pct_65plus"]
demo2 = pd.read_csv(PRIVATE / "tract_acs_features.csv", dtype={"GEOID": str})[["GEOID", "pct_under18"]]
df = df.merge(demo2, on="GEOID", how="left")
IMP_X.append("pct_under18")
IMP_LABELS = {"income_10k": "Median household income", "av_10k": "Median assessed value",
              "pct_single_family": "% single-family buildings", "pct_black": "% Black", "pct_hispanic": "% Hispanic",
              "pct_asian": "% Asian", "pct_65plus": "% age 65+", "pct_under18": "% under 18"}
lines += ["## Which variables matter (full linear model)", "",
          "OLS with every variable at once, tracts with at least 25 buildings, HC1 errors. \"Per 1 SD\" = change in "
          "points for a typical (one standard deviation) difference in that variable, so effects compare across units. "
          "\"R-squared lost\" = how much explanatory power disappears when that one variable is dropped (its unique "
          "contribution). Age reference group is 18-64; race reference group is white and other.", ""]
for key, m in MEASURES.items():
    d = df[(df[m["n"]] > 0) & ~df[m["few"]]].dropna(subset=IMP_X + [m["pct"]])
    res = sm.OLS(d[m["pct"]], sm.add_constant(d[IMP_X])).fit(cov_type="HC1")
    rows_ = []
    for x in IMP_X:
        r_drop = sm.OLS(d[m["pct"]], sm.add_constant(d[[c for c in IMP_X if c != x]])).fit().rsquared
        rows_.append((IMP_LABELS[x], res.params[x] * d[x].std(), d[x].std(), res.pvalues[x], res.rsquared - r_drop))
    rows_.sort(key=lambda r: -r[4])
    lines += [f"### {m['label']} ({len(d)} tracts, R-squared {res.rsquared:.2f}, mean {d[m['pct']].mean():.1f}%)", "",
              "| Variable | Pts per 1 SD | 1 SD = | p | R-squared lost if dropped |", "|---|---|---|---|---|"]
    for lab, eff, sd, p_, lost in rows_:
        unit = f"${sd * 10:,.0f}k" if lab.startswith("Median") else f"{sd:.1f} pts"
        lines.append(f"| {lab} | {eff:+.2f} | {unit} | {p_:.3g} | {lost:.3f} |")
    lines.append("")

lines += ["## Caveats", "",
          "- Tract-level (ecological) relationships: they describe tracts, not households.",
          "- ACS tract income has wide margins of error; the CV robustness row drops the least reliable estimates.",
          "- \"Not on the list\" includes PIN-matching failures (about 13,300 list rows have no usable PIN).",
          "- Income and home value move together; with both in the model, each one's effect is net of the other.",
          ""]
(NOTES / "income_regression.md").write_text("\n".join(lines))
(OUT / "fit.json").write_text(json.dumps(fit, separators=(",", ":")))
print("\n".join(lines))
