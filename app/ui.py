"""Shared look and building blocks. Colours come from config/theme.yaml (validated)."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import plotly.io as pio  # noqa: E402
import streamlit as st  # noqa: E402
import yaml  # noqa: E402

THEME = yaml.safe_load((ROOT / "config" / "theme.yaml").read_text(encoding="utf-8"))
U = THEME["ui"]
CAT = THEME["chart_categorical"]
ORIGIN = THEME["origin"]

pio.templates["tii"] = go.layout.Template(layout=dict(
    font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif", color=U["ink"], size=13),
    colorway=CAT, paper_bgcolor=U["surface"], plot_bgcolor=U["surface"],
    xaxis=dict(gridcolor=U["gridline"], linecolor=U["axis"], zeroline=False, tickfont=dict(color=U["ink_secondary"])),
    yaxis=dict(gridcolor=U["gridline"], linecolor=U["axis"], zeroline=False, tickfont=dict(color=U["ink_secondary"])),
    legend=dict(orientation="h", y=-0.18, font=dict(color=U["ink_secondary"])),
    margin=dict(l=10, r=10, t=10, b=10), hoverlabel=dict(bgcolor=U["surface"], font=dict(color=U["ink"]))))
pio.templates.default = "tii"

CSS = f"""
<style>
  .block-container {{ padding-top: 1.6rem; max-width: 1250px; }}
  h1, h2, h3, h4 {{ color: {U['ink']}; letter-spacing: 0; }}
  .tii-band {{ background: {U['header']}; color: #fff; padding: 14px 22px; border-radius: 8px; margin-bottom: 18px; }}
  .tii-band .t {{ font-size: 13px; color: {U['header_subtitle']}; text-transform: uppercase; letter-spacing: .6px; }}
  .tii-band .h {{ font-size: 26px; font-weight: 700; line-height: 1.25; margin-top: 4px; color: #fff; }}
  .tii-band .s {{ font-size: 15px; color: {U['header_subtitle']}; margin-top: 6px; }}
  .tii-kpi {{ background: {U['surface']}; border: 1px solid {U['border']}; border-radius: 8px; padding: 12px 14px; }}
  .tii-kpi .v {{ font-size: 26px; font-weight: 700; color: {U['ink']}; }}
  .tii-kpi .l {{ font-size: 12px; color: {U['ink_secondary']}; text-transform: uppercase; letter-spacing: .4px; }}
  .tii-kpi .n {{ font-size: 12.5px; color: {U['ink_secondary']}; }}
  .tii-card {{ background: {U['surface']}; border: 1px solid {U['border']}; border-left: 4px solid {U['highlight']};
               border-radius: 6px; padding: 14px 16px; }}
  .tii-card .k {{ font-size: 12px; font-weight: 700; color: {U['ink_secondary']}; text-transform: uppercase; letter-spacing: .5px; }}
  .tii-card .h {{ font-size: 16.5px; font-weight: 700; color: {U['ink']}; margin: 4px 0 6px 0; line-height: 1.3; }}
  .tii-card .b {{ font-size: 14px; color: {U['ink']}; line-height: 1.5; }}
  .tii-src {{ font-size: 12px; color: {U['ink_secondary']}; margin-top: -6px; margin-bottom: 10px; }}
  .tii-chip {{ display: inline-block; border-radius: 4px; padding: 1px 8px; font-size: 11.5px; font-weight: 700; margin-right: 6px; }}
  .tii-pill {{ display: inline-block; border: 1px solid {U['border']}; border-radius: 12px; padding: 1px 10px; font-size: 12px;
               color: {U['ink_secondary']}; background: {U['surface']}; margin-right: 6px; }}
  .tii-step {{ background: {U['surface']}; border: 1px solid {U['border']}; border-top: 4px solid {U['accent']};
               border-radius: 6px; padding: 12px; min-height: 175px; }}
  .tii-step .h {{ font-weight: 700; color: {U['ink']}; font-size: 14.5px; }}
  .tii-step .b {{ font-size: 13px; color: {U['ink_secondary']}; margin-top: 4px; line-height: 1.45; }}
  .tii-foot {{ font-size: 12px; color: {U['ink_secondary']}; border-top: 1px solid {U['border']}; padding-top: 8px; margin-top: 28px; }}
</style>"""


def page_header(kicker: str, headline: str, subtitle: str = ""):
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(f"<div class='tii-band'><div class='t'>{kicker}</div><div class='h'>{headline}</div>"
                + (f"<div class='s'>{subtitle}</div>" if subtitle else "") + "</div>", unsafe_allow_html=True)


def kpis(items):
    for c, (label, value, note) in zip(st.columns(len(items)), items):
        c.markdown(f"<div class='tii-kpi'><div class='l'>{label}</div><div class='v'>{value}</div>"
                   f"<div class='n'>{note}</div></div>", unsafe_allow_html=True)


def card(kicker, headline, body, min_height=None):
    style = f" style='min-height:{min_height}px'" if min_height else ""
    st.markdown(f"<div class='tii-card'{style}><div class='k'>{kicker}</div><div class='h'>{headline}</div>"
                f"<div class='b'>{body}</div></div>", unsafe_allow_html=True)


def source(text):
    st.markdown(f"<div class='tii-src'>Source: {text}</div>", unsafe_allow_html=True)


def show_data(df: pd.DataFrame, key: str, label: str = "Show the data behind this chart"):
    with st.expander(label):
        st.dataframe(df, hide_index=True, width="stretch", key=f"tbl_{key}")


def footer():
    st.markdown("<div class='tii-foot'>Prototype for discussion. Enforcement records come from an anonymized client "
                "extract; survey data, extra history, routes, persons, documents and case records are synthetic or "
                "simulated and are labelled as such throughout.</div>", unsafe_allow_html=True)


def chip(label: str) -> str:
    bg, fg = THEME["statement_labels"].get(label, ["#5B6B82", "#FFFFFF"])
    return f"<span class='tii-chip' style='background:{bg};color:{fg}'>{label}</span>"


def check_badge(status: str) -> str:
    key = "Number not found" if status.startswith("Number not found") else status
    color, icon = THEME["check_status"].get(key, [U["ink_secondary"], "info"])
    sym = {"check": "✓", "warning": "⚠", "info": "ⓘ"}[icon]
    return f"<span style='color:{color};font-size:12.5px;font-weight:600'>{sym} {status}</span>"


def verdict_badge(v: str) -> str:
    key = next((k for k in THEME["verdict"] if v.startswith(k)), "Insufficient evidence")
    sym = {"Corresponds": "✓", "Diverges": "⚠", "Insufficient evidence": "ⓘ"}[key]
    return f"<span style='color:{THEME['verdict'][key]};font-weight:700'>{sym} {v}</span>"


def nice(col: str) -> str:
    from tii.semantic import model
    m = model()["metrics"].get(col)
    return m["label"] if m else col.replace("_", " ").capitalize()


GREY = "#A7B0BE"


def line_chart(df, x, y, color, percent=False, height=360, highlight=None):
    """Lines for the entities the story is about get categorical colours (slot order = highlight order)
    and a direct end label; every other line is grey and grouped under 'Other' in the legend."""
    highlight = list(highlight or [])
    fig = go.Figure()
    fmt = ".1%" if percent else ",.0f"
    others_shown = False
    groups = sorted(df.groupby(color, sort=False), key=lambda kv: kv[0] in highlight)   # grey first, so colours sit on top
    for k, d in groups:
        hi = k in highlight
        c = CAT[highlight.index(k) % len(CAT)] if hi else GREY
        fig.add_trace(go.Scatter(x=d[x], y=d[y], mode="lines+markers", name=str(k) if hi else "Other markets",
                                 legendgroup=str(k) if hi else "other", showlegend=hi or not others_shown,
                                 line=dict(width=2.5 if hi else 1.5, color=c),
                                 marker=dict(size=8 if hi else 6, color=c, line=dict(color="#fff", width=2)),
                                 hovertemplate=f"{k}<br>%{{x}}: %{{y:{fmt}}}<extra></extra>"))
        others_shown = others_shown or not hi
        if hi and len(d):
            fig.add_annotation(x=d[x].iloc[-1], y=d[y].iloc[-1], text=f"<b>{k}</b>", showarrow=False, xanchor="left",
                               xshift=8, font=dict(size=11.5, color=U["ink"]))
    fig.update_layout(height=height, showlegend=True, margin=dict(r=150))
    if percent:
        fig.update_yaxes(tickformat=".0%")
    return fig


def bar_chart(df, x, y, color=None, horizontal=False, percent=False, height=340, colors=None):
    fig = go.Figure()
    groups = list(df.groupby(color, sort=False)) if color else [(nice(y), df)]
    for i, (k, d) in enumerate(groups):
        c = (colors or {}).get(k, CAT[i % len(CAT)])
        kw = dict(x=d[y], y=d[x], orientation="h") if horizontal else dict(x=d[x], y=d[y])
        fig.add_trace(go.Bar(name=str(k), marker=dict(color=c, line=dict(color="#fff", width=2)),
                             texttemplate="%{x:,.0f}" if horizontal else ("%{y:.0%}" if percent else "%{y:,.0f}"),
                             textposition="outside", textfont=dict(color=U["ink"], size=11), cliponaxis=False, **kw))
    fig.update_layout(height=height, barmode="stack" if (color and not horizontal) else "group",
                      showlegend=bool(color), bargap=0.35)
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    if percent:
        fig.update_yaxes(tickformat=".0%")
    return fig


# ---------------------------------------------------------------- network view
NODE_STYLE = {  # colour slot + marker symbol (shape is the second channel, so colour is never alone)
    "Organization": (CAT[0], "circle"), "Person": (CAT[1], "diamond"), "Location": (CAT[2], "square"),
    "CFGroup": (CAT[3], "triangle-up"), "CaseEntity": (CAT[4], "pentagon"), "Document": (CAT[5], "hexagon"),
}
OTHER = ("#8A94A6", "circle-open")
NODE_NAMES = {"CaseEntity": "Case record", "CFGroup": "CF Group"}


def collapse_events(G, keep=None):
    import networkx as nx
    H = nx.Graph()
    for n, d in G.nodes(data=True):
        if d.get("label") not in ("Event", "Shipment", "Country", "Brand", "Case") or n == keep:
            H.add_node(n, **d)
    for u, v, d in G.edges(data=True):
        if u in H and v in H:
            H.add_edge(u, v, type=d.get("type"), weight=1)
    for n, d in G.nodes(data=True):
        if d.get("label") in ("Event", "Shipment") and n != keep:
            nb = [m for m in set(G.predecessors(n)) | set(G.successors(n)) if m in H]
            for i, a in enumerate(nb):
                for b in nb[i + 1:]:
                    w = H.get_edge_data(a, b, {}).get("weight", 0)
                    H.add_edge(a, b, type="shared records", weight=w + 1)
    H.remove_nodes_from([n for n in list(H.nodes) if H.degree(n) == 0 and n != keep])
    return H


def network_figure(G, focus=None, height=560, max_labels=24, use_names=True):
    import networkx as nx
    H = collapse_events(G, keep=focus)
    if H.number_of_nodes() == 0:
        return go.Figure()
    pos = nx.kamada_kawai_layout(H) if (H.number_of_nodes() <= 90 and nx.is_connected(H)) else nx.spring_layout(H, seed=7)
    fig = go.Figure()
    for u, v, d in H.edges(data=True):
        proposed = d.get("type") in ("POSSIBLE_MATCH", "MENTIONS", "CASE_RELATIONSHIP")
        fig.add_trace(go.Scatter(x=[pos[u][0], pos[v][0]], y=[pos[u][1], pos[v][1]], mode="lines", hoverinfo="skip",
                                 showlegend=False, line=dict(width=1 + min(d.get("weight", 1), 9) ** 0.5,
                                 color="#7A869A" if proposed else "#C9D1DD", dash="dot" if proposed else "solid")))
    deg = dict(H.degree(weight="weight"))
    labelled = set(sorted(deg, key=deg.get, reverse=True)[:max_labels]) | {focus}
    groups = {}
    for n, d in H.nodes(data=True):
        groups.setdefault(d.get("label", "Other"), []).append(n)
    for lab, ns in groups.items():
        color, symbol = NODE_STYLE.get(lab, OTHER)
        txt = [(f"{n} ({H.nodes[n]['display_name']})" if (use_names and H.nodes[n].get("display_name")) else H.nodes[n].get("name", n)) for n in ns]
        fig.add_trace(go.Scatter(
            x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns], mode="markers+text", name=NODE_NAMES.get(lab, lab),
            text=[t if n in labelled else "" for t, n in zip(txt, ns)], textposition="top center",
            textfont=dict(size=11, color=U["ink"]),
            hovertext=[f"<b>{t}</b><br>{NODE_NAMES.get(lab, lab)}<br>origin: {H.nodes[n].get('origin', '')}" for t, n in zip(txt, ns)], hoverinfo="text",
            marker=dict(symbol=symbol, size=[26 if n == focus else min(11 + deg.get(n, 0) ** 0.5 * 2, 24) for n in ns],
                        color=color, line=dict(color="#FFFFFF", width=2))))
    fig.update_layout(height=height, xaxis=dict(visible=False), yaxis=dict(visible=False), legend=dict(y=-0.04))
    return fig
