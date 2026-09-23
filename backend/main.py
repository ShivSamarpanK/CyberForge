import os, json, uuid, datetime, shutil, logging
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from database import conn, init_db
from vision import quality_check
from ocr import run_ocr
from extraction import extract_fields, flatten, field_value, apply_officer_values
from rule_engine import evaluate
from evidence import link_evidence, attach_extraction_evidence
from quantity import compare_quantities
from report import build_pdf
import ocr_health
import auth as auth_mod
import re

log = logging.getLogger("metrisure")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

UPLOAD = os.path.join(os.path.dirname(__file__), "uploads")
REPORT_DIR = os.path.join(os.path.dirname(__file__), "reports")
os.makedirs(UPLOAD, exist_ok=True); os.makedirs(REPORT_DIR, exist_ok=True)

ALLOWED_ORIGINS = [o.strip() for o in
                   os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
                   if o.strip()]

app = FastAPI(title="MetriSure API")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
init_db()

class LoginIn(BaseModel):
    email: str; password: str


def _bearer_token(request: Request) -> str:
    """Token from Authorization: Bearer header, or ?token= query (used by
    <img> evidence tags which cannot set headers)."""
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.query_params.get("token") or "").strip()


def require_officer(request: Request) -> dict:
    """Dependency: valid, non-expired session. 401 otherwise (never 500)."""
    token = _bearer_token(request)
    if not token:
        raise HTTPException(401, "Authentication required. Please log in.")
    c = conn()
    try:
        sess = auth_mod.lookup_session(c, token)
    finally:
        c.close()
    if not sess:
        raise HTTPException(401, "Session invalid or expired. Please log in again.")
    return {"email": sess["email"], "officer": sess["officer"]}


@app.post("/auth/login")
def login(b: LoginIn):
    email = (b.email or "").strip().lower()
    c = conn()
    u = c.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    c.close()
    if u is None or not auth_mod.verify_password(b.password or "", u["password"] or ""):
        log.warning("failed login attempt for %s", email)
        raise HTTPException(401, "Invalid email or password.")
    c = conn()
    try:
        sess = auth_mod.create_session(c, email, u["name"])
    finally:
        c.close()
    log.info("login ok for %s", email)
    return {"ok": True, **sess}


@app.post("/auth/logout")
def logout(request: Request):
    token = _bearer_token(request)
    if token:
        c = conn()
        try:
            auth_mod.revoke_session(c, token)
        finally:
            c.close()
    return {"ok": True}


@app.get("/auth/me")
def me(user: dict = Depends(require_officer)):
    return {"ok": True, **user}
class CompareIn(BaseModel):
    inspection_id: str; listing: dict
class PhysicalIn(BaseModel):
    inspection_id: str; declared_quantity: str; actual_quantity: str
class VerifyIn(BaseModel):
    officer: str = "Officer"
    pdp_confirmed: bool | None = None
    readability_confirmed: bool | None = None


MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(8 * 1024 * 1024)))
ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _new_inspection_id() -> str:
    return "INS-" + uuid.uuid4().hex[:12].upper()


def _validate_upload(up: UploadFile, side: str) -> tuple[bytes, str]:
    """Validate an uploaded file: MIME, extension, size, decodability,
    dimensions. Returns (raw_bytes, safe_ext). Raises 400/413 otherwise."""
    ctype = (up.content_type or "").lower()
    if not (ctype.startswith("image/") or ctype == "application/octet-stream"):
        raise HTTPException(400, f"Invalid file for '{side}': not an image upload.")
    raw = up.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, f"File for '{side}' exceeds "
                                 f"{MAX_UPLOAD_BYTES // (1024*1024)} MB limit.")
    if len(raw) < 100:
        raise HTTPException(400, f"File for '{side}' is empty or corrupt.")
    import cv2
    import numpy as np
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, f"File for '{side}' could not be decoded as an image.")
    h, w = img.shape[:2]
    if min(h, w) < 32 or max(h, w) > 8000:
        raise HTTPException(400, f"File for '{side}': unsupported dimensions {w}x{h}.")
    # Extension from validated content, never from the client filename.
    ext = ".jpg"
    if raw[:8].startswith(b"\x89PNG"):
        ext = ".png"
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        ext = ".webp"
    return raw, ext


