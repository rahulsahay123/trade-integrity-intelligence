"""Cleanse and harmonize the three Enforcement and Forensic Records (EFR) extracts.

Input : data/client_extract/raw/EFR_Events.xlsx, EFR_Product_Samples.xlsx, EFR_Transport.xlsx
Output: data/client_extract/cleansed/*.csv  (clean tables with lineage columns)
        data/client_extract/cleansed/dq_issues.csv  (one row per issue found, with the original value)
        docs/DATA_QUALITY.md  (report)

Principles
- Nothing is silently dropped. Every change is logged in dq_issues.csv with the original value.
- Every record keeps source_file and source_row (the Excel row number), so any answer can be
  traced back to the exact row of the extract.
- Fix automatically only what is unambiguous (format, spelling, duplicates). Anything that
  needs business judgement is flagged for review, not changed.

Run:  python -m tii.cleanse     (from the src folder)  or  python scripts/run_cleanse.py
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import re
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "client_extract" / "raw"
OUT = ROOT / "data" / "client_extract" / "cleansed"
DOCS = ROOT / "docs"
ORIGIN = "client extract"
MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                      "September", "October", "November", "December"], start=1)}


@dataclass
class Rule:
    rule_id: str
    dimension: str      # completeness, validity, consistency, uniqueness, conformity, integrity
    title: str
    action: str         # "Fixed automatically" or "Flagged for review"
    why: str


RULES = {r.rule_id: r for r in [
    Rule("DQ01", "Uniqueness", "Duplicate event references in the Events file", "Fixed automatically",
         "Pairs of rows share a reference and all attributes except one missing value; merged into one record."),
    Rule("DQ02", "Conformity", "Masking prefix on codes in the Product Samples file", "Fixed automatically",
         "Codes such as SB_Country_014 are aligned to the Country_014 form used in the other files."),
    Rule("DQ03", "Conformity", "Leading or trailing spaces in text values", "Fixed automatically",
         "Spaces stop values matching (for example a category with a leading space)."),
    Rule("DQ04", "Conformity", "Misspelt column name in the Transport file", "Fixed automatically",
         "'Orgnization Type' renamed to organization_role."),
    Rule("DQ05", "Conformity", "Inconsistent capitalisation of product categories", "Fixed automatically",
         "Categories in capitals (for example NICOTINE GUM) put in title case; every category mapped to a category group."),
    Rule("DQ06", "Validity", "Placeholder text in event comments", "Flagged for review",
         "Comments start with a placeholder phrase; the original is kept and the placeholder marked."),
    Rule("DQ07", "Completeness", "Missing region", "Fixed where possible",
         "Region filled from the same country where another record states it; otherwise left blank and flagged."),
    Rule("DQ08", "Completeness", "Sample rows without a sample reference or sample type", "Flagged for review",
         "These rows describe an event with no sample; a surrogate key is assigned so they stay traceable."),
    Rule("DQ09", "Validity", "Unknown or missing brand", "Fixed automatically",
         "'UNKNOWN' and blanks standardised to empty with brand_known = false."),
    Rule("DQ10", "Consistency", "Counterfeit Group recorded on a sample that is not counterfeit", "Flagged for review",
         "A CF Group normally applies to counterfeit samples; needs forensic confirmation."),
    Rule("DQ11", "Consistency", "Raid type recorded on an event that is not a factory raid", "Flagged for review",
         "Raid type should only describe factory raids."),
    Rule("DQ12", "Validity", "Quantity inspected greater than quantity seized", "Flagged for review",
         "Cannot inspect more than was seized; one of the two values is likely wrong."),
    Rule("DQ13", "Validity", "Quantity recorded as zero", "Flagged for review",
         "Zero may mean 'not counted' rather than 'nothing seized'."),
    Rule("DQ14", "Validity", "Extreme quantity values", "Flagged for review",
         "Values above 100 million are far outside the normal range; unit or entry error likely."),
    Rule("DQ15", "Conformity", "Quantity unit not stated", "Flagged for review",
         "No column states whether quantities are sticks, packs or kilograms. Assumed sticks for cigarettes until confirmed."),
    Rule("DQ16", "Completeness", "Media source and web link not recorded together", "Flagged for review",
         "A link without a media type, or a media type without a link, weakens open-source evidence."),
    Rule("DQ17", "Conformity", "Event date split into month name and year", "Fixed automatically",
         "Combined into a proper date; precision recorded as 'month' (day set to the 15th) or 'day'."),
    Rule("DQ18", "Integrity", "Event references are not shared across the three files", "Flagged for review",
         "The same reference in two files describes different events (country and dates disagree), so the files "
         "were anonymized separately. Events are keyed per file and not joined on reference."),
    Rule("DQ19", "Consistency", "Goods details vary within one transport profile", "Flagged for review",
         "Brand or quantity differs between rows of the same shipment profile."),
    Rule("DQ20", "Completeness", "Transport party, document or equipment details missing", "Flagged for review",
         "Missing organisation names, document references or equipment types limit entity and route analysis."),
    Rule("DQ21", "Validity", "Routing country masked to a single value", "Flagged for review",
         "Every routing point carries the same country code, so routes cannot be analysed from this extract alone."),
    Rule("DQ22", "Conformity", "Original destination market in two formats", "Fixed automatically",
         "Parsed into market code and channel (DOM domestic, DF duty free) where the format allows."),
    Rule("DQ23", "Conformity", "Transport file mixes three levels of detail in one row", "Fixed automatically",
         "Split into shipments, routing points and parties (one row each)."),
]}

issues: list[dict] = []


def log(rule, table, key, src_file, src_row, column=None, original=None, cleaned=None, note=None, action=None):
    issues.append(dict(rule_id=rule, table=table, record_key=key, source_file=src_file, source_row=src_row,
                       column=column, original_value=None if pd.isna(original) else str(original),
                       cleaned_value=None if (cleaned is None or (isinstance(cleaned, float) and pd.isna(cleaned))) else str(cleaned),
                       action=action or RULES[rule].action, note=note))


def load(name):
    df = pd.read_excel(RAW / f"{name}.xlsx", sheet_name="Export", dtype=object)
    df.insert(0, "source_row", range(2, len(df) + 2))       # Excel row number (header is row 1)
    df.insert(0, "source_file", f"{name}.xlsx")
    return df


def tidy_text(df, table, key_col):
    for c in df.columns:
        if c in ("source_file", "source_row"):
            continue
        s = df[c]
        mask = s.map(lambda v: isinstance(v, str) and v != v.strip())
        for i in df.index[mask]:
            log("DQ03", table, df.at[i, key_col], df.at[i, "source_file"], df.at[i, "source_row"], c, s[i], s[i].strip())
        df[c] = s.map(lambda v: v.strip() if isinstance(v, str) else v)
    return df


def to_date(year, month, day=None):
    m = MONTHS.get(str(month).strip())
    if pd.isna(year) or not m:
        return pd.NaT
    return pd.Timestamp(int(year), m, int(day) if (day is not None and pd.notna(day)) else 15)


CATEGORY_GROUP = [
    (r"cigarette paper|tipping|acetate|filter rod|inner liner|inner frame|hinge lid|wrapping film|tear tape|"
     r"soft label|sticker|display carton|adhesive|tubes|spare part|production waste|leaf tobacco|raw tobacco|cut filler",
     "Components and materials"),
    (r"heated tobacco", "Heated tobacco"),
    (r"nicotine|ncp|snus|pouch", "Nicotine products"),
    (r"cigarette|cigarillo|roll your own|make your own|waterpipe", "Combustible tobacco"),
]


def category_group(cat):
    if pd.isna(cat):
        return None
    c = str(cat).lower()
    for pat, grp in CATEGORY_GROUP:
        if re.search(pat, c):
            return grp
    return "Other"


def forensic_class(t):
    s = "" if pd.isna(t) else str(t).lower()
    if "counterfeit" in s:
        return "Counterfeit"
    if "authentic" in s:
        return "Genuine"
    if "tampered" in s:
        return "Tampered"
    if "competitor" in s:
        return "Competitor"
    if "generic" in s:
        return "Generic / unbranded"
    if "analy" in s:
        return "Pending analysis"
    return "No sample"


def parse_odm(v):
    if pd.isna(v):
        return None, None
    m = re.match(r"^(Market_\d+)\s+(DOM|DF)$", str(v))
    if m:
        return m.group(1), m.group(2)
    return str(v), None


def fill_region(df, table, key_col, country_col="Country", region_col="Region"):
    known = df.dropna(subset=[region_col]).groupby(country_col)[region_col].agg(lambda s: s.mode().iloc[0])
    for i in df.index[df[region_col].isna()]:
        c = df.at[i, country_col]
        new = known.get(c)
        log("DQ07", table, df.at[i, key_col], df.at[i, "source_file"], df.at[i, "source_row"], region_col, None, new,
            "filled from same country" if new else "no other record for this country; left blank",
            action=None if new else "Flagged for review")
        if new:
            df.at[i, region_col] = new
    return df


# ------------------------------------------------------------------ events file
def clean_events():
    e = load("EFR_Events")
    e = tidy_text(e, "event", "Event reference number")
    # DQ01 duplicates: merge pairs, keeping the first non-null value per column
    keep = []
    for ref, g in e.groupby("Event reference number", sort=False):
        row = g.iloc[0].copy()
        if len(g) > 1:
            for c in g.columns:
                if c in ("source_row",):
                    continue
                vals = g[c].dropna()
                if pd.isna(row[c]) and len(vals):
                    row[c] = vals.iloc[0]
            log("DQ01", "event", "EV:" + ref, row["source_file"], ", ".join(str(x) for x in g.source_row), None,
                f"{len(g)} rows", "1 row", "rows merged; non-missing values kept")
            row["source_row"] = ", ".join(str(x) for x in g.source_row)
        keep.append(row)
    e = pd.DataFrame(keep).reset_index(drop=True)
    e = fill_region(e, "event", "Event reference number")
    out = pd.DataFrame({
        "event_key": "EV:" + e["Event reference number"],
        "event_ref": e["Event reference number"],
        "event_type": e["Event type description"],
        "event_date": [to_date(y, m) for y, m in zip(e["Event date - Year"], e["Event date - Month"])],
        "date_precision": "month",
        "region": e["Region"], "country": e["Country"], "province": e["Event province"],
        "location": e["Event Locations"],
        "quantity": pd.to_numeric(e["Sample quantity seized"], errors="coerce"),
        "field_inspection": e["Field inspection Y/N"], "lot_size_ref": e["AAMS lot size"],
        "notifiable_flag": e["UK notifiable"], "owner_brands_impacted": e["Event Owner Brands Impacted"],
        "raid_type": e["Raid type"], "cf_group": e["Event Counterfeit Group"],
        "media_source": e["Media source"], "web_link": e["Web link"],
        "comment_original": e["Event comment"],
        "source_file": e["source_file"], "source_row": e["source_row"],
    })
    for i, r in out.iterrows():
        k, f, sr = r.event_key, r.source_file, r.source_row
        if isinstance(r.comment_original, str) and r.comment_original.lower().startswith("synthetic example"):
            log("DQ06", "event", k, f, sr, "Event comment", r.comment_original, None, "placeholder text")
        if pd.notna(r.raid_type) and r.event_type != "Factory Raid":
            log("DQ11", "event", k, f, sr, "Raid type", r.raid_type, None, f"event type is {r.event_type}")
        if r.quantity == 0:
            log("DQ13", "event", k, f, sr, "Sample quantity seized", 0, None)
        if pd.notna(r.quantity) and r.quantity > 1e8:
            log("DQ14", "event", k, f, sr, "Sample quantity seized", r.quantity, None)
        if pd.notna(r.web_link) != pd.notna(r.media_source):
            log("DQ16", "event", k, f, sr, "Media source / Web link", r.media_source if pd.notna(r.media_source) else r.web_link, None)
    out["comment_is_placeholder"] = out.comment_original.fillna("").str.lower().str.startswith("synthetic example")
    out["comment"] = out.comment_original.where(~out.comment_is_placeholder)
    return out


# ---------------------------------------------------------- product samples file
def clean_samples():
    s = load("EFR_Product_Samples")
    # DQ02 masking prefix
    for c in s.columns:
        if c in ("source_file", "source_row"):
            continue
        mask = s[c].map(lambda v: isinstance(v, str) and v.startswith("SB_"))
        if mask.any():
            log("DQ02", "sample", "(column)", "EFR_Product_Samples.xlsx", None, c, "SB_ prefix", "removed",
                f"{int(mask.sum())} values")
            s[c] = s[c].map(lambda v: v[3:] if isinstance(v, str) and v.startswith("SB_") else v)
    key = s["Sample reference"].copy()
    s["sample_key"] = ["SM:" + k if pd.notna(k) else f"SM:NOREF-row{r}" for k, r in zip(key, s.source_row)]
    s = tidy_text(s, "sample", "sample_key")
    s = fill_region(s, "sample", "sample_key")
    cat = s["Sample product category name"].map(lambda v: v.title() if isinstance(v, str) and v.isupper() else v)
    for i in s.index[(cat != s["Sample product category name"]) & cat.notna()]:
        log("DQ05", "sample", s.at[i, "sample_key"], s.at[i, "source_file"], s.at[i, "source_row"],
            "Sample product category name", s.at[i, "Sample product category name"], cat[i])
    brand = s["Sample Brand"].where(s["Sample Brand"].astype(str).str.upper() != "UNKNOWN")
    odm = s["Sample ODM"].map(parse_odm)
    out = pd.DataFrame({
        "sample_key": s["sample_key"], "sample_ref": s["Sample reference"],
        "event_key": "SE:" + s["Event reference number"], "event_ref": s["Event reference number"],
        "product_category": cat, "category_group": cat.map(category_group),
        "brand": brand, "brand_known": brand.notna(), "brand_variant": s["Sample Differentiator"],
        "odm_market": [o[0] for o in odm], "odm_channel": [o[1] for o in odm],
        "sample_type": s["Sample type"], "forensic_class": s["Sample type"].map(forensic_class),
        "quantity": pd.to_numeric(s["Sample quantity seized"], errors="coerce"),
        "quantity_inspected": pd.to_numeric(s["Quantity inspected"], errors="coerce"),
        "cf_main_group": s["Counterfeit main group"], "cf_group": s["Counterfeit group"],
        "cf_group_name": s["Counterfeit group name"], "cf_origin_country": s["Counterfeit group country of origin"],
        "cf_status": s["Counterfeit group status"], "cf_type": s["Counterfeit group type"],
        "cf_validity": s["Counterfeit group validity"],
        "field_inspection": s["Field inspection Y/N"],
        "source_file": s["source_file"], "source_row": s["source_row"],
    })
    # events implied by the samples file (the file repeats event attributes on each sample)
    ev = s.drop_duplicates("Event reference number")
    events = pd.DataFrame({
        "event_key": "SE:" + ev["Event reference number"], "event_ref": ev["Event reference number"],
        "event_type": ev["Event type description"],
        "event_date": [to_date(y, m) for y, m in zip(ev["Event date - Year"], ev["Event date - Month"])],
        "date_precision": "month", "region": ev["Region"], "country": ev["Country"],
        "province": ev["Event province"], "location": ev["Event Locations"],
        "source_file": ev["source_file"], "source_row": ev["source_row"].astype(str),
    })
    for _, r in out.iterrows():
        k, f, sr = r.sample_key, r.source_file, r.source_row
        if pd.isna(r.sample_ref) and pd.isna(r.sample_type):
            log("DQ08", "sample", k, f, sr, "Sample reference", None, k, "surrogate key assigned")
        if not r.brand_known and pd.notna(r.sample_type) and r.sample_type != "No Sample":
            log("DQ09", "sample", k, f, sr, "Sample Brand", None, None, "brand not recorded")
        if pd.notna(r.cf_group) and r.forensic_class != "Counterfeit":
            log("DQ10", "sample", k, f, sr, "Counterfeit group", r.cf_group, None, f"sample type is {r.sample_type}")
        if pd.notna(r.quantity_inspected) and pd.notna(r.quantity) and r.quantity_inspected > r.quantity:
            log("DQ12", "sample", k, f, sr, "Quantity inspected", r.quantity_inspected, None, f"seized {r.quantity:g}")
        if r.quantity == 0:
            log("DQ13", "sample", k, f, sr, "Sample quantity seized", 0, None)
        if pd.notna(r.quantity) and r.quantity > 1e8:
            log("DQ14", "sample", k, f, sr, "Sample quantity seized", r.quantity, None)
    log("DQ22", "sample", "(column)", "EFR_Product_Samples.xlsx", None, "Sample ODM", "ODM_0xx", "odm_market",
        "no channel in this file; market code kept")
    return out, events


# ---------------------------------------------------------------- transport file
def clean_transport():
    t = load("EFR_Transport")
    t = t.rename(columns={"Orgnization Type": "organization_role"})
    log("DQ04", "transport", "(column)", "EFR_Transport.xlsx", 1, "Orgnization Type", "Orgnization Type", "organization_role")
    t["row_key"] = "TR:" + t["source_row"].astype(str)
    t = tidy_text(t, "transport", "row_key")
    odm = t["Sample ODM"].map(parse_odm)
    t["odm_market"], t["odm_channel"] = [o[0] for o in odm], [o[1] for o in odm]
    log("DQ22", "transport", "(column)", "EFR_Transport.xlsx", None, "Sample ODM", "Market_004 DOM", "odm_market + odm_channel")
    t["brand"] = t["Sample Brand"].where(t["Sample Brand"].astype(str).str.upper() != "UNKNOWN")
    for i in t.index[t["Sample Brand"].astype(str).str.upper() == "UNKNOWN"]:
        log("DQ09", "transport", t.at[i, "row_key"], t.at[i, "source_file"], t.at[i, "source_row"], "Sample Brand", "UNKNOWN", None)

    def rows(g):
        return ", ".join(str(x) for x in g.source_row)

    ship = (t.groupby("trpprf_ref_num", sort=False)
             .agg(event_ref=("Event Reference Number", "first"), logistics_ref=("Reference Number", "first"),
                  transport_type=("Transport type", "first"), equipment_type=("Equipment Type", "first"),
                  gross_weight_kg=("Gross Weight", "max"), volume_m3=("volume", "max"),
                  document_type=("Document Type", "first"), document_ref=("Document Reference Number", "first"),
                  info_source=("Source of information", "first"), event_type=("Event Type", "first"),
                  country=("Event Country", "first"), region=("Event Region", "first"),
                  y=("Event date - Year", "first"), m=("Event date - Month", "first"), d=("Event date - Day", "first"),
                  product_category=("Sample Product Category Name", "first"), brand=("brand", "first"),
                  brands_distinct=("brand", "nunique"), sample_type=("Sample type", "first"),
                  odm_market=("odm_market", "first"), odm_channel=("odm_channel", "first"),
                  quantity=("Sample Quantity", "max"), quantities_distinct=("Sample Quantity", "nunique"),
                  source_row=("source_row", lambda x: ", ".join(str(v) for v in x)))
             .reset_index().rename(columns={"trpprf_ref_num": "shipment_id"}))
    ship["event_key"] = "TE:" + ship.event_ref
    ship["event_date"] = [to_date(y, m, d) for y, m, d in zip(ship.y, ship.m, ship.d)]
    ship["forensic_class"] = ship.sample_type.map(forensic_class)
    ship["source_file"] = "EFR_Transport.xlsx"
    for _, r in ship.iterrows():
        if r.brands_distinct > 1 or r.quantities_distinct > 1:
            log("DQ19", "shipment", r.shipment_id, r.source_file, r.source_row, "Sample Brand / Sample Quantity",
                f"{r.brands_distinct} brands, {r.quantities_distinct} quantities", None, "first brand and largest quantity kept")
        if pd.isna(r.equipment_type):
            log("DQ20", "shipment", r.shipment_id, r.source_file, r.source_row, "Equipment Type", None, None)
        if pd.isna(r.document_ref):
            log("DQ20", "shipment", r.shipment_id, r.source_file, r.source_row, "Document Reference Number", None, None)
    events = pd.DataFrame({"event_key": ship.event_key, "event_ref": ship.event_ref, "event_type": ship.event_type,
                           "event_date": ship.event_date, "date_precision": "day", "region": ship.region,
                           "country": ship.country, "quantity": pd.to_numeric(ship.quantity, errors="coerce"),
                           "transport_means": ship.transport_type, "source_file": ship.source_file,
                           "source_row": ship.source_row})
    routing = (t.groupby(["trpprf_ref_num", "Routing Type", "Routing Location"], sort=False)
                .agg(routing_country=("Routing Country", "first"), source_row=("source_row", lambda x: ", ".join(str(v) for v in x)))
                .reset_index().rename(columns={"trpprf_ref_num": "shipment_id", "Routing Type": "routing_type",
                                               "Routing Location": "location"}))
    routing["source_file"] = "EFR_Transport.xlsx"
    log("DQ21", "routing_point", "(column)", "EFR_Transport.xlsx", None, "Routing Country",
        f"{t['Routing Country'].nunique()} distinct value", None, "routes need the synthetic route legs (Step 4)")
    parties = t[["trpprf_ref_num", "organization_role", "Organization name", "source_file", "source_row"]].rename(
        columns={"trpprf_ref_num": "shipment_id", "Organization name": "organization"})
    for _, r in parties[parties.organization.isna()].iterrows():
        log("DQ20", "party", f"TR:{r.source_row}", r.source_file, r.source_row, "Organization name", None, None,
            f"role {r.organization_role}")
    log("DQ23", "transport", "(file)", "EFR_Transport.xlsx", None, None, f"{len(t)} rows",
        f"{len(ship)} shipments, {len(routing)} routing points, {len(parties)} parties")
    ship = ship.drop(columns=["y", "m", "d"])
    return ship, routing, parties, events


def cross_file_check(ev, smp_ev, tr_ev):
    """DQ18: are references shared across files describing the same event?"""
    for other, label in [(smp_ev, "Product Samples"), (tr_ev, "Transport")]:
        m = ev.merge(other, on="event_ref", suffixes=("", "_o"))
        if len(m):
            agree = (m.country == m.country_o).mean()
            log("DQ18", "event", "(file)", f"EFR_Events.xlsx vs {label}", None, "Event reference number",
                f"{len(m)} shared references", None, f"country agrees on {agree:.0%} of them; not joined")


def run():
    issues.clear()
    OUT.mkdir(parents=True, exist_ok=True)
    ev = clean_events()
    smp, smp_ev = clean_samples()
    ship, routing, parties, tr_ev = clean_transport()
    cross_file_check(ev, smp_ev, tr_ev)
    for q, prec in (("EFR_Events.xlsx", "month"), ("EFR_Product_Samples.xlsx", "month"), ("EFR_Transport.xlsx", "day")):
        log("DQ17", "event", "(file)", q, None, "Event date - Year / Month", "month name + year", "event_date",
            f"precision: {prec}")
        log("DQ15", "all", "(file)", q, None, "quantity", None, None, "unit not stated; sticks assumed for cigarettes")
    events = pd.concat([ev, smp_ev, tr_ev], ignore_index=True)
    events["year"] = events.event_date.dt.year
    tables = {"efr_event": events, "efr_sample": smp, "efr_shipment": ship, "efr_routing_point": routing,
              "efr_party": parties}
    for name, df in tables.items():
        df["record_origin"] = ORIGIN
        df.to_csv(OUT / f"{name}.csv", index=False)
    dq = pd.DataFrame(issues)
    dq.to_csv(OUT / "dq_issues.csv", index=False)
    write_report(tables, dq)
    return tables, dq


def write_report(tables, dq):
    raw_rows = {f: len(pd.read_excel(RAW / f"{f}.xlsx")) for f in ("EFR_Events", "EFR_Product_Samples", "EFR_Transport")}
    rec = dq[dq.record_key != "(column)"].copy()
    by_rule = dq.groupby("rule_id").agg(records=("record_key", lambda s: (s.str.startswith("(") == False).sum()),
                                        entries=("rule_id", "size"))
    fixed = (dq.action == "Fixed automatically").sum()
    flagged = (dq.action == "Flagged for review").sum()
    lines = [
        "# Data quality report: Enforcement and Forensic Records extracts", "",
        "_Generated by `src/tii/cleanse.py`. Do not edit by hand; rerun the script._", "",
        "## Summary", "",
        f"Three anonymized extracts ({', '.join(f'{k}.xlsx: {v} rows' for k, v in raw_rows.items())}) were profiled "
        f"against {len(RULES)} rules across six quality dimensions. {fixed} issues were fixed automatically because the "
        f"correction is unambiguous; {flagged} were flagged for review because they need a business decision. "
        "No record was deleted: every change is logged with its original value, source file and Excel row.", "",
        "**Most important findings**", "",
        "1. The three files cannot be joined on event reference: the same reference describes different events in "
        "different files (DQ18). Each file's events are kept as separate records.",
        "2. Routing countries are masked to one value (DQ21), so route analysis needs additional data.",
        "3. Quantity units are not stated (DQ15) and some values are extreme (DQ14); measures based on quantity "
        "carry an assumption until the unit is confirmed.",
        "4. Counterfeit Groups appear on samples that are not counterfeit (DQ10); this affects any analysis that "
        "uses CF Group as the link between survey and enforcement data.", "",
        "## Rules and results", "",
        "| Rule | Dimension | Check | Fixed | Flagged for review |", "|---|---|---|---|---|",
    ]
    counts = dq.groupby(["rule_id", "action"]).size().unstack(fill_value=0)
    for rid, r in RULES.items():
        fx = int(counts.get("Fixed automatically", {}).get(rid, 0)) if rid in counts.index else 0
        fl = int(counts.get("Flagged for review", {}).get(rid, 0)) if rid in counts.index else 0
        lines.append(f"| {rid} | {r.dimension} | {r.title} | {fx} | {fl} |")
    lines += ["", "## What each rule means", ""]
    for rid, r in RULES.items():
        lines.append(f"- **{rid} {r.title}.** {r.why}")
    lines += ["", "## Output tables", "", "| Table | Rows | Grain |", "|---|---|---|"]
    grains = {"efr_event": "one row per event (keyed per source file: EV, SE, TE)",
              "efr_sample": "one row per product sample", "efr_shipment": "one row per transport profile",
              "efr_routing_point": "one row per routing point of a shipment",
              "efr_party": "one row per organisation role on a shipment"}
    for k, v in tables.items():
        lines.append(f"| `{k}` | {len(v)} | {grains[k]} |")
    lines += ["", "Every table carries `source_file`, `source_row` (Excel row numbers) and `record_origin`, so each "
              "value can be traced to its row in the original extract. Issue-level detail is in "
              "`data/client_extract/cleansed/dq_issues.csv`.", "",
              "## Open questions for the data owner", "",
              "1. Unit of the quantity fields, by product category.",
              "2. Whether a Counterfeit Group may legitimately sit on non-counterfeit samples.",
              "3. Meaning of the lot-size and notifiable flags, which are almost always empty.",
              "4. Whether unmasked routing countries can be provided for route analysis.", ""]
    (DOCS / "DATA_QUALITY.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    t, dq = run()
    for k, v in t.items():
        print(f"{k}: {len(v)} rows")
    print(dq.groupby(["rule_id", "action"]).size().to_string())
