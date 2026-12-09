"""Build the tract layer and the public CSV for the refuse service map.

Two measures per tract, both "share NOT on the City's refuse service list", where a building counts as on
the list if its PIN OR its street address is on it (scripts/address_check.py, scripts/build_buildings.py):
  all residences      every building people live in: houses, rowhouses, 2-6 flats, mixed-use, condos,
                      apartment buildings (not garages, vacant land, commercial or exempt property)
  single-family homes all single-family house classes (202-209, 234, 278), which should all get city pickup

Inputs:
  data/build/buildings.parquet                             one row per building (scripts/build_buildings.py)
  Garbage Fee/gabriela-output/tracts_refuse_service.csv    the full list of 789 Chicago tracts
  data/raw/cb_2023_17_tract_500k.zip                       Census cartographic tracts (clipped to shoreline)
  data/raw/city_boundary.geojson                           Chicago city limits (data portal qqq8-j68g)
  data/raw/community_areas.geojson                         Chicago community areas (data portal igwz-8jzy)
("Garbage Fee/" is private and git-ignored. data/raw/ is re-downloadable, see README.)

Outputs (public, in refuseServiceMap/):
  refuseServiceMap.csv     one row per tract, the numbers the map shows
  tracts.geojson           tract shapes clipped to the city and lightly simplified, GEOID only
  city.geojson             city outline, minus the O'Hare airport area (no tract data there)
  labels.json              community-area label points used on the map

Run with: .venv/bin/python scripts/build_tracts.py
"""

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
SRC = ROOT / "Garbage Fee" / "gabriela-output"
OUT = ROOT / "refuseServiceMap"
MIN_HOMES = 25      # below this (per measure) a tract is shown as "too few to measure"
PLANAR = 3435       # Illinois State Plane East (ft), for clipping and areas
SIMPLIFY_FT = 15    # well under a pixel at embed size
LABELS = ["Rogers Park", "Lincoln Park", "Austin", "Loop", "Garfield Ridge",
          "Englewood", "Hyde Park", "Beverly", "South Deering"]

RESIDENTIAL_GROUPS = {"Other single-family houses", "Newer two-story houses", "Rowhouses and townhomes",
                      "2-4 unit buildings", "5-6 unit buildings", "2-6 unit buildings, unit count unknown",
                      "Mixed-use buildings", "Condominium buildings", "Apartment buildings, 7+ units"}
SINGLE_FAMILY_GROUPS = {"Other single-family houses", "Newer two-story houses"}

all_tracts = pd.read_csv(SRC / "tracts_refuse_service.csv", dtype={"GEOID": str})[["GEOID"]]
bld = pd.read_parquet(ROOT / "data" / "build" / "buildings.parquet")
bld = bld[bld.tract.isin(all_tracts.GEOID)]


def per_tract(mask, n_col, miss_col):
    g = bld[mask].groupby("tract").agg(**{n_col: ("pin10", "size"), "_on": ("on_list", "sum")})
    g[miss_col] = g[n_col] - g["_on"]
    return g.drop(columns="_on")


res = per_tract(bld.group.isin(RESIDENTIAL_GROUPS), "residential_pins", "res_missing")
sf = per_tract(bld.group.isin(SINGLE_FAMILY_GROUPS), "n_target", "n_unserved")
stats = all_tracts.merge(res, left_on="GEOID", right_index=True, how="left") \
                  .merge(sf, left_on="GEOID", right_index=True, how="left").fillna(0)
for c in ["residential_pins", "res_missing", "n_target", "n_unserved"]:
    stats[c] = stats[c].astype(int)
stats["served_pins"] = stats.residential_pins - stats.res_missing

tracts = gpd.read_file(RAW / "cb_2023_17_tract_500k.zip")[["GEOID", "NAMELSAD", "geometry"]]
tracts = tracts[tracts.GEOID.isin(stats.GEOID)].to_crs(PLANAR)
missing = set(stats.GEOID) - set(tracts.GEOID)
assert not missing, f"{len(missing)} tracts missing from cartographic file: {sorted(missing)[:5]}"

city = gpd.read_file(RAW / "city_boundary.geojson").to_crs(PLANAR)
city = city.dissolve()[["geometry"]]
tracts = gpd.clip(tracts, city)
tracts = tracts[~tracts.geometry.is_empty]
assert len(tracts) == len(stats), f"{len(stats) - len(tracts)} tracts dropped by the city clip"

# Community area: the one holding the largest share of the tract.
ca = gpd.read_file(RAW / "community_areas.geojson").to_crs(PLANAR)[["community", "geometry"]]
ca["community"] = ca["community"].str.title().str.replace(r"\bOhare\b", "O'Hare", regex=True).str.replace(r"\bMckinley\b", "McKinley", regex=True)
pieces = gpd.overlay(tracts[["GEOID", "geometry"]], ca, how="intersection", keep_geom_type=True)
pieces["area"] = pieces.geometry.area
best = pieces.sort_values("area", ascending=False).drop_duplicates("GEOID")[["GEOID", "community"]]

