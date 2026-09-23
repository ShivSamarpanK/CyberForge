"""Legal Metrology rule evaluation (deterministic, evidence-tiered).

rules.json is the configurable source of legal rules; this module only
interprets the configured checks. It never invents legal requirements.

Evidence tiers per field (from field_meta built out of extraction sources):
  conclusive-present : officer-verified non-empty value  -> may PASS or FAIL
  machine-present    : OCR/GEMINI non-empty value        -> may PASS or REVIEW
  confirmed-absent   : officer explicitly cleared value  -> conclusive FAIL
                       (mandatory declaration verified missing on the pack)
  missing            : no value anywhere                 -> REVIEW, never FAIL
                       (absent OCR text does not prove an absent declaration)

Verdict semantics (deterministic):
  FAIL   : at least one rule conclusively failed by available evidence
  REVIEW : no conclusive failure, but >=1 requirement needs officer verification
  PASS   : every applicable rule has sufficient evidence and passes

Every finding carries: rule_id, reference, name, status (PASS/FAIL/REVIEW),
detected_value, explanation, evidence, source, confidence.
"""
import json
import os
import re

CITIES_STATES = ("kolkata|mumbai|delhi|new delhi|chennai|bengaluru|bangalore|hyderabad|"
                 "ahmedabad|pune|jaipur|lucknow|kanpur|nagpur|indore|surat|kochi|"
                 "coimbatore|karnataka|maharashtra|tamil nadu|west bengal|gujarat|"
                 "rajasthan|uttar pradesh|madhya pradesh|telangana|kerala|punjab|"
                 "haryana|bihar|odisha|assam|india")
STREET_WORDS = ("road|street|rd\\b|st\\b|nagar|marg|lane|gali|plot|no\\b|house|"
                "building|floor|area|colony|phase|sector|park|estate|godown")
STANDARD_UNITS = {"mg", "g", "kg", "ml", "l", "litre", "litres",
                  "pcs", "pc", "piece", "pieces", "packet", "packets",
                  "pack", "packs", "nos", "no", "m", "cm", "mm"}


def load_rules():
    with open(os.path.join(os.path.dirname(__file__), "rules", "rules.json")) as f:
        return json.load(f)


def _present(v):
    return bool(v and str(v).strip())


def _tier(name, fields, meta):
    """Return (tier, value, source, conf) for a field.

    meta entries may carry source/confidence plus verified=True when the
    officer explicitly confirmed the value (even an unchanged OCR value).
    Officer-confirmed values are conclusive evidence, exactly like
    officer-entered ones.
    """
    v = str(fields.get(name, "") or "").strip()
    m = (meta or {}).get(name, {}) or {}
    src = m.get("source", "")
    verified = bool(m.get("verified", False)) or src == "OFFICER"
    try:
        conf = float(m.get("confidence", 0.0))
    except Exception:
        conf = 0.0
    if v and verified:
        return ("conclusive", v, src or "OFFICER", conf or 1.0)
    if v:
        return ("machine", v, src or "OCR", conf or 0.5)
    if verified:
        return ("confirmed-absent", "", src or "OFFICER", 1.0)
    return ("missing", "", src, 0.0)


def _src_of(tiers):
    """Best provenance across tiers used: OFFICER > GEMINI > OCR > ''."""
    order = {"OFFICER": 3, "GEMINI": 2, "OCR": 1, "": 0}
    best, best_src = -1, ""
    for t in tiers:
        rank = order.get(t[2], 0)
        if rank > best:
            best, best_src = rank, t[2]
    return best_src


def _conf_of(tiers):
    """Conservative (minimum) confidence across tiers used; 0 when none."""
    confs = [t[3] for t in tiers if t[0] in ("conclusive", "machine")]
    if not confs:
        return 0.0
    return round(min(confs), 3)


