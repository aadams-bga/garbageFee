"""Excel workbook that rebuilds valueBands/valueBands.csv from Gabriela's PIN file using only worksheet formulas.

Raw inputs are copied in unchanged (sorted where a lookup needs it); every derived column and every summary
number is a formula.

Inputs (private):
  Garbage Fee/gabriela-output/served_property_values.csv   Gabriela: every Chicago 10-digit PIN, class, AV, on-list-by-PIN
  analysis/off_list_pins_address_on_list.csv               PINs whose street address is on the list (scripts/address_check.py)
  data/raw/ccao_chars/apts_*.csv                           Cook County Assessor 2024 characteristics, classes 211/212
Output (private, git-ignored):
  analysis/valueBands_workbook.xlsx

Run with: .venv/bin/python scripts/build_workbook.py, then recalculate (LibreOffice or open in Excel).
"""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.formula import ArrayFormula

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "analysis" / "valueBands_workbook.xlsx"

FONT = Font(name="Arial", size=10)
BOLD = Font(name="Arial", size=10, bold=True)
TITLE = Font(name="Arial", size=14, bold=True)
BLUE = Font(name="Arial", size=10, color="0000FF")          # hardcoded inputs
RAW_FILL = PatternFill("solid", fgColor="E7E6E6")            # header of copied source data
CALC_FILL = PatternFill("solid", fgColor="DDEBF7")           # header of formula columns
WRAP = Alignment(wrap_text=True, vertical="top")

# ------------------------------------------------------------------ inputs
gab = pd.read_csv(ROOT / "Garbage Fee" / "gabriela-output" / "served_property_values.csv", dtype=str)
addr = pd.read_csv(ROOT / "analysis" / "off_list_pins_address_on_list.csv", dtype=str)
addr["pin10_num"] = addr.pin10.astype("int64")
addr = addr.sort_values("pin10_num")                         # sorted: lookups use binary-search MATCH
chars = pd.concat([pd.read_csv(f, dtype=str) for f in sorted((ROOT / "data" / "raw" / "ccao_chars").glob("apts_*.csv"))])
chars = chars.sort_values(["pin", "card"])                   # sorted by PIN: running max per PIN works top-down
classes = sorted(gab.cls.astype(int).unique())

N = len(gab) + 1                  # last data row on "Gabriela data"
NA = len(addr) + 1                # last row on "Address matches"
NU = len(chars) + 1               # last row on "Unit counts"
NC = len(classes) + 1             # last row on "Class groups"
D = "'Gabriela data'!"

GROUPS = [  # group, eligibility, line on the value chart
    ("Other single-family houses", "Eligible", "Single-family homes"),
    ("Newer two-story houses", "Eligible", "Single-family homes"),
    ("2-4 unit buildings", "Eligible", "Two- to four-unit buildings"),
    ("Rowhouses and townhomes", "Depends", "Rowhouses and townhomes"),
    ("Mixed-use buildings", "Depends", "Mixed-use buildings"),
    ("2-6 unit buildings, unit count unknown", "Depends", "Not charted"),
    ("5-6 unit buildings", "Not eligible", "Not charted"),
    ("Condominium buildings", "Not eligible", "Not charted"),
    ("Apartment buildings, 7+ units", "Not eligible", "Not charted"),
    ("Commercial and industrial", "Not eligible", "Not charted"),
    ("Vacant land and garages", "No building to serve", "Not charted"),
    ("Tax-exempt and other", "No building to serve", "Not charted"),
]
SERIES = ["Single-family homes", "Two- to four-unit buildings", "Rowhouses and townhomes", "Mixed-use buildings"]
BANDS = [(0, "Under $150k"), (150000, "$150k-$250k"), (250000, "$250k-$400k"), (400000, "$400k-$700k"), (700000, "$700k+")]
WORDS = [("Two", 2), ("Three", 3), ("Four", 4), ("Five", 5), ("Six", 6), ("None", 0), ("One", 1)]
CLASS_NAMES = {
    0: "Tax-exempt", 100: "Vacant land", 190: "Minor improvement on vacant land", 200: "Residential land",
    201: "Residential garage", 202: "One-story house, up to 999 sq ft", 203: "One-story house, 1,000-1,800 sq ft",
    204: "One-story house, 1,801+ sq ft", 205: "Two-story house, 62+ years old, up to 2,200 sq ft",
    206: "Two-story house, 62+ years old, 2,201-4,999 sq ft", 207: "Two-story house, up to 62 years old, up to 2,000 sq ft",
    208: "Two-story house, up to 62 years old, 3,801-4,999 sq ft", 209: "Two-story house, 5,000+ sq ft",
    210: "Older rowhouse or townhouse (62+ years)", 211: "Apartment building, 2-6 units",
    212: "Mixed-use building, storefront plus up to 6 apartments", 234: "Split-level house",
    241: "Vacant land next to a home, same owner", 278: "Two-story house, up to 62 years old, 2,001-3,800 sq ft",
    290: "Minor residential improvement", 295: "Newer townhome or rowhouse (up to 62 years)",
    297: "Special residential improvement", 299: "Condominium building",
}
# Published numbers, to check the formulas against.
PUBLISHED = pd.read_csv(ROOT / "valueBands" / "valueBands.csv")


