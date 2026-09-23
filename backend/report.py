"""Inspection PDF reports: escaped text, full audit sections, unicode-safe."""
import os
from xml.sax.saxutils import escape as _esc

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, Image as RLImage)
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT, FONT_BOLD = "Helvetica", "Helvetica-Bold"


def _register_fonts():
    """Prefer Arial (covers ₹ and most Latin-ext glyphs); fall back to the
    built-in Helvetica with ₹ transliterated."""
    global FONT, FONT_BOLD
    try:
        pdfmetrics.registerFont(TTFont("MSArial", r"C:\Windows\Fonts\arial.ttf"))
        pdfmetrics.registerFont(TTFont("MSArial-B", r"C:\Windows\Fonts\arialbd.ttf"))
        FONT, FONT_BOLD = "MSArial", "MSArial-B"
    except Exception as e:
        print("PDF font fallback to Helvetica:", e)
        FONT, FONT_BOLD = "Helvetica", "Helvetica-Bold"


_register_fonts()
USE_TTF = FONT.startswith("MS")


def clean(text, limit=500):
    """Escape arbitrary user/OCR text for ReportLab Paragraphs; bound length
    so long/unusual text cannot break layout; keep unicode safe."""
    s = str(text if text is not None else "")
    if not USE_TTF:
        s = s.replace("₹", "Rs.")
    s = s.replace("\x00", "")
    if len(s) > limit:
        s = s[:limit] + "…"
    return _esc(s)