def evaluate(fields, ocr_conf=1.0, quality=None, is_imported=False, is_wholesale=False,
             listing=None, ocr_empty=False, field_meta=None, ocr_text="",
             verification=None):
    """Returns (findings, verdict, coverage, next_action, counts).

    fields: flat {name: value}. field_meta: {name: {source, confidence}}.
    ocr_text: combined OCR text for format-condition checks. verification:
    {"pdp_confirmed": bool, "readability_confirmed": bool} from the officer.
    Extra params are optional; legacy positional calls keep working.
    """
    rules = load_rules()
    quality = quality or {}
    verification = verification or {}
    ocr_text = ocr_text or ""
    findings = []
    passed = failed = review = 0
    applicable = 0

    def add(rule, status, value, expl, ev=None, tiers=()):
        nonlocal passed, failed, review, applicable
        applicable += 1
        if status == "PASS":
            passed += 1
        elif status == "FAIL":
            failed += 1
        else:
            status = "REVIEW"
            review += 1
        findings.append({"rule_id": rule["rule_id"], "reference": rule["reference"],
                         "name": rule["name"], "status": status,
                         "detected_value": value or "—", "explanation": expl,
                         "evidence": ev or [], "source": _src_of(tiers),
                         "confidence": _conf_of(tiers)})

    for r in rules:
        if not r.get("active"):
            continue
        chk = r.get("check", {})
        rid = r["rule_id"]
        if chk.get("wholesale_only") and not is_wholesale:
            continue
        if chk.get("only_if_imported") and not (
                is_imported or _present(fields.get("importer"))
                or "import" in (str(fields.get("product_name", ""))
                                + str(fields.get("manufacturer", ""))).lower()):
            continue
        if chk.get("always_review"):
            add(r, "REVIEW", "—",
                "Deception screening needs officer judgement (Rule 23). "
                "Verify claims visually; never auto-failed.", [])
            continue

        # ---- Rule 7: principal display panel (placement needs eyes, not OCR) --
        if chk.get("pdp_check"):
            if verification.get("pdp_confirmed"):
                add(r, "PASS", "PDP confirmed",
                    "Officer confirmed the required declarations appear on the "
                    "principal display panel.", [],
                    tiers=[("conclusive", "x", "OFFICER", 1.0)])
            else:
                add(r, "REVIEW", "—",
                    "OCR recognition only proves text was read somewhere; it does "
                    "not prove placement/prominence on the principal display panel. "
                    "Officer to confirm visually.", [])
            continue

        # ---- Rule 9: readability (OCR conf is not legal readability) ---------
        if chk.get("readability_check"):
            if verification.get("readability_confirmed"):
                add(r, "PASS", "Readability confirmed",
                    "Officer confirmed declarations are legible, prominent and "
                    "indelible on the pack.", [],
                    tiers=[("conclusive", "x", "OFFICER", 1.0)])
                continue
            detail = (f"OCR confidence {ocr_conf}" +
                      ("; " + "; ".join(quality.get("reasons", []))
                       if quality.get("reasons") else ""))
            add(r, "REVIEW", f"conf {ocr_conf}",
                "OCR confidence measures machine recognition, not legal "
                "readability (legible/prominent/indelible, contrast, font size). "
                f"System evidence: {detail or 'none'}. Officer to confirm visually.",
                [])
            continue

        # ---- Rule 18: MRP format conditions ----------------------------------
        if chk.get("format_check") == "mrp":
            t = _tier("mrp", fields, field_meta)
            if t[0] == "confirmed-absent":
                add(r, "FAIL", "—",
                    "Officer verified on the physical pack: no MRP declared on "
                    "this retail package.", [], tiers=[t])
                continue
            if t[0] == "missing":
                add(r, "REVIEW", "—",
                    "MRP not captured by OCR — verify on the physical pack. "
                    "Missing OCR text is never an automatic FAIL.", [], tiers=[t])
                continue
            need = chk.get("requires", [])
            have_cur = bool(re.search(r"(rs\.?|₹|\binr\b)", ocr_text, re.I))
            have_incl = bool(re.search(r"incl[^.\n]{0,30}tax|inclusive[^.\n]{0,30}tax",
                                       ocr_text, re.I))
            lacking = [c for c in need
                       if (c == "currency_mark" and not have_cur)
                       or (c == "inclusive_taxes_note" and not have_incl)]
            if not lacking:
                add(r, "PASS", f"Rs. {t[1]}",
                    "MRP declared with currency mark and 'inclusive of all taxes' "
                    "note visible in pack text.", [], tiers=[t])
            else:
                add(r, "REVIEW", t[1],
                    "MRP number captured but the configured format evidence is "
                    f"incomplete ({', '.join(lacking)} not seen in OCR text). "
                    "Officer to confirm on the pack.", [], tiers=[t])
            continue

        # ---- Rule 10: conservative address validation ------------------------
        if rid == "LM-10":
            t = _tier("manufacturer_address", fields, field_meta)
            if t[0] == "confirmed-absent":
                add(r, "FAIL", "—",
                    "Officer verified: no maker/packer/importer address on pack.",
                    [], tiers=[t])
                continue
            if t[0] == "missing":
                add(r, "REVIEW", "—",
                    "Address not captured by OCR — verify on the physical pack.",
                    [], tiers=[t])
                continue
            a = t[1]
            has_pin = bool(re.search(r"\b\d{6}\b", a))
            has_city = bool(re.search(CITIES_STATES, a, re.I))
            has_street = bool(re.search(STREET_WORDS, a, re.I))
            # A bare six-digit number never proves a complete postal address.
            if has_pin and has_city and len(a) >= 20 and (has_street or "," in a):
                add(r, "PASS", a,
                    "Address carries PIN, city/state and street-level detail.",
                    [], tiers=[t])
            else:
                why = []
                if not has_pin:
                    why.append("no 6-digit PIN seen")
                if not has_city:
                    why.append("no city/state seen")
                if len(a) < 20 or not (has_street or "," in a):
                    why.append("street-level detail unclear")
                add(r, "REVIEW", a,
                    "Address text captured but completeness unproven "
                    f"({'; '.join(why)}). Officer verification required.", [],
                    tiers=[t])
            continue

        # ---- Explicit configured alternatives (6(1)(a), 6(2)) -----------------
        if chk.get("alternatives"):
            alts = chk["alternatives"]
            best = None  # (rank, branch_idx, branch_tiers)
            for i, branch in enumerate(alts):
                tiers = [_tier(nm, fields, field_meta) for nm in branch]
                states = {t[0] for t in tiers}
                if states <= {"conclusive", "machine"}:
                    rank = 3 if all(t[0] == "conclusive" for t in tiers) else 2
                elif "confirmed-absent" in states and not (
                        {"conclusive", "machine"} & states):
                    rank = -1  # branch conclusively empty
                elif {"conclusive", "machine"} & states:
                    rank = 1  # partial branch
                else:
                    rank = 0  # nothing captured
                if best is None or rank > best[0]:
                    best = (rank, i, tiers)
            rank, bi, btiers = best
            branch = alts[bi]
            val = "; ".join(f"{nm}={fields.get(nm)}"
                            for nm in branch if _present(fields.get(nm))) or "—"
            names = {"LM-6-1-a": ("manufacturer", "packer", "importer"),
                     "LM-6-2": ("consumer-care contact", "phone + email")}
            if rank >= 2:
                who = branch[0].replace("_", " ")
                add(r, "PASS", val,
                    f"{r['description']} Satisfied via {who} branch.", [],
                    tiers=btiers)
            elif rank == 1:
                missing_p = [nm for nm, t in zip(branch, btiers)
                             if t[0] in ("missing", "confirmed-absent")]
                if rid == "LM-6-2":
                    add(r, "REVIEW", val,
                        "Only a single contact detail captured (phone or email "
                        "alone does not prove a complete consumer-care contact). "
                        "Officer to verify the full contact on the pack.", [],
                        tiers=btiers)
                else:
                    add(r, "REVIEW", val,
                        f"Partial identity: {', '.join(missing_p)} not captured "
                        "for this branch. Officer to verify name and complete "
                        "address on the pack.", [], tiers=btiers)
            elif rank == -1:
                add(r, "FAIL", "—",
                    "Officer verified on the physical pack: none of the "
                    f"configured alternatives ({' / '.join(names.get(rid, branch))}) "
                    "is declared.", [], tiers=btiers)
            else:
                add(r, "REVIEW", "—",
                    f"{r['description']} Nothing captured by OCR for any "
                    "configured alternative — verify on the physical pack. "
                    "Missing OCR text is never an automatic FAIL.", [],
                    tiers=btiers)
            continue

        # ---- Generic configured field checks ----------------------------------
        flds = chk.get("fields", [])
        if not flds:
            add(r, "REVIEW", "—", r["description"] + " Officer to verify.", [])
            continue
        tiers = [_tier(nm, fields, field_meta) for nm in flds]
        by_state = {}
        for nm, t in zip(flds, tiers):
            by_state.setdefault(t[0], []).append(nm)
        val = "; ".join(f"{nm}={fields.get(nm)}" for nm in flds
                        if _present(fields.get(nm))) or "—"

        if set(by_state) <= {"conclusive", "machine"}:
            # Rule 6(1)(c): captured unit must be a standard unit.
            if rid == "LM-6-1-c":
                unit = str(fields.get("net_quantity_unit", "")).strip().lower()
                if unit and unit not in STANDARD_UNITS:
                    add(r, "FAIL", val,
                        f"Net quantity captured with non-standard unit '{unit}'. "
                        "Conclusive format violation on available evidence.", [],
                        tiers=tiers)
                    continue
            add(r, "PASS", val, r["description"] + " Declared.", [], tiers=tiers)
            continue
        if "confirmed-absent" in by_state and not (
                {"conclusive", "machine"} & set(by_state)):
            if chk.get("review_if_missing"):
                add(r, "REVIEW", val,
                    r["description"] + " Officer confirmed absent — confirm "
                    "whether applicable to this product.", [], tiers=tiers)
            else:
                add(r, "FAIL", val,
                    r["description"] + " Officer verified on the physical pack: "
                    "declaration missing.", [], tiers=tiers)
            continue
        if chk.get("review_if_missing"):
            add(r, "REVIEW", val,
                r["description"] + " Not found in OCR — confirm if applicable "
                "to this product.", [], tiers=tiers)
            continue
        # Partial capture or nothing captured -> officer verification, never auto-FAIL.
        if {"conclusive", "machine"} & set(by_state):
            missing_p = by_state.get("missing", []) + by_state.get("confirmed-absent", [])
            add(r, "REVIEW", val,
                f"Partially captured; {', '.join(missing_p)} still needs officer "
                "verification on the pack.", [], tiers=tiers)
        else:
            add(r, "REVIEW", val,
                r["description"] + " Not captured by OCR — verify on the "
                "physical pack. Missing OCR text is never an automatic FAIL.",
                [], tiers=tiers)

    if failed > 0:
        verdict = "FAIL"
    elif review > 0:
        verdict = "REVIEW"
    else:
        verdict = "PASS"
    coverage = f"{passed + failed}/{applicable}" if applicable else "0/0"

    officer_inputs = any((m.get("source") == "OFFICER" or m.get("verified", False))
                         for m in (field_meta or {}).values()
                         if isinstance(m, dict))
    if ocr_empty and not officer_inputs:
        nba = ("OCR captured no readable text — retake image(s) clearly or enter "
               "declarations manually below.")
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
    return findings, verdict, coverage, nba, {"passed": passed, "failed": failed,
                                              "review": review, "applicable": applicable}