def cell(ws, value, font=FONT, fill=None, fmt=None, align=None):
    c = WriteOnlyCell(ws, value=value)
    c.font = font
    if fill:
        c.fill = fill
    if fmt:
        c.number_format = fmt
    if align:
        c.alignment = align
    return c


def header(ws, names, fills):
    ws.append([cell(ws, n, BOLD, f, align=WRAP) for n, f in zip(names, fills)])


def widths(ws, ws_widths):
    for col, w in ws_widths.items():
        ws.column_dimensions[col].width = w


wb = Workbook(write_only=True)

# ------------------------------------------------------------------ README
ws = wb.create_sheet("README")
widths(ws, {"A": 120})
for line, font in [
    ("Share of Chicago buildings not on the city's refuse (garbage) service list, by building type and home value", TITLE),
    ("Rebuilds valueBands/valueBands.csv (the four-line value chart) with worksheet formulas only.", FONT),
    ("", FONT),
    ("Tabs", BOLD),
    ("Summary: one row per chart line x value band (same rows and columns as valueBands.csv). All COUNTIFS / MEDIAN formulas.", FONT),
    ("Chart data: the same rates laid out wide (value bands down, chart lines across), ready to paste into a chart tool.", FONT),
    ("Check: Summary next to the published valueBands.csv numbers; the difference columns should all be 0.", FONT),
    ("Gabriela data: Gabriela's served_property_values.csv copied unchanged (gray headers, columns A-I), one row per 10-digit PIN.", FONT),
    ("     Blue-header columns J-Q are formulas added to each row: address match, on the list, apartments, building group, eligibility, chart line, market value, value band.", FONT),
    ("Address matches: PINs not matched to the list by PIN whose street address is on the list (from scripts/address_check.py). Input, sorted by PIN.", FONT),
    ("Unit counts: Cook County Assessor 2024 residential characteristics for classes 211 and 212, one row per building card. Input columns A-F, formulas G-I.", FONT),
    ("Class groups: every assessor class in Gabriela's file and the building group it belongs to (formula from the class code).", FONT),
    ("Lookups: building group -> eligibility and chart line; apartment words -> numbers; value bands.", FONT),
    ("", FONT),
    ("Definitions", BOLD),
    ("On the list = Gabriela's PIN match (column I, served) OR a street-address match (column J).", FONT),
    ("Estimated market value = 2024 assessed value (av) x 10. Residential property in Cook County is assessed at 10% of market value.", FONT),
    ("PINs with assessed value 0 get value band 'No value' and are left out of the Summary, as in the published CSV.", FONT),
    ("Class 211 is split by apartments in its largest building (Unit counts): 2-4 = eligible, 5-6 = not eligible, unknown = depends.", FONT),
    ("Single-family homes = classes 202-209, 234 and 278. Rowhouses and townhomes = 210 and 295. Mixed-use = 212.", FONT),
    ("", FONT),
    ("Notes", BOLD),
    ("Lookups on Address matches and Unit counts use MATCH with match type 1 (binary search) on PIN-sorted lists, which keeps 600,000 rows fast. Keep those tabs sorted by PIN if you edit them.", FONT),
    ("The address match itself (normalizing ~1 million street addresses) is done in Python and enters here as an input list; everything after it is a formula.", FONT),
    ("Header colors: gray = copied source data, blue = formulas. Blue text = hardcoded values typed in (published numbers on Check, lookup tables).", FONT),
]:
    ws.append([cell(ws, line, font)])

