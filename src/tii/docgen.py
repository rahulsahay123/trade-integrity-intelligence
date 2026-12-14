"""Generate synthetic, realistic-looking PDF documents linked to the structured data.

Every document:
- is issued by a FICTIONAL body and carries a footer stating it is synthetic;
- states the records it relates to in a "Linked records" table and in the PDF metadata
  (keywords), so it can be joined to the data through the document register;
- uses form elements found in real paperwork: tables, check-boxes, radio buttons,
  signature blocks; 2 to 3 pages.
"""
from __future__ import annotations
from pathlib import Path
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[2]
STRUCT = ROOT / "data" / "synthetic" / "structured"
OUT = ROOT / "data" / "synthetic" / "documents"
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")
for name, file in [("Body", "DejaVuSans.ttf"), ("Body-Bold", "DejaVuSans-Bold.ttf"), ("Body-Italic", "DejaVuSans-Oblique.ttf")]:
    try:
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))
    except Exception:  # fall back to built-in fonts on machines without DejaVu
        pass
F = "Body" if "Body" in pdfmetrics.getRegisteredFontNames() else "Helvetica"
FB = "Body-Bold" if "Body-Bold" in pdfmetrics.getRegisteredFontNames() else "Helvetica-Bold"
FI = "Body-Italic" if "Body-Italic" in pdfmetrics.getRegisteredFontNames() else "Helvetica-Oblique"

INK, GREY, LINE, SHADE = colors.HexColor("#1B2A41"), colors.HexColor("#5B6B82"), colors.HexColor("#9AA5B4"), colors.HexColor("#EEF1F5")
ST = {
    "h1": ParagraphStyle("h1", fontName=FB, fontSize=13, leading=16, textColor=INK, spaceAfter=2),
    "h2": ParagraphStyle("h2", fontName=FB, fontSize=10, leading=13, textColor=colors.white),
    "body": ParagraphStyle("body", fontName=F, fontSize=8.6, leading=11.4, textColor=INK, alignment=TA_LEFT),
    "small": ParagraphStyle("small", fontName=F, fontSize=7.4, leading=9.4, textColor=GREY),
    "cell": ParagraphStyle("cell", fontName=F, fontSize=8, leading=10, textColor=INK),
    "cellb": ParagraphStyle("cellb", fontName=FB, fontSize=8, leading=10, textColor=INK),
    "hand": ParagraphStyle("hand", fontName=FI, fontSize=9, leading=11, textColor=colors.HexColor("#1F3A93")),
}
BOX, TICK, RADIO, DOT = "☐", "☒", "○", "●"


def P(text, style="cell"):
    return Paragraph(str(text), ST[style])


def checks(options: list[tuple[str, bool]], per_row: int = 4):
    cells = [P(f"<font size=10>{TICK if on else BOX}</font>&nbsp; {label}") for label, on in options]
    rows = [cells[i:i + per_row] + [""] * (per_row - len(cells[i:i + per_row])) for i in range(0, len(cells), per_row)]
    t = Table(rows, colWidths=[(170 * mm) / per_row] * per_row)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 2)]))
    return t


def radios(label: str, options: list[str], chosen: str):
    parts = "&nbsp;&nbsp;&nbsp; ".join(f"<font size=10>{DOT if o == chosen else RADIO}</font> {o}" for o in options)
    t = Table([[P(label, "cellb"), P(parts)]], colWidths=[42 * mm, 128 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    return t


def section(title):
    t = Table([[P(title, "h2")]], colWidths=[170 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), INK), ("LEFTPADDING", (0, 0), (-1, -1), 5),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return [Spacer(1, 5 * mm), t, Spacer(1, 2 * mm)]


def grid(rows, widths, header=True, label_col=False):
    data = [[c if not isinstance(c, str) else P(c, "cellb" if (header and i == 0) or (label_col and j == 0) else "cell")
             for j, c in enumerate(r)] for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), SHADE))
    if label_col:
        style.append(("BACKGROUND", (0, 0), (0, -1), SHADE))
    t.setStyle(TableStyle(style))
    return t


def letterhead(issuer: str, unit: str, title: str, doc_id: str, ref_line: str):
    left = [P(issuer, "h1"), P(unit, "small")]
    right = [P(f"<b>{doc_id}</b>", "cell"), P(ref_line, "small")]
    t = Table([[left, right]], colWidths=[120 * mm, 50 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 1.2, INK),
                           ("ALIGN", (1, 0), (1, 0), "RIGHT"), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return [t, Spacer(1, 3 * mm), P(title, "h1")]


def signature_block(rows):
    data = [["Role", "Name", "Signature", "Date"]] + [[r[0], r[1], P(r[2], "hand"), r[3]] for r in rows]
    return grid(data, [40, 45, 50, 35])


def build(path: Path, story: list, doc_id: str, meta: dict, title: str, subject: str):
    keywords = "; ".join(f"{k}={v}" for k, v in meta.items())

    def on_page(c, d):
        c.saveState()
        c.setFont(F, 7)
        c.setFillColor(GREY)
        c.drawString(20 * mm, 10 * mm, "SYNTHETIC DOCUMENT · generated for demonstration · not an official record")
        c.drawRightString(190 * mm, 10 * mm, f"{doc_id} · page {d.page}")
        c.setTitle(title)
        c.setSubject(subject)
        c.setAuthor("Trade Integrity Intelligence (synthetic data generator)")
        c.setCreator("Trade Integrity Intelligence")
        c.setKeywords(keywords)
        c.restoreState()

    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=title, author="Trade Integrity Intelligence (synthetic)")
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return path