@app.get("/uploads/{name}")
def serve_upload(name: str, user: dict = Depends(require_officer)):
    """Evidence files require authentication. Traversal-safe: basename only,
    must resolve inside the uploads directory."""
    safe = os.path.basename(name or "")
    if not safe or os.path.splitext(safe)[1].lower() not in ALLOWED_EXTS:
        raise HTTPException(404, "Evidence file not found.")
    path = os.path.realpath(os.path.join(UPLOAD, safe))
    if not path.startswith(os.path.realpath(UPLOAD) + os.sep) or not os.path.isfile(path):
        raise HTTPException(404, "Evidence file not found.")
    return FileResponse(path)


def _normalize_rich(stored):
    """Wrap legacy flat string fields into rich records (source unknown)."""
    from extraction import FIELDS
    rich = {}
    for k in FIELDS:
        v = (stored or {}).get(k, "")
        if isinstance(v, dict):
            rich[k] = v
        elif str(v or "").strip():
            rich[k] = {"value": str(v), "source": "OCR", "confidence": 0.5,
                       "evidence": None}
        else:
            rich[k] = {"value": "", "source": "", "confidence": 0.0,
                       "evidence": None}
    for k, v in (stored or {}).items():
        if k not in rich:
            rich[k] = v
    return rich


def _field_meta(rich):
    meta = {}
    for k, rec in (rich or {}).items():
        if isinstance(rec, dict) and "value" in rec:
            meta[k] = {"source": rec.get("source", ""),
                       "confidence": rec.get("confidence", 0.0)}
    return meta


def _verification_flags(iid):
    c = conn()
    try:
        rows = c.execute("SELECT kind, confirmed FROM verification_checks WHERE inspection_id=?",
                         (iid,)).fetchall()
    except Exception:
        rows = []
    c.close()
    return {r["kind"] + "_confirmed": bool(r["confirmed"]) for r in rows}


def _load_eval_context(iid):
    """Flat fields + meta + ocr text/lines + verification for re-evaluation."""
    d = one(iid)
    rich = _normalize_rich(d.get("fields", {}))
    lines, texts = [], []
    for o in d.get("ocr", []):
        texts.append(o.get("text") or "")
        for ln in (o.get("boxes") or []):
            lines.append({**ln, "side": o.get("side")})
    return {"flat": flatten(rich), "rich": rich, "meta": _field_meta(rich),
            "ocr_text": " ".join(texts), "lines": lines,
            "verification": _verification_flags(iid), "stored": d}


def _insert_findings(c, iid, findings):
    """Persist findings with name/source/confidence; falls back to legacy
    columns on databases predating the migration."""
    for f in findings:
        try:
            c.execute("INSERT INTO findings (inspection_id,rule_id,reference,name,status,detected_value,explanation,evidence_json,source,confidence) VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (iid, f["rule_id"], f["reference"], f.get("name", ""), f["status"],
                       f["detected_value"], f["explanation"], json.dumps(f.get("evidence", [])),
                       f.get("source", ""), f.get("confidence", 0.0)))
        except Exception:
            c.execute("INSERT INTO findings (inspection_id,rule_id,reference,status,detected_value,explanation,evidence_json) VALUES (?,?,?,?,?,?,?)",
                      (iid, f["rule_id"], f["reference"], f["status"], f["detected_value"],
                       f["explanation"], json.dumps(f.get("evidence", []))))


def _store_evaluation(iid, flat, rich, findings, verdict, coverage, nba, product_fallback=""):
    c = conn()
    c.execute("INSERT OR REPLACE INTO extracted_fields VALUES (?,?)", (iid, json.dumps(rich)))
    c.execute("DELETE FROM findings WHERE inspection_id=?", (iid,))
    _insert_findings(c, iid, findings)
    pname = flat.get("product_name") or product_fallback
    c.execute("UPDATE inspections SET product_name=?, verdict=?, coverage=?, next_action=? WHERE id=?",
              (pname, verdict, coverage, nba, iid))
    c.commit(); c.close()

@app.get("/system/health")
def system_health():
    """OCR / dependency health. Reports what is actually installed and which
    OCR engine will be used. Never claims an engine that is absent."""
    h = ocr_health.health_report()
    c = conn()
    try:
        n = c.execute("SELECT COUNT(*) n FROM inspections").fetchone()["n"]
        h["database"] = {"ok": True, "inspections": n, "backend": "sqlite"}
    except Exception as e:
        h["database"] = {"ok": False, "reason": f"{type(e).__name__}: {e}"}
    finally:
        c.close()
    return h