def _kv_table(st, pairs, widths=(2 * inch, 4.5 * inch)):
    rows = [[Paragraph(f"<b>{clean(k, 60)}</b>", st["Normal"]),
             Paragraph(clean(v, 400), st["Normal"])] for k, v in pairs]
    t = Table([["Field", "Value"]] + rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def _src_label(rec):
    if not isinstance(rec, dict):
        return ""
    src = rec.get("source", "")
    by = rec.get("verified_by", "")
    who = f" by {by}" if by else ""
    if rec.get("verification") == "corrected":
        return f"OFFICER VERIFIED (corrected){who}"
    if rec.get("verification") == "marked_missing":
        return f"OFFICER VERIFIED missing{who}"
    if rec.get("verification") == "confirmed":
        return f"OCR, officer-confirmed{who}"
    if src == "OFFICER":
        return f"OFFICER VERIFIED{who}"
    if src == "GEMINI":
        return "GEMINI (structured from OCR text — not a legal decision)"
    if src:
        return "OCR"
    return "not captured"


def build_pdf(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    doc = SimpleDocTemplate(path, pagesize=A4, topMargin=36, bottomMargin=36,
                            title=f"MetriSure {data.get('id')}")
    st = getSampleStyleSheet()
    for s in st.byName.values():
        s.fontName = FONT
    els = []
    els.append(Paragraph("<b>MetriSure — Packaged Commodity Inspection Report</b>", st["Title"]))
    els.append(Paragraph(
        f"Inspection {clean(data.get('id'))} | Officer: {clean(data.get('officer'))} | "
        f"{clean(data.get('created_at'))} | Verdict: <b>{clean(data.get('verdict'))}</b>",
        st["Normal"]))
    els.append(Spacer(1, 12))
    els.append(Paragraph(
        f"<b>Product:</b> {clean(data.get('product_name'))} &nbsp; "
        f"<b>Evidence Coverage:</b> {clean(data.get('coverage'))} &nbsp; "
        f"<b>Next action:</b> {clean(data.get('next_action'), 300)}", st["Normal"]))
    els.append(Spacer(1, 12))

    # ---- declarations with source labels ----
    els.append(Paragraph("<b>Extracted declarations (with source)</b>", st["Heading2"]))
    fields = data.get("fields") or {}
    pairs = []
    for k, rec in fields.items():
        if str(k).startswith("_"):
            continue
        val = rec.get("value", "") if isinstance(rec, dict) else rec
        pairs.append((k, f"{val if str(val).strip() else '—'}  [{_src_label(rec)}]"))
    els.append(_kv_table(st, pairs or [("(none)", "No declarations captured")]))
    els.append(Spacer(1, 12))

    # ---- rule findings ----
    els.append(Paragraph("<b>Rule findings (PASS / FAIL / REVIEW)</b>", st["Heading2"]))
    for f in data.get("findings", []):
        ev = f.get("evidence") or []
        ev_txt = "; ".join(
            f"“{(e.get('text') or '')[:60]}” [{e.get('side', '?')}]" for e in ev[:3])
        els.append(Paragraph(
            f"<b>{clean(f.get('status'))}</b> — {clean(f.get('reference'))} "
            f"({clean(f.get('rule_id'))}): {clean(f.get('name'))} "
            f"[source: {clean(f.get('source') or 'none')}]<br/>"
            f"Found: {clean(f.get('detected_value', '—'), 300)}<br/>"
            f"{clean(f.get('explanation', ''), 400)}"
            + (f"<br/>OCR evidence: {clean(ev_txt, 300)}" if ev_txt else
               "<br/>OCR evidence: none — officer verification required"),
            st["Normal"]))
    els.append(Spacer(1, 12))

    # ---- listing cross-check ----
    els.append(Paragraph("<b>Listing cross-check</b>", st["Heading2"]))
    conflicts = data.get("listing_conflicts") or []
    if conflicts:
        for c in conflicts:
            els.append(Paragraph(
                f"⚠ {clean(c.get('field'))}: pack “{clean(c.get('package'), 120)}” vs "
                f"listing “{clean(c.get('listing'), 120)}” — "
                f"{clean(c.get('note'), 200)}", st["Normal"]))
    else:
        els.append(Paragraph("No listing conflicts recorded.", st["Normal"]))
    els.append(Spacer(1, 12))

    # ---- physical verification ----
    els.append(Paragraph("<b>Physical quantity verification</b>", st["Heading2"]))
    phys = data.get("physical") if isinstance(data.get("physical"), dict) else None
    if phys and (phys.get("declared_raw") or phys.get("actual_raw")):
        els.append(_kv_table(st, [
            ("Declared", f"{phys.get('declared_value', '—')} {phys.get('declared_unit') or ''}".strip()),
            ("Actual (measured)", f"{phys.get('actual_value', '—')} {phys.get('actual_unit') or ''}".strip()),
            ("Normalized", f"{phys.get('normalized_declared_value', '—')} vs "
                           f"{phys.get('normalized_actual_value', '—')} "
                           f"{phys.get('base_unit') or ''}".strip()),
            ("Absolute difference", str(phys.get("absolute_difference", "—"))),
            ("Percentage difference",
             f"{phys.get('percentage_difference')}%" if phys.get("percentage_difference") is not None else "—"),
            ("Outcome", f"{phys.get('status', 'REVIEW')} — {phys.get('note', '')}"),
            ("Performed by", f"{phys.get('officer', '—')} at {phys.get('checked_at', '—')}"),
        ], widths=(2 * inch, 4.5 * inch)))
    else:
        els.append(Paragraph("No physical measurement recorded.", st["Normal"]))
    els.append(Spacer(1, 12))

    # ---- officer corrections + audit ----
    els.append(Paragraph("<b>Officer corrections & audit trail</b>", st["Heading2"]))
    audit = data.get("audit") or []
    if audit:
        for a in audit:
            els.append(Paragraph(
                f"{clean(a.get('checked_at') or a.get('changed_at'))} — "
                f"<b>{clean(a.get('field_name'))}</b>: “{clean(a.get('old_value'), 120)}” → "
                f"“{clean(a.get('new_value'), 120)}” "
                f"(by {clean(a.get('changed_by') or a.get('officer'))}, source {clean(a.get('source'))})",
                st["Normal"]))
    else:
        els.append(Paragraph("No officer corrections recorded.", st["Normal"]))
    verifs = data.get("verifications") or {}
    for kind, v in verifs.items():
        els.append(Paragraph(
            f"Visual check '{clean(kind)}': "
            f"{'confirmed' if v.get('confirmed') else 'not confirmed'} by "
            f"{clean(v.get('officer'))} at {clean(v.get('checked_at'))}", st["Normal"]))
    els.append(Spacer(1, 12))

    # ---- evidence images ----
    for im in (data.get("images") or [])[:4]:
        p = im.get("path")
        if p and os.path.exists(p):
            try:
                els.append(Paragraph(f"<b>Evidence: {clean(im.get('side'))}</b>", st["Heading3"]))
                els.append(RLImage(p, width=4 * inch, height=3 * inch, kind="proportional"))
            except Exception:
                els.append(Paragraph("(image could not be embedded)", st["Normal"]))
    els.append(Spacer(1, 12))
    els.append(Paragraph(
        "<b>Officer verification</b><br/>Signature: ____________________ &nbsp; "
        "Date: __________ &nbsp; Seal: __________<br/><br/>"
        "I verify the above findings against the physical package.", st["Normal"]))
    doc.build(els)
    return path
