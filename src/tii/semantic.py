"""Semantic layer: turns governed metric requests into SQL and returns data with evidence.

Every result comes with an evidence dict: the SQL and parameters, the metric definitions and
their status, filters, role, how many rows of each origin were used, and a lineage query
that lists the exact source records behind the numbers.
"""
from __future__ import annotations
from functools import lru_cache
import pandas as pd
import yaml
from .config import CONFIG
from .model import query
from .security import Role


@lru_cache(maxsize=1)
def model() -> dict:
    return yaml.safe_load((CONFIG / "semantic_model.yaml").read_text(encoding="utf-8"))


class SemanticError(ValueError):
    pass


def _col(dim: str, entity: str) -> str:
    d = model()["dimensions"][dim]
    if entity not in d["entities"]:
        raise SemanticError(f"Dimension '{dim}' is not available for {entity} metrics. "
                            f"It is available for: {', '.join(d['entities'])}.")
    return d["column"]


def catalog() -> dict:
    m = model()
    return {"metrics": {k: {"label": v["label"], "source": m["entities"][v["entity"]]["source"],
                            "definition": v["description"], "status": v["status"]} for k, v in m["metrics"].items()},
            "dimensions": {k: {"available_for": v["entities"], "synonyms": v.get("synonyms", []),
                               "description": v.get("description", "")} for k, v in m["dimensions"].items()}}


def _where(entity, filters, year_from, year_to, role):
    where, params = [], []
    for d, v in (filters or {}).items():
        if d not in model()["dimensions"]:
            raise SemanticError(f"Unknown dimension '{d}'. Available: {list(model()['dimensions'])}")
        vals = v if isinstance(v, list) else [v]
        where.append(f"{_col(d, entity)} IN ({', '.join('?' for _ in vals)})")
        params += vals
    if year_from:
        where.append("year >= ?"); params.append(int(year_from))
    if year_to:
        where.append("year <= ?"); params.append(int(year_to))
    if role and role.market_sql("country"):
        where.append(role.market_sql("country"))
    return where, params


def query_metrics(metrics: list[str], dimensions: list[str] | None = None, filters: dict | None = None,
                  year_from: int | None = None, year_to: int | None = None, role: Role | None = None,
                  limit: int = 500) -> tuple[pd.DataFrame, dict]:
    m = model()
    dimensions = dimensions or []
    unknown = [x for x in metrics if x not in m["metrics"]]
    if unknown:
        raise SemanticError(f"Unknown metric(s) {unknown}. Available: {list(m['metrics'])}")
    ents = {m["metrics"][x]["entity"] for x in metrics}
    if len(ents) != 1:
        raise SemanticError("Survey, event and sample metrics have different grains; query them separately.")
    entity = ents.pop()
    ent = m["entities"][entity]
    for d in dimensions:
        if d not in m["dimensions"]:
            raise SemanticError(f"Unknown dimension '{d}'.")
    where, params = _where(entity, filters, year_from, year_to, role)
    sel = [f"{_col(d, entity)} AS {d}" for d in dimensions] + [f"{m['metrics'][x]['sql']} AS {x}" for x in metrics]
    w = (" WHERE " + " AND ".join(where)) if where else ""
    sql = f"SELECT {', '.join(sel)} FROM {ent['view']}{w}"
    if dimensions:
        idx = ", ".join(str(i + 1) for i in range(len(dimensions)))
        sql += f" GROUP BY {idx} ORDER BY {idx}"
    sql += f" LIMIT {int(limit)}"
    df = query(sql, params)
    origin = query(f"SELECT record_origin, count(*) AS n FROM {ent['view']}{w} GROUP BY 1 ORDER BY 2 DESC", params)
    evidence = {
        "kind": "governed metric", "source": ent["source"], "entity": entity,
        "metrics": {x: {"label": m["metrics"][x]["label"], "definition": m["metrics"][x]["description"],
                        "status": m["metrics"][x]["status"]} for x in metrics},
        "dimensions": dimensions, "filters": filters or {}, "years": [year_from, year_to],
        "role": role.name if role else None, "sql": sql, "params": params,
        "row_origin": {r.record_origin: int(r.n) for r in origin.itertuples()},
        "lineage": {"view": ent["view"], "key": ent["key"], "where": where, "params": params},
    }
    return df, evidence


