"""Prototype authentication: PBKDF2-hashed passwords (stdlib only) + opaque
session tokens with expiry. No plaintext passwords, no arbitrary users,
no passwords ever returned through the API."""
import hashlib
import hmac
import os
import secrets
import sqlite3
import datetime

ITERATIONS = 200_000
SESSION_TTL_HOURS = int(os.getenv("SESSION_TTL_HOURS", "24"))


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                 bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


def is_hashed(stored: str) -> bool:
    return isinstance(stored, str) and stored.startswith("pbkdf2_sha256$")


def ensure_user(conn: sqlite3.Connection, name: str, email: str, password: str):
    """Create the user with a hashed password, or migrate a legacy plaintext
    password to a hash. Never stores plaintext."""
    row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if row is None:
        conn.execute("INSERT INTO users (name,email,password) VALUES (?,?,?)",
                     (name, email, hash_password(password)))
    elif not is_hashed(row["password"]):
        # Migrate legacy plaintext password: keep the same password, hash it.
        conn.execute("UPDATE users SET password=?, name=? WHERE email=?",
                     (hash_password(row["password"]), name, email))
    conn.commit()


def create_session(conn: sqlite3.Connection, email: str, officer: str) -> dict:
    token = secrets.token_urlsafe(32)
    now = datetime.datetime.now()
    exp = now + datetime.timedelta(hours=SESSION_TTL_HOURS)
    conn.execute("INSERT INTO sessions (token,email,officer,created_at,expires_at) VALUES (?,?,?,?,?)",
                 (token, email, officer, now.isoformat(timespec="seconds"),
                  exp.isoformat(timespec="seconds")))
    conn.commit()
    return {"token": token, "officer": officer, "email": email,
            "expires_at": exp.isoformat(timespec="seconds")}


def lookup_session(conn: sqlite3.Connection, token: str):
    if not token:
        return None
    # opportunistic cleanup of expired sessions
    try:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?",
                     (datetime.datetime.now().isoformat(timespec="seconds"),))
        conn.commit()
    except Exception:
        pass
    row = conn.execute("SELECT * FROM sessions WHERE token=?", (token,)).fetchone()
    if row is None:
        return None
    try:
        if datetime.datetime.fromisoformat(row["expires_at"]) <= datetime.datetime.now():
            conn.execute("DELETE FROM sessions WHERE token=?", (token,))
            conn.commit()
            return None
    except Exception:
        return None
    return dict(row)


def revoke_session(conn: sqlite3.Connection, token: str):
    conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    conn.commit()
