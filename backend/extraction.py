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
    mrp = find(r"MRP\s*(?:Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)")
    qty = find(r"(?:Net\s*(?:Qty|Quantity|Wt)?)[:\s]*([\d.,]+\s*(?:kg|g|ml|l|litre|litres|pcs|packets?))")
    qty_v, qty_u = "", ""
    if qty:
        m = re.match(r"([\d.,]+)\s*(.*)", qty)
        if m: qty_v, qty_u = m.group(1), m.group(2)
    mfd = find(r"(?:MFD|Mfg|Manufactured|Packed|Pkd)[^\d]*(\d{1,2}[/\-]\d{2,4})")
    bb = find(r"(?:Best\s*Before|Use\s*By|Expiry)[^\d]*([\d]+\s*(?:months?|days?|years?)|[\d/\-]{4,10})")
    coo = find(r"Country of Origin[:\s]*([A-Za-z ]+)")
    mfr = find(r"(?:Mfd by|Mfg by|Manufactured by|Mfd & Pkd by|Packed by)[:\s]*([A-Z][A-Za-z .,&()Ltd\-]+)")
    addr = find(r"((?:\d{1,4}[,\s][A-Za-z .,\-]+?(?:Kolkata|Mumbai|Delhi|Chennai|India)[^.]*(?:\d{6})?))")
    care = find(r"(Customer Care[^.]*?)(?:\.|$)")
    usp = find(r"Unit Sale Price[:\s]*([^\s][^.]*?)(?:\.|$)")
    prod = ""
    m = re.search(r"^([A-Z][A-Za-z ]+(?:Atta|Milk|Salt|Oil|Noodles|Biscuits|Chocolate|Soap|Rice|Sugar)[A-Za-z0-9 .]*)", t)
    if m: prod = m.group(1).strip()[:80]
    return {"product_name": prod or find(r"([A-Z][A-Za-z ]{3,40})")[:60], "manufacturer": mfr, "manufacturer_address": addr,
      "packer": "", "importer": mfr if "import" in t.lower() else "", "country_of_origin": coo,
      "net_quantity": qty_v, "net_quantity_unit": qty_u, "mrp": mrp, "unit_sale_price": usp,
      "manufacture_date": mfd, "best_before": bb, "consumer_care": care or ("Customer Care " + phone if phone else ""),
      "phone": phone, "email": email}

def extract_fields(combined_text: str):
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
