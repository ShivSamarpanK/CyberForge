# MetriSure — AI-powered Legal Metrology packaged-commodity compliance inspection (prototype)

## 1. Prerequisites

- Python 3.12, Node.js 18+, Git
- Tesseract OCR (Windows executable — pip does **not** install it):
  `winget install --exact --id UB-Mannheim.TesseractOCR`
  The backend finds it via `TESSERACT_CMD`, `PATH`, or
  `C:\Program Files\Tesseract-OCR\tesseract.exe`.

## 2. Backend setup

```
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Initialize the database (creates SQLite file, hashes the demo password,
loads legal rules, seeds demo inspections on first run):

```
python -c "import database; database.init_db()"
```

Run the backend (from `backend/`):

```
uvicorn main:app --reload --port 8000
```

API docs: http://localhost:8000/docs — Health: http://localhost:8000/system/health

## 3. Frontend setup

```
cd frontend
npm install
```

Local dev uses `frontend/.env` (`VITE_API_BASE_URL=` empty = same origin
through the Vite proxy, no CORS issues). For a production build point it at
the backend origin:

```
VITE_API_BASE_URL=https://metrisure-backend.example.com
```

Run the frontend (from `frontend/`):

```
npm run dev      # http://localhost:5173
npm run build    # TypeScript check + production build
```

## 4. Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DEMO_PASSWORD` | `metrisure123` | Demo officer password (hashed on seed) |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated CORS origins (no wildcard) |
| `TESSERACT_CMD` | _(auto-detect)_ | Full path to `tesseract.exe` if not on PATH |
| `GEMINI_API_KEY` | _(unset)_ | Optional: Gemini structuring of OCR text |
| `MAX_UPLOAD_BYTES` | `8388608` | Max upload size (8 MB) |
| `SESSION_TTL_HOURS` | `24` | Login session lifetime |

## 5. DEMO credentials (clearly labelled — demo only, not real secrets)

- Email: `officer@metrisure.in`
- Password: `metrisure123` (or whatever `DEMO_PASSWORD` was set to at first seed)

Passwords are stored as PBKDF2 hashes, sessions expire, logout revokes tokens.

## 6. Demo flow

Login → Dashboard (real database statistics) → New Inspection → upload front /
back / side photos → ANALYZE PACKAGE → workspace (OCR text, evidence boxes,
rule findings) → correct fields as the officer (audit-trailed) → listing
cross-check → physical quantity check → visual verification (Rules 7/9) →
Generate PDF report → Logout.

## 7. Notes

- `backend/metrisure.db`, `backend/uploads/`, `backend/reports/`, `__pycache__/`,
  `node_modules/` and `.env` files are local runtime artifacts (git-ignored).
  A fresh clone starts clean: `init_db()` recreates everything.
- PaddleOCR and Gemini are optional; the backend reports exactly which engines
  are available at `/system/health`.
