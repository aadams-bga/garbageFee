# garbageFee

Graphics for the Illinois Answers Project's reporting on Chicago's garbage fee and city refuse service.

## Graphics

- [refuseServiceMap](https://aadams-bga.github.io/garbageFee/refuseServiceMap/): lorem ipsum dolor sit amet
- [incomeScatter](https://aadams-bga.github.io/garbageFee/incomeScatter/): lorem ipsum dolor sit amet
- [peerCityComparison](https://aadams-bga.github.io/garbageFee/peerCityComparison/): lorem ipsum dolor sit amet
- [buildingTypes](https://aadams-bga.github.io/garbageFee/buildingTypes/): lorem ipsum dolor sit amet
- [valueBands](https://aadams-bga.github.io/garbageFee/valueBands/): lorem ipsum dolor sit amet
- [valueBandsCounts](https://aadams-bga.github.io/garbageFee/valueBandsCounts/): lorem ipsum dolor sit amet (reads `valueBands/valueBands.csv`)
- [valueBandsByClass](https://aadams-bga.github.io/garbageFee/valueBandsByClass/): lorem ipsum dolor sit amet

**Use this as the embed code**
Change the id and the slug part of the src URL.

```html
<iframe
  id="refuseServiceMap"
  src="https://aadams-bga.github.io/garbageFee/refuseServiceMap/"
  height="900"
  loading="lazy"
  scrolling="no"
  frameborder="0"
  style="display:block;width:100%;border:0;overflow:hidden"
></iframe>
```

**Put this somewhere on the page** (it resizes the iframes to fit their content)

```html
<script>
(function () {
  function ask() {
    var frames = document.getElementsByTagName("iframe");
    for (var i = 0; i < frames.length; i++) {
      try { frames[i].contentWindow.postMessage({ type: "iap-graphic-request" }, "*"); } catch (e) {}
    }
  }
  window.addEventListener("message", function (e) {
    if (!e.data || e.data.type !== "iap-graphic-height") return;
    var frame = document.getElementById(e.data.id);
    if (frame) frame.style.height = e.data.height + "px";
  });
  ask();
  window.addEventListener("load", ask);
  setTimeout(ask, 500);
  setTimeout(ask, 2000);
})();
</script>
```

## Data

`refuseServiceMap/refuseServiceMap.csv` has one row per Chicago census tract (789):

| Column | Meaning |
|---|---|
| `GEOID` | 2020 census tract ID |
| `tract_name`, `community_area` | Tract name and the community area that holds most of it |
| `residences` | Buildings people live in (one per 10-digit PIN, 2024 assessor class): houses, rowhouses, 2-6 flats, mixed-use, condo and apartment buildings. Not garages, vacant land, commercial or exempt property |
| `residences_not_on_list`, `pct_residences_not_on_list` | Those not on the City's refuse service list, count and percent |
| `too_few_residences` | Fewer than 25 residential buildings, so the percent is unstable (still shaded on the map) |
| `single_family_homes` | Single-family houses: assessor classes 202-209, 234 and 278 |
| `single_family_not_on_list`, `pct_single_family_not_on_list` | Those not on the list, count and percent |
| `too_few_single_family` | Fewer than 25 such homes, so the percent is unstable (still shaded on the map) |

The map colors each view on a continuous scale that tops out at 60% (all residences) and 10% (single-family
homes). About 5% of tracts in each view are at or above the top and get the darkest color. Every tract is shaded;
only tracts with no buildings of that kind (and airports, parks and other areas with no tract data) are hatched.

**On the list** means the building's PIN is on the City's refuse service list, or its street address is (the
list sometimes carries an old or missing PIN; address matching recovers about 20,600 buildings). A home missing
from the list may still get city pickup. Some list entries have no usable PIN or don't match an
assessor record.

## Rebuilding

The tract counts come from the analysis in
[mansueto-institute/garbage_fee_analysis](https://github.com/mansueto-institute/garbage_fee_analysis)
(`unserved_homes.py`). Its outputs and the source data are kept outside this repo. To rebuild the map files:

```bash
mkdir -p data/raw && cd data/raw
curl -LO https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_17_tract_500k.zip
curl -L -o community_areas.geojson "https://data.cityofchicago.org/resource/igwz-8jzy.geojson?\$limit=100"
curl -L -o city_boundary.geojson "https://data.cityofchicago.org/resource/qqq8-j68g.geojson"
cd ../..
uv venv && uv pip install geopandas pyogrio shapely pandas
.venv/bin/python scripts/build_tracts.py
```

`incomeScatter/incomeScatter.csv` adds 2020-2024 ACS median household income (B19013, with margin of error) to
both measures. `incomeScatter/fit.json` holds the trend lines: an income-only fractional logit weighted by building
count. Rebuild with `.venv/bin/python scripts/income_analysis.py` after downloading the ACS file (the command is in
the script's docstring; it needs a free Census API key in `census_api_key.txt`, which is git-ignored).

`buildingTypes/buildingTypes.csv` has one row per building group (with an eligibility tier: eligible for city
pickup, depends on the building, not eligible), and `buildingTypes/classTable.csv` one row per assessor class.
Both report the share not on the list by PIN-or-address match and by PIN match only. Unit counts for 2-6 unit
buildings come from the Assessor's 2024 residential characteristics (largest building on the PIN).

`valueBands/valueBands.csv` splits single-family homes (all single-family classes), 2-4 unit buildings, rowhouses and
townhomes, and mixed-use buildings by estimated market value (2024 assessed value x 10);
`valueBandsByClass/valueBandsByClass.csv` does the same for each eligible assessor class (211 = 2-4 unit buildings only).
The chart hides class/value cells with fewer than 50 buildings and marks those under 100 with hollow dots.

Build order: `scripts/address_check.py` -> `scripts/build_buildings.py` -> `scripts/build_tracts.py` ->
`scripts/income_analysis.py`, and `scripts/build_value_bands.py` after `build_buildings.py`. The first two read the private service list and are not reproducible from this repo.