def _names():
    names = {}
    for f in ("ref_market", "ref_brand", "ref_organization", "ref_location", "ref_cf_group"):
        df = pd.read_csv(STRUCT / f"{f}.csv")
        names.update(dict(zip(df.code, df.display_name)))
    return names


def nm(code, names):
    return f"{names[code]} ({code})" if code in names else str(code)


# ---------------------------------------------------------------------- seizure report
def seizure_report(event_key: str) -> tuple[Path, dict]:
    n = _names()
    ev = pd.read_csv(STRUCT / "syn_event.csv").set_index("event_key").loc[event_key]
    smp = pd.read_csv(STRUCT / "syn_sample.csv").query("event_key == @event_key")
    sh = pd.read_csv(STRUCT / "syn_shipment.csv").query("event_key == @event_key").iloc[0]
    legs = pd.read_csv(STRUCT / "syn_routing_leg.csv").query("shipment_id == @sh.shipment_id").sort_values("leg_seq")
    parties = pd.read_csv(STRUCT / "syn_party.csv").query("shipment_id == @sh.shipment_id")
    num = ev.event_ref.split("-")[1]
    doc_id = f"DOC-SR-{num}"
    date = pd.Timestamp(ev.event_date)
    qty = int(ev.quantity)
    brand = smp.brand.iloc[0]
    meta = {"doc_id": doc_id, "doc_type": "Seizure report", "event_key": event_key, "shipment_id": sh.shipment_id,
            "sample_keys": ",".join(smp.sample_key), "cf_group": ev.cf_group, "case_id": "CASE-01",
            "country": ev.country, "record_origin": "synthetic"}
    party = {r.organization_role: r.organization for r in parties.itertuples()}

    s = letterhead("Kestland Revenue and Customs Authority", "Port Enforcement Unit · Kesh Harbor Container Terminal",
                   "Seizure Report: Suspected Counterfeit Tobacco Products", doc_id,
                   f"Case file ref. KH/{date.year}/{num}<br/>Version 1.0 · Restricted")
    s += [Spacer(1, 2 * mm), P("Linked records (for analysis systems)", "cellb"),
          grid([["Record", "Reference"],
                ["Enforcement event", f"{event_key} ({ev.event_ref})"], ["Shipment profile", sh.shipment_id],
                ["Samples", ", ".join(smp.sample_key)], ["Counterfeit Group (provisional)", nm(ev.cf_group, n)],
                ["Related case", "CASE-01"]], [60, 110])]

    s += section("1. Event details")
    s += [grid([["Date of seizure", date.strftime("%d %B %Y"), "Time", "14:20"],
                ["Place", nm(ev.location, n), "Country", nm(ev.country, n)],
                ["Unit", "Port Enforcement Unit, Team B", "Operation", f"OP-KH-{date.year}-{int(num) % 97:02d}"]],
               [32, 63, 25, 50], header=False, label_col=True), Spacer(1, 2 * mm),
          radios("Selection basis", ["Routine", "Risk-profiled", "Intelligence-led", "Random"], "Risk-profiled"),
          P("Detection method", "cellb"),
          checks([("X-ray scan", True), ("Physical examination", True), ("Detector dog", False), ("Document check", True)])]

    s += section("2. Conveyance and transport documents")
    s += [radios("Transport mode", ["Sea", "Air", "Road", "Rail", "Postal"], "Sea"),
          grid([["Container type", sh.equipment_type, "Bill of lading", sh.document_ref],
                ["Declared goods", "Household plastics (HS 3924)", "Gross weight", f"{int(sh.gross_weight_kg):,} kg"],
                ["Information source", sh.info_source, "Seal intact", "Yes, seal no. KH-55102"]],
               [32, 63, 25, 50], header=False, label_col=True)]

    s += section("3. Routing")
    s += [grid([["Leg", "Routing point", "Location", "Country"]] +
               [[str(r.leg_seq), r.routing_type, nm(r.location, n), nm(r.country, n)] for r in legs.itertuples()] +
               [[str(len(legs) + 1), "Onward road leg (CMR)", "Kesh Harbor to inland address", nm(ev.country, n)]],
               [12, 40, 63, 55])]

    s += [PageBreak()]
    s += section("4. Goods seized")
    s += [grid([["Line", "Brand", "Variant", "Category", "Quantity (sticks)", "Tax stamp"],
                ["1", nm(brand, n), smp.brand_variant.iloc[0], "Cigarettes", f"{qty:,}", "Present, suspect"]],
               [12, 45, 25, 28, 32, 28]), Spacer(1, 2 * mm),
          P("Suspected status of goods", "cellb"),
          checks([("Counterfeit", True), ("Genuine, diverted", False), ("Illicit white", False), ("Undetermined", False)]),
          radios("Packaging condition", ["Master cases sealed", "Opened", "Repacked"], "Master cases sealed"),
          Spacer(1, 2 * mm), P("Samples taken", "cellb"),
          grid([["Sample reference", "Quantity", "Sent to", "Date sent"]] +
               [[r.sample_key, "2 packs (40 sticks)", "Forensic laboratory, Brand Protection", (date + pd.Timedelta(days=2)).strftime("%d %b %Y")]
                for r in smp.itertuples()], [40, 35, 60, 35])]

    s += section("5. Persons and organisations")
    s += [grid([["Role", "Name", "Code", "Source"],
                ["Carrier", n.get(party["Carrier"], party["Carrier"]), party["Carrier"], "Bill of lading"],
                ["Consignee (sea)", n.get(party["Consignee"], party["Consignee"]), party["Consignee"], "Bill of lading"],
                ["Consignor (shipper)", n.get(party["Consignor (Shipper)"], ""), party["Consignor (Shipper)"], "Bill of lading"],
                ["Consignee (road)", "<b>Tallow Bay Traders</b>", "not on file", "Road consignment note (CMR)"],
                ["Driver, onward leg", "Kaspar Venn", "PER-001", "Officer interview"]], [35, 55, 35, 45]),
          Spacer(1, 2 * mm),
          P("Note: Tallow Bay Traders is registered at the same business-park address as the sea consignee, "
            "Brightharbor Freight. Registry details have been requested.", "small")]

    s += section("6. Officer's account")
    s += [P(f"On {date.strftime('%d %B %Y')} container {sh.equipment_type} under bill of lading {sh.document_ref} was "
            "selected by the risk profile for the route Q-Terminal (Free Zone Q) via Port Ansel. The X-ray image showed "
            "uniform dense cartons behind a front layer of plastic goods. Physical examination found "
            f"{qty // 10000} master cases of {n.get(brand, brand)} cigarettes. Pack print quality, the tax-stamp hologram "
            "and the carton glue pattern did not match genuine product.", "body"), Spacer(1, 2 * mm),
          P("The onward truck was waiting at the terminal gate. The driver, Kaspar Venn, stated that he works for "
            f"{n.get(party['Carrier'], 'the carrier')} and was instructed to deliver to Tallow Bay Traders. He could "
            "not name the final recipient after Tallow Bay Traders.", "body")]

    s += [PageBreak()]
    s += section("7. Follow-up")
    s += [P("Actions taken or requested", "cellb"),
          checks([("Samples to forensic laboratory", True), ("Brand owner notified", True), ("Criminal referral", False),
                  ("Company registry request", True), ("Vehicle details recorded", True), ("Media release", False)], per_row=3),
          Spacer(1, 2 * mm),
          radios("Risk assessment", ["Low", "Medium", "High"], "High"),
          radios("Repeat pattern?", ["First occurrence", "Seen before", "Unknown"], "Seen before"),
          Spacer(1, 2 * mm), P("Open questions", "cellb"),
          grid([["#", "Question", "Owner", "Due"],
                ["1", "Who receives goods after Tallow Bay Traders?", "Investigations", (date + pd.Timedelta(days=14)).strftime("%d %b %Y")],
                ["2", "Do the samples match an existing Counterfeit Group?", "Forensics", (date + pd.Timedelta(days=10)).strftime("%d %b %Y")],
                ["3", "Other shipments by the same carrier on this route?", "Risk targeting", (date + pd.Timedelta(days=7)).strftime("%d %b %Y")]],
               [8, 92, 35, 35])]

    s += section("8. Attachments")
    s += [checks([("Photographs (14)", True), ("X-ray image", True), ("Bill of lading copy", True), ("CMR copy", True),
                  ("Interview notes", True), ("Seal record", False)], per_row=3)]
    s += section("9. Sign-off")
    s += [KeepTogether([signature_block([
        ("Reporting officer", "Insp. Mara Delcourt", "M. Delcourt", date.strftime("%d %b %Y")),
        ("Reviewing supervisor", "Snr Insp. Hal Okafor", "H. Okafor", (date + pd.Timedelta(days=1)).strftime("%d %b %Y"))]),
        Spacer(1, 3 * mm),
        P("Distribution: Port Enforcement Unit file; Brand Protection liaison; Risk Targeting Centre.", "small")])]

    path = build(OUT / f"{doc_id}.pdf", s, doc_id, meta, f"Seizure report {doc_id}",
                 f"Seizure of suspected counterfeit cigarettes, {nm(ev.location, n)}")
    return path, meta


