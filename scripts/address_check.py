"""Are 'not on the list' buildings really missing, or on the list under a different PIN?

For every building (10-digit PIN) that is not on the City's service list by PIN, look up its street
address in the assessor address file and check whether that address appears on the service list.
Reports, by assessor class, the share of off-list buildings whose address IS on the list.

Private: reads the raw service list (addresses). Writes analysis/address_check_by_class.csv (git-ignored).
Run with: .venv/bin/python scripts/address_check.py
"""
import re
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "Garbage Fee" / "source"
GAB = ROOT / "Garbage Fee" / "gabriela-output"
(ROOT / "analysis").mkdir(exist_ok=True)

UNIT = re.compile(r"\s+(UNIT|APT|#|STE|SUITE|FL|FLOOR|REAR|BSMT|GARDEN|COACH)\b.*$")
SUFFIX = re.compile(r"\s+(AVE|AV|ST|BLVD|BL|RD|DR|PL|CT|PKWY|TER|LN|WAY|HWY|SQ|CIR|ROW)$")


def norm(a):
    if not isinstance(a, str):
        return None
    a = re.sub(r"[.,]", " ", a.upper())
    a = re.sub(r"\s+", " ", a).strip()
    a = UNIT.sub("", a)
    return a or None


def loose(a):
    """House number + direction + street name, no suffix (AVE vs ST mismatches)."""
    if not isinstance(a, str):
        return None
    return SUFFIX.sub("", a)


svc = pd.read_excel(SRC / "Active_Refuse_Service.xlsx", dtype=str)
svc["addr"] = svc["Premise Address"].map(norm)
svc_exact = set(svc.addr.dropna())
svc_loose = set(svc.addr.dropna().map(loose))

addr = pq.read_table(SRC / "assessor_parcel_addresses_current.parquet",
                     columns=["pin10", "property_address", "property_city"]).to_pandas()
addr = addr[addr.property_city.str.upper().str.strip().eq("CHICAGO")]
addr["addr"] = addr.property_address.map(norm)
addr = addr.dropna(subset=["addr"]).drop_duplicates(["pin10", "addr"])

b = pd.read_csv(GAB / "served_property_values.csv", usecols=["pin10", "cls", "served"], dtype={"pin10": str, "cls": str})
b["served"] = b.served.astype(str).str.lower().eq("true")
off = b[~b.served]

m = off.merge(addr[["pin10", "addr"]], on="pin10", how="left")
m["has_addr"] = m.addr.notna()
m["hit_exact"] = m.addr.isin(svc_exact)
m["hit_loose"] = m.addr.map(loose).isin(svc_loose)
per_pin = m.groupby(["pin10", "cls"]).agg(has_addr=("has_addr", "max"), hit_exact=("hit_exact", "max"),
                                         hit_loose=("hit_loose", "max")).reset_index()
out = per_pin.groupby("cls").agg(off_list=("pin10", "size"), with_address=("has_addr", "sum"),
                                 address_on_list=("hit_exact", "sum"), address_on_list_loose=("hit_loose", "sum"))
out["pct_address_on_list"] = (100 * out.address_on_list / out.with_address).round(1)
out["pct_address_on_list_loose"] = (100 * out.address_on_list_loose / out.with_address).round(1)
out = out.sort_values("off_list", ascending=False)
out.to_csv(ROOT / "analysis" / "address_check_by_class.csv")
per_pin[per_pin.hit_exact | per_pin.hit_loose][["pin10", "cls"]].to_csv(ROOT / "analysis" / "off_list_pins_address_on_list.csv", index=False)
print(f"service list rows {len(svc):,}, distinct normalized addresses {len(svc_exact):,}")
print(out[out.off_list >= 300].to_string())
