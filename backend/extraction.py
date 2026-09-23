"""Structured field extraction from OCR text.

Rules:
- NEVER invent missing declarations (empty string when absent).
- Deterministic regex extraction is the default path.
- Gemini (optional) is used ONLY to structure OCR text into fields, its JSON
  is strictly validated, malformed responses are rejected, and Gemini NEVER
  decides legal compliance.
- Every non-empty field records {value, source, confidence, evidence} where
  evidence is the exact OCR line/box that produced it (match-offset mapping,
  not keyword guessing). Possible sources: OCR | GEMINI | OFFICER.
"""
import os
import re
import json

FIELDS = ["product_name", "manufacturer", "manufacturer_address", "packer", "importer",
          "country_of_origin", "net_quantity", "net_quantity_unit", "mrp", "unit_sale_price",
          "manufacture_date", "best_before", "consumer_care", "phone", "email"]

CITIES = ("Kolkata|Mumbai|Delhi|New Delhi|Chennai|Bengaluru|Bangalore|Hyderabad|Ahmedabad|"
          "Pune|Jaipur|Lucknow|Kanpur|Nagpur|Indore|Surat|Kochi|Coimbatore|India")

_MRP_LABEL = r"(?:M\s*\.?\s*R\s*\.?\s*P\s*\.?|MRP|Maximum Retail Price)"
_MONEY = r"(?:Rs\.?|₹|INR)"


# ------------------------------------------------------------ corpus & spans
def build_corpus(ocr_lines):
    """Join OCR line texts (in order) into one searchable corpus while keeping
    char-offset spans per line so regex matches map back to exact lines/boxes.

    Returns (combined, line_spans) where line_spans[i] = (start, end) of the
    i-th line in `ocr_lines` order.
    """
    parts, spans = [], []
    pos = 0
    for ln in (ocr_lines or []):
        seg = f"[{ln.get('side', '')}] {(ln.get('text') or '').strip()} "
        parts.append(seg)
        start = pos + seg.index((ln.get('text') or '').strip()) if (ln.get('text') or '').strip() else pos
        end = start + len((ln.get('text') or '').strip())
        spans.append((start, end))
        pos += len(seg)
    return "".join(parts), spans


def line_for_span(line_spans, lines, start, end):
    """Return the OCR line whose span contains the match midpoint."""
    if start is None or not lines:
        return None
    mid = (start + end) / 2.0
    for i, (s, e) in enumerate(line_spans):
        if s <= mid <= e and (lines[i].get("text") or "").strip():
            return lines[i]
    return None


def locate_value(corpus, line_spans, lines, value):
    """Locate an externally produced value (e.g. from Gemini) verbatim in the
    corpus; returns the matching OCR line or None (never fuzzy-guessed)."""
    v = (value or "").strip()
    if not v or len(v) < 2:
        return None
    idx = corpus.find(v)
    if idx < 0:
        # try case-insensitive exact locate
        idx = corpus.lower().find(v.lower())
        if idx < 0:
            return None
    return line_for_span(line_spans, lines, idx, idx + len(v))


def _ev(line):
    if not line:
        return None
    return {"side": line.get("side", ""), "box": line.get("box"),
            "text": line.get("text", ""), "conf": line.get("conf")}


def _field(value, source, confidence, evidence):
    return {"value": value or "", "source": source if value else "",
            "confidence": round(float(confidence), 3) if value else 0.0,
            "evidence": evidence if value else None}


# ------------------------------------------------------------ regex path
class _Finder:
    def __init__(self, corpus):
        self.t = corpus or ""

    def span(self, pat):
        m = re.search(pat, self.t, re.I)
        if not m:
            return "", None, None
        g = m.lastindex if m.lastindex else 0
        try:
            val = (m.group(g) if g else m.group(0)).strip()
        except Exception:
            val = m.group(0).strip()
        return val, m.start(g) if g else m.start(0), m.end(g) if g else m.end(0)


