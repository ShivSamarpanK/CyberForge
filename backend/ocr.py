"""OCR: PaddleOCR -> Tesseract fallback. NEVER fabricates text.

If no OCR engine is installed, returns empty text with engine='unavailable'
so downstream rules go to REVIEW (officer verifies on physical pack)
instead of passing on invented data.
"""
import os
import shutil

_paddle_instance = None

TESSERACT_CANDIDATES = [
    "tesseract",
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]

def _tesseract_cmd():
    for c in TESSERACT_CANDIDATES:
        p = shutil.which(c) or (c if os.path.exists(c) else None)
        if p:
            return p
    return None

def _paddle():
    global _paddle_instance
    if _paddle_instance is not None:
        return _paddle_instance
    try:
        from paddleocr import PaddleOCR
        _paddle_instance = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
    except Exception as e:
        print("PaddleOCR unavailable:", e)
        _paddle_instance = False
    return _paddle_instance

def _tesseract(path: str):
    """Word-level boxes via tesseract, grouped into lines. Returns None if unusable."""
    try:
        import cv2
        import numpy as np
        import pytesseract
        from PIL import Image
    except Exception as e:
        print("tesseract libs unavailable:", e)
        return None
    cmd = _tesseract_cmd()
    if not cmd:
        print("tesseract binary not found")
        return None
    pytesseract.pytesseract.tesseract_cmd = cmd
    try:
        img = cv2.imread(path)
        if img is None:
            return None
        # Preprocess for print on packaging: upscale small shots, denoise, threshold.
        h, w = img.shape[:2]
        if max(h, w) < 1200:
            img = cv2.resize(img, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray = cv2.fastNlMeansDenoising(gray, None, 8, 7, 21)
        _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        data = pytesseract.image_to_data(Image.fromarray(bw),
                                         config="--oem 1 --psm 6",
                                         output_type=pytesseract.Output.DICT)
        n = len(data.get("text", []))
        lines = {}
        for i in range(n):
            try: conf = float(data["conf"][i])
            except Exception: conf = -1.0
            txt = (data["text"][i] or "").strip()
            if not txt or conf < 30:
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            l, t, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
            e = lines.setdefault(key, {"words": [], "confs": [], "x0": l, "y0": t, "x1": l + w, "y1": t + h})
            e["words"].append(txt)
            e["confs"].append(conf / 100.0)
            e["x0"] = min(e["x0"], l); e["y0"] = min(e["y0"], t)
            e["x1"] = max(e["x1"], l + w); e["y1"] = max(e["y1"], t + h)
        out = []
        for e in lines.values():
            x0, y0, x1, y1 = e["x0"], e["y0"], e["x1"], e["y1"]
            out.append({"box": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
                        "text": " ".join(e["words"]),
                        "conf": round(sum(e["confs"]) / len(e["confs"]), 3)})
        full = " ".join(o["text"] for o in out)
        avg = round(sum(o["conf"] for o in out) / len(out), 3) if out else 0.0
        return {"text": full, "lines": out, "avg_conf": avg, "engine": "tesseract"}
    except Exception as e:
        print("tesseract OCR failed:", e)
        return None

def run_ocr(path: str):
    p = _paddle()
    if p:
        try:
            res = p.ocr(path, cls=True)
            lines = res[0] if res and res[0] else []
            out = []
            for box, (txt, conf) in lines:
                out.append({"box": [[float(x), float(y)] for x, y in box], "text": txt, "conf": float(conf)})
            full = " ".join(o["text"] for o in out)
            avg = round(sum(o["conf"] for o in out) / len(out), 3) if out else 0.0
            return {"text": full, "lines": out, "avg_conf": avg, "engine": "paddleocr"}
        except Exception as e:
            print("PaddleOCR run failed:", e)
    t = _tesseract(path)
    if t is not None:
        return t
    return {"text": "", "lines": [], "avg_conf": 0.0, "engine": "unavailable",
            "note": "No OCR engine installed (need PaddleOCR or Tesseract). Officer must read the pack manually."}