out = (stats.merge(best, on="GEOID", how="left")
            .merge(tracts[["GEOID", "NAMELSAD"]], on="GEOID", how="left"))
assert out["community"].notna().all()
out = pd.DataFrame({
    "GEOID": out.GEOID,
    "tract_name": out.NAMELSAD,
    "community_area": out.community,
    "residences": out.residential_pins,
    "residences_not_on_list": out.residential_pins - out.served_pins,
    "pct_residences_not_on_list": (100 * (out.residential_pins - out.served_pins)
                                   / out.residential_pins).round(1),
    "too_few_residences": out.residential_pins < MIN_HOMES,
    "single_family_homes": out.n_target,
    "single_family_not_on_list": out.n_unserved,
    "pct_single_family_not_on_list": (100 * out.n_unserved / out.n_target.where(out.n_target > 0)).round(1),
    "too_few_single_family": out.n_target < MIN_HOMES,
})
out.sort_values("GEOID").to_csv(OUT / "refuseServiceMap.csv", index=False)


def write_small(gdf: gpd.GeoDataFrame, path: Path) -> None:
    """Simplify (shared edges stay aligned at this tolerance), round to ~1 m, drop the CRS block."""
    g = gdf.copy()
    g["geometry"] = g.geometry.simplify(SIMPLIFY_FT, preserve_topology=True)
    g = g.to_crs(4326)
    g["geometry"] = shapely.set_precision(g.geometry.values, 1e-5)
    # d3-geo is spherical: exterior rings must run clockwise or the shape fills the globe.
    g["geometry"] = shapely.orient_polygons(g.geometry.values, exterior_cw=True)
    path.write_text(g.to_json(drop_id=True, separators=(",", ":")))


write_small(tracts[["GEOID", "geometry"]], OUT / "tracts.geojson")
# Drop O'Hare airport: the part of the O'Hare community area that no data tract covers
# (the airport tract has no residences, so it is not in the data). This also removes the
# narrow strip of city limits that connects the airport to the rest of the city.
ohare = ca[ca.community == "O'Hare"].geometry.union_all()
airport = ohare.difference(tracts.geometry.union_all()).buffer(5)
city_map = city.copy()
city_map["geometry"] = city.geometry.difference(airport)
# Keep only pieces that are mostly covered by data tracts; this drops airport fragments that sit
# just outside the community-area line, and slivers along the old airport edge.
city_map = city_map.explode(index_parts=False)
all_tracts_geom = tracts.geometry.union_all()
covered = city_map.geometry.intersection(all_tracts_geom).area / city_map.geometry.area
print(f"city outline pieces: {len(city_map)}, kept {(covered > 0.5).sum()}")
city_map = city_map[covered > 0.5].dissolve()[["geometry"]]
print(f"city outline: removed {airport.area / 27878400:.1f} sq mi of O'Hare airport area")
write_small(city_map, OUT / "city.geojson")

lab = ca[ca.community.isin(LABELS)].copy()
assert len(lab) == len(LABELS), set(LABELS) - set(lab.community)
lab["geometry"] = lab.geometry.representative_point()
lab = lab.to_crs(4326)
(OUT / "labels.json").write_text(json.dumps(
    [{"name": r.community, "lon": round(r.geometry.x, 4), "lat": round(r.geometry.y, 4)}
     for r in lab.itertuples()], indent=1))

res = out[~out.too_few_residences]
print(f"all residences: {out.too_few_residences.sum()} tracts under {MIN_HOMES}; "
      f"{out.residences_not_on_list.sum():,} of {out.residences.sum():,} not on the list "
      f"({100 * out.residences_not_on_list.sum() / out.residences.sum():.1f}%); "
      f"mapped median {res.pct_residences_not_on_list.median():.1f}%, "
      f"p90 {res.pct_residences_not_on_list.quantile(.9):.1f}%, p95 {res.pct_residences_not_on_list.quantile(.95):.1f}%")
shown = out[~out.too_few_single_family]
print(f"{len(out)} tracts; {out.too_few_single_family.sum()} under {MIN_HOMES} single-family homes "
      f"({(out.single_family_homes == 0).sum()} with none)")
print(f"citywide: {out.single_family_homes.sum():,} single-family-type homes, "
      f"{out.single_family_not_on_list.sum():,} not on the list "
      f"({100 * out.single_family_not_on_list.sum() / out.single_family_homes.sum():.1f}%)")
print(f"single-family mapped: median {shown.pct_single_family_not_on_list.median():.1f}%, "
      f"p90 {shown.pct_single_family_not_on_list.quantile(.9):.1f}%, p95 {shown.pct_single_family_not_on_list.quantile(.95):.1f}%, "
      f"max {shown.pct_single_family_not_on_list.max():.1f}%")