# ---------------------------------------------------------------- transit seizure (hub)
def transit_seizure_report(event_key: str) -> tuple[Path, dict]:
    n = _names()
    ev = pd.read_csv(STRUCT / "syn_event.csv").set_index("event_key").loc[event_key]
    smp = pd.read_csv(STRUCT / "syn_sample.csv").query("event_key == @event_key")
    sh = pd.read_csv(STRUCT / "syn_shipment.csv").query("event_key == @event_key").iloc[0]
    legs = pd.read_csv(STRUCT / "syn_routing_leg.csv").query("shipment_id == @sh.shipment_id").sort_values("leg_seq")
    parties = {r.organization_role: r.organization for r in
               pd.read_csv(STRUCT / "syn_party.csv").query("shipment_id == @sh.shipment_id").itertuples()}
    num = ev.event_ref.split("-")[1]
    doc_id, date, qty, brand = f"DOC-SR-{num}", pd.Timestamp(ev.event_date), int(ev.quantity), smp.brand.iloc[0]
    dest = legs.iloc[-1]
    meta = {"doc_id": doc_id, "doc_type": "Seizure report", "event_key": event_key, "shipment_id": sh.shipment_id,
            "sample_keys": ",".join(smp.sample_key), "cf_group": ev.cf_group, "case_id": "",
            "country": ev.country, "record_origin": "synthetic"}
    s = letterhead("Veloria Customs Directorate", "Maritime Control Division · Port Ansel Transshipment Hub",
                   "Seizure Report: Goods in Transit", doc_id, f"Hub file ref. PA/{date.year}/{num}<br/>Version 1.0 · Restricted")
    s += [Spacer(1, 2 * mm), P("Linked records (for analysis systems)", "cellb"),
          grid([["Record", "Reference"], ["Enforcement event", f"{event_key} ({ev.event_ref})"],
                ["Shipment profile", sh.shipment_id], ["Samples", ", ".join(smp.sample_key)],
                ["Counterfeit Group (provisional)", nm(ev.cf_group, n)]], [60, 110])]
    s += section("1. Event details")
    s += [grid([["Date of seizure", date.strftime("%d %B %Y"), "Time", "09:05"],
                ["Place", nm(ev.location, n), "Country", nm(ev.country, n)],
                ["Customs status", "In transit (transshipment)", "Destination", nm(dest.country, n)]],
               [32, 63, 25, 50], header=False, label_col=True), Spacer(1, 2 * mm),
          radios("Selection basis", ["Routine", "Risk-profiled", "Intelligence-led", "Random"], "Intelligence-led"),
          P("Detection method", "cellb"),
          checks([("X-ray scan", True), ("Physical examination", True), ("Detector dog", True), ("Document check", True)])]
    s += section("2. Conveyance, route and parties")
    s += [radios("Transport mode", ["Sea", "Air", "Road", "Rail", "Postal"], "Sea"),
          grid([["Leg", "Routing point", "Location", "Country"]] +
               [[str(r.leg_seq), r.routing_type, nm(r.location, n), nm(r.country, n)] for r in legs.itertuples()],
               [12, 40, 63, 55]), Spacer(1, 2 * mm),
          grid([["Role", "Organisation", "Code"]] +
               [[k, n.get(v, v), v] for k, v in parties.items()], [45, 75, 50])]
    s += [PageBreak()]
    s += section("3. Goods seized")
    s += [grid([["Line", "Brand", "Category", "Quantity (sticks)", "Container", "Bill of lading"],
                ["1", nm(brand, n), "Cigarettes", f"{qty:,}", sh.equipment_type, sh.document_ref]],
               [12, 45, 28, 30, 25, 30]), Spacer(1, 2 * mm),
          P("Suspected status of goods", "cellb"),
          checks([("Counterfeit", True), ("Genuine, diverted", False), ("Illicit white", False), ("Undetermined", False)]),
          Spacer(1, 2 * mm), P("Samples taken", "cellb"),
          grid([["Sample reference", "Quantity", "Sent to"]] +
               [[r.sample_key, "2 packs", "Forensic laboratory, Brand Protection"] for r in smp.itertuples()], [45, 45, 80])]
    s += section("4. Officer's account")
    s += [P(f"The container was flagged by a partner-agency alert while in transshipment at Port Ansel. It was bound for "
            f"{n.get(dest.country, dest.country)} and was not declared for entry into Veloria. Examination found "
            f"{qty:,} sticks of {n.get(brand, brand)} with print and tax-stamp defects. Goods in transit are rarely sold "
            "in the hub market itself, so market surveys here may show little of this product.", "body")]
    s += section("5. Follow-up and sign-off")
    s += [checks([("Samples to forensic laboratory", True), ("Destination customs notified", True),
                  ("Brand owner notified", True), ("Criminal referral", False)], per_row=2), Spacer(1, 2 * mm),
          radios("Risk assessment", ["Low", "Medium", "High"], "High"), Spacer(1, 2 * mm),
          signature_block([("Examining officer", "Off. Rhea Santos", "R. Santos", date.strftime("%d %b %Y")),
                           ("Shift supervisor", "Lt. Ivo Brandt", "I. Brandt", date.strftime("%d %b %Y"))])]
    path = build(OUT / f"{doc_id}.pdf", s, doc_id, meta, f"Seizure report {doc_id}",
                 f"Transit seizure of suspected counterfeit cigarettes, {nm(ev.location, n)}")
    return path, meta


