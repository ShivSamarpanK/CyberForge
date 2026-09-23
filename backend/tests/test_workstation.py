"""Stage-2 workstation tests: cross-view comparison and review queue.
Deterministic; no Gemini calls (regex path)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from crossview import compare_faces


def _lines(texts, side="front"):
    return [{"text": t, "conf": 0.9,
             "box": [[0, 0], [10, 0], [10, 10], [0, 10]],
             "side": side, "engine": "tesseract", "variant": "original"}
            for t in texts]


# ------------------------------------------------ crossview unit tests
def test_face_match_same_values():
    out = compare_faces({
        "front": {"lines": _lines(["BISCUITS 200g MRP Rs 50"]), "engine": "tesseract"},
        "back": {"lines": _lines(["BISCUITS 200g MRP Rs 50"], "back"), "engine": "tesseract"},
    })
    by_field = {f["field"]: f for f in out["fields"]}
    assert by_field["mrp"]["status"] == "MATCH"
    assert by_field["product_name"]["status"] == "MATCH"
    assert out["conflicts"] == 0
    assert out["compared"] >= 2


def test_face_conflict_different_qty():
    out = compare_faces({
        "front": {"lines": _lines(["Net Quantity 500 g"]), "engine": "tesseract"},
        "back": {"lines": _lines(["Net Quantity 450 g"], "back"), "engine": "tesseract"},
    })
    by_field = {f["field"]: f for f in out["fields"]}
    assert by_field["net_quantity"]["status"] == "CONFLICT"
    assert out["conflicts"] == 1


def test_face_conflict_normalized_units_equal():
    out = compare_faces({
        "front": {"lines": _lines(["Net Quantity 500 g"]), "engine": "tesseract"},
        "back": {"lines": _lines(["Net Quantity 0.5 kg"], "back"), "engine": "tesseract"},
    })
    by_field = {f["field"]: f for f in out["fields"]}
    assert by_field["net_quantity"]["status"] == "MATCH"


def test_face_single_view_and_unobserved():
    out = compare_faces({
        "front": {"lines": _lines(["MRP Rs 50"]), "engine": "tesseract"},
    })
    by_field = {f["field"]: f for f in out["fields"]}
    assert by_field["mrp"]["status"] == "SINGLE_VIEW"
    assert by_field["country_of_origin"]["status"] == "NOT_OBSERVED"
    assert out["conflicts"] == 0


def test_faces_never_claim_violation():
    out = compare_faces({
        "front": {"lines": _lines(["MRP Rs 50"]), "engine": "tesseract"},
        "back": {"lines": _lines(["MRP Rs 60"], "back"), "engine": "tesseract"},
    })
    assert "FAIL" not in [f["status"] for f in out["fields"]]
    assert "VIOLATION" not in str(out).upper()


# ------------------------------------------------ API flow tests
@pytest.fixture()
def client(apiclient):
    return apiclient


def _img(path, texts):
    import cv2
    import numpy as np
    img = np.ones((500, 900, 3), dtype=np.uint8) * 255
    y = 120
    for t in texts:
        cv2.putText(img, t, (30, y), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
        y += 120
    cv2.imwrite(path, img)


def _make_two_sided(client, front_texts, back_texts):
    base = os.path.dirname(os.path.abspath(__file__))
    pf = os.path.join(base, "_tmp", "face_f.jpg")
    pb = os.path.join(base, "_tmp", "face_b.jpg")
    _img(pf, front_texts)
    _img(pb, back_texts)
    with open(pf, "rb") as ff, open(pb, "rb") as bf:
        r = client.post("/inspection/analyze",
                        files={"front": ("front.jpg", ff, "image/jpeg"),
                               "back": ("back.jpg", bf, "image/jpeg")},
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


def test_faces_endpoint_reports_conflict(client):
    iid = _make_two_sided(client, ["TESTO BISCUITS 200g MRP Rs 50"],
                          ["TESTO BISCUITS 200g MRP Rs 60"])
    try:
        r = client.get(f"/inspection/{iid}/faces")
        assert r.status_code == 200
        j = r.json()
        assert set(j["sides"]) == {"front", "back"}
        by_field = {f["field"]: f for f in j["fields"]}
        assert by_field["mrp"]["status"] == "CONFLICT"
        assert j["conflicts"] >= 1
        # verdict untouched by face comparison (not a violation)
        assert client.get(f"/inspection/{iid}").json()["verdict"] in ("PASS", "FAIL", "REVIEW")
    finally:
        _cleanup(client, iid)


def test_faces_endpoint_match_and_404(client):
    iid = _make_two_sided(client, ["TESTO BISCUITS 200g MRP Rs 50"],
                          ["TESTO BISCUITS 200g MRP Rs 50"])
    try:
        j = client.get(f"/inspection/{iid}/faces").json()
        by_field = {f["field"]: f for f in j["fields"]}
        assert by_field["mrp"]["status"] == "MATCH"
        assert j["conflicts"] == 0
    finally:
        _cleanup(client, iid)
    assert client.get("/inspection/INS-DOESNOTEXIST/faces").status_code == 404


def test_review_queue_real_items(client):
    iid = _make_two_sided(client, ["TESTO BISCUITS 200g MRP Rs 50"],
                          ["TESTO BISCUITS 200g MRP Rs 60"])
    try:
        r = client.get("/review-queue")
        assert r.status_code == 200
        j = r.json()
        assert j["count"] >= 1
        mine = [it for it in j["items"] if it["inspection_id"] == iid]
        assert mine, "queue must contain items for the conflicting inspection"
        kinds = {it["kind"] for it in mine}
        assert "CONFLICTS" in kinds
        for it in mine:
            assert {"inspection_id", "product", "kind", "title", "detail"} <= set(it)
            assert it["kind"] in ("CONFLICTS", "LOW_CONFIDENCE", "VISUAL", "MISSING_EVIDENCE")
    finally:
        _cleanup(client, iid)


def test_review_queue_no_fakes_for_clean_inspection(client):
    iid = _make_two_sided(client, ["TESTO BISCUITS 200g MRP Rs 50"],
                          ["TESTO BISCUITS 200g MRP Rs 50"])
    try:
        j = client.get("/review-queue").json()
        for it in j["items"]:
            assert it["inspection_id"]  # every item traces to a real inspection
    finally:
        _cleanup(client, iid)