def _regex_extract(corpus, line_spans, lines):
    f = _Finder(corpus)

    def done(value, s, e, fallback_conf=0.5):
        ln = line_for_span(line_spans, lines, s, e)
        conf = ln.get("conf", fallback_conf) if ln else (fallback_conf if value else 0.0)
        return _field(value, "OCR", conf, _ev(ln))

    out = {}
    email, es, ee = f.span(r"([\w.\-+]+@[\w.\-]+\.\w+)")
    out["email"] = done(email, es, ee)
    phone, ps, pe = f.span(r"((?:1800[\-\s]?\d[\d\s\-]{5,12}\d|\+?91[\-\s]?[6-9]\d{9}|\+?91[\-\s]?\d{5}[\-\s]?\d{5}|[6-9]\d{9}))")
    out["phone"] = done(phone, ps, pe)

    mrp, ms, me = f.span(_MRP_LABEL + r"\s*(?:" + _MONEY + r"|₹)?\s*([\d,]+(?:\.\d{1,2})?)")
    if not mrp:
        mrp, ms, me = f.span(r"([\d,]+\.\d{2})\s*(?:" + _MONEY + r")")  # "50.00 Rs."
    if not mrp:
        mrp, ms, me = f.span(_MONEY + r"\s*([\d,]+\.\d{2})(?!\s*per)")  # skip unit prices
    out["mrp"] = done(mrp, ms, me)

    qty, qs, qe = f.span(r"(?:Net\s*(?:Qty|Quantity|Wt|Weight)?|Weight)[:\s]*([\d.,]+\s*(?:kg|g|mg|ml|l|litre|litres|pcs|packets?|pieces?))\b")
    if not qty:
        qty, qs, qe = f.span(r"\b([\d.,]+\s*(?:kg|g|mg|ml|l))\b")
    qty_v, qty_u = "", ""
    if qty:
        m = re.match(r"([\d.,]+)\s*(.*)", qty)
        if m:
            qty_v, qty_u = m.group(1), m.group(2)
    if not qty_v:
        w, ws, we = f.span(r"Weight[:\s]*([\d.,]+)")
        if w:
            qty_v, qs, qe = w, ws, we  # unit left for officer to confirm
    out["net_quantity"] = done(qty_v, qs, qe)
    out["net_quantity_unit"] = done(qty_u, qs, qe)

    mfd, ds, de = f.span(r"(?:MFD|MFG|PKD|Manufactured|Packed|Date of (?:Mfg|Manufacture|Packing))[^\d]{0,10}(\d{1,2}[/\-.]\d{2,4}(?:[/\-.]\d{2,4})?)")
    if not mfd:
        mfd, ds, de = f.span(r"\b(\d{1,2}/\d{2}(?:/\d{2,4})?)\b")
    out["manufacture_date"] = done(mfd, ds, de)

    bb, bs, be = f.span(r"(?:Best\s*Before|Use\s*By|Expiry|Exp\.?\s*Date)[^\dA-Za-z]{0,10}([\d]+\s*(?:months?|days?|years?)|[\d/\-.]{4,10})")
    out["best_before"] = done(bb, bs, be)

    coo, cs, ce = f.span(r"Country of Origin[:\s]*([A-Za-z][A-Za-z .\-]{1,40})")
    if not coo:
        coo, cs, ce = f.span(r"Made in[:\s]*([A-Za-z][A-Za-z .\-]{1,40})")
    out["country_of_origin"] = done((coo or "").strip().rstrip(".,;"), cs, ce)

    mfr, fs, fe = f.span(r"Manufacturer[:\s]*([A-Z][A-Za-z .,&()\-]{2,80})")
    if not mfr:
        mfr, fs, fe = f.span(r"(?:Manufactured\s*(?:by|&)?|Mfd\s*(?:by|&)?|Mfg\s*(?:by)?|Mfd\s*&\s*Pkd\s*by|Packed\s*by)[:\s]*([A-Z][A-Za-z .,&()\-]{2,80})")
    out["manufacturer"] = done((mfr or "").strip().rstrip(".,;"), fs, fe)

    pkr, pks, pke = f.span(r"Packer[:\s]*([A-Z][A-Za-z .,&()\-]{2,80})")
    if not pkr:
        pkr, pks, pke = f.span(r"(?:Packed\s*(?:by|&)|Pkd\s*(?:by|&))[:\s]*([A-Z][A-Za-z .,&()\-]{2,80})")
    out["packer"] = done((pkr or "").strip().rstrip(".,;"), pks, pke)

    imp, ins_, ine = f.span(r"Importer[:\s]*([A-Z][A-Za-z .,&()\-]{2,80})")
    if not imp:
        imp, ins_, ine = f.span(r"Imported\s*by[:\s]*([A-Z][A-Za-z .,&()\-]{2,80})")
    out["importer"] = done((imp or "").strip().rstrip(".,;"), ins_, ine)

    addr, ags, age = f.span(r"((?:\d{1,4}[,\s][A-Za-z .,\-]{3,120}?(?:" + CITIES + r")[^.\n]{0,60}(?:\b\d{6}\b)?))")
    if not addr:
        addr, ags, age = f.span(r"([A-Za-z][A-Za-z .,\-]{5,120}?\b\d{6}\b)")  # address incl. PIN
    out["manufacturer_address"] = done((addr or "").strip(), ags, age)

    care, cgs, cge = f.span(r"(Customer Care[^.\n]{0,120})")
    if not care and phone:
        care, cgs, cge = "Customer Care " + phone, ps, pe
    out["consumer_care"] = done((care or "").strip(), cgs, cge)

    usp, us, ue = f.span(r"Unit Sale Price[:\s]*([^\s][^.\n]{0,60})")
    if not usp:
        usp, us, ue = f.span(r"(" + _MONEY + r"?\s*[\d.]+\s*per\s*[a-z0-9]+)")
    out["unit_sale_price"] = done((usp or "").strip().rstrip(".,;"), us, ue)

    prod, prs, pre = f.span(r"^([A-Z][A-Za-z ]{2,60}(?:Atta|Milk|Salt|Oil|Noodles?|Biscuits?|Chocolate|Soap|Rice|Sugar|Tea|Coffee|Shampoo|Detergent)[A-Za-z0-9 .]{0,30})")
    if not prod:
        prod, prs, pre = f.span(r"([A-Za-z]{0,20}\s?(?:biscuit|biscut|atta|milk|salt|oil|noodle|rice|sugar|soap|chocolate|tea|coffee)[a-z ]{0,20})")
    if not prod:
        prod, prs, pre = f.span(r"([A-Z][A-Za-z ]{3,40})")
    out["product_name"] = done(re.sub(r"\s+", " ", (prod or "")).strip()[:80], prs, pre)
    return out


