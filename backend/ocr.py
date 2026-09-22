"""PaddleOCR wrapper with graceful mock fallback (so prototype runs without heavy models)."""
import os

_ocr = None

def _load():
    global _ocr
    if _ocr is not None:
        return _ocr
    try:
        from paddleocr import PaddleOCR
        _ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
    except Exception as e:
        print("PaddleOCR unavailable, using mock:", e)
        _ocr = False
    return _ocr

def run_ocr(path: str):
    ocr = _load()
    if ocr:
        try:
            res = ocr.ocr(path, cls=True)
            lines = res[0] if res and res[0] else []
            out = []
            for box, (txt, conf) in lines:
                out.append({"box": [[float(x), float(y)] for x, y in box], "text": txt, "conf": float(conf)})
            full = " ".join(o["text"] for o in out)
            avg = round(sum(o["conf"] for o in out)/len(out), 3) if out else 0.0
            return {"text": full, "lines": out, "avg_conf": avg, "engine": "paddleocr"}
        except Exception as e:
            print("ocr fail, mock fallback:", e)
    # ---- mock fallback: plausible Indian pack text so demo flow works ----
    fname = os.path.basename(path).lower()
    mock_text = ("Aashirvaad Whole Wheat Atta Net Qty 5 kg MRP Rs. 275/- (incl. of all taxes) "
                 "Mfd by ITC Ltd, 37 J L Nehru Road Kolkata 700071 Best Before 6 months "
                 "Mfd 08/2026 Customer Care customercare@itc.in 1800-425-4444")
    if "back" in fname or "side" in fname:
        mock_text = ("NET QUANTITY: 5 kg MRP Rs. 275/- MFD: 08/2026 BEST BEFORE 6 MONTHS FROM MFG "
                     "Mfd & Pkd by ITC Limited, Kolkata 700071 Country of Origin: India "
                     "Customer Care: 1800-425-4444 customercare@itc.in Unit Sale Price Rs. 55/kg")
    boxes = [{"box": [[10, 10+i*30], [500, 10+i*30], [500, 35+i*30], [10, 35+i*30]],
              "text": t, "conf": 0.92} for i, t in enumerate(mock_text.split("  ")[:6])]
    return {"text": mock_text, "lines": boxes, "avg_conf": 0.92, "engine": "mock (PaddleOCR unavailable)"}
