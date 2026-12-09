"""One row per building (10-digit PIN): class, tract, units, building group, and whether it is on the
City's refuse service list, matched by PIN or by street address.

Inputs (private, git-ignored):
  Garbage Fee/gabriela-output/served_property_values.csv   every Chicago 10-digit PIN with 2024 class, on-list-by-PIN flag
  analysis/off_list_pins_address_on_list.csv               PINs whose address is on the list (scripts/address_check.py)
  data/raw/parcel_tracts/p_*.csv                           Parcel Universe 2025: pin10 -> census tract (Chicago)
  data/raw/ccao_chars/apts_*.csv                           Assessor 2024 characteristics, classes 211/212: apartments per card

Outputs:
  data/build/buildings.parquet           private building table (no addresses)
  buildingTypes/buildingTypes.csv        public: one row per building group
  buildingTypes/classTable.csv           public: one row per assessor class

Run after scripts/address_check.py:  .venv/bin/python scripts/build_buildings.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
GAB = ROOT / "Garbage Fee" / "gabriela-output"
RAW = ROOT / "data" / "raw"
BUILD = ROOT / "data" / "build"
OUT = ROOT / "buildingTypes"
BUILD.mkdir(parents=True, exist_ok=True)
OUT.mkdir(exist_ok=True)

SINGLE_FAMILY = {"202", "203", "204", "205", "206", "207", "208", "209", "234", "278"}
NEWER_TWO_STORY = {"207", "208", "278"}   # two-story houses up to 62 years old
CLASS_NAMES = {
    "0": "Tax-exempt", "100": "Vacant land", "190": "Minor improvement on vacant land",
    "200": "Residential land", "201": "Residential garage",
    "202": "One-story house, up to 999 sq ft", "203": "One-story house, 1,000-1,800 sq ft",
    "204": "One-story house, 1,801+ sq ft", "205": "Two-story house, 62+ years old, up to 2,200 sq ft",
    "206": "Two-story house, 62+ years old, 2,201-4,999 sq ft",
    "207": "Two-story house, up to 62 years old, up to 2,000 sq ft",
    "208": "Two-story house, up to 62 years old, 3,801-4,999 sq ft", "209": "Two-story house, 5,000+ sq ft",
    "210": "Older rowhouse or townhouse (62+ years)", "211": "Apartment building, 2-6 units",
    "212": "Mixed-use building, storefront plus up to 6 apartments", "234": "Split-level house",
    "241": "Vacant land next to a home, same owner", "278": "Two-story house, up to 62 years old, 2,001-3,800 sq ft",
    "290": "Minor residential improvement", "295": "Newer townhome or rowhouse (up to 62 years)",
    "297": "Special residential improvement", "299": "Condominium building",
}
WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5, "Six": 6, "None": 0}

# ------------------------------------------------------------------ buildings + on-list flags
b = pd.read_csv(GAB / "served_property_values.csv", usecols=["pin10", "cls", "av", "served"],
                dtype={"pin10": str, "cls": str})
b["on_list_pin"] = b.served.astype(str).str.lower().eq("true")
addr_hits = set(pd.read_csv(ROOT / "analysis" / "off_list_pins_address_on_list.csv", dtype={"pin10": str}).pin10)
b["on_list_address"] = ~b.on_list_pin & b.pin10.isin(addr_hits)
b["on_list"] = b.on_list_pin | b.on_list_address
b = b.drop(columns="served")

# ------------------------------------------------------------------ tract
pt = pd.concat([pd.read_csv(f, dtype=str) for f in sorted((RAW / "parcel_tracts").glob("p_*.csv"))])
pt = pt.dropna(subset=["census_tract_geoid"]).drop_duplicates("pin10")   # a few PINs straddle tracts: keep first
b = b.merge(pt.rename(columns={"census_tract_geoid": "tract"}), on="pin10", how="left")

# ------------------------------------------------------------------ units for 2-6 unit and mixed-use buildings
ch = pd.concat([pd.read_csv(f, dtype=str) for f in sorted((RAW / "ccao_chars").glob("apts_*.csv"))])
ch["pin10"] = ch.pin.str[:10]
ch["apts"] = ch.char_apts.map(WORDS)
# Eligibility is per building, and a PIN can hold several buildings (cards): use the largest one.
units = ch.groupby("pin10").apts.max().rename("units")
b = b.merge(units, on="pin10", how="left")
b.loc[~b.cls.isin(["211", "212"]), "units"] = np.nan

# ------------------------------------------------------------------ groups and eligibility
def group(cls, units):
    if cls in NEWER_TWO_STORY:
        return "Newer two-story houses"
    if cls in SINGLE_FAMILY:
        return "Other single-family houses"
    if cls in ("210", "295"):
        return "Rowhouses and townhomes"
    if cls == "211":
        if pd.isna(units) or units < 2:
            return "2-6 unit buildings, unit count unknown"
        return "2-4 unit buildings" if units <= 4 else "5-6 unit buildings"
    if cls == "212":
        return "Mixed-use buildings"
    if cls == "299":
        return "Condominium buildings"
    if cls.startswith("3"):
        return "Apartment buildings, 7+ units"
    if cls in ("100", "190", "200", "201", "241", "290", "297") or cls.startswith("1"):
        return "Vacant land and garages"
    if cls[:1] in "45678":
        return "Commercial and industrial"
    return "Tax-exempt and other"


ELIGIBILITY = {
    "Other single-family houses": "Eligible", "Newer two-story houses": "Eligible", "2-4 unit buildings": "Eligible",
    "Rowhouses and townhomes": "Depends", "Mixed-use buildings": "Depends",
    "2-6 unit buildings, unit count unknown": "Depends",
    "5-6 unit buildings": "Not eligible", "Condominium buildings": "Not eligible",
    "Apartment buildings, 7+ units": "Not eligible", "Commercial and industrial": "Not eligible",
    "Vacant land and garages": "No building to serve", "Tax-exempt and other": "No building to serve",
}
b["group"] = [group(c, u) for c, u in zip(b.cls, b.units)]
b["eligibility"] = b.group.map(ELIGIBILITY)
b.to_parquet(BUILD / "buildings.parquet", index=False)


# ------------------------------------------------------------------ public tables
def summarize(df, by):
    g = df.groupby(by).agg(buildings=("pin10", "size"), on_list_by_pin=("on_list_pin", "sum"),
                           on_list_by_address_only=("on_list_address", "sum"), on_list=("on_list", "sum"))
    g["not_on_list"] = g.buildings - g.on_list
    g["pct_not_on_list"] = (100 * g.not_on_list / g.buildings).round(1)
    g["pct_not_on_list_pin_match_only"] = (100 * (1 - g.on_list_by_pin / g.buildings)).round(1)
    return g.reset_index()


grp = summarize(b, ["group", "eligibility"]).sort_values("buildings", ascending=False)
grp.to_csv(OUT / "buildingTypes.csv", index=False)

cl = summarize(b, ["cls"])
cl.insert(1, "description", cl.cls.map(CLASS_NAMES).fillna(""))
cl = cl.merge(b.drop_duplicates("cls")[["cls", "group", "eligibility"]], on="cls")
cl = cl.rename(columns={"cls": "assessor_class"}).sort_values("buildings", ascending=False)
cl.to_csv(OUT / "classTable.csv", index=False)

print(f"{len(b):,} buildings; {b.tract.isna().sum():,} without a tract; "
      f"on list by PIN {b.on_list_pin.sum():,}, plus by address {b.on_list_address.sum():,}")
print(f"2-6 unit buildings by units: {b[b.cls == '211'].units.value_counts(dropna=False).sort_index().to_dict()}")
pd.set_option("display.width", 220)
print(grp.to_string(index=False))
sf = summarize(b[b.cls.isin(SINGLE_FAMILY)], ["cls"])
print("\nSingle-family classes:\n" + sf[["cls", "buildings", "pct_not_on_list_pin_match_only", "pct_not_on_list"]].to_string(index=False))
