"""Stage-4 tests: centralized verdict, physical/listing persistence across
re-evaluation, officer confirm-unchanged provenance, full-UUID ids, reload
stability. Deterministic; no Gemini calls."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from verdict import calculate_overall_verdict, rule_verdict_from_statuses


# ------------------------------------------------ central verdict unit tests
def test_pass_plus_physical_review_is_review():
    out = calculate_overall_verdict("PASS", [], "REVIEW")
    assert out["verdict"] == "REVIEW"
    assert out["stages"] == {"rules": "PASS", "physical": "REVIEW"}


def test_pass_plus_physical_fail_is_fail():
    out = calculate_overall_verdict("PASS", [], "FAIL")
    assert out["verdict"] == "FAIL"


def test_review_sticky_without_fail():
    assert calculate_overall_verdict("REVIEW", [], None)["verdict"] == "REVIEW"
    assert calculate_overall_verdict("PASS", [{"field": "mrp"}], None)["verdict"] == "REVIEW"


def test_fail_beats_everything():
    assert calculate_overall_verdict("REVIEW", [{"field": "x"}], "FAIL")["verdict"] == "FAIL"
    assert calculate_overall_verdict("PASS", [], "FAIL")["verdict"] == "FAIL"


def test_pass_only_when_all_pass():
    out = calculate_overall_verdict("PASS", [], None)
    assert out["verdict"] == "PASS"


def test_rule_verdict_from_statuses():
    assert rule_verdict_from_statuses(["PASS", "PASS"]) == "PASS"
    assert rule_verdict_from_statuses(["PASS", "REVIEW"]) == "REVIEW"
    assert rule_verdict_from_statuses(["REVIEW", "FAIL"]) == "FAIL"
    assert rule_verdict_from_statuses([]) == "REVIEW"


# ------------------------------------------------ API flow tests
@pytest.fixture()
def client(apiclient):
    return apiclient


def _make_inspection(client):
    import cv2
    import numpy as np
    img = np.ones((500, 900, 3), dtype=np.uint8) * 255
    cv2.putText(img, "TESTA BISCUITS 200g MRP Rs 50", (30, 250),
                cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tmp", "s4.jpg")
    cv2.imwrite(p, img)
    with open(p, "rb") as fh:
        r = client.post("/inspection/analyze",
                        files={"front": ("front.jpg", fh, "image/jpeg")},
                        data={"product_hint": ""})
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


def test_physical_fail_escalates_and_survives_reeval(client):
    iid = _make_inspection(client)
    try:
        # incompatible units -> physical FAIL
        ph = client.post("/inspection/physical",
                         json={"inspection_id": iid, "declared_quantity": "200 g",
                               "actual_quantity": "200 ml"}).json()
        assert ph["status"] == "FAIL"
        assert ph["officer"]  # audit: who performed it
        assert ph["checked_at"]
        assert ph["verdict"] == "FAIL"
        # reload shows the same authoritative verdict
        assert client.get(f"/inspection/{iid}").json()["verdict"] == "FAIL"
        # a later rule re-evaluation must NOT clear the physical FAIL
        d = client.put(f"/inspection/{iid}/fields",
                       json={"fields": {"product_name": "Testa Biscuits Gold"}}).json()
        assert d["verdict"] == "FAIL"
        assert d["physical_json"]["status"] == "FAIL"
        # ... nor may it become PASS; a fresh compatible check only lowers to REVIEW
        d2 = client.post("/inspection/physical",
                         json={"inspection_id": iid, "declared_quantity": "200 g",
                               "actual_quantity": "0.2 kg"}).json()
        assert d2["status"] == "REVIEW"
        d3 = client.get(f"/inspection/{iid}").json()
        assert d3["verdict"] != "PASS"  # physical FAIL can never become PASS this way
    finally:
        _cleanup(client, iid)


def test_listing_conflict_survives_field_update_and_verify(client):
    iid = _make_inspection(client)
    try:
        cc = client.post("/inspection/compare",
                         json={"inspection_id": iid,
                               "listing": {"mrp": "4242", "product_name": "",
                                           "net_quantity": "", "manufacturer": ""}}).json()
        assert len(cc["conflicts"]) == 1
        # field correction re-runs rules: listing REVIEW must survive
        d = client.put(f"/inspection/{iid}/fields",
                       json={"fields": {"product_name": "Testa Biscuits"}}).json()
        assert d["verdict"] == "REVIEW"
        assert len(d["listing_json"]["conflicts"]) == 1
        # visual verification re-run: still survives
        d2 = client.post(f"/inspection/{iid}/verify",
                         json={"pdp_confirmed": True}).json()
        assert d2["verdict"] == "REVIEW"
        assert len(d2["listing_json"]["conflicts"]) == 1
        # reload preserves it
        d3 = client.get(f"/inspection/{iid}").json()
        assert d3["verdict"] == "REVIEW"
    finally:
        _cleanup(client, iid)


def test_confirm_unchanged_ocr_value(client):
    iid = _make_inspection(client)
    try:
        before = client.get(f"/inspection/{iid}").json()
        mrp_val = before["fields"]["mrp"]["value"]
        assert mrp_val  # OCR read something
        n_audit = len(before["audit"])
        d = client.put(f"/inspection/{iid}/fields",
                       json={"fields": {}, "confirm": ["mrp"]}).json()
        rec = d["fields"]["mrp"]
        assert rec["value"] == mrp_val  # unchanged
        assert rec["verification"] == "confirmed"
        assert rec["verified_by"]  # officer recorded
        assert rec["verified_at"]
        assert len(d["audit"]) == n_audit  # confirmation is not a correction
        # engine now treats it as conclusive officer evidence
        f = next(x for x in d["findings"] if x["rule_id"] == "LM-6-1-e")
        assert f["source"] in ("OCR", "OFFICER")
    finally:
        _cleanup(client, iid)


def test_correction_and_marked_missing_provenance(client):
    iid = _make_inspection(client)
    try:
        d = client.put(f"/inspection/{iid}/fields",
                       json={"fields": {"product_name": "Changed Name"}}).json()
        rec = d["fields"]["product_name"]
        assert rec["source"] == "OFFICER" and rec["verification"] == "corrected"
        d2 = client.put(f"/inspection/{iid}/fields",
                        json={"fields": {"mrp": ""}}).json()
        mrec = d2["fields"]["mrp"]
        assert mrec["value"] == "" and mrec["verification"] == "marked_missing"
        assert next(x["status"] for x in d2["findings"]
                    if x["rule_id"] == "LM-6-1-e") == "FAIL"
    finally:
        _cleanup(client, iid)


def test_full_uuid_ids_unique(client):
    a = _make_inspection(client)
    b = _make_inspection(client)
    try:
        assert a != b
        assert a.startswith("INS-") and len(a) == 4 + 32
        int(a[4:], 16)  # valid hex
    finally:
        _cleanup(client, a)
        _cleanup(client, b)


def test_reload_preserves_final_verdict(client):
    iid = _make_inspection(client)
    try:
        client.post("/inspection/physical",
                    json={"inspection_id": iid, "declared_quantity": "1 kg",
                          "actual_quantity": "1 L"}).json()
        v1 = client.get(f"/inspection/{iid}").json()["verdict"]
        assert v1 == "FAIL"
        v2 = client.get(f"/inspection/{iid}").json()["verdict"]
        assert v2 == v1
        stats = client.get("/dashboard/stats").json()
        assert stats["fail"] >= 1  # dashboard uses the same authoritative verdict
    finally:
        _cleanup(client, iid)
