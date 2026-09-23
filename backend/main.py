import os, json, uuid, datetime, shutil
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from database import conn, init_db
from vision import quality_check
from ocr import run_ocr
from extraction import extract_fields
from rule_engine import evaluate
from evidence import link_evidence
from report import build_pdf

UPLOAD = os.path.join(os.path.dirname(__file__), "uploads")
REPORT_DIR = os.path.join(os.path.dirname(__file__), "reports")
os.makedirs(UPLOAD, exist_ok=True); os.makedirs(REPORT_DIR, exist_ok=True)

app = FastAPI(title="MetriSure API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/uploads", StaticFiles(directory=UPLOAD), name="uploads")
init_db()

class LoginIn(BaseModel):
    email: str; password: str
class CompareIn(BaseModel):
    inspection_id: str; listing: dict
class PhysicalIn(BaseModel):
    inspection_id: str; declared_quantity: str; actual_quantity: str

@app.post("/auth/login")
def login(b: LoginIn):
    c = conn()
    u = c.execute("SELECT * FROM users WHERE email=?", (b.email,)).fetchone()
    c.close()
    # prototype: accept seeded officer OR any email with password metrisure123
    if (u and b.password == "metrisure123") or (b.email and b.password == "metrisure123"):
        name = u["name"] if u else "Insp. R. Sharma"
        return {"ok": True, "officer": name, "email": b.email}
    raise HTTPException(401, "Invalid credentials. Hint: password is metrisure123")

@app.get("/rules")
def rules():
    c = conn(); rows = c.execute("SELECT * FROM rules").fetchall(); c.close()
    return [dict(r) for r in rows]

@app.get("/inspections")
def inspections():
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
def one(iid: str):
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
    c.close()
    return d

@app.post("/inspection/analyze")
async def analyze(front: UploadFile = File(None), back: UploadFile = File(None), side: UploadFile = File(None),
                  officer: str = Form("Insp. R. Sharma"), product_hint: str = Form(""),
                  is_imported: bool = Form(False), is_wholesale: bool = Form(False)):
    iid = "INS-2026-" + uuid.uuid4().hex[:4].upper()
    saved, all_lines, combined, qualities, ocr_sides = [], [], "", {}, []
    for label, f in (("front", front), ("back", back), ("side", side)):
        if not f: continue
        ext = os.path.splitext(f.filename or "")[1] or ".jpg"
        p = os.path.join(UPLOAD, f"{iid}_{label}{ext}")
        with open(p, "wb") as out: shutil.copyfileobj(f.file, out)
        saved.append({"side": label, "path": p, "url": f"/uploads/{os.path.basename(p)}"})
        q = quality_check(p)
        qualities[label] = q
        o = run_ocr(p)
        saved[-1]["ocr_engine"] = o.get("engine", "")
        all_lines += [{**l, "side": label} for l in o["lines"]]
        combined += " " + o["text"]
        ocr_sides.append({"side": label, "engine": o.get("engine", ""), "text": o["text"],
                          "avg_conf": o["avg_conf"], "note": o.get("note", "")})
        c = conn()
        c.execute("INSERT INTO images (inspection_id,side,path,quality_json) VALUES (?,?,?,?)", (iid, label, p, json.dumps(q)))
        c.execute("INSERT INTO ocr_results (inspection_id,side,text,boxes_json,avg_conf) VALUES (?,?,?,?,?)",
                  (iid, label, o["text"], json.dumps(o["lines"]), o["avg_conf"]))
        c.commit(); c.close()
    if not saved:
        raise HTTPException(400, "Upload at least one package image (front/back/side).")
    fields = extract_fields(combined)
    if product_hint and not fields.get("product_name"): fields["product_name"] = product_hint
    confs = [l.get("conf", 0) for l in all_lines if isinstance(l.get("conf"), (int, float))]
    avg_conf = round(sum(confs) / len(confs), 3) if confs else 0.0
    ocr_empty = not combined.strip()
    worst_q = max(qualities.values(), key=lambda q: 1 if q.get("recommend_retake") else 0) if qualities else {}
    findings, verdict, coverage, nba, counts = evaluate(fields, ocr_conf=avg_conf,
                                                       quality=worst_q, is_imported=is_imported, is_wholesale=is_wholesale,
                                                       ocr_empty=ocr_empty)
    findings = link_evidence(findings, all_lines)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    c = conn()
    c.execute("INSERT INTO inspections (id,officer,product_name,status,verdict,coverage,created_at,images_json,next_action,demo,is_imported,is_wholesale) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
              (iid, officer, fields.get("product_name") or product_hint or "Unknown product", "completed", verdict, coverage, now,
               json.dumps(saved), nba, 0, 1 if is_imported else 0, 1 if is_wholesale else 0))
    c.execute("INSERT OR REPLACE INTO extracted_fields VALUES (?,?)", (iid, json.dumps(fields)))
    for f in findings:
        c.execute("INSERT INTO findings (inspection_id,rule_id,reference,status,detected_value,explanation,evidence_json) VALUES (?,?,?,?,?,?,?)",
                  (iid, f["rule_id"], f["reference"], f["status"], f["detected_value"], f["explanation"], json.dumps(f["evidence"])))
    c.commit(); c.close()
    return {"inspection_id": iid, "verdict": verdict, "coverage": coverage, "fields": fields,
            "findings": findings, "quality": qualities, "next_action": nba, "counts": counts,
            "ocr": ocr_sides, "ocr_empty": ocr_empty}