# ---------------------------------------------------------------- forensic report
def forensic_report(cf_group: str, seizure_event: str) -> tuple[Path, dict]:
    n = _names()
    client = pd.read_csv(ROOT / "data" / "client_extract" / "cleansed" / "efr_sample.csv")
    syn = pd.read_csv(STRUCT / "syn_sample.csv")
    cs, ss = client[client.cf_group == cf_group], syn[syn.cf_group == cf_group]
    origin = cs.cf_origin_country.dropna().iloc[0]
    examined = ss[ss.event_key == seizure_event]
    doc_id = f"DOC-FR-{cf_group.replace('Group_', 'G')}"
    date = pd.Timestamp(pd.read_csv(STRUCT / "syn_event.csv").set_index("event_key").event_date[seizure_event]) + pd.Timedelta(days=9)
    meta = {"doc_id": doc_id, "doc_type": "Forensic examination report", "event_key": seizure_event, "shipment_id": "",
            "sample_keys": ",".join(examined.sample_key), "cf_group": cf_group, "case_id": "CASE-01",
            "country": origin, "record_origin": "synthetic"}
    s = letterhead("Brand Protection Forensic Laboratory", "Product Authentication Section (fictional laboratory)",
                   f"Forensic Examination Report: Counterfeit Group {cf_group}", doc_id,
                   f"Lab request ref. LAB/{date.year}/{cf_group[-3:]}-{seizure_event[-3:]}<br/>Version 1.0 · Restricted")
    s += [Spacer(1, 2 * mm), P("Linked records (for analysis systems)", "cellb"),
          grid([["Record", "Reference"], ["Counterfeit Group", nm(cf_group, n)],
                ["Samples examined", ", ".join(examined.sample_key)], ["Originating seizure", seizure_event],
                ["Earlier group samples (client extract)", ", ".join(cs.sample_key.head(4)) + (" and others" if len(cs) > 4 else "")],
                ["Related case", "CASE-01"]], [60, 110])]
    s += section("1. Group profile")
    s += [grid([["Group code", nm(cf_group, n), "Main group", str(cs.cf_main_group.dropna().iloc[0]) if cs.cf_main_group.notna().any() else "n/a"],
                ["Suspected origin", nm(origin, n), "Status", "Active"],
                ["Brands imitated", ", ".join(nm(b, n) for b in pd.concat([cs.brand, ss.brand]).dropna().unique()[:3]), "Validity", "Confirmed"]],
               [32, 63, 25, 50], header=False, label_col=True), Spacer(1, 2 * mm),
          radios("Production type", ["Machine made", "Semi-machine made", "Hand made", "Repacking"], "Machine made"),
          P("Note: the client extract records the production type of this group as 'Unknown'. This examination "
            "indicates machine production; the record should be reviewed.", "small")]
    s += section("2. Characteristics examined")
    s += [grid([["Feature", "Genuine reference", "Examined samples", "Match to group"],
                ["Tipping paper", "Laser perforation, 2 rows", "Mechanical perforation, 1 row", P(f"{TICK} Yes")],
                ["Tax stamp hologram", "Kinetic effect present", "Flat print, no kinetic effect", P(f"{TICK} Yes")],
                ["Carton glue pattern", "Two vertical lines", "Three dots", P(f"{TICK} Yes")],
                ["Filter density", "Within specification", "8% below specification", P(f"{TICK} Yes")],
                ["Pack print", "Offset, sharp", "Slight colour shift on logo", P(f"{BOX} Inconclusive")]],
               [38, 42, 52, 38])]
    s += [PageBreak()]
    s += section("3. Conclusion")
    s += [checks([("Counterfeit", True), ("Genuine", False), ("Tampered", False), ("Inconclusive", False)]),
          radios("Confidence", ["Low", "Medium", "High"], "High"),
          P(f"The samples share four of five defining characteristics with {cf_group}. Group samples were previously "
            f"recorded in {cs.event_key.nunique()} events in the client extract across "
            f"{client[client.cf_group == cf_group].sample_key.nunique()} samples, which suggests one production source supplying "
            "several markets.", "body"), Spacer(1, 2 * mm),
          P("Limitation: membership of a Counterfeit Group links products to a common production source. It does not by "
            "itself show that two seizures were shipped by the same people.", "small")]
    s += section("4. Sign-off")
    s += [signature_block([("Examiner", "Dr. Ines Varga", "I. Varga", date.strftime("%d %b %Y")),
                           ("Peer reviewer", "Dr. Paul Mensah", "P. Mensah", (date + pd.Timedelta(days=1)).strftime("%d %b %Y"))])]
    path = build(OUT / f"{doc_id}.pdf", s, doc_id, meta, f"Forensic report {doc_id}", f"Forensic examination of {cf_group}")
    return path, meta