@app.get("/rules")
def rules():
    c = conn(); rows = c.execute("SELECT * FROM rules").fetchall(); c.close()
    return [dict(r) for r in rows]

@app.get("/dashboard/stats")
def dashboard_stats(user: dict = Depends(require_officer)):
    """All dashboard numbers from the real database. No fixed dates, no
    hardcoded categories, no fake trend points. Zero-data state returns zeros
    and empty series."""
    c = conn()
    today = datetime.datetime.now().date().isoformat()
    counts = {r["verdict"]: r["n"] for r in
              c.execute("SELECT verdict, COUNT(*) n FROM inspections GROUP BY verdict").fetchall()}
    total = c.execute("SELECT COUNT(*) n FROM inspections").fetchone()["n"]
    today_n = c.execute("SELECT COUNT(*) n FROM inspections WHERE substr(created_at,1,10)=?",
                        (today,)).fetchone()["n"]
    days = [(datetime.datetime.now().date() - datetime.timedelta(days=i)).isoformat()
            for i in range(6, -1, -1)]
    trend = []
    for dday in days:
        n = c.execute("SELECT COUNT(*) n FROM inspections WHERE substr(created_at,1,10)=?",
                      (dday,)).fetchone()["n"]
        trend.append({"date": dday, "day": dday[5:], "n": n})
    catmap = {r["rule_id"]: (r["category"] or "Other") for r in
              c.execute("SELECT rule_id, category FROM rules").fetchall()}
    cats: dict = {}
    for f in c.execute("SELECT rule_id FROM findings WHERE status IN ('FAIL','REVIEW')").fetchall():
        cat = catmap.get(f["rule_id"], "Other")
        cats[cat] = cats.get(cat, 0) + 1
    with_ev = without_ev = 0
    for f in c.execute("SELECT evidence_json FROM findings").fetchall():
        try:
            ev = json.loads(f["evidence_json"] or "[]")
            if ev:
                with_ev += 1
            else:
                without_ev += 1
        except Exception:
            without_ev += 1
    c.close()
    return {"today": today, "today_count": today_n, "total": total,
            "pass": counts.get("PASS", 0), "fail": counts.get("FAIL", 0),
            "review": counts.get("REVIEW", 0), "trend": trend,
            "categories": [{"n": k, "v": v} for k, v in sorted(cats.items(), key=lambda x: -x[1])],
            "evidence": {"with_evidence": with_ev, "without_evidence": without_ev}}

@app.get("/inspections")
def inspections(user: dict = Depends(require_officer)):
    c = conn()
    rows = c.execute("SELECT * FROM inspections ORDER BY created_at DESC").fetchall()
    out = []
    for r in rows:
        d = dict(r)
        fs = c.execute("SELECT * FROM findings WHERE inspection_id=?", (d["id"],)).fetchall()
        d["findings"] = [dict(f) for f in fs]
        out.append(d)
    c.close()
    return out

@app.get("/inspection/{iid}")
def one(iid: str, user: dict | None = Depends(require_officer)):
    c = conn()
    r = c.execute("SELECT * FROM inspections WHERE id=?", (iid,)).fetchone()
    if not r: c.close(); raise HTTPException(404, "Not found")
    d = dict(r)
    d["images"] = [dict(x) for x in c.execute("SELECT * FROM images WHERE inspection_id=?", (iid,)).fetchall()]
    for im in d["images"]:
        try:
            im["url"] = f"/uploads/{os.path.basename(im.get('path') or '')}"
        except Exception:
            im["url"] = ""
    ocrs = [dict(x) for x in c.execute("SELECT * FROM ocr_results WHERE inspection_id=?", (iid,)).fetchall()]
    for o in ocrs:
        try: o["boxes"] = json.loads(o.get("boxes_json") or "[]")
        except Exception: o["boxes"] = []
    d["ocr"] = ocrs
    ef = c.execute("SELECT * FROM extracted_fields WHERE inspection_id=?", (iid,)).fetchone()
    try: d["fields"] = json.loads(ef["fields_json"]) if ef else {}
    except Exception: d["fields"] = {}
    d["findings"] = [dict(f) for f in c.execute("SELECT * FROM findings WHERE inspection_id=?", (iid,)).fetchall()]
    for f in d["findings"]:
        try: f["evidence"] = json.loads(f.get("evidence_json") or "[]")
        except Exception: f["evidence"] = []
    for k in ("images_json","listing_json","physical_json"):
        try: d[k] = json.loads(d.get(k) or "null")
        except Exception: pass
    c2 = conn()
    try:
        d["audit"] = [dict(a) for a in c2.execute(
            "SELECT * FROM audit_trail WHERE inspection_id=? ORDER BY id", (iid,)).fetchall()]
    except Exception:
        d["audit"] = []
    try:
        d["verifications"] = {r["kind"]: {"confirmed": bool(r["confirmed"]),
                                          "officer": r["officer"],
                                          "checked_at": r["checked_at"]}
                              for r in c2.execute(
                                  "SELECT * FROM verification_checks WHERE inspection_id=?",
                                  (iid,)).fetchall()}
    except Exception:
        d["verifications"] = {}
    c2.close()
    c.close()
    return d