# ------------------------------------------------------------ gemini path
def _gemini_structured_fields(combined):
    """Returns (values_dict, used, reason). Strictly validates the response:
    must be a JSON object, keys limited to FIELDS, values must be strings.
    Anything else -> (None, False, reason). Never raises."""
    import ocr_health
    g = ocr_health.detect_gemini()
    if not g.get("configured"):
        return None, False, g.get("reason") or "Gemini not configured"
    try:
        import google.generativeai as genai
    except Exception as e:
        return None, False, f"Gemini package import failed: {type(e).__name__}"
    try:
        genai.configure(api_key=os.getenv("GEMINI_API_KEY", "").strip())
        model = genai.GenerativeModel("gemini-1.5-flash")
        prompt = ("Copy ONLY these labelled declarations from the OCR text into a "
                  "single JSON object with exactly these keys: " + ", ".join(FIELDS) +
                  ". Use \"\" when a declaration is absent. Do not guess, do not "
                  "add keys, no legal judgement. OCR text:\n" + combined[:6000])
        resp = model.generate_content(prompt)
        txt = getattr(resp, "text", "") or ""
        m = re.search(r"\{.*\}", txt, re.S)
        if not m:
            return None, False, "Gemini response contained no JSON object"
        data = json.loads(m.group(0))
        if not isinstance(data, dict):
            return None, False, "Gemini response JSON was not an object"
        unknown = [k for k in data if k not in FIELDS]
        if unknown:
            return None, False, f"Gemini response had unexpected keys: {unknown}"
        values = {}
        for k in FIELDS:
            v = data.get(k, "")
            if v is None:
                v = ""
            if not isinstance(v, str):
                return None, False, f"Gemini value for '{k}' was not a string"
            values[k] = v.strip()
        return values, True, "Gemini structured the OCR text"
    except Exception as e:
        return None, False, f"Gemini call failed: {type(e).__name__}: {e}"