# ---------------------------------------------------------------- bill of lading + CMR
def transport_documents(shipment_id: str) -> tuple[Path, dict]:
    n = _names()
    sh = pd.read_csv(STRUCT / "syn_shipment.csv").set_index("shipment_id").loc[shipment_id]
    legs = pd.read_csv(STRUCT / "syn_routing_leg.csv").query("shipment_id == @shipment_id").sort_values("leg_seq")
    parties = {r.organization_role: r.organization for r in
               pd.read_csv(STRUCT / "syn_party.csv").query("shipment_id == @shipment_id").itertuples()}
    date = pd.Timestamp(sh.event_date) - pd.Timedelta(days=21)
    doc_id = f"DOC-TD-{shipment_id.split('-')[-1]}"
    meta = {"doc_id": doc_id, "doc_type": "Transport documents (bill of lading and CMR)", "event_key": sh.event_key,
            "shipment_id": shipment_id, "sample_keys": "", "cf_group": "", "case_id": "CASE-01",
            "country": sh.country, "record_origin": "synthetic"}
    load, tran, dis = legs.iloc[0], legs.iloc[1], legs.iloc[2]
    s = letterhead(n.get(parties["Carrier"], parties["Carrier"]), "Ocean carrier · copy obtained by customs (fictional company)",
                   "Bill of Lading (Copy, Non-negotiable)", doc_id, f"B/L no. {sh.document_ref}<br/>Issued {date.strftime('%d %b %Y')}")
    s += [Spacer(1, 2 * mm), P("Linked records (for analysis systems)", "cellb"),
          grid([["Record", "Reference"], ["Shipment profile", shipment_id], ["Enforcement event", sh.event_key]], [60, 110])]
    s += section("Parties")
    s += [grid([["Shipper", f"{n.get(parties['Consignor (Shipper)'], '')} ({parties['Consignor (Shipper)']})<br/>Unit 7, Free Zone Q Logistics Park"],
                ["Consignee", f"{n.get(parties['Consignee'], '')} ({parties['Consignee']})<br/>Business Park North, Building 4, Kesh Harbor"],
                ["Notify party", "Same as consignee"],
                ["Carrier", f"{n.get(parties['Carrier'], '')} ({parties['Carrier']})"]], [40, 130], header=False, label_col=True)]
    s += section("Voyage")
    s += [grid([["Port of loading", nm(load.location, n), "Port of transshipment", nm(tran.location, n)],
                ["Port of discharge", nm(dis.location, n), "Vessel / voyage", "MV Corran Star / 214E"]],
               [35, 50, 35, 50], header=False, label_col=True), Spacer(1, 2 * mm),
          radios("Freight", ["Prepaid", "Collect"], "Prepaid"), radios("Service", ["FCL/FCL", "LCL/LCL", "FCL/LCL"], "FCL/FCL")]
    s += section("Description of goods (as declared by shipper)")
    s += [grid([["Container", "Seal", "Packages", "Description", "Gross weight"],
                [sh.equipment_type, "KH-55102", "45 cartons", "Household plastics (HS 3924)", f"{int(sh.gross_weight_kg):,} kg"]],
               [25, 25, 25, 60, 35]),
          P("Shipper's load, stow and count. Carrier not responsible for contents.", "small")]
    s += [PageBreak()]
    s += letterhead("Road Consignment Note (CMR)", "International carriage of goods by road · copy",
                    "CMR Consignment Note", doc_id, f"CMR no. CMR-{shipment_id[-4:]}-K")
    s += section("Parties and route")
    s += [grid([["1. Sender", f"{n.get(parties['Consignee'], '')}, Business Park North, Building 4, Kesh Harbor"],
                ["2. Consignee", "<b>Tallow Bay Traders</b>, Business Park North, Building 4, Kesh Harbor"],
                ["3. Place of delivery", "Inland warehouse, address to be advised"],
                ["4. Place of taking over", f"{nm(dis.location, n)}, container terminal gate"],
                ["16. Carrier / driver", f"{n.get(parties['Carrier'], '')}; driver Kaspar Venn"]], [45, 125], header=False, label_col=True),
          P("Note for analysts: the road consignee shares the sea consignee's address.", "small")]
    s += section("Goods")
    s += [grid([["Marks", "Packages", "Nature of goods", "Gross weight"],
                ["KH-55102", "45", "Household plastics", f"{int(sh.gross_weight_kg):,} kg"]], [35, 30, 70, 35])]
    s += section("Instructions and signatures")
    s += [checks([("Dangerous goods", False), ("Cash on delivery", False), ("Sender's instructions attached", True),
                  ("Reservations by carrier", False)], per_row=2), Spacer(1, 2 * mm),
          signature_block([("Sender", "for Brightharbor Freight", "J. Teller", pd.Timestamp(sh.event_date).strftime("%d %b %Y")),
                           ("Carrier", "Kaspar Venn", "K. Venn", pd.Timestamp(sh.event_date).strftime("%d %b %Y"))])]
    path = build(OUT / f"{doc_id}.pdf", s, doc_id, meta, f"Transport documents {doc_id}", f"Bill of lading and CMR for {shipment_id}")
    return path, meta


