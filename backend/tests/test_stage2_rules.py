"""Stage-2 tests: rule correctness, verification, cross-check, physical qty,
evidence linking, verdicts, reports. Deterministic; no Gemini calls."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from rule_engine import evaluate
from quantity import parse_quantity, normalize, compare_quantities

os.environ.pop("GEMINI_API_KEY", None)


def O(*names):
    """field_meta with OCR source for the named fields."""
    return {n: {"source": "OCR", "confidence": 0.8} for n in names}


def F(**kw):
    return dict(kw)


def status_of(findings, rid):
    return next(f["status"] for f in findings if f["rule_id"] == rid)


def finding_of(findings, rid):
    return next(f for f in findings if f["rule_id"] == rid)


# ------------------------------------------------ Rule 6(1)(a) alternatives
def test_6_1_a_manufacturer_branch():
    f = F(manufacturer="ITC Ltd", manufacturer_address="37 JL Nehru Road, Kolkata 700071")
    fd, v, _, _, _ = evaluate(f, field_meta=O("manufacturer", "manufacturer_address"),
                              ocr_text="Mfd by ITC Ltd Kolkata")
    r = finding_of(fd, "LM-6-1-a")
    assert r["status"] == "PASS" and r["source"] == "OCR" and r["confidence"] > 0


def test_6_1_a_packer_branch():
    f = F(packer="PackWell Foods", manufacturer_address="Plot 5, Mumbai 400001")
    fd, _, _, _, _ = evaluate(f, field_meta=O("packer", "manufacturer_address"))
    assert status_of(fd, "LM-6-1-a") == "PASS"


def test_6_1_a_importer_branch():
    f = F(importer="Global Imports", manufacturer_address="Delhi 110001, Main Road")
    fd, _, _, _, _ = evaluate(f, field_meta=O("importer", "manufacturer_address"),
                              is_imported=True)
    assert status_of(fd, "LM-6-1-a") == "PASS"


def test_6_1_a_name_without_address_is_review():
    f = F(manufacturer="ITC Ltd")
    fd, v, _, _, _ = evaluate(f, field_meta=O("manufacturer"), ocr_text="Mfd by ITC Ltd")
    assert status_of(fd, "LM-6-1-a") == "REVIEW"
    assert v != "FAIL"


def test_6_1_a_missing_is_review_not_fail():
    fd, v, _, _, _ = evaluate({}, ocr_conf=0.9, ocr_empty=False,
                              ocr_text="some unrelated label text here")
    assert status_of(fd, "LM-6-1-a") == "REVIEW"
    assert "FAIL" not in [x["status"] for x in fd if x["rule_id"] == "LM-6-1-a"]


def test_6_1_a_officer_confirmed_absent_is_fail():
    meta = {"manufacturer": {"source": "OFFICER", "confidence": 1.0},
            "manufacturer_address": {"source": "OFFICER", "confidence": 1.0},
            "packer": {"source": "OFFICER", "confidence": 1.0},
            "importer": {"source": "OFFICER", "confidence": 1.0}}
    fd, v, _, _, _ = evaluate({}, field_meta=meta, ocr_text="")
    assert status_of(fd, "LM-6-1-a") == "FAIL"
    assert v == "FAIL"


# ------------------------------------------------ Rule 6(2) alternatives
def test_6_2_consumer_care_pass():
    f = F(consumer_care="Customer Care care@x.in")
    fd, _, _, _, _ = evaluate(f, field_meta=O("consumer_care"))
    assert status_of(fd, "LM-6-2") == "PASS"


def test_6_2_phone_plus_email_pass():
    f = F(phone="1800-123-456", email="care@x.in")
    fd, _, _, _, _ = evaluate(f, field_meta=O("phone", "email"))
    assert status_of(fd, "LM-6-2") == "PASS"


def test_6_2_single_phone_is_review():
    f = F(phone="1800123456")
    fd, v, _, _, _ = evaluate(f, field_meta=O("phone"), ocr_text="call 1800123456")
    r = finding_of(fd, "LM-6-2")
    assert r["status"] == "REVIEW"  # one random number proves no complete contact
    assert v != "FAIL"


def test_6_2_missing_is_review_despite_ocr_text():
    fd, _, _, _, _ = evaluate({"product_name": "X"}, field_meta=O("product_name"),
                              ocr_text="X biscuits tasty")
    assert status_of(fd, "LM-6-2") == "REVIEW"


# ------------------------------------------------ Rules 7 / 9 / 10 / 18
def test_7_needs_visual_not_confidence():
    fd, _, _, _, _ = evaluate({"product_name": "X"}, ocr_conf=1.0,
                              field_meta=O("product_name"))
    r = finding_of(fd, "LM-7")
    assert r["status"] == "REVIEW"
    assert "placement" in r["explanation"].lower() or "panel" in r["explanation"].lower()


def test_7_passes_with_officer_confirmation():
    fd, _, _, _, _ = evaluate({}, verification={"pdp_confirmed": True})
    r = finding_of(fd, "LM-7")
    assert r["status"] == "PASS" and r["source"] == "OFFICER"


def test_9_confidence_is_not_readability():
    fd, _, _, _, _ = evaluate({}, ocr_conf=0.99)
    r = finding_of(fd, "LM-9")
    assert r["status"] == "REVIEW"
    assert "confidence" in r["explanation"].lower()


def test_9_passes_with_officer_confirmation():
    fd, _, _, _, _ = evaluate({}, verification={"readability_confirmed": True})
    assert status_of(fd, "LM-9") == "PASS"


def test_10_bare_pin_is_review():
    f = F(manufacturer_address="560001")
    fd, _, _, _, _ = evaluate(f, field_meta=O("manufacturer_address"))
    assert status_of(fd, "LM-10") == "REVIEW"


def test_10_full_address_passes():
    f = F(manufacturer_address="Plot 12, MG Road, Bengaluru, Karnataka 560001")
    fd, _, _, _, _ = evaluate(f, field_meta=O("manufacturer_address"))
    assert status_of(fd, "LM-10") == "PASS"


def test_18_requires_conditions():
    f = F(mrp="50")
    fd, _, _, _, _ = evaluate(f, field_meta=O("mrp"), ocr_text="MRP Rs 50")
    r = finding_of(fd, "LM-18")
    assert r["status"] == "REVIEW"  # inclusive-taxes note not evidenced
    fd2, _, _, _, _ = evaluate(f, field_meta=O("mrp"),
                               ocr_text="MRP Rs. 50 inclusive of all taxes")
    assert status_of(fd2, "LM-18") == "PASS"


# ------------------------------------------------ verdict logic
def test_missing_never_fails_overall():
    fd, v, cov, _, counts = evaluate({}, ocr_conf=0.9, ocr_text="tasty biscuits pack")
    assert v == "REVIEW"
    assert counts["failed"] == 0


def test_empty_ocr_never_fails():
    fd, v, _, _, counts = evaluate({}, ocr_conf=0.0, ocr_empty=True)
    assert v == "REVIEW" and counts["failed"] == 0


def test_overall_pass_with_subset_rules(monkeypatch):
    import rule_engine as re_mod
    keep = {"LM-6-1-b", "LM-6-1-c"}
    real = re_mod.load_rules
    monkeypatch.setattr(re_mod, "load_rules", lambda: [r for r in real() if r["rule_id"] in keep])
    f = F(product_name="Salt", net_quantity="1", net_quantity_unit="kg")
    fd, v, cov, _, _ = evaluate(f, field_meta=O(*f), ocr_text="Salt 1 kg")
    assert v == "PASS" and cov == "2/2"


def test_conclusive_fail_from_bad_unit():
    f = F(product_name="X", net_quantity="2", net_quantity_unit="lbs")
    fd, v, _, _, _ = evaluate(f, field_meta=O(*f))
    assert status_of(fd, "LM-6-1-c") == "FAIL"
    assert v == "FAIL"


def test_findings_carry_source_and_confidence():
    f = F(product_name="X")
    fd, _, _, _, _ = evaluate(f, field_meta=O("product_name"))
    for x in fd:
        assert set(("rule_id", "reference", "name", "status", "detected_value",
                    "explanation", "evidence", "source", "confidence")) <= set(x)
        assert x["status"] in ("PASS", "FAIL", "REVIEW")


# ------------------------------------------------ quantity module
def test_500g_vs_half_kg():
    r = compare_quantities("500 g", "0.5 kg")
    assert r["compatible"] and r["normalized_declared_value"] == 500.0
    assert r["normalized_actual_value"] == 500.0
    assert r["absolute_difference"] == 0.0 and r["percentage_difference"] == 0.0
    assert r["base_unit"] == "g" and r["status"] == "REVIEW"  # no tolerance -> REVIEW


def test_1000ml_vs_1l():
    r = compare_quantities("1000 ml", "1 L")
    assert r["compatible"] and r["normalized_declared_value"] == 1000.0
    assert r["base_unit"] == "ml"


def test_incompatible_units():
    r = compare_quantities("500 g", "500 ml")
    assert not r["compatible"] and r["status"] == "FAIL"
    assert "ncompatible" in r["note"]


def test_insufficient_physical_evidence():
    r = compare_quantities("", "500 g")
    assert not r["compatible"] and r["status"] == "REVIEW"
    r2 = compare_quantities("abc", "500 g")
    assert not r2["compatible"]


def test_parse_variants():
    assert parse_quantity("0.5kg") == (0.5, "kg")
    assert parse_quantity("2 packets") == (2.0, "packets")
    assert normalize(1000, "mg") == (1.0, "g", "mass")


# ------------------------------------------------ API: correction, audit, listing, physical, report
@pytest.fixture()
def client(apiclient):
    return apiclient


def _make_inspection(client):
    import cv2
    import numpy as np
    img = np.ones((500, 900, 3), dtype=np.uint8) * 255
    cv2.putText(img, "TESTA BISCUITS 200g MRP Rs 50", (30, 250),
                cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tmp", "s2.jpg")
    cv2.imwrite(p, img)
    with open(p, "rb") as fh:
        r = client.post("/inspection/analyze",
                        files={"front": ("front.jpg", fh, "image/jpeg")},
                        data={"officer": "Stage2", "product_hint": ""})
    assert r.status_code == 200, r.text
    return r.json()["inspection_id"]


def _cleanup(client, iid):
    import database
    db = database.conn()
    for tbl, col in (("findings", "inspection_id"), ("ocr_results", "inspection_id"),
                     ("images", "inspection_id"), ("extracted_fields", "inspection_id"),
                     ("audit_trail", "inspection_id"), ("verification_checks", "inspection_id")):
        db.execute(f"DELETE FROM {tbl} WHERE {col}=?", (iid,))
    db.execute("DELETE FROM inspections WHERE id=?", (iid,))
    db.commit(); db.close()


def test_officer_correction_audit_and_reeval(client):
    iid = _make_inspection(client)
    try:
        before = client.get(f"/inspection/{iid}").json()
        assert before["audit"] == []
        r = client.put(f"/inspection/{iid}/fields",
                       json={"fields": {"product_name": "Testa Biscuits", "mrp": "55"},
                             "officer": "Insp. T"})
        assert r.status_code == 200
        d = r.json()
        assert d["fields"]["product_name"]["source"] == "OFFICER"
        assert d["fields"]["product_name"]["evidence"] is None  # never claim OCR verified it
        assert len(d["audit"]) == 2
        assert d["audit"][0]["old_value"] != "Testa Biscuits"
        # audit records the AUTHENTICATED officer, not the request body
        assert d["audit"][0]["changed_by"] == "Insp. R. Sharma"
        # second correction appends, never overwrites
        r2 = client.put(f"/inspection/{iid}/fields",
                        json={"fields": {"product_name": "Testa Biscuits Gold"},
                              "officer": "Insp. T"})
        assert len(r2.json()["audit"]) == 3
        # confirmed-absent flips a rule to FAIL (correction changes result)
        r3 = client.put(f"/inspection/{iid}/fields",
                        json={"fields": {"mrp": ""}, "officer": "Insp. T"})
        d3 = r3.json()
        assert next(f["status"] for f in d3["findings"] if f["rule_id"] == "LM-6-1-e") == "FAIL"
        assert d3["verdict"] == "FAIL"
    finally:
        _cleanup(client, iid)


def test_listing_conflict_moves_pass_to_review(client):
    import database
    iid = _make_inspection(client)
    try:
        db = database.conn()
        db.execute("UPDATE inspections SET verdict='PASS' WHERE id=?", (iid,))
        db.commit(); db.close()
        r = client.post("/inspection/compare",
                        json={"inspection_id": iid,
                              "listing": {"mrp": "99999", "product_name": "", "net_quantity": "",
                                          "manufacturer": ""}})
        assert r.status_code == 200
        assert len(r.json()["conflicts"]) == 1
        assert r.json()["verdict"] == "REVIEW"
        d = client.get(f"/inspection/{iid}").json()
        assert d["verdict"] == "REVIEW"  # persisted
        assert d["listing_json"]["conflicts"][0]["field"] == "mrp"
        # no conflict -> verdict recomputed centrally from actual stage states
        # (rule findings here are REVIEW, so REVIEW — never an invented PASS,
        # and a hand-edited stale verdict is not preserved over real states)
        r2 = client.post("/inspection/compare",
                         json={"inspection_id": iid,
                               "listing": {"mrp": "", "product_name": "", "net_quantity": "",
                                           "manufacturer": ""}})
        assert r2.json()["conflicts"] == []
        assert client.get(f"/inspection/{iid}").json()["verdict"] == "REVIEW"
    finally:
        _cleanup(client, iid)


def test_listing_qty_units_compared(client):
    iid = _make_inspection(client)
    try:
        r = client.post("/inspection/compare",
                        json={"inspection_id": iid,
                              "listing": {"net_quantity": "0.2 kg", "product_name": "",
                                          "mrp": "", "manufacturer": ""}})
        # pack says 200 g == 0.2 kg -> no conflict expected if OCR read qty
        d = client.get(f"/inspection/{iid}").json()
        from extraction import field_value
        if field_value(d["fields"], "net_quantity"):
            assert r.json()["conflicts"] == []
    finally:
        _cleanup(client, iid)


def test_physical_endpoint_normalizes(client):
    iid = _make_inspection(client)
    try:
        r = client.post("/inspection/physical",
                        json={"inspection_id": iid, "declared_quantity": "500 g",
                              "actual_quantity": "0.5 kg"})
        j = r.json()
        assert j["compatible"] and j["absolute_difference"] == 0.0
        assert j["status"] == "REVIEW"
        d = client.get(f"/inspection/{iid}").json()
        assert d["physical_json"]["base_unit"] == "g"
    finally:
        _cleanup(client, iid)


def test_visual_verification_passes_7_and_9(client):
    iid = _make_inspection(client)
    try:
        d0 = client.get(f"/inspection/{iid}").json()
        assert next(f["status"] for f in d0["findings"] if f["rule_id"] == "LM-7") == "REVIEW"
        r = client.post(f"/inspection/{iid}/verify",
                        json={"officer": "Insp. T", "pdp_confirmed": True,
                              "readability_confirmed": True})
        assert r.status_code == 200
        d = r.json()
        assert next(f["status"] for f in d["findings"] if f["rule_id"] == "LM-7") == "PASS"
        assert next(f["status"] for f in d["findings"] if f["rule_id"] == "LM-9") == "PASS"
        assert d["verifications"]["pdp"]["officer"] == "Insp. R. Sharma"
    finally:
        _cleanup(client, iid)


def test_report_generation_with_unicode(client):
    iid = _make_inspection(client)
    try:
        evil = ("₹ M.R.P. <b>bold</b> & \"quoted\" आटा " + "x" * 2000)
        client.put(f"/inspection/{iid}/fields",
                   json={"fields": {"product_name": evil, "mrp": "50"}, "officer": "Insp. T"})
        client.post("/inspection/compare",
                    json={"inspection_id": iid,
                          "listing": {"mrp": "60", "product_name": "", "net_quantity": "",
                                      "manufacturer": ""}})
        client.post("/inspection/physical",
                    json={"inspection_id": iid, "declared_quantity": "200 g",
                          "actual_quantity": "198 g"})
        r = client.post(f"/report/{iid}")
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/pdf"
        assert len(r.content) > 5000  # real multi-section PDF, not an empty shell
        assert r.content[:4] == b"%PDF"
    finally:
        _cleanup(client, iid)
