"""Unified analysis model: client extract + generated data in one in-memory DuckDB.

Built from CSV files at start-up (about a second), so the repository holds no database file.
Every row keeps three lineage columns:
  record_origin  client extract | synthetic | simulated (CIP)
  source_file    the file the row came from (Excel extract or CSV)
  source_row     the row number in that file (Excel rows for client data, CSV lines for generated data)
"""
from __future__ import annotations
from functools import lru_cache
import duckdb
import pandas as pd
from .config import CLIENT, SYNTH, DOCS_DIR

ROUTE_ORDER = {"Loading": 1, "Transshipment": 2, "Discharge": 3}


def _csv(folder, name, lineage=True):
    df = pd.read_csv(folder / f"{name}.csv")
    if lineage and "source_file" not in df.columns:
        df["source_file"] = f"{name}.csv"
        df["source_row"] = (df.index + 2).astype(str)       # CSV line number (header is line 1)
    if "source_row" in df.columns:
        df["source_row"] = df["source_row"].astype(str)
    return df


def build() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")

    def put(name, df):
        con.register("_df", df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM _df")
        con.unregister("_df")

    # events -------------------------------------------------------------
    ce, se = _csv(CLIENT, "efr_event"), _csv(SYNTH, "syn_event")
    cols = ["event_key", "event_ref", "event_type", "event_date", "date_precision", "region", "country", "location",
            "quantity", "transport_means", "cf_group", "owner_brands_impacted", "raid_type", "comment",
            "record_origin", "source_file", "source_row"]
    ev = pd.concat([ce.reindex(columns=cols), se.reindex(columns=cols)], ignore_index=True)
    ev["event_date"] = pd.to_datetime(ev.event_date)
    put("event", ev)
    # samples ------------------------------------------------------------
    cols = ["sample_key", "sample_ref", "event_key", "product_category", "category_group", "brand", "brand_variant",
            "odm_market", "odm_channel", "sample_type", "forensic_class", "quantity", "cf_main_group", "cf_group",
            "cf_origin_country", "cf_status", "cf_type", "cf_validity", "record_origin", "source_file", "source_row"]
    put("sample", pd.concat([_csv(CLIENT, "efr_sample").reindex(columns=cols),
                             _csv(SYNTH, "syn_sample").reindex(columns=cols)], ignore_index=True))
    # shipments, routes, parties -----------------------------------------
    cols = ["shipment_id", "event_key", "transport_type", "equipment_type", "gross_weight_kg", "document_type",
            "document_ref", "info_source", "country", "event_date", "brand", "quantity", "record_origin",
            "source_file", "source_row"]
    sh = pd.concat([_csv(CLIENT, "efr_shipment").reindex(columns=cols), _csv(SYNTH, "syn_shipment").reindex(columns=cols)],
                   ignore_index=True)
    sh["event_date"] = pd.to_datetime(sh.event_date)
    put("shipment", sh)
    crp = _csv(CLIENT, "efr_routing_point").rename(columns={"routing_country": "country"})
    crp["leg_seq"] = crp.routing_type.map(ROUTE_ORDER)
    crp["order_note"] = "leg order derived from routing type"
    srl = _csv(SYNTH, "syn_routing_leg")
    srl["order_note"] = "leg order recorded"
    cols = ["shipment_id", "leg_seq", "routing_type", "country", "location", "order_note", "record_origin",
            "source_file", "source_row"]
    put("routing_leg", pd.concat([crp.reindex(columns=cols), srl.reindex(columns=cols)], ignore_index=True))
    cols = ["shipment_id", "organization_role", "organization", "record_origin", "source_file", "source_row"]
    put("party", pd.concat([_csv(CLIENT, "efr_party").reindex(columns=cols), _csv(SYNTH, "syn_party").reindex(columns=cols)],
                           ignore_index=True))
    # survey, people, case platform, reference ---------------------------
    put("survey_pack", _csv(SYNTH, "mps_pack"))
    for name in ["syn_person", "syn_event_person", "cip_entity", "cip_relationship", "cip_case"]:
        put(name.replace("syn_", ""), _csv(SYNTH, name))
    names = pd.concat([_csv(SYNTH, f, lineage=False).assign(kind=f.replace("ref_", ""))[["code", "display_name", "kind"]]
                       for f in ["ref_market", "ref_brand", "ref_organization", "ref_location", "ref_cf_group"]])
    put("display_name", names)
    put("document_register", pd.read_csv(DOCS_DIR / "document_register.csv", dtype=str).fillna(""))
    put("document_mention", pd.read_csv(DOCS_DIR / "document_mentions.csv", dtype=str).fillna(""))
    put("dq_issue", _csv(CLIENT, "dq_issues", lineage=False))

    # analysis views (period columns used by the semantic layer) ---------
    period = ("year({d}) AS year, year({d}) || '-Q' || quarter({d}) AS quarter, "
              "year({d}) || '-H' || CASE WHEN month({d}) <= 6 THEN 1 ELSE 2 END AS half_year")
    con.execute(f"CREATE VIEW v_event AS SELECT *, {period.format(d='event_date')} FROM event")
    con.execute("""CREATE VIEW v_sample AS
        SELECT s.*, e.country, e.region, e.event_type, e.event_date, e.year, e.quarter, e.half_year,
               e.transport_means, e.location
        FROM sample s LEFT JOIN v_event e USING (event_key)""")
    con.execute(f"""CREATE VIEW v_survey AS
        SELECT *, market AS country, CAST(wave_date AS DATE) AS survey_date, {period.format(d='CAST(wave_date AS DATE)')}
        FROM survey_pack""")
    return con


@lru_cache(maxsize=1)
def connection() -> duckdb.DuckDBPyConnection:
    return build()


def query(sql: str, params=None) -> pd.DataFrame:
    return connection().cursor().execute(sql, params or []).df()


@lru_cache(maxsize=1)
def names() -> dict:
    df = query("SELECT code, display_name FROM display_name")
    return dict(zip(df.code, df.display_name))


def label(code, use_names: bool = True) -> str:
    if code is None or (isinstance(code, float) and pd.isna(code)):
        return ""
    n = names().get(str(code))
    return f"{code} ({n})" if (use_names and n) else str(code)
