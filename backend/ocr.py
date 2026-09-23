"""OCR: PaddleOCR -> Tesseract, with explicit status reporting.

Result contract (never fabricated):
{
  "text": str,               # concatenated line texts (may be "")
  "lines": [                 # one entry per OCR line, boxes in ORIGINAL image coords
    {"text": str, "conf": float 0..1, "box": [[x,y]x4],
     "side": str, "engine": str, "variant": str}
  ],
  "avg_conf": float,         # mean line confidence (0.0 when no lines)
  "engine": str,             # "paddleocr" | "tesseract" | "unavailable"
  "status": str,             # SUCCESS | NO_TEXT | ENGINE_UNAVAILABLE | OCR_ERROR | INVALID_IMAGE
  "error": str | None,       # human-readable reason when status != SUCCESS
  "preprocessing": str|None, # winning variant name
  "variants_tried": [...],   # per-variant scoring summary
  "image": {...},            # width/height/blur/brightness/contrast/image_quality diagnostics
}
"""
import ocr_health

STATUS_SUCCESS = "SUCCESS"
STATUS_NO_TEXT = "NO_TEXT"
STATUS_ENGINE_UNAVAILABLE = "ENGINE_UNAVAILABLE"
STATUS_OCR_ERROR = "OCR_ERROR"
STATUS_INVALID_IMAGE = "INVALID_IMAGE"

_paddle_instance = None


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


# ---------------------------------------------------------------- diagnostics
def image_diagnostics(bgr) -> dict:
    """Resolution / blur / brightness / contrast diagnostics. Never rejects."""
    import cv2
    import numpy as np
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))
    notes = []
    if max(h, w) < 600:
        notes.append(f"low resolution ({w}x{h}); OCR may be unreliable")
    if blur < 100:
        notes.append(f"soft/blurry (sharpness {blur:.0f})")
    if contrast < 30:
        notes.append(f"low contrast ({contrast:.0f})")
    if brightness < 50:
        notes.append("dark image")
    if brightness > 220:
        notes.append("overexposed image")
    if blur < 40 or max(h, w) < 320:
        quality = "POOR"
    elif notes:
        quality = "WARNING"
    else:
        quality = "OK"
    return {"width": w, "height": h, "blur": round(blur, 1),
            "brightness": round(brightness, 1), "contrast": round(contrast, 1),
            "image_quality": quality, "notes": notes}


# ------------------------------------------------------- preprocessing variants
def build_variants(bgr):
    """Return [(name, gray_image, scale)] where scale maps variant px back to
    original px (orig_coord = variant_coord / scale). Original is preserved;
    variants are derived copies only.

    Variants: original grayscale, contrast-enhanced (CLAHE), adaptive
    threshold, OTSU threshold, sharpened. Small images are upscaled first so
    Tesseract gets enough pixels (boxes are mapped back via `scale`).
    """
    import cv2
    import numpy as np
    h, w = bgr.shape[:2]
    # Upscale tiny shots (e.g. ~500x300) toward ~1000px on the long edge.
    scale = max(1.0, min(2.5, 1000.0 / max(1, max(h, w))))
    if scale > 1.0:
        base = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    else:
        base = bgr
    gray = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY)

    variants = [("original", gray, scale)]

    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    variants.append(("contrast-clahe", clahe.apply(gray), scale))

    adap = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                 cv2.THRESH_BINARY, 31, 10)
    variants.append(("adaptive-threshold", adap, scale))

    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    variants.append(("otsu-threshold", otsu, scale))

    blur = cv2.GaussianBlur(gray, (0, 0), 2.0)
    sharp = cv2.addWeighted(gray, 1.6, blur, -0.6, 0)
    variants.append(("sharpened", sharp, scale))
    return variants


def _group_lines(data, scale, side, engine, variant):
    """Group Tesseract word boxes into lines; map coords to ORIGINAL image."""
    lines = {}
    n = len(data.get("text", []))
    for i in range(n):
        try:
            conf = float(data["conf"][i])
        except Exception:
            conf = -1.0
        txt = (data["text"][i] or "").strip()
        if not txt or conf < 30:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        l, t, w, h = (float(data["left"][i]), float(data["top"][i]),
                      float(data["width"][i]), float(data["height"][i]))
        e = lines.setdefault(key, {"words": [], "confs": [], "x0": l, "y0": t,
                                   "x1": l + w, "y1": t + h})
        e["words"].append(txt)
        e["confs"].append(conf / 100.0)
        e["x0"] = min(e["x0"], l)
        e["y0"] = min(e["y0"], t)
        e["x1"] = max(e["x1"], l + w)
        e["y1"] = max(e["y1"], t + h)
    out = []
    for e in lines.values():
        x0, y0, x1, y1 = (round(e["x0"] / scale, 1), round(e["y0"] / scale, 1),
                          round(e["x1"] / scale, 1), round(e["y1"] / scale, 1))
        out.append({"text": " ".join(e["words"]),
                    "conf": round(sum(e["confs"]) / len(e["confs"]), 3),
                    "box": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
                    "side": side, "engine": engine, "variant": variant})
    # deterministic reading order: top-to-bottom, then left-to-right
    out.sort(key=lambda o: (min(p[1] for p in o["box"]), min(p[0] for p in o["box"])))
    return out


def _score(lines):
    words = sum(len(o["text"].split()) for o in lines)
    chars = sum(len(o["text"]) for o in lines)
    avg = round(sum(o["conf"] for o in lines) / len(lines), 3) if lines else 0.0
    return {"words": words, "chars": chars, "avg_conf": avg}