# ------------------------------------------------------------------ Summary
ws = wb.create_sheet("Summary")
widths(ws, {"A": 30, "B": 14, "C": 11, "D": 14, "E": 11, "F": 12, "G": 12, "H": 14, "I": 16})
header(ws, ["series", "eligibility", "band_order", "band", "band_min", "buildings", "not_on_list",
            "pct_not_on_list", "median_market_value"], [CALC_FILL] * 9)
r = 2
rng = lambda col: f"{D}${col}$2:${col}${N}"
for s in SERIES:
    for i, (lo, label) in enumerate(BANDS, start=1):
        ws.append([
            cell(ws, s),
            cell(ws, f"=INDEX(Lookups!$B$3:$B${2 + len(GROUPS)},MATCH(A{r},Lookups!$C$3:$C${2 + len(GROUPS)},0))"),
            cell(ws, i),
            cell(ws, f"=INDEX(Lookups!$I$3:$I$7,C{r})"),
            cell(ws, f"=INDEX(Lookups!$H$3:$H$7,C{r})", fmt="$#,##0"),
            cell(ws, f"=COUNTIFS({rng('O')},A{r},{rng('Q')},D{r})", fmt="#,##0"),
            cell(ws, f"=COUNTIFS({rng('O')},A{r},{rng('Q')},D{r},{rng('K')},FALSE)", fmt="#,##0"),
            cell(ws, f"=IF(F{r}=0,\"\",G{r}/F{r})", fmt="0.0%"),
            cell(ws, ArrayFormula(f"I{r}", f"=MEDIAN(IF(({rng('O')}=A{r})*({rng('Q')}=D{r}),{rng('P')}))"), fmt="$#,##0"),
        ])
        r += 1
SUMMARY_LAST = r - 1

# ------------------------------------------------------------------ Chart data (wide)
ws = wb.create_sheet("Chart data")
widths(ws, {"A": 16, "B": 20, "C": 26, "D": 24, "E": 20})
header(ws, ["Estimated market value"] + SERIES, [CALC_FILL] * 5)
cols = "BCDE"
for i, (lo, label) in enumerate(BANDS, start=2):
    row = [cell(ws, f"=Lookups!$I${i + 1}")]
    for j, s in enumerate(SERIES):
        row.append(cell(ws, f"=SUMIFS(Summary!$H$2:$H${SUMMARY_LAST},Summary!$A$2:$A${SUMMARY_LAST},{cols[j]}$1,"
                            f"Summary!$D$2:$D${SUMMARY_LAST},$A{i})", fmt="0.0%"))
    ws.append(row)
ws.append([])
ws.append([cell(ws, "Share of buildings not on the city's refuse service list. Source: Summary tab.", FONT)])

# ------------------------------------------------------------------ Check
ws = wb.create_sheet("Check")
widths(ws, {"A": 30, "B": 14, "C": 18, "D": 18, "E": 14, "F": 20, "G": 20, "H": 14})
header(ws, ["series", "band", "buildings (formula)", "buildings (published)", "difference",
            "pct not on list (formula)", "pct not on list (published, %)", "difference (pts)"], [CALC_FILL] * 8)
