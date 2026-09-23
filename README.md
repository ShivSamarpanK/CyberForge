MetriSure — AI-powered Legal Metrology packaged-commodity compliance inspection (prototype).

## Run backend
```
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
Optional: set GEMINI_API_KEY for Gemini structuring (else regex fallback). PaddleOCR optional (mock fallback).

Seeded login: officer@metrisure.in / metrisure123

## Real OCR (important)
The prototype NEVER invents label text. If no OCR engine is installed, inspections
come back REVIEW with empty declarations for the officer to fill from the pack.
For real machine reading install ONE of:
- PaddleOCR: pip install paddleocr paddlepaddle
- Tesseract: install the Tesseract binary + pip install pytesseract pillow
Optional: set GEMINI_API_KEY for Gemini structuring (else regex fallback).

## Run frontend
```
cd frontend
npm install
npm run dev
```
Vite proxies /auth /inspection* /inspections /rules /report* /uploads to http://localhost:8000.