# ---------------------------------------------------------------- CIP case note (simulated)
def case_note(case_id: str) -> tuple[Path, dict]:
    n = _names()
    cases = pd.read_csv(STRUCT / "cip_case.csv").set_index("case_id")
    ent = pd.read_csv(STRUCT / "cip_entity.csv").query("case_id == @case_id")
    rel = pd.read_csv(STRUCT / "cip_relationship.csv").query("case_id == @case_id")
    en = dict(zip(ent.entity_id, ent.entity_name))
    doc_id = f"DOC-CN-{case_id.replace('-', '')}"
    meta = {"doc_id": doc_id, "doc_type": "Case note (simulated case platform)", "event_key": "", "shipment_id": "",
            "sample_keys": "", "cf_group": "Group_001", "case_id": case_id, "country": "Country_051",
            "record_origin": "simulated (CIP)"}
    s = letterhead("Case Intelligence Platform (simulated)", "Brand Protection team · case development",
                   f"Case Note: {case_id}, {cases.case_title[case_id]}", doc_id, "Note 3 of 3<br/>Sensitivity: High")
    s += [Spacer(1, 2 * mm), P("Linked records (for analysis systems)", "cellb"),
          grid([["Record", "Reference"], ["Case", case_id], ["Entities", ", ".join(ent.entity_id)],
                ["Relationships", ", ".join(rel.relationship_id)], ["Counterfeit Group", nm("Group_001", n)]], [60, 110])]
    s += section("1. Summary")
    s += [P("An informant, whose reliability has not yet been graded, reports that Nordline Logistics Limited regularly "
            "moves containers for Tallow Bay Traders from Free Zone Q to Kestland through Port Ansel. This has not been "
            "seen in shipping documents. K. Venn is believed to be a Nordline employee who drives the final road leg. "
            "The informant also claims that Tallow Bay Traders supplies Selmar Distribution, a wholesaler in Kestland; "
            "there is no supporting record for this link.", "body"), Spacer(1, 2 * mm),
          radios("Source reliability", ["A Reliable", "B Usually", "C Fairly", "F Not graded"], "F Not graded"),
          radios("Information credibility", ["1 Confirmed", "2 Probable", "3 Possible", "6 Unknown"], "3 Possible")]
    s += section("2. Entities of interest")
    s += [grid([["ID", "Name", "Type", "Status"]] + [[r.entity_id, r.entity_name, r.entity_type, r.status]
                                                     for r in ent.itertuples()], [28, 72, 35, 35])]
    s += [PageBreak()]
    s += section("3. Relationships and evidence")
    s += [grid([["ID", "Relationship", "Evidence", "Confidence"]] +
               [[r.relationship_id, f"{en.get(r.entity_a_id, r.entity_a_id)} <i>{r.relationship_type.replace('_', ' ')}</i> {en.get(r.entity_b_id, r.entity_b_id)}",
                 r.evidence_ref if isinstance(r.evidence_ref, str) else "<b>None recorded</b>", r.confidence] for r in rel.itertuples()],
               [22, 78, 45, 25])]
    s += section("4. Next steps")
    s += [checks([("Check carrier records on routes into Kestland", True), ("Registry data: Tallow Bay Traders", True),
                  ("Registry data: Selmar Distribution", True), ("Survey presence of Group_001 near Selmar", False)], per_row=2),
          Spacer(1, 2 * mm), radios("Case priority", ["Low", "Medium", "High"], "High"), Spacer(1, 2 * mm),
          signature_block([("Case analyst", "A. Rowe", "A. Rowe", "14 Nov 2032"), ("Case lead", "S. Iyer", "S. Iyer", "15 Nov 2032")])]
    path = build(OUT / f"{doc_id}.pdf", s, doc_id, meta, f"Case note {doc_id}", f"Case development note for {case_id} (simulated)")
    return path, meta