def _run_tesseract_variants(bgr, side):
    """Run Tesseract over all variants, keep the strongest result."""
    import pytesseract
    from PIL import Image
    from ocr_health import detect_tesseract_binary
    cmd = detect_tesseract_binary()
    if not cmd.get("found"):
        return None
    pytesseract.pytesseract.tesseract_cmd = cmd["path"]
    tried = []
    best = None  # (sort_key, variant_name, lines)
    for name, img, scale in build_variants(bgr):
        try:
            data = pytesseract.image_to_data(
                Image.fromarray(img), config="--oem 1 --psm 6",
                output_type=pytesseract.Output.DICT)
        except Exception as e:
            tried.append({"variant": name, "words": 0, "chars": 0,
                          "avg_conf": 0.0, "error": f"{type(e).__name__}: {e}"})
            continue
        lines = _group_lines(data, scale, side, "tesseract", name)
        s = _score(lines)
        tried.append({"variant": name, **s})
        key = (s["words"], s["avg_conf"], s["chars"])
        if best is None or key > best[0]:
            best = (key, name, lines)
    if best is None:
        return {"lines": [], "tried": tried,
                "error": "Tesseract failed on every preprocessing variant."}
    return {"lines": best[2], "tried": tried, "winner": best[1], "error": None}


def _empty_result(engine, status, error, diag=None, tried=None):
    return {"text": "", "lines": [], "avg_conf": 0.0, "engine": engine,
            "status": status, "error": error, "preprocessing": None,
            "variants_tried": tried or [], "image": diag}


def run_ocr(path: str, side: str = "") -> dict:
    """Run OCR on an image file. Never raises, never fabricates text."""
    import cv2
    try:
        bgr = cv2.imread(path)
    except Exception as e:
        return _empty_result("unavailable", STATUS_INVALID_IMAGE,
                             f"Could not read image file: {type(e).__name__}: {e}")
    if bgr is None:
        return _empty_result("unavailable", STATUS_INVALID_IMAGE,
                             "Unreadable image file (cv2 could not decode it).")
    diag = image_diagnostics(bgr)

    # --- PaddleOCR (optional, original-coordinate boxes) ---
    if ocr_health.detect_paddleocr().get("installed"):
        p = _paddle()
        if p:
            try:
                res = p.ocr(path, cls=True)
                raw = res[0] if res and res[0] else []
                lines = []
                for box, (txt, conf) in raw:
                    if not (txt or "").strip():
                        continue
                    lines.append({
                        "text": txt, "conf": round(float(conf), 3),
                        "box": [[round(float(x), 1), round(float(y), 1)] for x, y in box],
                        "side": side, "engine": "paddleocr", "variant": "original"})
                lines.sort(key=lambda o: (min(p[1] for p in o["box"]), min(p[0] for p in o["box"])))
                if lines:
                    full = " ".join(o["text"] for o in lines)
                    avg = round(sum(o["conf"] for o in lines) / len(lines), 3)
                    return {"text": full, "lines": lines, "avg_conf": avg,
                            "engine": "paddleocr", "status": STATUS_SUCCESS,
                            "error": None, "preprocessing": "original",
                            "variants_tried": [{**_score(lines), "variant": "original"}],
                            "image": diag}
                return _empty_result("paddleocr", STATUS_NO_TEXT,
                                     "PaddleOCR ran but detected no text lines.", diag)
            except Exception as e:
                print("PaddleOCR run failed:", e)
                # fall through to Tesseract rather than failing outright
    else:
        print("PaddleOCR not installed; using Tesseract path.")

    # --- Tesseract (needs python package + executable) ---
    py = ocr_health.detect_pytesseract()
    binary = ocr_health.detect_tesseract_binary()
    if not py.get("installed") or not binary.get("found"):
        reasons = "; ".join(x for x in
                            [None if py.get("installed") else
                             f"pytesseract package: {py.get('reason')}",
                             None if binary.get("found") else
                             f"tesseract executable: {binary.get('reason')}"] if x)
        return _empty_result("unavailable", STATUS_ENGINE_UNAVAILABLE,
                             f"No OCR engine usable. {reasons} "
                             "Officer must read the pack manually.", diag)
    try:
        out = _run_tesseract_variants(bgr, side)
    except Exception as e:
        return _empty_result("tesseract", STATUS_OCR_ERROR,
                             f"OCR crashed: {type(e).__name__}: {e}", diag)
    if out is None:  # defensive; already covered above
        return _empty_result("unavailable", STATUS_ENGINE_UNAVAILABLE,
                             "Tesseract executable disappeared mid-run.", diag)
    if out.get("error") and not out["lines"]:
        return _empty_result("tesseract", STATUS_OCR_ERROR, out["error"], diag,
                             out.get("tried"))
    if not out["lines"]:
        return _empty_result("tesseract", STATUS_NO_TEXT,
                             "OCR ran on all preprocessing variants but detected no text. "
                             "Retake the photo clearly or enter declarations manually.",
                             diag, out.get("tried"))
    full = " ".join(o["text"] for o in out["lines"])
    avg = round(sum(o["conf"] for o in out["lines"]) / len(out["lines"]), 3)
    return {"text": full, "lines": out["lines"], "avg_conf": avg,
            "engine": "tesseract", "status": STATUS_SUCCESS, "error": None,
            "preprocessing": out.get("winner"), "variants_tried": out.get("tried"),
            "image": diag}
