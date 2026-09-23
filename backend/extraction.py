"""Gemini structuring (ONLY structuring, never legal decisions) with regex fallback."""
import os, re, json

FIELDS = ["product_name","manufacturer","manufacturer_address","packer","importer","country_of_origin",
  "net_quantity","net_quantity_unit","mrp","unit_sale_price","manufacture_date","best_before",
  "consumer_care","phone","email"]

def _regex_extract(text: str):
    t = text or ""
    def find(pat, flags=re.I):
        m = re.search(pat, t, flags)
        return m.group(1).strip() if m else ""
    email = find(r"([\w.\-+]+@[\w.\-]+\.\w+)")
    phone = find(r"((?:1800|\+?91[\-\s]?)?[\d][\d\s\-]{7,13}\d)")
    mrp = (find(r"MRP\s*(?:Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)")
           or find(r"([\d,]+\.\d{2})\s*Rs\.?")          # e.g. "50.00 Rs." (preferred over unit-price)
           or find(r"Rs\.?\s*([\d,]+\.\d{2})(?!\s*per)"))  # skip "Rs. 0.25 per g" style unit prices
    qty = (find(r"(?:Net\s*(?:Qty|Quantity|Wt|Weight)?|Weight)[:\s]*([\d.,]+\s*(?:kg|g|ml|l|litre|litres|pcs|packets?))")
           or find(r"\b([\d.,]+\s*(?:kg|g|ml|l))\b"))
    qty_v, qty_u = "", ""
    if qty:
        m = re.match(r"([\d.,]+)\s*(.*)", qty)
        if m: qty_v, qty_u = m.group(1), m.group(2)
    if not qty_v:
        # Noisy-OCR fallback: number right after WEIGHT, unit left for officer to confirm.
        w = find(r"Weight[:\s]*([\d.,]+)", re.I)
        if w: qty_v = w
    mfd = find(r"(?:MFD|Mfg|Manufactured|Packed|Pkd)[^\d]*(\d{1,2}[/\-]\d{2,4})")
    if not mfd:
        # Noisy-OCR fallback: standalone date-like token (PKD/MFD keyword often misread).
        mfd = find(r"\b(\d{1,2}/\d{2}(?:/\d{2,4})?)\b")
    bb = find(r"(?:Best\s*Before|Use\s*By|Expiry)[^\d]*([\d]+\s*(?:months?|days?|years?)|[\d/\-]{4,10})")
    coo = find(r"Country of Origin[:\s]*([A-Za-z ]+)")
    mfr = find(r"(?:Mfd by|Mfg by|Manufactured by|Mfd & Pkd by|Packed by)[:\s]*([A-Z][A-Za-z .,&()Ltd\-]+)")
    addr = find(r"((?:\d{1,4}[,\s][A-Za-z .,\-]+?(?:Kolkata|Mumbai|Delhi|Chennai|India)[^.]*(?:\d{6})?))")
    care = find(r"(Customer Care[^.]*?)(?:\.|$)")
    usp = find(r"Unit Sale Price[:\s]*([^\s][^.]*?)(?:\.|$)") or find(r"(Rs\.?\s*[\d.]+\s*per\s*[a-z0-9]+)")
    prod = ""
    m = re.search(r"^([A-Z][A-Za-z ]+(?:Atta|Milk|Salt|Oil|Noodles|Biscuits|Chocolate|Soap|Rice|Sugar)[A-Za-z0-9 .]*)", t)
    if m: prod = m.group(1).strip()[:80]
    if not prod:
        # Noisy-OCR tolerant: find a known commodity keyword anywhere (case-insensitive).
        k = re.search(r"([A-Za-z]{0,20}\s?(?:biscuit|biscut|atta|milk|salt|oil|noodle|rice|sugar|soap|chocolate|tea|coffee)[a-z ]{0,20})", t, re.I)
        if k: prod = re.sub(r"\s+", " ", k.group(1)).strip()[:80]
    return {"product_name": prod or find(r"([A-Z][A-Za-z ]{3,40})")[:60], "manufacturer": mfr, "manufacturer_address": addr,
      "packer": "", "importer": mfr if "import" in t.lower() else "", "country_of_origin": coo,
      "net_quantity": qty_v, "net_quantity_unit": qty_u, "mrp": mrp, "unit_sale_price": usp,
      "manufacture_date": mfd, "best_before": bb, "consumer_care": care or ("Customer Care " + phone if phone else ""),
      "phone": phone, "email": email}

def extract_fields(combined_text: str):
    if not (combined_text or "").strip():
        # Honest empty result: OCR read nothing. Never invent declarations.
        d = {k: "" for k in FIELDS}
        d["_engine"] = "no-ocr-text"
        d["_warning"] = "OCR captured no readable text. All missing declarations need officer verification."
        return d
    api_key = os.getenv("GEMINI_API_KEY", "")
    if api_key:
        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            model = genai.GenerativeModel("gemini-1.5-flash")
            prompt = ("Extract ONLY the JSON object with keys: " + ", ".join(FIELDS) +
                      ". Use empty string when absent. No legal judgement. OCR text:\n" + combined_text[:6000])
            resp = model.generate_content(prompt)
            txt = resp.text
            m = re.search(r"\{.*\}", txt, re.S)
            if m:
                data = json.loads(m.group(0))
                return {k: str(data.get(k, "")) for k in FIELDS} | {"_engine": "gemini"}
        except Exception as e:
            print("Gemini failed, regex fallback:", e)
    d = _regex_extract(combined_text)
    d["_engine"] = "regex-fallback (set GEMINI_API_KEY for Gemini)"
    return d