# ---------------------------------------------------------------- test purchase
def test_purchase_report(event_key: str) -> tuple[Path, dict]:
    n = _names()
    ev = pd.read_csv(STRUCT / "syn_event.csv").set_index("event_key").loc[event_key]
    smp = pd.read_csv(STRUCT / "syn_sample.csv").query("event_key == @event_key")
    date, num = pd.Timestamp(ev.event_date), ev.event_ref.split("-")[1]
    doc_id = f"DOC-TP-{num}"
    meta = {"doc_id": doc_id, "doc_type": "Test purchase report", "event_key": event_key, "shipment_id": "",
            "sample_keys": ",".join(smp.sample_key), "cf_group": ev.cf_group, "case_id": "CASE-02",
            "country": ev.country, "record_origin": "synthetic"}
    s = letterhead("Marovia Market Monitoring Services", "Field investigations · contracted by the brand owner (fictional company)",
                   "Test Purchase Report", doc_id, f"Assignment TP/{date.year}/{num}<br/>Version 1.0")
    s += [Spacer(1, 2 * mm), P("Linked records (for analysis systems)", "cellb"),
          grid([["Record", "Reference"], ["Enforcement event", f"{event_key} ({ev.event_ref})"],
                ["Samples", ", ".join(smp.sample_key)], ["Counterfeit Group (provisional)", nm(ev.cf_group, n)],
                ["Related case", "CASE-02"]], [60, 110])]
    s += section("1. Purchase")
    s += [grid([["Date", date.strftime("%d %B %Y"), "Market", nm(ev.country, n)],
                ["Outlet type", "Street kiosk", "District", "Old Market, North quarter"],
                ["Price paid", "2.10 per pack (legal retail 4.60)", "Payment", "Cash"]], [30, 60, 25, 55], header=False, label_col=True),
          Spacer(1, 2 * mm), radios("Outlet type", ["Supermarket", "Kiosk", "Street vendor", "Online"], "Kiosk"),
          P("Observed at outlet", "cellb"),
          checks([("No tax stamp", False), ("Foreign tax stamp", True), ("Price well below legal", True),
                  ("Sold by single stick", True), ("Other brands suspicious", True), ("Seller refused receipt", True)], per_row=3)]
    s += section("2. Items purchased")
    s += [grid([["Sample", "Brand", "Packs", "Initial assessment"]] +
               [[r.sample_key, nm(r.brand, n), "2", "Suspected counterfeit"] for r in smp.itertuples()], [40, 60, 20, 50])]
    s += [PageBreak()]
    s += section("3. Investigator's observations")
    s += [P("Three of the five kiosks visited in the district offered the same brand well below the legal price. Vendors "
            "said supply is regular and arrives by van twice a week. No enforcement activity was reported by vendors in "
            "the last year.", "body"), Spacer(1, 2 * mm),
          radios("Availability in district", ["Rare", "Occasional", "Widespread"], "Widespread"),
          radios("Recommend enforcement referral", ["Yes", "No", "Undecided"], "Yes")]
    s += section("4. Sign-off")
    s += [signature_block([("Field investigator", "T. Nouri", "T. Nouri", date.strftime("%d %b %Y")),
                           ("Team lead", "B. Achterberg", "B. Achterberg", (date + pd.Timedelta(days=2)).strftime("%d %b %Y"))])]
    path = build(OUT / f"{doc_id}.pdf", s, doc_id, meta, f"Test purchase report {doc_id}", f"Test purchase in {nm(ev.country, n)}")
    return path, meta