def source_records(lineage: dict, extra_filter: dict | None = None, limit: int = 200) -> pd.DataFrame:
    """The individual records behind a metric result, down to file and row."""
    where, params = list(lineage["where"]), list(lineage["params"])
    for col, v in (extra_filter or {}).items():
        where.append(f"{col} = ?"); params.append(v)
    w = (" WHERE " + " AND ".join(where)) if where else ""
    cols = f"{lineage['key']} AS record_key, record_origin, source_file, source_row"
    return query(f"SELECT {cols} FROM {lineage['view']}{w} ORDER BY record_origin, source_file LIMIT {int(limit)}", params)


def find_changes(metric: str, by: str, filters: dict | None = None, year_from=None, year_to=None,
                 role: Role | None = None, period: str = "half_year", top: int = 10):
    """Business question 1: where did an indicator change most between the first and last period?"""
    df, ev = query_metrics([metric], [by, period], filters, year_from, year_to, role)
    if df.empty:
        return df, ev
    first, last = df[period].min(), df[period].max()
    a = df[df[period] == first].set_index(by)[metric]
    b = df[df[period] == last].set_index(by)[metric]
    out = pd.DataFrame({f"{metric} {first}": a, f"{metric} {last}": b}).fillna(0)
    out["change"] = out.iloc[:, 1] - out.iloc[:, 0]
    out = out.sort_values("change", ascending=False).head(top).reset_index().rename(columns={"index": by})
    ev.update(kind="change analysis", periods_compared=[first, last], note=f"change = value in {last} minus value in {first}")
    return out, ev


def compare_sources(market: str, brand: str | None = None, cf_group: str | None = None,
                    year_from=None, year_to=None, role: Role | None = None):
    """Business question 2: do survey and enforcement data correspond, diverge, or lack evidence?"""
    r = model()["comparison_rules"]
    p = r["period"]
    f_s, f_e = {"market": market}, {"market": market}
    if brand:
        f_s["brand"] = brand; f_e["brand"] = brand
    if cf_group:
        f_e["cf_group"] = cf_group
    metric = "survey_counterfeit_share" if (brand or cf_group) else "survey_illicit_incidence"
    sv, ev1 = query_metrics(["survey_packs", metric], [p], f_s, year_from, year_to, role)
    en, ev2 = query_metrics(["events_with_counterfeit", "counterfeit_samples"], [p], f_e, year_from, year_to, role)
    df = sv.merge(en, on=p, how="outer").sort_values(p).fillna(0)
    verdict, reasons = _verdict(df, metric, r)
    return df, {"kind": "source comparison", "verdict": verdict, "reasons": reasons, "rules": r,
                "survey_evidence": ev1, "enforcement_evidence": ev2, "role": role.name if role else None,
                "row_origin": {**ev1["row_origin"], **{f"{k} (enforcement)": v for k, v in ev2["row_origin"].items()}}}


def _verdict(df, metric, r):
    reasons = []
    thin = df[df.survey_packs < r["min_packs_per_period"]]
    total = df.events_with_counterfeit.sum()
    if len(df) < 2 or len(thin) >= len(df) / 2:
        if len(thin):
            reasons.append(f"Fewer than {r['min_packs_per_period']} survey packs in: {', '.join(thin.iloc[:, 0].astype(str))}.")
        reasons.append(f"{int(total)} enforcement events with counterfeit samples in total.")
        return "Insufficient evidence", reasons
    ok = df[df.survey_packs >= r["min_packs_per_period"]]
    change = ok[metric].iloc[-1] - ok[metric].iloc[0]
    k = max(1, len(df) // 3)
    early, late = df.events_with_counterfeit.iloc[:k].mean(), df.events_with_counterfeit.iloc[-k:].mean()
    up_s, up_e = change >= r["material_change"], late >= max(1, early) * r["enforcement_rise_ratio"]
    label = model()["metrics"][metric]["label"].lower()
    reasons += [f"Survey {label} moved {change * 100:+.1f} percentage points from first to last period.",
                f"Enforcement events with counterfeit samples per period: {early:.1f} early, {late:.1f} late."]
    if total < r["min_events_total"]:
        reasons.append("Very few enforcement events, so enforcement cannot confirm or contradict the survey.")
        return ("Diverges: survey rising, little enforcement" if up_s else "Insufficient evidence"), reasons
    if up_s and up_e:
        return "Corresponds: both rising", reasons
    if up_s:
        return "Diverges: survey rising, enforcement flat (possible blind spot)", reasons
    if up_e or (df.events_with_counterfeit.mean() >= 3 and ok[metric].mean() < 0.05):
        return "Diverges: enforcement high, survey low (possible transit)", reasons
    return "Corresponds: both stable", reasons