pub = PUBLISHED.set_index(["series", "band_order"])
r = 2
for s in SERIES:
    for i in range(1, len(BANDS) + 1):
        p = pub.loc[(s, i)]
        ws.append([
            cell(ws, f"=Summary!A{r}"), cell(ws, f"=Summary!D{r}"),
            cell(ws, f"=Summary!F{r}", fmt="#,##0"), cell(ws, int(p.buildings), BLUE, fmt="#,##0"),
            cell(ws, f"=C{r}-D{r}", fmt="#,##0;-#,##0;0"),
            cell(ws, f"=Summary!H{r}", fmt="0.0%"), cell(ws, float(p.pct_not_on_list), BLUE, fmt="0.0"),
            cell(ws, f"=ROUND(F{r}*100,1)-G{r}", fmt="0.0;-0.0;0"),
        ])
        r += 1
ws.append([])
ws.append([cell(ws, "Published values (blue) typed in from valueBands/valueBands.csv in the garbageFee repo.", FONT)])
ws.append([cell(ws, "Total absolute difference:", BOLD), None, None, None,
           cell(ws, f"=SUMPRODUCT(ABS(E2:E{r - 1}))", BOLD, fmt="#,##0"), None, None,
           cell(ws, f"=SUMPRODUCT(ABS(H2:H{r - 1}))", BOLD, fmt="0.0")])

# ------------------------------------------------------------------ Gabriela data + formula columns
ws = wb.create_sheet("Gabriela data")
ws.freeze_panes = "B2"
widths(ws, {"A": 12, "B": 9, "C": 11, "D": 7, "E": 10, "F": 10, "G": 30, "H": 10, "I": 8,
            "J": 11, "K": 10, "L": 11, "M": 34, "N": 18, "O": 26, "P": 14, "Q": 13})
header(ws, list(gab.columns) + ["on list by address", "on list (PIN or address)", "apartments (largest building)",
                                "building group", "eligibility", "chart line", "estimated market value", "value band"],
       [RAW_FILL] * 9 + [CALC_FILL] * 8)
AM = f"'Address matches'!$A$2:$A${NA}"
UG, UI = f"'Unit counts'!$G$2:$G${NU}", f"'Unit counts'!$I$2:$I${NU}"
CG = f"'Class groups'!$A$2:$C${NC}"
LG = f"Lookups!$A$3:$C${2 + len(GROUPS)}"
num = lambda v: None if pd.isna(v) else int(float(v))
for k, row in enumerate(gab.itertuples(index=False), start=2):
    pin = int(row.pin10)
    ws.append([
        cell(ws, pin, fmt="0000000000"), num(row.n_parcels), row.residential == "true", int(row.cls),
        num(row.av), num(row.eav), None if pd.isna(row[6]) else row[6], num(row.n_service_rows),
        row.served == "true",
        f"=AND(NOT(I{k}),IFERROR(INDEX({AM},MATCH(A{k},{AM},1))=A{k},FALSE))",
        f"=OR(I{k},J{k})",
        f"=IF(OR(D{k}=211,D{k}=212),IFERROR(IF(INDEX({UG},MATCH(A{k}+0.5,{UG},1))=A{k},"
        f"INDEX({UI},MATCH(A{k}+0.5,{UG},1)),\"\"),\"\"),\"\")",
        f"=IF(D{k}=211,IF(N(L{k})<2,\"2-6 unit buildings, unit count unknown\",IF(L{k}<=4,\"2-4 unit buildings\","
        f"\"5-6 unit buildings\")),VLOOKUP(D{k},{CG},3,FALSE))",
        f"=VLOOKUP(M{k},{LG},2,FALSE)",
        f"=VLOOKUP(M{k},{LG},3,FALSE)",
        f"=E{k}*10",
        f"=IF(E{k}<=0,\"No value\",LOOKUP(P{k},Lookups!$H$3:$H$7,Lookups!$I$3:$I$7))",
    ])

# ------------------------------------------------------------------ Address matches
ws = wb.create_sheet("Address matches")
ws.freeze_panes = "A2"
widths(ws, {"A": 12, "B": 8})
header(ws, ["pin10", "cls"], [RAW_FILL] * 2)
for row in addr.itertuples(index=False):
    ws.append([cell(ws, int(row.pin10_num), fmt="0000000000"), int(row.cls)])