# ---------------------------------------------------------------- survey wave summary
def survey_summary(market: str, wave_id: str) -> tuple[Path, dict]:
    n = _names()
    mps = pd.read_csv(STRUCT / "mps_pack.csv")
    w = mps[(mps.market == market) & (mps.wave_id == wave_id)]
    prev_id = f"{wave_id[:3]}-{int(wave_id[4:8]) - 1}-{wave_id[-2:]}"
    pw = mps[(mps.market == market) & (mps.wave_id == prev_id)]
    doc_id = f"DOC-MS-{wave_id}"
    meta = {"doc_id": doc_id, "doc_type": "Market Pack Survey wave summary", "event_key": "", "shipment_id": "",
            "sample_keys": "", "cf_group": "Group_001", "case_id": "", "country": market, "survey_wave": wave_id,
            "record_origin": "synthetic"}

    def pct(df, cond):
        return f"{cond(df).mean():.1%}" if len(df) else "n/a"

    cf = lambda d: d.genuine_vs_counterfeit == "Counterfeit"      # noqa: E731
    nd = lambda d: d.domestic_flag == "Non-domestic"              # noqa: E731
    iw = lambda d: d.trademark_owner == "Unknown"                 # noqa: E731
    s = letterhead("Northgate Field Research", "Market Pack Survey programme · contracted research agency (fictional company)",
                   f"Survey Wave Summary: {nm(market, n)}, wave {wave_id}", doc_id, f"Fieldwork {pd.Timestamp(w.wave_date.iloc[0]).strftime('%b %Y')}")
    s += [Spacer(1, 2 * mm), P("Linked records (for analysis systems)", "cellb"),
          grid([["Record", "Reference"], ["Survey wave", wave_id], ["Market", nm(market, n)],
                ["Packs in this wave", f"{len(w):,} (pack_id {w.pack_id.min()} to {w.pack_id.max()})"]], [60, 110])]
    s += section("1. Fieldwork")
    s += [grid([["Packs collected", f"{len(w):,}", "Collection method", "Empty packs from public waste bins"],
                ["Cities covered", "6", "Previous comparable wave", prev_id]], [35, 45, 40, 50], header=False, label_col=True),
          Spacer(1, 2 * mm), P("Quality checks", "cellb"),
          checks([("Sample size target met", len(w) >= 300), ("Geographic quota met", True), ("Duplicate packs removed", True),
                  ("Forensic sub-sample taken", True)], per_row=2)]
    s += section("2. Headline indicators")
    s += [grid([["Indicator", wave_id, prev_id, "Note"],
                ["Counterfeit share", pct(w, cf), pct(pw, cf), "Proposed definition"],
                ["Non-domestic share", pct(w, nd), pct(pw, nd), "Origin differs from market"],
                ["Illicit-white share", pct(w, iw), pct(pw, iw), "No legitimate owner"],
                ["Counterfeit share, Brand_008", pct(w[w.brand == "Brand_008"], cf), pct(pw[pw.brand == "Brand_008"], cf), "Regent Blue"]],
               [50, 30, 30, 60])]
    s += [PageBreak()]
    s += section("3. Counterfeit packs by Counterfeit Group")
    g = w[cf(w)].cf_group.fillna("Not assigned").value_counts()
    s += [grid([["Counterfeit Group", "Packs", "Share of counterfeit"]] +
               [[nm(k, n), str(v), f"{v / max(1, g.sum()):.0%}"] for k, v in g.items()], [70, 40, 60])]
    s += section("4. Analyst assessment")
    s += [P(f"Counterfeit {n.get('Brand_008')} continues to rise and is dominated by {nm('Group_001', n)}. The agency "
            "recommends comparing with recent seizure activity before the next wave.", "body"), Spacer(1, 2 * mm),
          radios("Trend versus previous year", ["Down", "Stable", "Up"], "Up"),
          signature_block([("Survey manager", "L. Fontaine", "L. Fontaine", "02 Dec 2032"),
                           ("Quality reviewer", "K. Brandvold", "K. Brandvold", "03 Dec 2032")])]
    path = build(OUT / f"{doc_id}.pdf", s, doc_id, meta, f"Survey wave summary {doc_id}", f"Market Pack Survey {wave_id}")
    return path, meta


# ---------------------------------------------------------------- generate all + register
def generate_all() -> pd.DataFrame:
    import hashlib
    import json
    from pypdf import PdfReader
    a = json.loads((STRUCT / "scenario_anchors.json").read_text())
    for old in OUT.glob("*.pdf"):
        old.unlink()
    jobs = [seizure_report(a["seizure_report_event"]), transit_seizure_report("SY:EV-00182"),
            forensic_report("Group_001", a["seizure_report_event"]), transport_documents("SY-SH-0016"),
            case_note("CASE-01"), test_purchase_report("SY:EV-00187"), survey_summary("Country_051", "051-2032-W2")]
    rows = []
    for path, meta in jobs:
        r = PdfReader(str(path))
        rows.append({**{k: meta.get(k, "") for k in ("doc_id", "doc_type", "event_key", "shipment_id", "sample_keys",
                                                      "cf_group", "case_id", "country", "survey_wave")},
                     "file_name": path.name, "pages": len(r.pages), "title": r.metadata.title,
                     "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "record_origin": meta["record_origin"]})
    reg = pd.DataFrame(rows)
    reg.to_csv(OUT / "document_register.csv", index=False)
    return reg


if __name__ == "__main__":
    print(generate_all().to_string())