@app.post("/inspection/analyze")
async def analyze(request: Request, front: UploadFile = File(None), back: UploadFile = File(None),
                  side: UploadFile = File(None), officer: str = Form(""),
                  product_hint: str = Form(""),
                  is_imported: bool = Form(False), is_wholesale: bool = Form(False),
                  user: dict = Depends(require_officer)):
    officer_name = user["officer"]
    iid = _new_inspection_id()
    saved, all_lines, combined, qualities, ocr_sides = [], [], "", {}, []
    for label, f in (("front", front), ("back", back), ("side", side)):
        if f is None or not (f.filename or ""):
            continue
        raw, ext = _validate_upload(f, label)
        # Safe server-side filename: full UUID + side + validated extension.
        # The original client filename is never trusted or used.
        fname = f"{uuid.uuid4().hex}_{label}{ext}"
        p = os.path.join(UPLOAD, fname)
        with open(p, "wb") as out:
            out.write(raw)
        log.info("upload %s %s (%d bytes) for %s", label, fname, len(raw), iid)
        q = quality_check(p)
        qualities[label] = q
        o = run_ocr(p, side=label)
        entry = {"side": label, "path": p, "url": f"/uploads/{os.path.basename(p)}",
                 "ocr_engine": o.get("engine", ""), "ocr_status": o.get("status", ""),
                 "ocr_variant": o.get("preprocessing"), "ocr_conf": o.get("avg_conf", 0.0),
                 "quality": {"status": q.get("status"), "image_quality": q.get("image_quality")}}
        saved.append(entry)
        all_lines += o["lines"]
        combined += " " + o["text"]
        ocr_sides.append({"side": label, "engine": o.get("engine", ""),
                          "status": o.get("status", ""), "error": o.get("error"),
                          "preprocessing": o.get("preprocessing"),
                          "variants_tried": o.get("variants_tried", []),
                          "text": o["text"], "avg_conf": o["avg_conf"],
                          "image": o.get("image")})
        c = conn()
        c.execute("INSERT INTO images (inspection_id,side,path,quality_json) VALUES (?,?,?,?)", (iid, label, p, json.dumps(q)))
        try:
            c.execute("INSERT INTO ocr_results (inspection_id,side,text,boxes_json,avg_conf,engine,status,variant) VALUES (?,?,?,?,?,?,?,?)",
                      (iid, label, o["text"], json.dumps(o["lines"]), o["avg_conf"],
                       o.get("engine", ""), o.get("status", ""), o.get("preprocessing") or ""))
        except Exception:
            c.execute("INSERT INTO ocr_results (inspection_id,side,text,boxes_json,avg_conf) VALUES (?,?,?,?,?)",
                      (iid, label, o["text"], json.dumps(o["lines"]), o["avg_conf"]))
        c.commit(); c.close()
    if not saved:
        raise HTTPException(400, "Upload at least one package image (front/back/side).")
    # Rich extraction (value/source/confidence/exact OCR evidence)...
    first_status = next((s["status"] for s in ocr_sides if s["status"] not in ("SUCCESS", "NO_TEXT")), None)
    rich = extract_fields(combined, ocr_lines=all_lines,
                          ocr_meta={"engine": ocr_sides[0]["engine"] if ocr_sides else "",
                                    "status": first_status or (ocr_sides[0]["status"] if ocr_sides else "")})
    if product_hint and not field_value(rich, "product_name"):
        # Officer-supplied hint: tracked as OFFICER source, never machine evidence.
        rich["product_name"] = {"value": product_hint, "source": "OFFICER",
                                "confidence": 1.0, "evidence": None}
    flat = flatten(rich)
    confs = [l.get("conf", 0) for l in all_lines if isinstance(l.get("conf"), (int, float))]
    avg_conf = round(sum(confs) / len(confs), 3) if confs else 0.0
    ocr_empty = not combined.strip()
    worst_q = max(qualities.values(), key=lambda q: 1 if q.get("recommend_retake") else 0) if qualities else {}
    findings, verdict, coverage, nba, counts = evaluate(flat, ocr_conf=avg_conf,
                                                       quality=worst_q, is_imported=is_imported, is_wholesale=is_wholesale,
                                                       ocr_empty=ocr_empty,
                                                       field_meta=_field_meta(rich),
                                                       ocr_text=combined)
    # Evidence: exact extraction provenance first, keyword search only as fallback.
    findings = attach_extraction_evidence(findings, rich)
    link_evidence([f for f in findings if not f.get("evidence")], all_lines)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    c = conn()
    c.execute("INSERT INTO inspections (id,officer,product_name,status,verdict,coverage,created_at,images_json,next_action,demo,is_imported,is_wholesale) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
              (iid, officer_name, field_value(rich, "product_name") or product_hint or "Unknown product", "completed", verdict, coverage, now,
               json.dumps(saved), nba, 0, 1 if is_imported else 0, 1 if is_wholesale else 0))
    c.execute("INSERT OR REPLACE INTO extracted_fields VALUES (?,?)", (iid, json.dumps(rich)))
    _insert_findings(c, iid, findings)
    c.commit(); c.close()
    return {"inspection_id": iid, "verdict": verdict, "coverage": coverage, "fields": rich,
            "findings": findings, "quality": qualities, "next_action": nba, "counts": counts,
            "ocr": ocr_sides, "ocr_empty": ocr_empty}

