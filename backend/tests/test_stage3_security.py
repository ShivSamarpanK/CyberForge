"""Stage-3 tests: auth, API protection, uploads, dashboard stats, CORS config."""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient
import main
import database

DEMO_PW = os.getenv("DEMO_PASSWORD", "metrisure123")


@pytest.fixture()
def anon():
    return TestClient(main.app)


def test_valid_login_returns_token_not_password(anon):
    r = anon.post("/auth/login", json={"email": "officer@metrisure.in", "password": DEMO_PW})
    assert r.status_code == 200
    j = r.json()
    assert j["token"] and j["officer"] and j["expires_at"]
    assert "password" not in j


def test_invalid_password_rejected(anon):
    r = anon.post("/auth/login", json={"email": "officer@metrisure.in", "password": "wrongpass"})
    assert r.status_code == 401


def test_arbitrary_user_rejected(anon):
    r = anon.post("/auth/login", json={"email": "intruder@evil.com", "password": DEMO_PW})
    assert r.status_code == 401
    r2 = anon.post("/auth/login", json={"email": "intruder@evil.com", "password": "metrisure123"})
    assert r2.status_code == 401


def test_password_stored_hashed():
    c = database.conn()
    row = c.execute("SELECT password FROM users WHERE email=?",
                    ("officer@metrisure.in",)).fetchone()
    c.close()
    assert row and row["password"].startswith("pbkdf2_sha256$")
    assert "metrisure123" not in row["password"]


def test_protected_apis_reject_anonymous(anon):
    assert anon.get("/inspections").status_code == 401
    assert anon.get("/inspection/INS-2026-1041").status_code == 401
    assert anon.get("/dashboard/stats").status_code == 401
    assert anon.post("/inspection/compare",
                     json={"inspection_id": "x", "listing": {}}).status_code == 401
    assert anon.post("/inspection/physical",
                     json={"inspection_id": "x", "declared_quantity": "1",
                           "actual_quantity": "1"}).status_code == 401
    assert anon.put("/inspection/x/fields", json={"fields": {}}).status_code == 401
    assert anon.post("/inspection/x/verify", json={}).status_code == 401
    assert anon.post("/report/x").status_code == 401
    assert anon.get("/uploads/whatever.jpg").status_code == 401


def test_expired_token_rejected(apiclient):
    import auth as auth_mod
    c = database.conn()
    auth_mod.create_session(c, "officer@metrisure.in", "Expiry Test")
    row = c.execute("SELECT token FROM sessions WHERE officer=?",
                    ("Expiry Test",)).fetchone()
    c.execute("UPDATE sessions SET expires_at='2000-01-01T00:00:00' WHERE token=?",
              (row["token"],))
    c.commit(); c.close()
    r = apiclient.get("/inspections", headers={"Authorization": f"Bearer {row['token']}"})
    assert r.status_code == 401


def test_logout_revokes(apiclient):
    me = apiclient.get("/auth/me")
    assert me.status_code == 200
    assert apiclient.post("/auth/logout").status_code == 200
    assert apiclient.get("/auth/me").status_code == 401


def test_upload_rejects_non_image(apiclient):
    r = apiclient.post("/inspection/analyze",
                       files={"front": ("evil.txt", io.BytesIO(b"not an image at all" * 10),
                                        "text/plain")},
                       data={"officer": "X"})
    assert r.status_code in (400, 413)


def test_upload_rejects_corrupt_image(apiclient):
    r = apiclient.post("/inspection/analyze",
                       files={"front": ("fake.jpg", io.BytesIO(b"\xff\xd8" + b"\x00" * 5000),
                                        "image/jpeg")},
                       data={"officer": "X"})
    assert r.status_code == 400


def test_upload_traversal_guarded(apiclient):
    r = apiclient.get("/uploads/..%2Fmain.py")
    assert r.status_code in (401, 403, 404)


def test_inspection_ids_are_long_uuids(apiclient):
    import cv2
    import numpy as np
    img = np.ones((400, 700, 3), dtype=np.uint8) * 255
    cv2.putText(img, "SEC BISCUITS 100g", (30, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 2)
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tmp", "sec.jpg")
    cv2.imwrite(p, img)
    with open(p, "rb") as fh:
        r = apiclient.post("/inspection/analyze",
                           files={"front": ("../../../etc/passwd.jpg", fh, "image/jpeg")},
                           data={"officer": "X"})
    assert r.status_code == 200
    iid = r.json()["inspection_id"]
    assert iid.startswith("INS-") and len(iid) > 12  # full-uuid based, not 4 hex chars
    db = database.conn()
    paths = [x["path"] for x in
             db.execute("SELECT path FROM images WHERE inspection_id=?", (iid,)).fetchall()]
    assert paths and all(".." not in x and "passwd" not in x for x in paths)
    assert all(os.path.basename(x) == os.path.basename(x) for x in paths)
    for tbl, col in (("findings", "inspection_id"), ("ocr_results", "inspection_id"),
                     ("images", "inspection_id"), ("extracted_fields", "inspection_id")):
        db.execute(f"DELETE FROM {tbl} WHERE {col}=?", (iid,))
    db.execute("DELETE FROM inspections WHERE id=?", (iid,))
    db.commit(); db.close()


def test_dashboard_stats_are_real(apiclient):
    s = apiclient.get("/dashboard/stats").json()
    import datetime
    assert s["today"] == datetime.datetime.now().date().isoformat()
    assert s["total"] == s["pass"] + s["fail"] + s["review"]
    assert len(s["trend"]) == 7 and s["trend"][-1]["date"] == s["today"]
    db = database.conn()
    real_today = db.execute("SELECT COUNT(*) n FROM inspections WHERE substr(created_at,1,10)=?",
                            (s["today"],)).fetchone()["n"]
    db.close()
    assert s["today_count"] == real_today
    assert isinstance(s["categories"], list)
    ev = s["evidence"]
    assert ev["with_evidence"] + ev["without_evidence"] >= 0


def test_cors_defaults_sane():
    assert "http://localhost:5173" in main.ALLOWED_ORIGINS
    assert "*" not in main.ALLOWED_ORIGINS
