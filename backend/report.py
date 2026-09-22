import os
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage, PageBreak
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch

def badge_color(s):
    return {"PASS": colors.green, "FAIL": colors.red}.get(s, colors.orange)

def build_pdf(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    doc = SimpleDocTemplate(path, pagesize=A4, topMargin=36, bottomMargin=36)
    st = getSampleStyleSheet()
    els = []
    els.append(Paragraph("<b>MetriSure — Packaged Commodity Inspection Report</b>", st["Title"]))
    els.append(Paragraph(f"Inspection {data.get('id')} | Officer: {data.get('officer')} | {data.get('created_at')} | Verdict: <b>{data.get('verdict')}</b>", st["Normal"]))
    els.append(Spacer(1, 12))
    els.append(Paragraph(f"<b>Product:</b> {data.get('product_name')} &nbsp; <b>Evidence Coverage:</b> {data.get('coverage')} &nbsp; <b>Next action:</b> {data.get('next_action')}", st["Normal"]))
    els.append(Spacer(1, 12))
    els.append(Paragraph("<b>Extracted declarations</b>", st["Heading2"]))
    rows = [["Field", "Value"]] + [[k, str(v)[:90]] for k, v in (data.get("fields") or {}).items() if not k.startswith("_")]
    t = Table(rows, colWidths=[2*inch, 4.5*inch])
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#1e3a5f")),("TEXTCOLOR",(0,0),(-1,0),colors.white),
                           ("GRID",(0,0),(-1,-1),0.5,colors.grey),("FONTSIZE",(0,0),(-1,-1),9)]))
    els.append(t); els.append(Spacer(1, 12))
    els.append(Paragraph("<b>Rule findings (PASS/FAIL/REVIEW)</b>", st["Heading2"]))
    for f in data.get("findings", []):
        els.append(Paragraph(f"<b>{f['status']}</b> — {f['reference']} ({f['rule_id']}): {f.get('name','')} | Found: {f.get('detected_value','—')} | {f.get('explanation','')}", st["Normal"]))
    els.append(Spacer(1, 12))
    # images
    for im in data.get("images", [])[:4]:
        p = im.get("path")
        if p and os.path.exists(p):
            try:
                els.append(Paragraph(f"<b>Evidence: {im.get('side')}</b>", st["Heading3"]))
                els.append(RLImage(p, width=4*inch, height=3*inch, kind="proportional"))
            except Exception: pass
    els.append(Spacer(1, 12))
    els.append(Paragraph("<b>Officer verification</b><br/>Signature: ____________________ &nbsp; Date: __________ &nbsp; Seal: __________<br/><br/>I verify the above findings against the physical package.", st["Normal"]))
    doc.build(els)
    return path