@app.post("/inspection/compare")
def compare(b: CompareIn, user: dict = Depends(require_officer)):
    """Cross-check pack declarations vs product listing. Real conflicts are
    persisted and move a PASS inspection to REVIEW (never auto-FAIL)."""
    from quantity import normalize as _norm_qty, parse_quantity as _parse_qty
    d = one(b.inspection_id)
    stored, listing = d.get("fields", {}), b.listing or {}

    def _norm_name(s):
        return re.sub(r"[^a-z0-9]+", " ", str(s or "").strip().lower()).strip()

    def _norm_num(s):
        m = re.search(r"[\d.,]+", str(s or ""))
        if not m:
            return None
        try:
            return float(m.group(0).replace(",", ""))
        except Exception:
            return None

    def _qty_equal(a_val, a_unit, b_raw):
        bv, bu = _parse_qty(b_raw)
        if bv is None:
            return None  # listing qty unparseable -> cannot judge
        if not str(a_val or "").strip():
            return None  # pack side missing -> not a conflict, just missing
        av, au = _parse_qty(f"{a_val} {a_unit or ''}".strip())
        if av is None:
            return None
        from quantity import normalize as _nq
        na, _, ka = _nq(av, au)
        nb, _, kb = _nq(bv, bu)
        if ka != kb or ka in ("unknown", "none"):
            return None
        return abs(na - nb) < 1e-9

    checks = []
    if str(listing.get("product_name", "")).strip():
        a = _norm_name(field_value(stored, "product_name"))
        e = _norm_name(listing.get("product_name"))
        if a and e and a != e:
            checks.append({"field": "product_name", "package": field_value(stored, "product_name"),
                           "listing": listing.get("product_name")})
    if str(listing.get("manufacturer", "")).strip():
        a = _norm_name(field_value(stored, "manufacturer"))
        e = _norm_name(listing.get("manufacturer"))
        if a and e and a != e:
            checks.append({"field": "manufacturer", "package": field_value(stored, "manufacturer"),
                           "listing": listing.get("manufacturer")})
    if str(listing.get("mrp", "")).strip():
        a = _norm_num(field_value(stored, "mrp"))
        e = _norm_num(listing.get("mrp"))
        if a is not None and e is not None and a != e:
            checks.append({"field": "mrp", "package": field_value(stored, "mrp"),
                           "listing": listing.get("mrp")})
    if str(listing.get("net_quantity", "")).strip():
        eq = _qty_equal(field_value(stored, "net_quantity"),
                        field_value(stored, "net_quantity_unit"),
                        listing.get("net_quantity"))
        if eq is False:
            checks.append({"field": "net_quantity",
                           "package": (field_value(stored, "net_quantity") + " " +
                                       field_value(stored, "net_quantity_unit")).strip(),
                           "listing": listing.get("net_quantity")})
    conflicts = [{**c, "status": "REVIEW",
                  "note": "Conflict vs product listing — officer review, NOT auto-violation."}
                 for c in checks]
    record = {"listing": listing, "conflicts": conflicts,
              "checked_at": datetime.datetime.now().isoformat(timespec="seconds")}
    c = conn()
    c.execute("UPDATE inspections SET listing_json=? WHERE id=?",
              (json.dumps(record), b.inspection_id))
    verdict = d.get("verdict")
    if conflicts and verdict == "PASS":
        verdict = "REVIEW"
        c.execute("UPDATE inspections SET verdict=?, next_action=? WHERE id=?",
                  (verdict, "Listing conflict needs officer review.", b.inspection_id))
    c.commit(); c.close()
    return {"conflicts": conflicts, "verdict": verdict}

