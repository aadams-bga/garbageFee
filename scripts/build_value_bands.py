"""Share of eligible buildings not on the refuse service list, by building type and home value.

Home value = Cook County Assessor 2024 assessed value x 10 (residential property is assessed at 10% of
market value), i.e. the Assessor's estimated market value. "On the list" = PIN or street address match.

Input:  data/build/buildings.parquet   (scripts/build_buildings.py)
Output: valueBands/valueBands.csv                    public, one row per residential building type x value band
        valueBandsByClass/valueBandsByClass.csv      public, one row per eligible assessor class x value band
                                                     (class 211 = 2-4 unit buildings only)

Run with: .venv/bin/python scripts/build_value_bands.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "valueBands"
OUT.mkdir(exist_ok=True)

BANDS = [0, 150_000, 250_000, 400_000, 700_000, np.inf]
BAND_LABELS = ["Under $150k", "$150k-$250k", "$250k-$400k", "$400k-$700k", "$700k+"]

b = pd.read_parquet(ROOT / "data" / "build" / "buildings.parquet")
b["market_value"] = b.av * 10
b["band"] = pd.cut(b.market_value, BANDS, right=False, labels=BAND_LABELS)

# Chart series for valueBands: residential building types; older and newer single-family houses combined.
# The types the city serves or may serve; 5+ unit, condo and apartment buildings are not eligible, and
# "2-6 unit buildings, unit count unknown" is left out (no unit count to place it).
SERIES = {"Other single-family houses": "Single-family homes", "Newer two-story houses": "Single-family homes",
          "2-4 unit buildings": "Two- to four-unit buildings",
          "Rowhouses and townhomes": "Rowhouses and townhomes", "Mixed-use buildings": "Mixed-use buildings"}
r = b[b.group.isin(list(SERIES)) & (b.av > 0)].copy()
r["series"] = r.group.map(SERIES)
t = (r.groupby(["series", "eligibility", "band"], observed=True)
       .agg(buildings=("pin10", "size"), on_list=("on_list", "sum"),
            median_market_value=("market_value", "median"))
       .reset_index())
t["not_on_list"] = t.buildings - t.on_list
t["pct_not_on_list"] = (100 * t.not_on_list / t.buildings).round(1)
t["band_order"] = t.band.cat.codes + 1
t["band_min"] = t.band_order.map(dict(enumerate(BANDS[:-1], start=1))).astype(int)
t["median_market_value"] = t.median_market_value.round(-3).astype(int)
t = t[["series", "eligibility", "band_order", "band", "band_min", "buildings", "not_on_list", "pct_not_on_list", "median_market_value"]]
t.sort_values(["series", "band_order"]).to_csv(OUT / "valueBands.csv", index=False)

e = b[b.eligibility.eq("Eligible") & (b.av > 0)].copy()   # used by the per-class table below
print(t.to_string(index=False))


# ------------------------------------------------------------------ per assessor class
OUT2 = ROOT / "valueBandsByClass"
OUT2.mkdir(exist_ok=True)
e["class_key"] = np.where(e.cls.eq("211"), "211", e.cls)
c = (e.groupby(["class_key", "group", "band"], observed=True)
       .agg(buildings=("pin10", "size"), on_list=("on_list", "sum"))
       .reset_index())
c["not_on_list"] = c.buildings - c.on_list
c["pct_not_on_list"] = (100 * c.not_on_list / c.buildings).round(1)
c["band_order"] = c.band.cat.codes + 1
c = c.rename(columns={"class_key": "assessor_class"})
c = c[["assessor_class", "group", "band_order", "band", "buildings", "not_on_list", "pct_not_on_list"]]
c.sort_values(["assessor_class", "band_order"]).to_csv(OUT2 / "valueBandsByClass.csv", index=False)
wide = c.pivot(index="assessor_class", columns="band_order", values="pct_not_on_list")
n = c.pivot(index="assessor_class", columns="band_order", values="buildings")
print("\npct not on list by class x band:\n", wide.to_string())
print("\nbuildings:\n", n.to_string())