@app.post("/inspection/compare")
def compare(b: CompareIn):
    d = one(b.inspection_id)
    fields, listing = d.get("fields", {}), b.listing or {}
    conflicts = []
    for k in ("product_name", "net_quantity", "mrp", "manufacturer"):
        a, e = str(fields.get(k, "")).strip().lower(), str(listing.get(k, "")).strip().lower()
        if e and a and a != e:
            conflicts.append({"field": k, "package": fields.get(k), "listing": listing.get(k), "status": "REVIEW",
                              "note": "Conflict vs product listing — officer review, NOT auto-violation."})
    c = conn()
    c.execute("UPDATE inspections SET listing_json=? WHERE id=?", (json.dumps(listing), b.inspection_id))
    c.commit(); c.close()
    return {"conflicts": conflicts}

class FieldsIn(BaseModel):
    fields: dict

@app.put("/inspection/{iid}/fields")
def update_fields(iid: str, b: FieldsIn):
    """Officer corrects/adds declarations read from the physical pack, then
    rules are re-evaluated. Manual entries are the source of truth."""
    d = one(iid)  # 404 if missing
    fields = {k: str(v or "").strip() for k, v in (b.fields or {}).items()}
    fields["_corrected_by_officer"] = "yes"
    lines = []
    for o in d.get("ocr", []):
        for ln in (o.get("boxes") or []):
            lines.append({**ln, "side": o.get("side")})
    confs = [l.get("conf", 0) for l in lines if isinstance(l.get("conf"), (int, float))]
    avg = round(sum(confs) / len(confs), 3) if confs else 0.0
    ocr_empty = not any((o.get("text") or "").strip() for o in d.get("ocr", []))
    row = conn().execute("SELECT is_imported, is_wholesale FROM inspections WHERE id=?", (iid,)).fetchone()
    findings, verdict, coverage, nba, counts = evaluate(
        fields, ocr_conf=avg, quality={}, is_imported=bool(row["is_imported"]) if row else False,
        is_wholesale=bool(row["is_wholesale"]) if row else False, ocr_empty=ocr_empty)
    findings = link_evidence(findings, lines)
    c = conn()
    c.execute("INSERT OR REPLACE INTO extracted_fields VALUES (?,?)", (iid, json.dumps(fields)))
    c.execute("DELETE FROM findings WHERE inspection_id=?", (iid,))
    for f in findings:
        c.execute("INSERT INTO findings (inspection_id,rule_id,reference,status,detected_value,explanation,evidence_json) VALUES (?,?,?,?,?,?,?)",
                  (iid, f["rule_id"], f["reference"], f["status"], f["detected_value"], f["explanation"], json.dumps(f["evidence"])))
    c.execute("UPDATE inspections SET product_name=?, verdict=?, coverage=?, next_action=? WHERE id=?",
              (fields.get("product_name") or d.get("product_name"), verdict, coverage, nba, iid))
    c.commit(); c.close()
    return one(iid)

@app.post("/inspection/physical")
def physical(b: PhysicalIn):
    try: diff = float(b.actual_quantity or 0) - float((b.declared_quantity or "0").split()[0] or 0)
    except Exception: diff = None
    c = conn()
    c.execute("UPDATE inspections SET physical_json=? WHERE id=?",
              (json.dumps({"declared": b.declared_quantity, "actual": b.actual_quantity, "diff": diff,
                           "note": "Manual verification required. No auto Max Permissible Error unless commodity rule configured."}), b.inspection_id))
    c.commit(); c.close()
    return {"diff": diff, "note": "Manual verification required."}

@app.post("/report/{iid}")
def report(iid: str):
    d = one(iid)
    path = os.path.join(REPORT_DIR, f"{iid}.pdf")
    imgs = [{"side": i["side"], "path": i["path"]} for i in d.get("images", [])]
    build_pdf(path, {"id": iid, "officer": d["officer"], "created_at": d["created_at"],
                     "product_name": d["product_name"], "coverage": d.get("coverage"),
                     "verdict": d.get("verdict"), "next_action": d.get("next_action"),
                     "fields": d.get("fields"), "findings": d.get("findings"), "images": imgs})
    c = conn()
    c.execute("INSERT INTO reports (inspection_id,path,created_at) VALUES (?,?,?)",
              (iid, path, datetime.datetime.now().isoformat(timespec="seconds")))
    c.commit(); c.close()
    return FileResponse(path, media_type="application/pdf", filename=f"{iid}.pdf")

@app.get("/")
def root(): return {"ok": True, "app": "MetriSure", "docs": "/docs"}
