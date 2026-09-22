MetriSure — AI-powered Legal Metrology packaged-commodity compliance inspection (prototype).

## Run backend
```
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
Optional: set GEMINI_API_KEY for Gemini structuring (else regex fallback). PaddleOCR optional (mock fallback).

Seeded login: officer@metrisure.in / metrisure123

## Run frontend
```
cd frontend
npm install
npm run dev
```
Vite proxies /auth /inspection* /inspections /rules /report* /uploads to http://localhost:8000.