class FieldsIn(BaseModel):
    fields: dict
    officer: str = "Officer"

@app.put("/inspection/{iid}/fields")
def update_fields(iid: str, b: FieldsIn, user: dict = Depends(require_officer)):
    """Officer corrects/adds declarations read from the physical pack.

    Every change is audit-trailed (old/new value, officer, timestamp);
    corrected values get source=OFFICER and drive rule re-evaluation.
    Explicitly cleared values count as officer-confirmed absent.
    """
    from extraction import FIELDS
    ctx = _load_eval_context(iid)
    rich = ctx["rich"]
    now = datetime.datetime.now().isoformat(timespec="seconds")
    officer = user["officer"]  # authenticated identity, never the form body
    c = conn()
    for k in FIELDS:
        if k not in (b.fields or {}):
            continue
        new_v = str(b.fields[k] or "").strip()
        old_v = field_value(rich, k)
        if new_v == old_v:
            continue
        c.execute("INSERT INTO audit_trail (inspection_id,field_name,old_value,new_value,changed_by,changed_at,source) VALUES (?,?,?,?,?,?,?)",
                  (iid, k, old_v, new_v, officer, now, "OFFICER"))
        rich[k] = {"value": new_v,
                   "source": "OFFICER" if new_v else "OFFICER",
                   "confidence": 1.0 if new_v else 1.0,
                   "evidence": None, "verified_by": officer, "verified_at": now}
    c.commit(); c.close()
    # Re-run with verified values: OFFICER entries are conclusive evidence,
    # so the engine no longer treats them as OCR-empty.
    rich["_corrected_by_officer"] = "yes"
    flat = flatten(rich)
    meta = _field_meta(rich)
    row = conn().execute("SELECT is_imported, is_wholesale FROM inspections WHERE id=?", (iid,)).fetchone()
    lines = ctx["lines"]
    confs = [l.get("conf", 0) for l in lines if isinstance(l.get("conf"), (int, float))]
    avg = round(sum(confs) / len(confs), 3) if confs else 0.0
    ocr_empty = not ctx["ocr_text"].strip()
    findings, verdict, coverage, nba, counts = evaluate(
        flat, ocr_conf=avg, quality={}, is_imported=bool(row["is_imported"]) if row else False,
        is_wholesale=bool(row["is_wholesale"]) if row else False, ocr_empty=ocr_empty,
        field_meta=meta, ocr_text=ctx["ocr_text"], verification=ctx["verification"])
    findings = attach_extraction_evidence(findings, rich)
    link_evidence([f for f in findings if not f.get("evidence")], lines)
    _store_evaluation(iid, flat, rich, findings, verdict, coverage, nba,
                      product_fallback=ctx["stored"].get("product_name", ""))
    return one(iid)

