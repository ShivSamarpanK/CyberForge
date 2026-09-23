import sqlite3, os, json, datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "metrisure.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, email TEXT UNIQUE, password TEXT);
CREATE TABLE IF NOT EXISTS inspections (id TEXT PRIMARY KEY, officer TEXT, product_name TEXT, status TEXT, verdict TEXT, coverage TEXT, created_at TEXT, images_json TEXT, listing_json TEXT, physical_json TEXT, next_action TEXT, demo INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS images (id INTEGER PRIMARY KEY AUTOINCREMENT, inspection_id TEXT, side TEXT, path TEXT, quality_json TEXT);
CREATE TABLE IF NOT EXISTS ocr_results (id INTEGER PRIMARY KEY AUTOINCREMENT, inspection_id TEXT, side TEXT, text TEXT, boxes_json TEXT, avg_conf REAL);
CREATE TABLE IF NOT EXISTS extracted_fields (inspection_id TEXT PRIMARY KEY, fields_json TEXT);
CREATE TABLE IF NOT EXISTS findings (id INTEGER PRIMARY KEY AUTOINCREMENT, inspection_id TEXT, rule_id TEXT, reference TEXT, status TEXT, detected_value TEXT, explanation TEXT, evidence_json TEXT);
CREATE TABLE IF NOT EXISTS rules (rule_id TEXT PRIMARY KEY, reference TEXT, name TEXT, category TEXT, severity TEXT, applicability TEXT, active INTEGER, description TEXT);
CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY AUTOINCREMENT, inspection_id TEXT, path TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS audit_trail (id INTEGER PRIMARY KEY AUTOINCREMENT, inspection_id TEXT, field_name TEXT, old_value TEXT, new_value TEXT, changed_by TEXT, changed_at TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS verification_checks (inspection_id TEXT, kind TEXT, confirmed INTEGER, officer TEXT, checked_at TEXT, PRIMARY KEY (inspection_id, kind));
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, email TEXT, officer TEXT, created_at TEXT, expires_at TEXT);
"""

def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    c = conn()
    c.executescript(SCHEMA)
    # Seed officer (DEMO credentials). Password is stored HASHED, never plaintext.
    # Override the demo password via the DEMO_PASSWORD environment variable.
    import auth as _auth
    try:
        _auth.ensure_user(c, "Insp. R. Sharma", "officer@metrisure.in",
                          os.getenv("DEMO_PASSWORD", "metrisure123"))
    except Exception as e:
        print("user seed error", e)
    # seed rules
    try:
        with open(os.path.join(os.path.dirname(__file__), "rules", "rules.json")) as f:
            rules = json.load(f)
        for r in rules:
            c.execute("INSERT OR REPLACE INTO rules VALUES (?,?,?,?,?,?,?,?)",
                      (r["rule_id"], r["reference"], r["name"], r["category"], r["severity"], r["applicability"], 1 if r.get("active") else 0, r["description"]))
    except Exception as e:
        print("rule seed error", e)
    c.commit()
    for col in ("is_imported INTEGER DEFAULT 0", "is_wholesale INTEGER DEFAULT 0"):
        try: c.execute(f"ALTER TABLE inspections ADD COLUMN {col}")
        except Exception: pass
    # Per-side OCR provenance (engine/status/winning-variant). Boxes themselves
    # stay in boxes_json with per-line engine/variant tags.
    for col in ("engine TEXT DEFAULT ''", "status TEXT DEFAULT ''", "variant TEXT DEFAULT ''"):
        try: c.execute(f"ALTER TABLE ocr_results ADD COLUMN {col}")
        except Exception: pass
    # Findings must retain name/source/confidence across reloads (Stage 2 contract).
    for col in ("name TEXT DEFAULT ''", "source TEXT DEFAULT ''", "confidence REAL DEFAULT 0"):
        try: c.execute(f"ALTER TABLE findings ADD COLUMN {col}")
        except Exception: pass
    try:
        rules = json.load(open(os.path.join(os.path.dirname(__file__), "rules", "rules.json")))
        names = {r["rule_id"]: r["name"] for r in rules}
        for rid, nm in names.items():
            c.execute("UPDATE findings SET name=? WHERE rule_id=? AND (name IS NULL OR name='')",
                      (nm, rid))
    except Exception as e:
        print("findings backfill error", e)
    c.commit()
    # seed demo inspections if empty
    cur = c.execute("SELECT COUNT(*) n FROM inspections")
    if cur.fetchone()["n"] == 0:
        seed_demo(c)
    c.commit(); c.close()

def seed_demo(c):
    import random
    demos = [
        ("INS-2026-1041", "Aashirvaad Whole Wheat Atta 5kg", "PASS", "2026-09-21T10:12:00"),
        ("INS-2026-1042", "Amul Taaza Toned Milk 1L", "PASS", "2026-09-21T11:40:00"),
        ("INS-2026-1043", "Imported Swiss Chocolate 200g", "FAIL", "2026-09-21T13:05:00"),
        ("INS-2026-1044", "Parle-G Gold Biscuits 500g", "REVIEW", "2026-09-20T09:30:00"),
        ("INS-2026-1045", "Tata Salt 1kg", "PASS", "2026-09-20T12:15:00"),
        ("INS-2026-1046", "Maggi 2-Minute Noodles 840g", "FAIL", "2026-09-19T15:00:00"),
        ("INS-2026-1047", "Fortune Sunflower Oil 5L", "REVIEW", "2026-09-18T10:00:00"),
        ("INS-2026-1048", "Colgate MaxFresh 150g", "PASS", "2026-09-17T14:20:00"),
    ]
    for iid, prod, verdict, ts in demos:
        c.execute("INSERT OR REPLACE INTO inspections (id,officer,product_name,status,verdict,coverage,created_at,images_json,next_action,demo) VALUES (?,?,?,?,?,?,?,?,?,1)",
                  (iid, "Insp. R. Sharma", prod, "completed", verdict, "8/10", ts, "[]",
                   "Officer verification required." if verdict=="REVIEW" else ("Verify MRP & address." if verdict=="FAIL" else "No further action.")))
        # minimal findings
        c.execute("DELETE FROM findings WHERE inspection_id=?", (iid,))
        for rid, ref, st in [("LM-6-1-b","Rule 6(1)(b)","PASS"),("LM-6-1-c","Rule 6(1)(c)","PASS"),("LM-6-1-e","Rule 6(1)(e)","PASS" if verdict!="FAIL" else "FAIL")]:
            c.execute("INSERT INTO findings (inspection_id,rule_id,reference,status,detected_value,explanation,evidence_json) VALUES (?,?,?,?,?,?,?)",
                      (iid, rid, ref, st, prod if "6-1-b" in rid else "—", "Demo/sample record.", "[]"))
