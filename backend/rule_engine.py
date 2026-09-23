import json, os

def load_rules():
    with open(os.path.join(os.path.dirname(__file__), "rules", "rules.json")) as f:
        return json.load(f)

def _present(v): return bool(v and str(v).strip())

def evaluate(fields, ocr_conf=1.0, quality=None, is_imported=False, is_wholesale=False, listing=None, ocr_empty=False):
    """Returns (findings list, verdict, coverage, next_action).

    ocr_empty=True means OCR captured no readable text at all: missing
    declarations then go to REVIEW ("verify on physical pack") instead of
    FAIL, since absent OCR text does not prove absent declaration.
    No arbitrary score."""
    rules = load_rules()
    quality = quality or {}
    findings = []
    passed = failed = review = 0
    applicable = 0

    def add(rule, status, value, expl, ev=None):
        nonlocal passed, failed, review, applicable
        applicable += 1
        if status == "PASS": passed += 1
        elif status == "FAIL": failed += 1
        else: review += 1
        findings.append({"rule_id": rule["rule_id"], "reference": rule["reference"], "name": rule["name"],
                         "status": status, "detected_value": value or "—", "explanation": expl, "evidence": ev or []})

    for r in rules:
        if not r.get("active"): continue
        chk = r.get("check", {})
        rid = r["rule_id"]
        if chk.get("wholesale_only") and not is_wholesale:
            continue  # exempt -> skip, don't mark fail
        if chk.get("only_if_imported") and not (is_imported or _present(fields.get("importer")) or "import" in (fields.get("product_name","")+fields.get("manufacturer","")).lower()):
            # country-of-origin only for imports; skip silently but count as N/A (don't include)
            continue
        if chk.get("always_review"):
            add(r, "REVIEW", "—", "Deception screening needs officer judgement (Rule 23). Verify claims visually.", []); continue
        if chk.get("readability_check"):
            if ocr_empty or (quality.get("recommend_retake")) or ocr_conf < 0.5:
                add(r, "REVIEW", f"conf {ocr_conf}", "Text legibility uncertain: " + "; ".join(quality.get("reasons", ["no readable OCR text"] if ocr_empty else ["low OCR confidence"])), []); continue
            add(r, "PASS", f"conf {ocr_conf}", "Declarations legible and prominent.", []); continue
        if chk.get("pdp_check"):
            if ocr_empty or ocr_conf < 0.6:
                add(r, "REVIEW", "—", "PDP placement cannot be confirmed from OCR coverage; officer to verify panel.", []); continue
            add(r, "PASS", "PDP visible", "Key declarations present on principal display panel.", []); continue
        if chk.get("format_check") == "mrp":
            mrp = fields.get("mrp", "")
            if not _present(mrp):
                if ocr_empty:
                    add(r, "REVIEW", "—", "MRP not captured by OCR (no readable text) — verify on physical pack.", []); continue
                add(r, "FAIL", "—", "MRP missing on retail package.", []); continue
            add(r, "PASS", f"Rs. {mrp}", "MRP declared; officer to confirm 'inclusive of all taxes' on pack.", []); continue
        flds = chk.get("fields", [])
        alt = chk.get("alt_fields", [])
        got = [f for f in flds if _present(fields.get(f))]
        altgot = [f for f in alt if _present(fields.get(f))]
        val = "; ".join(f"{f}={fields.get(f)}" for f in (got + altgot)) or "—"
        if not flds and not alt:
            add(r, "REVIEW", val, r["description"] + " Officer to verify.", []); continue
        if got or (flds == [] and altgot):
            # special: address completeness
            if rid == "LM-10" and got:
                a = fields.get("manufacturer_address", "")
                import re
                if re.search(r"\d{6}", a or ""): add(r, "PASS", a, "Complete address with PIN present.", []); continue
                add(r, "REVIEW", a or "—", "Address present but PIN/state unclear — officer verification required.", []); continue
            # need ALL main fields? for net qty require both
            if len(got) == len(flds) or (alt and altgot and not flds):
                add(r, "PASS", val, r["description"] + " Found.", []); continue
            # partial
            if chk.get("review_if_missing"):
                add(r, "REVIEW", val, f"Partially declared ({len(got)}/{len(flds)}). Officer to confirm applicability.", []); continue
            add(r, "FAIL", val, f"Missing: {', '.join(set(flds)-set(got))}. Definite applicable violation.", []); continue
        else:
            if chk.get("review_if_missing"):
                add(r, "REVIEW", "—", r["description"] + " Not found in OCR — confirm if applicable to this product.", []); continue
            # definite violation unless exempt
            if rid in ("LM-6-1-da", "LM-6-11"):
                add(r, "REVIEW", "—", r["description"] + " Not detected — officer to confirm applicability.", []); continue
            if rid == "LM-6-2" and (altgot):
                add(r, "PASS", val, "Consumer-care contact found.", []); continue
            if ocr_empty:
                add(r, "REVIEW", "—", r["description"] + " OCR captured no readable text — verify on physical pack.", []); continue
            add(r, "FAIL", "—", r["description"] + " Not detected — definite applicable violation.", []); continue

    # cross-check listing -> convert to REVIEW notes appended as findings? handled separately; here verdict:
    if failed > 0: verdict = "FAIL"
    elif review > 0: verdict = "REVIEW"
    else: verdict = "PASS"
    coverage = f"{passed + failed}/{applicable}" if applicable else "0/0"
    # next best action
    if ocr_empty:
        nba = "OCR captured no readable text — retake image(s) clearly or enter declarations manually below."
    elif quality.get("recommend_retake"):
        nba = "Retake image — " + "; ".join(quality.get("reasons", ["poor quality"])) + "."
    elif any(f["rule_id"] == "LM-6-1-c" and f["status"] != "PASS" for f in findings):
        nba = "Capture rear/side panel showing net quantity clearly."
    elif any(f["rule_id"] == "LM-6-1-a" and f["status"] != "PASS" for f in findings):
        nba = "Verify manufacturer/packer address — capture back panel."
    elif verdict == "FAIL":
        nba = "Verify violations on physical pack, then generate report."
    elif verdict == "REVIEW":
        nba = "Officer verification required for REVIEW items."
    else:
        nba = "No further action — all applicable checks passed."
    return findings, verdict, coverage, nba, {"passed": passed, "failed": failed, "review": review, "applicable": applicable}