@app.post("/inspection/{iid}/verify")
def verify_visual(iid: str, b: VerifyIn, user: dict = Depends(require_officer)):
    """Officer confirms visual requirements OCR cannot prove (PDP placement
    for Rule 7, readability for Rule 9). Stored per kind with officer +
    timestamp, then rules are re-evaluated."""
    one(iid)  # 404 if missing
    now = datetime.datetime.now().isoformat(timespec="seconds")
    officer = user["officer"]  # authenticated identity, never the form body
    c = conn()
    for kind, val in (("pdp", b.pdp_confirmed), ("readability", b.readability_confirmed)):
        if val is not None:
            c.execute("INSERT OR REPLACE INTO verification_checks (inspection_id,kind,confirmed,officer,checked_at) VALUES (?,?,?,?,?)",
                      (iid, kind, 1 if val else 0, officer, now))
    c.commit(); c.close()
    ctx = _load_eval_context(iid)
    row = conn().execute("SELECT is_imported, is_wholesale FROM inspections WHERE id=?", (iid,)).fetchone()
    lines = ctx["lines"]
    confs = [l.get("conf", 0) for l in lines if isinstance(l.get("conf"), (int, float))]
    avg = round(sum(confs) / len(confs), 3) if confs else 0.0
    findings, verdict, coverage, nba, counts = evaluate(
        ctx["flat"], ocr_conf=avg, quality={}, is_imported=bool(row["is_imported"]) if row else False,
        is_wholesale=bool(row["is_wholesale"]) if row else False,
        ocr_empty=not ctx["ocr_text"].strip(), field_meta=ctx["meta"],
        ocr_text=ctx["ocr_text"], verification=ctx["verification"])
    findings = attach_extraction_evidence(findings, ctx["rich"])
    link_evidence([f for f in findings if not f.get("evidence")], lines)
    _store_evaluation(iid, ctx["flat"], ctx["rich"], findings, verdict, coverage, nba,
                      product_fallback=ctx["stored"].get("product_name", ""))
    return one(iid)

@app.post("/inspection/physical")
def physical(b: PhysicalIn, user: dict = Depends(require_officer)):
    """Physical quantity verification with unit normalization (500 g = 0.5 kg,
    1000 ml = 1 L). Incompatible/unparseable inputs are REVIEW, never compared
    numerically. No tolerance/MPE is applied, so the outcome is REVIEW
    (manual verification required), never an automatic legal violation."""
    res = compare_quantities(b.declared_quantity, b.actual_quantity)
    record = {"declared_raw": b.declared_quantity, "actual_raw": b.actual_quantity,
              **res,
              "checked_at": datetime.datetime.now().isoformat(timespec="seconds")}
    c = conn()
    c.execute("UPDATE inspections SET physical_json=? WHERE id=?",
              (json.dumps(record), b.inspection_id))
    c.commit(); c.close()
    return record

@app.post("/report/{iid}")
def report(iid: str, user: dict = Depends(require_officer)):
    d = one(iid)
    path = os.path.join(REPORT_DIR, f"{iid}.pdf")
    imgs = [{"side": i["side"], "path": i["path"]} for i in d.get("images", [])]
    listing = d.get("listing_json") or {}
    build_pdf(path, {"id": iid, "officer": d["officer"], "created_at": d["created_at"],
                     "product_name": d["product_name"], "coverage": d.get("coverage"),
                     "verdict": d.get("verdict"), "next_action": d.get("next_action"),
                     "fields": d.get("fields"), "findings": d.get("findings"), "images": imgs,
                     "listing_conflicts": (listing.get("conflicts") if isinstance(listing, dict) else []) or [],
                     "listing": (listing.get("listing") if isinstance(listing, dict) else None),
                     "physical": d.get("physical_json"),
                     "audit": d.get("audit", []),
                     "verifications": d.get("verifications", {})})
    c = conn()
    c.execute("INSERT INTO reports (inspection_id,path,created_at) VALUES (?,?,?)",
              (iid, path, datetime.datetime.now().isoformat(timespec="seconds")))
    c.commit(); c.close()
    return FileResponse(path, media_type="application/pdf", filename=f"{iid}.pdf")

@app.get("/")
def root(): return {"ok": True, "app": "MetriSure", "docs": "/docs"}
