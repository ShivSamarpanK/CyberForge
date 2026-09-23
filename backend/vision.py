import cv2, numpy as np, os

def quality_check(path: str):
    """Resize, grayscale, denoise, threshold, blur/brightness checks. Returns dict."""
    img = cv2.imread(path)
    if img is None:
        return {"status": "RETAKE", "reasons": ["Unreadable image file"], "blur": 0, "brightness": 0, "recommend_retake": True}
    h, w = img.shape[:2]
    # resize large images for pipeline
    scale = 1.0
    if max(h, w) > 1600:
        scale = 1600 / max(h, w)
        img = cv2.resize(img, (int(w*scale), int(h*scale)))
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    denoised = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)
    _, _th = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    contrast = float(np.std(gray))
    reasons = []
    if blur < 60: reasons.append(f"Image is blurred (sharpness {blur:.0f} < 60)")
    if brightness < 50: reasons.append(f"Too dark (brightness {brightness:.0f})")
    if brightness > 220: reasons.append(f"Overexposed (brightness {brightness:.0f})")
    # deskew hint
    coords = np.column_stack(np.where(_th < 128))
    angle = 0.0
    if len(coords) > 100:
        try:
            angle = float(cv2.minAreaRect(coords)[-1])
        except Exception:
            pass
    status = "OK" if not reasons else "RETAKE"
    # Extra diagnostics for the OCR pipeline (additive; rule-engine keys above unchanged).
    notes = []
    if max(h, w) < 600: notes.append(f"low resolution ({w}x{h}); OCR may be unreliable")
    if contrast < 30: notes.append(f"low contrast ({contrast:.0f})")
    if blur < 40 or max(h, w) < 320:
        image_quality = "POOR"
    elif notes or reasons:
        image_quality = "WARNING"
    else:
        image_quality = "OK"
    return {"status": status, "reasons": reasons, "blur": round(blur,1), "brightness": round(brightness,1),
            "deskew_angle": round(angle,2), "recommend_retake": bool(reasons),
            "width": w, "height": h, "contrast": round(contrast,1),
            "image_quality": image_quality, "quality_notes": notes,
            "note": "Preprocessed: resize+grayscale+denoise+Otsu threshold."}