# ------------------------------------------------------------ public API
def extract_fields(combined_text="", ocr_lines=None, ocr_meta=None):
    """Extract structured fields. Returns {field: {value, source, confidence,
    evidence}, _meta: {...}}. `ocr_lines` enables exact evidence mapping;
    without it, evidence is None. Sources: OCR | GEMINI | (OFFICER via
    apply_officer_values)."""
    lines = [dict(ln) for ln in (ocr_lines or []) if (ln.get("text") or "").strip()]
    meta_in = ocr_meta or {}
    if lines:
        corpus, spans = build_corpus(lines)
    else:
        corpus, spans = (combined_text or ""), []

    if not corpus.strip():
        empty = {k: {"value": "", "source": "", "confidence": 0.0, "evidence": None}
                 for k in FIELDS}
        empty["_meta"] = {"engine": "no-ocr-text", "gemini_used": False,
                          "gemini_reason": "no OCR text to structure",
                          "ocr_engine": meta_in.get("engine", ""),
                          "ocr_status": meta_in.get("status", ""),
                          "warning": "OCR captured no readable text. All missing "
                                     "declarations need officer verification."}
        return empty

    values, used, reason = _gemini_structured_fields(corpus)
    if used:
        rich = {}
        for k in FIELDS:
            v = values.get(k, "")
            ln = locate_value(corpus, spans, lines, v)
            conf = ln.get("conf", 0.5) if ln else (0.5 if v else 0.0)
            rich[k] = _field(v, "GEMINI", conf, _ev(ln))
        rich["_meta"] = {"engine": "gemini", "gemini_used": True,
                         "gemini_reason": reason,
                         "ocr_engine": meta_in.get("engine", ""),
                         "ocr_status": meta_in.get("status", "")}
        return rich

    rich = _regex_extract(corpus, spans, lines)
    rich["_meta"] = {"engine": "regex", "gemini_used": False,
                     "gemini_reason": reason,
                     "ocr_engine": meta_in.get("engine", ""),
                     "ocr_status": meta_in.get("status", "")}
    return rich


# ------------------------------------------------------------ compat helpers
def field_value(fields, key):
    """Plain string value for a field; accepts rich or legacy flat shapes."""
    v = (fields or {}).get(key, "")
    if isinstance(v, dict):
        return str(v.get("value", "") or "")
    return str(v or "")


def flatten(fields):
    """{field: plain string} for consumers that need simple values
    (e.g. the rule engine, which is intentionally untouched)."""
    return {k: field_value(fields, k) for k in FIELDS}


def apply_officer_values(fields, officer_dict):
    """Return a rich fields dict where officer-supplied values are marked
    source=OFFICER. (Officer editing UI itself is a later stage.)"""
    base = dict(fields or {})
    for k in FIELDS:
        if k in (officer_dict or {}) and str(officer_dict[k] or "").strip():
            base[k] = {"value": str(officer_dict[k]).strip(), "source": "OFFICER",
                       "confidence": 1.0, "evidence": None}
        elif k not in base:
            base[k] = {"value": "", "source": "", "confidence": 0.0, "evidence": None}
    base["_corrected_by_officer"] = "yes"
    return base
