"""Generate synthetic data that fills the gaps found in the client extracts.

Everything written here is GENERATED, not client data:
  record_origin = "synthetic"            for survey, events, samples, routes, persons, reference data
  record_origin = "simulated (CIP)"      for the Case Intelligence Platform tables
Output folder: data/synthetic/structured/   (client data stays in data/client_extract/)

Scenarios are anchored on codes that exist in the cleansed client extract:
  Brand_008    brand with the most owner-counterfeit samples
  Group_001    CF Group with Brand_008 samples; suspected origin Country_003 (client fact)
  Country_051  country with the most Brand_008 counterfeit samples
  Country_009  country with the most shipments; Organization_023 is its main carrier
  Location_004 busiest routing point
The answer key is in docs/SCENARIOS.md. Fixed random seed, so the output is reproducible.

Run:  python scripts/run_synthesize.py
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT / "data" / "client_extract" / "cleansed"
OUT = ROOT / "data" / "synthetic" / "structured"
SYN, CIP = "synthetic", "simulated (CIP)"
rng = np.random.default_rng(42)
YEARS = [2028, 2029, 2030, 2031, 2032]
WAVES = [(y, w) for y in YEARS for w in (1, 2)]        # W1 collected in May, W2 in November

MARKETS = {"Country_051": "Region_001", "Country_009": "Region_002", "Country_018": "Region_001",
           "Country_054": "Region_003", "Country_016": "Region_002", "Country_021": "Region_003"}
OWNER_BRANDS = ["Brand_008", "Brand_010", "Brand_013", "Brand_004"]
COMP_BRANDS = ["Brand_002", "Brand_019", "Brand_023"]
IW_BRAND = "Brand_IW01"                                    # synthetic illicit-white brand
OWNER = {**{b: "Brand owner" for b in OWNER_BRANDS}, "Brand_002": "Competitor A", "Brand_019": "Competitor B",
         "Brand_023": "Competitor C", IW_BRAND: "Unknown"}
VARIANTS = {b: [f"Variant_{i:03d}" for i in range(k, k + 3)]
            for k, b in zip(range(1, 100, 3), OWNER_BRANDS + COMP_BRANDS + [IW_BRAND])}
EVENT_TYPES = ["Seizure", "Test Purchase", "Investigation Sample", "In Market", "Customer Complaint",
               "Temporary Detention", "Factory Raid", "Market Survey"]


def check_anchors():
    """Fail loudly if the client facts the scenarios rely on are not in the cleansed extract."""
    s = pd.read_csv(CLIENT / "efr_sample.csv")
    top_cf_brand = s[s.forensic_class == "Counterfeit"].brand.value_counts().idxmax()
    g1_origin = s[s.cf_group == "Group_001"].cf_origin_country.dropna().unique().tolist()
    assert top_cf_brand == "Brand_008", top_cf_brand
    assert g1_origin == ["Country_003"], g1_origin
    return {"top_counterfeit_brand_in_client_data": top_cf_brand, "group_001_origin_in_client_data": g1_origin[0]}


# ------------------------------------------------------------------ survey (MPS)
def make_survey():
    rows, pid = [], 0
    b8_051 = [0.03, 0.04, 0.05, 0.06, 0.08, 0.12, 0.18, 0.24, 0.31, 0.38]   # planted rise
    g5_018 = np.linspace(0.02, 0.20, 10)
    iw_018 = np.linspace(0.01, 0.09, 10)
    brand_p = np.array([0.32, 0.19, 0.11, 0.08, 0.12, 0.10, 0.08])
    for mk, reg in MARKETS.items():
        for wi, (y, w) in enumerate(WAVES):
            n = 30 if (mk == "Country_054" and y == 2028) else 400        # thin 2028 sample in Country_054
            wave_date = pd.Timestamp(y, 5 if w == 1 else 11, 15)
            p_iw = iw_018[wi] if mk == "Country_018" else 0.02
            for b in rng.choice(OWNER_BRANDS + COMP_BRANDS, size=n, p=brand_p / brand_p.sum()):
                pid += 1
                if rng.random() < p_iw:
                    b = IW_BRAND
                cf, grp, origin = "Genuine", None, mk
                p_cf = 0.02 if mk == "Country_009" else 0.03
                if mk == "Country_051" and b == "Brand_008":
                    p_cf = b8_051[wi]
                if mk == "Country_018" and b in ("Brand_008", "Brand_019"):
                    p_cf = g5_018[wi]
                if b == IW_BRAND:
                    origin = "Country_003"
                elif rng.random() < p_cf:
                    cf = "Counterfeit"
                    origin = "Country_003" if rng.random() < 0.7 else "Unknown"
                    grp = ("Group_001" if (mk == "Country_051" and b == "Brand_008") else
                           "Group_005" if mk == "Country_018" else rng.choice(["Group_041", "Group_050", "Group_010", None]))
                elif rng.random() < (0.04 if mk == "Country_009" else 0.09):
                    origin = rng.choice(["Country_016", "Country_021", "Country_054", "Country_018"])
                rows.append(dict(pack_id=f"MPS-{pid:06d}", market=mk, region=reg, wave_id=f"{mk[-3:]}-{y}-W{w}",
                                 wave_date=wave_date.date(), product_category="Cigarettes", brand=b,
                                 brand_variant=rng.choice(VARIANTS[b]), pack_size=int(rng.choice([20, 20, 20, 10, 25])),
                                 country_of_origin=origin, trademark_owner=OWNER[b], genuine_vs_counterfeit=cf,
                                 domestic_flag="Domestic" if origin == mk else "Non-domestic", cf_group=grp,
                                 record_origin=SYN))
    return pd.DataFrame(rows)


# ---------------------------------------------------------- events and samples
def quarter_dates(y, q, k):
    start = pd.Timestamp(y, 3 * q - 2, 1)
    return [start + pd.Timedelta(days=int(d)) for d in rng.integers(0, 88, size=k)]


def make_events():
    ev, sm = [], []

    def add(mk, date, etype, brand, fclass, grp=None, means=None, qty=None, loc=None, origin=None):
        key = f"SY:EV-{len(ev) + 1:05d}"
        ev.append(dict(event_key=key, event_ref=f"EV-{len(ev) + 1:05d}", event_type=etype, event_date=date.date(),
                       date_precision="day", region=MARKETS.get(mk, "Region_001"), country=mk, location=loc,
                       quantity=qty, transport_means=means, cf_group=grp,
                       owner_brands_impacted="Yes" if brand in OWNER_BRANDS else "No", record_origin=SYN))
        for _ in range(int(rng.integers(1, 3))):
            n = len(sm) + 1
            sample_type = ("Owner Counterfeit" if fclass == "Counterfeit" and brand in OWNER_BRANDS else
                           "Generic" if brand == IW_BRAND else "Owner Authentic" if brand in OWNER_BRANDS else "Competitor")
            sm.append(dict(sample_key=f"SY:SM-{n:05d}", sample_ref=f"SM-{n:05d}", event_key=key,
                           product_category="Cigarettes", category_group="Combustible tobacco", brand=brand,
                           brand_variant=rng.choice(VARIANTS[brand]), odm_market=mk.replace("Country", "Market"),
                           odm_channel="DOM", sample_type=sample_type,
                           forensic_class=fclass if brand != IW_BRAND else "Generic / unbranded", quantity=qty,
                           cf_group=grp, cf_origin_country=origin, cf_status="Active" if grp else None,
                           cf_type="Machine made" if grp else None, cf_validity="Confirmed" if grp else None,
                           record_origin=SYN))
        return key

    per_q_051 = {2028: 1, 2029: 1, 2030: 2, 2031: 4, 2032: 6}
    for y in YEARS:
        for q in (1, 2, 3, 4):
            for d in quarter_dates(y, q, per_q_051[y] + int(q >= 3 and y >= 2031)):      # rising with survey
                add("Country_051", d, rng.choice(["Seizure", "Seizure", "Factory Raid", "Test Purchase"]), "Brand_008",
                    "Counterfeit", "Group_001", qty=int(rng.integers(2, 60)) * 10000,
                    loc=rng.choice(["Location_002", "Location_011", None]), origin="Country_003")
            for d in quarter_dates(y, q, int(rng.integers(4, 7))):                         # transit hub
                add("Country_009", d, "Seizure", "Brand_010", "Counterfeit", "Group_041", means="Sea",
                    qty=int(rng.integers(40, 120)) * 100000, loc="Location_007", origin="Country_003")
            if q == 2:                                                                       # blind spot
                add("Country_018", quarter_dates(y, q, 1)[0], "Test Purchase", "Brand_019", "Counterfeit", "Group_005")
            for mk in ["Country_016", "Country_021", "Country_054"]:                         # background
                if mk == "Country_054" and y == 2028:
                    continue                                                                 # no 2028 events
                for d in quarter_dates(y, q, int(rng.integers(0, 3))):
                    add(mk, d, rng.choice(EVENT_TYPES), rng.choice(OWNER_BRANDS + COMP_BRANDS),
                        rng.choice(["Counterfeit", "Genuine"]))
    return pd.DataFrame(ev), pd.DataFrame(sm)


def make_people(events):
    names = ["Kaspar Venn", "Lio Marsh", "Dana Kroll", "Ivo Petrak", "Mira Solt", "Otto Brenn", "Sana Iqbal",
             "Tomas Reiner", "Ada Hollis", "Ruben Calo", "Petra Lind", "Yusuf Arden"]
    persons = pd.DataFrame({"person_id": [f"PER-{i + 1:03d}" for i in range(len(names))], "person_name": names,
                            "record_origin": SYN})
    links = []
    late_051 = events[(events.country == "Country_051") & (pd.to_datetime(events.event_date) >= "2031-07-01")
                      & (events.event_type == "Seizure")].event_key.tolist()
    hub = events[events.country == "Country_009"].event_key.tolist()
    venn_events = list(rng.choice(late_051, 5, replace=False))
    links += [("PER-001", k, "Driver") for k in venn_events + list(rng.choice(hub, 2, replace=False))]
    for k in rng.choice(events.event_key, 25, replace=False):
        links.append((rng.choice(persons.person_id[1:]), k, rng.choice(["Driver", "Owner", "Suspect", "Witness"])))
    ep = pd.DataFrame(links, columns=["person_id", "event_key", "role"]).drop_duplicates()
    ep["record_origin"] = SYN
    return persons, ep, venn_events


# ------------------------------------------------------------ shipments and routes
def make_shipments(events):
    ships, legs, parties = [], [], []
    route_new = events[(events.country == "Country_051") & (pd.to_datetime(events.event_date) >= "2031-07-01")
                       & (events.event_type == "Seizure")].event_key.tolist()
    hub = events[events.country == "Country_009"].event_key.tolist()
    work = [(k, "new") for k in route_new] + [(k, "hub") for k in rng.choice(hub, 30, replace=False)]
    for n, (key, kind) in enumerate(work, start=1):
        sid = f"SY-SH-{n:04d}"
        if kind == "new":
            route = [("Loading", "Country_003", "Location_004"), ("Transshipment", "Country_009", "Location_007"),
                     ("Discharge", "Country_051", "Location_002")]
            orgs = [("Carrier", "Organization_023"), ("Consignee", "Organization_013"),
                    ("Consignor (Shipper)", "Organization_053")]
        else:
            route = [("Loading", "Country_003", "Location_005"), ("Transshipment", "Country_009", "Location_007"),
                     ("Discharge", str(rng.choice(["Country_016", "Country_021"])), "Location_003")]
            orgs = [("Carrier", str(rng.choice(["Organization_023", "Organization_079"]))),
                    ("Consignee", str(rng.choice(["Organization_036", "Organization_038", "Organization_055"]))),
                    ("Consignor (Shipper)", "Organization_080")]
        ev = events.set_index("event_key").loc[key]
        ships.append(dict(shipment_id=sid, event_key=key, transport_type="Sea",
                          equipment_type=str(rng.choice(["40'HC", "20'DV"])),
                          gross_weight_kg=int(rng.integers(6, 14)) * 1000, document_type="Bill of Lading",
                          document_ref=f"BL-SY-{n:04d}", info_source="Law enforcement", country=ev.country,
                          event_date=ev.event_date, brand=None, quantity=ev.quantity, record_origin=SYN))
        for seq, (rt, c, loc) in enumerate(route, start=1):
            legs.append(dict(shipment_id=sid, leg_seq=seq, routing_type=rt, country=c, location=loc, record_origin=SYN))
        for role, org in orgs:
            parties.append(dict(shipment_id=sid, organization_role=role, organization=org, record_origin=SYN))
    return pd.DataFrame(ships), pd.DataFrame(legs), pd.DataFrame(parties)


# ------------------------------------------------- Case Intelligence Platform (simulated)
def make_cip(anchor_event, seizure_doc_id):
    ent = pd.DataFrame([
        ("CIP-E-001", "Nordline Logistics Limited", "Organization", "Country_009", "CASE-01", "Confirmed"),
        ("CIP-E-002", "K. Venn", "Person", "Country_051", "CASE-01", "Confirmed"),
        ("CIP-E-003", "Tallow Bay Traders", "Organization", "Country_051", "CASE-01", "Unconfirmed"),
        ("CIP-E-004", "Brightharbor Freight Co.", "Organization", "Country_051", "CASE-01", "Confirmed"),
        ("CIP-E-005", "Selmar Distribution", "Organization", "Country_051", "CASE-01", "Unconfirmed"),
        ("CIP-E-006", "Delta Pack Exports FZE", "Organization", "Country_003", "CASE-01", "Unconfirmed"),
        ("CIP-E-007", "M. Solt", "Person", "Country_018", "CASE-02", "Unconfirmed"),
        ("CIP-E-008", "Harrow Imports", "Organization", "Country_018", "CASE-02", "Unconfirmed"),
    ], columns=["entity_id", "entity_name", "entity_type", "market", "case_id", "status"])
    rel = pd.DataFrame([
        ("CIP-R-001", "CIP-E-002", "CIP-E-001", "employed_by", "CASE-01", f"EFR:{anchor_event}", "High", "Confirmed"),
        ("CIP-R-002", "CIP-E-001", "CIP-E-003", "ships_for", "CASE-01", "DOC:DOC-CN-CASE01", "Low", "Unconfirmed"),
        ("CIP-R-003", "CIP-E-003", "CIP-E-005", "supplies", "CASE-01", None, "Low", "Unconfirmed"),
        ("CIP-R-004", "CIP-E-004", "CIP-E-003", "shares_address_with", "CASE-01", f"DOC:{seizure_doc_id}", "Medium", "Unconfirmed"),
        ("CIP-R-005", "CIP-E-006", "CIP-E-001", "ships_with", "CASE-01", "EFR:route Location_004 > Location_002", "Medium", "Unconfirmed"),
        ("CIP-R-006", "CIP-E-007", "CIP-E-008", "director_of", "CASE-02", None, "Low", "Unconfirmed"),
    ], columns=["relationship_id", "entity_a_id", "entity_b_id", "relationship_type", "case_id", "evidence_ref",
                "confidence", "status"])
    cases = pd.DataFrame([("CASE-01", "Group_001 supply chain into Country_051", "Open"),
                          ("CASE-02", "Group_005 activity in Country_018", "Open")],
                         columns=["case_id", "case_title", "case_status"])
    for df in (ent, rel, cases):
        df["record_origin"] = CIP
    return ent, rel, cases


# ------------------------------------------------------- reference data (fictional names)
def make_reference():
    m = pd.DataFrame([("Country_051", "Kestland", "Region_001"), ("Country_009", "Veloria", "Region_002"),
                      ("Country_018", "Marovia", "Region_001"), ("Country_054", "Lindor", "Region_003"),
                      ("Country_016", "Brennmark", "Region_002"), ("Country_021", "Ostavia", "Region_003"),
                      ("Country_003", "Free Zone Q", None), ("Country_001", "Transit State", None)],
                     columns=["code", "display_name", "region"])
    m["has_survey"] = m.code.isin(MARKETS)
    b = pd.DataFrame([(k, v, OWNER[k]) for k, v in [("Brand_008", "Regent Blue"), ("Brand_010", "Calden"),
                      ("Brand_013", "Strand"), ("Brand_004", "Avery"), ("Brand_002", "Bexley"), ("Brand_019", "Harlow"),
                      ("Brand_023", "Marquee"), (IW_BRAND, "Gold Crest")]], columns=["code", "display_name", "trademark_owner"])
    o = pd.DataFrame([("Organization_023", "Nordline Logistics Ltd"), ("Organization_013", "Brightharbor Freight"),
                      ("Organization_053", "Delta Pack Exports"), ("Organization_079", "Oskar Shipping Line"),
                      ("Organization_080", "Ferrow Trading")], columns=["code", "display_name"])
    loc = pd.DataFrame([("Location_004", "Q-Terminal", "Country_003"), ("Location_007", "Port Ansel", "Country_009"),
                        ("Location_002", "Kesh Harbor", "Country_051"), ("Location_005", "Ravel Port", "Country_003"),
                        ("Location_003", "North Quay", None)], columns=["code", "display_name", "country"])
    g = pd.DataFrame([("Group_001", "Eastline"), ("Group_005", "Marsh"), ("Group_041", "Tidewater")],
                     columns=["code", "display_name"])
    for df in (m, b, o, loc, g):
        df["record_origin"] = SYN
    return {"ref_market": m, "ref_brand": b, "ref_organization": o, "ref_location": loc, "ref_cf_group": g}


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    facts = check_anchors()
    survey = make_survey()
    events, samples = make_events()
    persons, event_person, venn_events = make_people(events)
    ships, legs, parties = make_shipments(events)
    anchor = sorted(set(venn_events) & set(ships.event_key), key=lambda k: events.set_index("event_key").event_date[k])[-1]
    doc_id = "DOC-SR-" + str(anchor).split("-")[-1]
    ent, rel, cases = make_cip(anchor, doc_id)
    tables = {"mps_pack": survey, "syn_event": events, "syn_sample": samples, "syn_shipment": ships,
              "syn_routing_leg": legs, "syn_party": parties, "syn_person": persons, "syn_event_person": event_person,
              "cip_entity": ent, "cip_relationship": rel, "cip_case": cases, **make_reference()}
    for k, v in tables.items():
        v.to_csv(OUT / f"{k}.csv", index=False)
    anchors = {**facts, "seizure_report_event": str(anchor), "seizure_report_doc_id": doc_id,
               "forensic_report_cf_group": "Group_001", "case_note_case": "CASE-01",
               "note": "Used by the document generator in Step 5 so documents point at real synthetic records."}
    (OUT / "scenario_anchors.json").write_text(json.dumps(anchors, indent=2) + "\n", encoding="utf-8")
    return tables, anchors


if __name__ == "__main__":
    t, a = run()
    for k, v in t.items():
        print(f"{k}: {len(v)}")
    print(a)
