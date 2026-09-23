"""OCR / AI dependency detection. Single source of truth.

Used by ocr.py (engine selection) and GET /system/health (status display).
Never raises: every probe is wrapped so the backend keeps running even
when optional dependencies are missing.
"""
import os
import shutil

# Standard Windows install locations (checked only if PATH/env miss).
_WINDOWS_TESSERACT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]


def detect_pytesseract() -> dict:
    """Is the pytesseract *Python package* importable?"""
    try:
        import pytesseract  # noqa: F401
        return {"installed": True}
    except Exception as e:
        return {"installed": False, "reason": f"{type(e).__name__}: {e}"}


def detect_tesseract_binary() -> dict:
    """Is the Tesseract *executable* reachable? Checks TESSERACT_CMD env,
    then PATH, then common Windows install locations."""
    env_cmd = (os.getenv("TESSERACT_CMD") or "").strip()
    if env_cmd:
        if os.path.exists(env_cmd):
            return {"found": True, "path": env_cmd, "source": "TESSERACT_CMD"}
        return {"found": False, "path": None, "source": "TESSERACT_CMD",
                "reason": f"TESSERACT_CMD points to missing file: {env_cmd}"}
    on_path = shutil.which("tesseract")
    if on_path:
        return {"found": True, "path": on_path, "source": "PATH"}
    for p in _WINDOWS_TESSERACT_PATHS:
        if os.path.exists(p):
            return {"found": True, "path": p, "source": "windows-default"}
    return {"found": False, "path": None, "source": None,
            "reason": "Tesseract executable not on PATH, TESSERACT_CMD unset, "
                      "and not found in standard Windows locations."}


def detect_paddleocr() -> dict:
    try:
        import paddleocr  # noqa: F401
        return {"installed": True}
    except Exception as e:
        return {"installed": False, "reason": f"{type(e).__name__}: {e}"}


def detect_gemini() -> dict:
    """Package installed AND API key configured?"""
    try:
        import google.generativeai  # noqa: F401
    except Exception as e:
        return {"configured": False, "package": False,
                "reason": f"package missing ({type(e).__name__})"}
    if not (os.getenv("GEMINI_API_KEY") or "").strip():
        return {"configured": False, "package": True,
                "reason": "package installed but GEMINI_API_KEY is not set"}
    return {"configured": True, "package": True}


def detect_opencv() -> dict:
    try:
        import cv2
        return {"available": True, "version": getattr(cv2, "__version__", "?")}
    except Exception as e:
        return {"available": False, "reason": f"{type(e).__name__}: {e}"}


def tesseract_version(binary_path: str | None) -> str | None:
    if not binary_path:
        return None
    try:
        import subprocess
        out = subprocess.run([binary_path, "--version"],
                             capture_output=True, text=True, timeout=15)
        first = (out.stdout or "").strip().splitlines()
        return first[0] if first else None
    except Exception:
        return None


def health_report() -> dict:
    py = detect_pytesseract()
    binary = detect_tesseract_binary()
    paddle = detect_paddleocr()
    gemini = detect_gemini()
    cv = detect_opencv()
    tesseract_usable = bool(py.get("installed") and binary.get("found"))
    paddle_usable = bool(paddle.get("installed"))
    if tesseract_usable:
        selected = "tesseract"
    elif paddle_usable:
        selected = "paddleocr"
    else:
        selected = "none"
    return {
        "tesseract_python": py.get("installed", False),
        "tesseract_binary": binary.get("found", False),
        "tesseract_binary_path": binary.get("path"),
        "tesseract_binary_source": binary.get("source"),
        "tesseract_version": tesseract_version(binary.get("path")),
        "tesseract_unavailable_reason": None if tesseract_usable else "; ".join(
            x for x in [py.get("reason"), binary.get("reason")] if x) or None,
        "paddleocr": paddle_usable,
        "gemini": gemini.get("configured", False),
        "gemini_detail": ("configured" if gemini.get("configured")
                          else gemini.get("reason")),
        "opencv": cv.get("available", False),
        "opencv_version": cv.get("version"),
        "selected_ocr_engine": selected,
    }
