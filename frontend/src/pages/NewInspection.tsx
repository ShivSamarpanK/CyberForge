import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { api } from '../services/api'

// Honest pipeline stages — generic descriptions of what actually happens.
// No engine is named unless the backend reports it (see /system/health).
const STAGES = [
  '01 Checking image quality',
  '02 Extracting package text',
  '03 Structuring declarations',
  '04 Applying compliance rules',
  '05 Linking evidence',
  '06 Preparing inspection',
]

function Pick({ label, file, set }: any) {
  const [dims, setDims] = useState('')
  const onFile = (f: any) => {
    setDims('')
    set(f)
    if (f && f.type.startsWith('image/')) {
      const img = new Image()
      img.onload = () => setDims(`${img.naturalWidth}×${img.naturalHeight} px · ${(f.size / 1024).toFixed(0)} KB`)
      img.src = URL.createObjectURL(f)
    }
  }
  return (
    <div className="card text-center !p-4">
      <div className="kpi-title mb-2">{label}</div>
      <div className="text-3xl">{file ? '✅' : '📷'}</div>
      <label className="mt-2 inline-block btn-t text-white bg-blue-600 px-6 py-2 rounded-2xl cursor-pointer">Upload
        <input type="file" accept="image/*" capture="environment" className="hidden" onChange={e => onFile(e.target.files?.[0])} />
      </label>
      {file && <div className="mt-2 secondary-t font-bold break-words">{file.name}</div>}
      {dims && <div className="meta-t opacity-70">{dims} (actual file info)</div>}
      {file?.type?.startsWith('image/') && <img src={URL.createObjectURL(file)} className="mt-3 rounded-xl max-h-48 mx-auto" alt="" />}
    </div>
  )
}

export default function NewInspection() {
  const [front, setFront] = useState<any>(null)
  const [back, setBack] = useState<any>(null)
  const [side, setSide] = useState<any>(null)
  const [hint, setHint] = useState('')
  const [isWholesale, setIsWholesale] = useState(false)
  const [isImported, setIsImported] = useState(false)
  const [engine, setEngine] = useState<string | null>(null)
  const [stage, setStage] = useState(0)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const nav = useNavigate()
  useEffect(() => {
    // Actual OCR engine reported by the backend — shown only if known.
    api.get('/system/health').then(r => setEngine(r.data?.selected_ocr_engine || null)).catch(() => setEngine(null))
  }, [])
  useEffect(() => {
    if (!busy) { setStage(0); return }
    const t = setInterval(() => setStage(s => Math.min(s + 1, STAGES.length - 1)), 4000)
    return () => clearInterval(t)
  }, [busy])
  const analyze = async () => {
    if (!front && !back && !side) { setErr('Please upload at least one package image.'); return }
    if (busy) return
    setErr(''); setBusy(true); setStage(0)
    const fd = new FormData()
    if (front) fd.append('front', front); if (back) fd.append('back', back); if (side) fd.append('side', side)
    fd.append('product_hint', hint)
    fd.append('is_wholesale', String(isWholesale)); fd.append('is_imported', String(isImported))
    try {
      const r = await api.post('/inspection/analyze', fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 180000 })
      const iid = r.data?.inspection_id
      if (!iid) throw new Error('Backend did not return an inspection ID')
      setStage(STAGES.length - 1)
      nav(`/inspection/${iid}`, { replace: true })
    } catch (e: any) { setErr(e?.response?.data?.detail || e?.message || 'Analysis failed. Is the backend running?'); setBusy(false) }
  }
  return (
    <div className="flex bg-slate-100 min-h-screen"><Sidebar />
      <main className="flex-1 p-6"><Topbar />
        <h2 className="page-h mb-1">➕ New Inspection</h2>
        <div className="secondary-t opacity-70 mb-4">Field workflow — capture, context, analyze.{engine && engine !== 'none' && <span> OCR: <b>{engine === 'tesseract' ? 'Tesseract' : engine === 'paddleocr' ? 'PaddleOCR' : engine}</b> (as reported by backend).</span>}</div>
        <h3 className="sec-h mb-2">CAPTURE</h3>
        <div className="grid grid-cols-3 gap-4 mb-4">
          <Pick label="FRONT" file={front} set={setFront} />
          <Pick label="BACK" file={back} set={setBack} />
          <Pick label="SIDE" file={side} set={setSide} />
        </div>
        <h3 className="sec-h mb-2 mt-2">CONTEXT</h3>
        <div className="card mb-4">
          <label className="body-t font-bold">Product name hint (optional)</label>
          <input value={hint} onChange={e => setHint(e.target.value)} placeholder="e.g. Aashirvaad Atta 5kg" className="w-full input-t border-2 rounded-2xl px-4 py-3 mt-2 mb-4" />
          <label className="flex items-center gap-3 body-t mt-2">
            <input type="checkbox" className="w-7 h-7" checked={isWholesale} onChange={e => setIsWholesale(e.target.checked)} /> Wholesale package
          </label>
          <label className="flex items-center gap-3 body-t mt-2">
            <input type="checkbox" className="w-7 h-7" checked={isImported} onChange={e => setIsImported(e.target.checked)} /> Imported product
          </label>
        </div>
        <h3 className="sec-h mb-2 mt-2">ANALYZE</h3>
        <button onClick={analyze} disabled={busy} className="big-btn bg-blue-600 text-white w-full disabled:opacity-60">{busy ? '⏳ ANALYZING...' : '🔍 ANALYZE PACKAGE'}</button>
        {busy && <div className="card mt-4"><div className="sec-h text-navy mb-2">⏳ Processing — {STAGES[stage]}</div>
          {STAGES.map((s, i) => <div key={s} className={`body-t ${i < stage ? 'text-green-700' : i === stage ? 'font-bold text-navy' : 'opacity-50'}`}>{i < stage ? '✓' : i === stage ? '▶' : '○'} {s}</div>)}</div>}
        {err && <div className="card mt-4 body-t font-bold text-red-700">⚠ {err}</div>}
      </main></div>
  )
}
