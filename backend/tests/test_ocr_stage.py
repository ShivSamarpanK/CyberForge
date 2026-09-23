"""Stage-1 OCR tests. No Gemini calls (no API key set; package absent)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np
import pytest

import ocr
import ocr_health
import extraction
from extraction import FIELDS, field_value, flatten

TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tmp")
os.makedirs(TMP, exist_ok=True)


def _img(name, draw=None, size=(800, 600), color=255):
    p = os.path.join(TMP, name)
    img = np.ones((size[1], size[0], 3), dtype=np.uint8) * color
    if draw:
        draw(img)
    cv2.imwrite(p, img)
    return p


def _text_img(name, lines, size=(900, 500)):
    def draw(img):
        y = 90
        for ln in lines:
            cv2.putText(img, ln, (40, y), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 0, 0), 3)
            y += 90
    return _img(name, draw, size)


# ---------------------------------------------------------- engine detection
def test_health_shape():
    h = ocr_health.health_report()
    for k in ("tesseract_python", "tesseract_binary", "paddleocr", "gemini",
              "selected_ocr_engine"):
        assert k in h, k
    assert h["selected_ocr_engine"] in ("tesseract", "paddleocr", "none")


def test_tesseract_detected_here():
    # This dev machine has the binary; documents the real environment.
    b = ocr_health.detect_tesseract_binary()
    assert b["found"] and b["path"]
    assert ocr_health.detect_pytesseract()["installed"]


def test_gemini_not_claimed():
    os.environ.pop("GEMINI_API_KEY", None)
    g = ocr_health.detect_gemini()
    assert g["configured"] is False


# ---------------------------------------------------------- failure handling
def test_invalid_image_status():
    r = ocr.run_ocr(os.path.join(TMP, "does-not-exist.jpg"), side="front")
    assert r["status"] == ocr.STATUS_INVALID_IMAGE
    assert r["text"] == "" and r["lines"] == []
    assert r["error"]


def test_engine_unavailable_no_crash(monkeypatch):
    monkeypatch.setattr(ocr_health, "detect_paddleocr", lambda: {"installed": False})
    monkeypatch.setattr(ocr_health, "detect_pytesseract", lambda: {"installed": False, "reason": "x"})
    monkeypatch.setattr(ocr_health, "detect_tesseract_binary",
                        lambda: {"found": False, "reason": "no binary"})
    p = _text_img("unavail.jpg", ["HELLO"])
    r = ocr.run_ocr(p, side="front")
    assert r["status"] == ocr.STATUS_ENGINE_UNAVAILABLE
    assert r["engine"] == "unavailable"
    assert "reason" in (r["error"] or "").lower() or r["error"]


def test_empty_ocr_status():
    p = _img("blank.jpg")  # plain white
    r = ocr.run_ocr(p, side="front")
    assert r["status"] in (ocr.STATUS_NO_TEXT, ocr.STATUS_SUCCESS)
    if r["status"] == ocr.STATUS_NO_TEXT:
        assert r["text"] == "" and r["error"]
    assert r["engine"] in ("tesseract", "paddleocr")


# ---------------------------------------------------------- successful OCR
def test_successful_ocr_and_boxes():
    p = _text_img("mrp.jpg", ["BRITANNIA BISCUITS 200g", "MRP Rs 50.00"])
    r = ocr.run_ocr(p, side="front")
    assert r["status"] == ocr.STATUS_SUCCESS, r
    assert "BISCUIT" in r["text"].upper()
    assert r["avg_conf"] > 0
    assert r["preprocessing"]  # a winning variant was selected
    assert r["variants_tried"]
    H, W = 500, 900
    for ln in r["lines"]:
        assert ln["side"] == "front" and ln["engine"] == r["engine"]
        assert ln["text"].strip()
        xs = [pt[0] for pt in ln["box"]]
        ys = [pt[1] for pt in ln["box"]]
        # boxes refer to ORIGINAL image coordinates
        assert min(xs) >= 0 and max(xs) <= W, ln["box"]
        assert min(ys) >= 0 and max(ys) <= H, ln["box"]


def test_lowres_image_warns_not_rejects():
    small = np.ones((300, 500, 3), dtype=np.uint8) * 255
    cv2.putText(small, "MRP Rs 25", (30, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    p = os.path.join(TMP, "small.jpg")
    cv2.imwrite(p, small)
    r = ocr.run_ocr(p, side="side")
    assert r["image"]["width"] == 500 and r["image"]["height"] == 300
    assert r["image"]["image_quality"] in ("OK", "WARNING", "POOR")
    assert "blur" in r["image"] and "contrast" in r["image"] and "brightness" in r["image"]
    # never auto-rejected with an error status purely for size
    assert r["status"] in (ocr.STATUS_SUCCESS, ocr.STATUS_NO_TEXT)


# ---------------------------------------------------------- extraction
def _rich(text):
    lines = [{"text": t, "conf": 0.9,
              "box": [[0, 0], [10, 0], [10, 10], [0, 10]], "side": "front",
              "engine": "tesseract", "variant": "original"}
             for t in text.split("\n")]
    return extraction.extract_fields("", ocr_lines=lines,
                                     ocr_meta={"engine": "tesseract", "status": "SUCCESS"})


def test_mrp_variants():
    for txt, want in [("MRP Rs. 275", "275"), ("M.R.P. Rs 99.50", "99.50"),
                      ("MRP ₹ 45", "45"), ("MRP: Rs 50.00 (incl taxes)", "50.00"),
                      ("50.00 Rs.", "50.00")]:
        rich = _rich(txt)
        assert field_value(rich, "mrp") == want, (txt, rich["mrp"])
        assert rich["mrp"]["source"] == "OCR"
        assert rich["mrp"]["evidence"] and rich["mrp"]["evidence"]["box"]


def test_quantity_units():
    for txt, v, u in [("Net Qty 5 kg", "5", "kg"), ("NET WEIGHT 200 g", "200", "g"),
                      ("Net 500 mg", "500", "mg"), ("Net Qty 1 L", "1", "L"),
                      ("NET 750 ml", "750", "ml")]:
        rich = _rich(txt)
        assert field_value(rich, "net_quantity") == v, (txt, rich["net_quantity"])
        assert field_value(rich, "net_quantity_unit").lower() == u.lower()


def test_dates_phones_email_pin():
    rich = _rich("MFD 08/2026\nBest Before 6 months\nCustomer Care 1800-425-4444\n"
                 "customercare@itc.in\nMfd by ITC Ltd, 37 J L Nehru Road Kolkata 700071")
    assert field_value(rich, "manufacture_date") == "08/2026"
    assert "6 month" in field_value(rich, "best_before")
    assert "1800" in field_value(rich, "phone")
    assert field_value(rich, "email") == "customercare@itc.in"
    assert "700071" in field_value(rich, "manufacturer_address")
    assert "ITC" in field_value(rich, "manufacturer")


def test_missing_fields_never_invented():
    rich = _rich("BISCUITS 200g")
    assert field_value(rich, "mrp") == ""
    assert field_value(rich, "email") == ""
    assert rich["mrp"] == {"value": "", "source": "", "confidence": 0.0, "evidence": None}
    flat = flatten(rich)
    assert set(flat) == set(FIELDS)


def test_empty_corpus_no_gemini():
    os.environ.pop("GEMINI_API_KEY", None)
    rich = extraction.extract_fields("", ocr_lines=[])
    assert rich["_meta"]["engine"] == "no-ocr-text"
    assert rich["_meta"]["gemini_used"] is False
    assert all(field_value(rich, k) == "" for k in FIELDS)


def test_gemini_malformed_rejected(monkeypatch):
    import types
    fake = types.ModuleType("google.generativeai")

    class _Resp:
        text = "not json at all"

    class _Model:
        def __init__(self, *a, **k): pass

        def generate_content(self, *a, **k): return _Resp()

    fake.GenerativeModel = _Model
    fake.configure = lambda **k: None
    gpkg = types.ModuleType("google")
    monkeypatch.setitem(sys.modules, "google", gpkg)
    monkeypatch.setitem(sys.modules, "google.generativeai", fake)
    monkeypatch.setattr(ocr_health, "detect_gemini",
                        lambda: {"configured": True, "package": True})
    rich = extraction.extract_fields("MRP Rs 10",
                                     ocr_lines=[{"text": "MRP Rs 10", "conf": 0.9,
                                                 "box": [[0, 0], [1, 0], [1, 1], [0, 1]],
                                                 "side": "front", "engine": "t",
                                                 "variant": "original"}],
                                     ocr_meta={"engine": "t", "status": "SUCCESS"})
    assert rich["_meta"]["gemini_used"] is False
    assert field_value(rich, "mrp") == "10"  # deterministic fallback still works


# ---------------------------------------------------------- API wiring
def test_health_endpoint_and_analyze_e2e(apiclient):
    import database
    c = apiclient
    h = c.get("/system/health").json()
    assert h["selected_ocr_engine"] in ("tesseract", "paddleocr", "none")
    assert "tesseract_binary" in h and "gemini" in h

    p = _text_img("e2e.jpg", ["PARLE BISCUITS 500g", "MRP Rs 40.00"])
    with open(p, "rb") as fh:
        r = c.post("/inspection/analyze", files={"front": ("front.jpg", fh, "image/jpeg")},
                   data={"officer": "TestOCR", "product_hint": ""})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ocr"][0]["status"] == "SUCCESS"
    assert j["ocr"][0]["engine"] == "tesseract"
    assert "PARLE" in j["ocr"][0]["text"].upper()
    mrp = j["fields"]["mrp"]
    assert mrp["value"] == "40.00" and mrp["source"] == "OCR"
    assert mrp["evidence"] and mrp["evidence"]["box"]  # exact provenance, not keyword guess
    assert any(f["rule_id"] == "LM-6-1-e" and f["evidence"] for f in j["findings"])

    iid = j["inspection_id"]
    u = c.put(f"/inspection/{iid}/fields", json={"fields": {"product_name": "Parle Biscuits"}})
    assert u.status_code == 200
    assert u.json()["fields"]["product_name"]["source"] == "OFFICER"

    db = database.conn()
    for tbl, col in (("findings", "inspection_id"), ("ocr_results", "inspection_id"),
                     ("images", "inspection_id"), ("extracted_fields", "inspection_id")):
        db.execute(f"DELETE FROM {tbl} WHERE {col}=?", (iid,))
    db.execute("DELETE FROM inspections WHERE id=?", (iid,))
    db.commit()
    db.close()