# ------------------------------------------------------------------ Unit counts
ws = wb.create_sheet("Unit counts")
ws.freeze_panes = "A2"
widths(ws, {"A": 16, "B": 7, "C": 6, "D": 10, "E": 9, "F": 10, "G": 12, "H": 11, "I": 16})
header(ws, list(chars.columns) + ["pin10", "apartments", "largest building so far (this PIN)"],
       [RAW_FILL] * 6 + [CALC_FILL] * 3)
for k, row in enumerate(chars.itertuples(index=False), start=2):
    ws.append([row.pin, num(row[1]), num(row.card), None if pd.isna(row.char_apts) else row.char_apts,
               None if pd.isna(row.char_ncu) else row.char_ncu, num(row.char_yrblt),
               cell(ws, f"=VALUE(LEFT(A{k},10))", fmt="0000000000"),
               f"=IF(D{k}=\"\",\"\",VLOOKUP(D{k},Lookups!$E$3:$F${2 + len(WORDS)},2,FALSE))",
               f"=IF(G{k}=G{k - 1},MAX(H{k},I{k - 1}),N(H{k}))" if k > 2 else f"=N(H{k})"])

# ------------------------------------------------------------------ Class groups
ws = wb.create_sheet("Class groups")
widths(ws, {"A": 8, "B": 52, "C": 36})
header(ws, ["class", "description", "building group"], [RAW_FILL, RAW_FILL, CALC_FILL])
for k, c in enumerate(classes, start=2):
    a = f"A{k}"
    h = f"INT({a}/100)"
    f = (f"=IF(OR({a}=207,{a}=208,{a}=278),\"Newer two-story houses\","
         f"IF(OR({a}=202,{a}=203,{a}=204,{a}=205,{a}=206,{a}=209,{a}=234),\"Other single-family houses\","
         f"IF(OR({a}=210,{a}=295),\"Rowhouses and townhomes\","
         f"IF({a}=211,\"(split by apartments)\","
         f"IF({a}=212,\"Mixed-use buildings\","
         f"IF({a}=299,\"Condominium buildings\","
         f"IF({h}=3,\"Apartment buildings, 7+ units\","
         f"IF(OR({a}=200,{a}=201,{a}=241,{a}=290,{a}=297,{h}=1),\"Vacant land and garages\","
         f"IF(AND({h}>=4,{h}<=8),\"Commercial and industrial\",\"Tax-exempt and other\")))))))))")
    ws.append([cell(ws, int(c), BLUE), cell(ws, CLASS_NAMES.get(int(c), ""), BLUE), cell(ws, f)])

# ------------------------------------------------------------------ Lookups
ws = wb.create_sheet("Lookups")
widths(ws, {"A": 36, "B": 20, "C": 26, "D": 3, "E": 10, "F": 10, "G": 3, "H": 12, "I": 14})
ws.append([cell(ws, "Building groups", BOLD), None, None, None, cell(ws, "Apartments", BOLD), None, None,
           cell(ws, "Value bands", BOLD)])
ws.append([cell(ws, h, BOLD, CALC_FILL) if h else None for h in
           ["building group", "eligibility", "chart line", None, "word", "number", None, "minimum value", "band"]])
for i in range(max(len(GROUPS), len(WORDS), len(BANDS))):
    row = [None] * 9
    if i < len(GROUPS):
        row[0:3] = [cell(ws, v, BLUE) for v in GROUPS[i]]
    if i < len(WORDS):
        row[4:6] = [cell(ws, v, BLUE) for v in WORDS[i]]
    if i < len(BANDS):
        row[7] = cell(ws, BANDS[i][0], BLUE, fmt="$#,##0")
        row[8] = cell(ws, BANDS[i][1], BLUE)
    ws.append(row)
ws.append([])
ws.append([cell(ws, "Eligibility is Illinois Answers' reading of the city's rule (buildings of 4 or fewer units); "
                    "value bands match valueBands.csv.", FONT)])

wb.save(OUT)
print(f"wrote {OUT}  ({OUT.stat().st_size / 1e6:.1f} MB)  rows: data {N - 1:,}, addresses {NA - 1:,}, cards {NU - 1:,}, classes {NC - 1}")
