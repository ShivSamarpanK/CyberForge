import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { api } from '../services/api'

function Pick({ label, file, set }: any) {
  return (
    <label className="card text-center cursor-pointer block">
      <div className="text-2xl font-bold mb-2">{label}</div>
      <div className="text-6xl">{file ? '✅' : '📷'}</div>
      <div className="mt-2 text-lg text-blue-700 font-bold">{file ? file.name : 'Upload / Capture'}</div>
      <input type="file" accept="image/*" capture="environment" className="hidden" onChange={e => set(e.target.files?.[0])} />
      {file && <img src={URL.createObjectURL(file)} className="mt-3 rounded-xl max-h-48 mx-auto" alt="" />}
    </label>
  )
}

export default function NewInspection() {
  const [front, setFront] = useState<any>(null)
  const [back, setBack] = useState<any>(null)
  const [side, setSide] = useState<any>(null)
  const [hint, setHint] = useState('')
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')
  const nav = useNavigate()
  const analyze = async () => {
    if (!front && !back && !side) { setErr('Please upload at least one package image.'); return }
    if (busy) return
    setErr('')
    setBusy('Step 1/5: Image quality check (OpenCV)...')
    const fd = new FormData()
    if (front) fd.append('front', front); if (back) fd.append('back', back); if (side) fd.append('side', side)
    fd.append('officer', localStorage.getItem('officer') || 'Officer'); fd.append('product_hint', hint)
    try {
      setBusy('Step 2/5: PaddleOCR reading text... Step 3/5: Gemini structuring...')
      const r = await api.post('/inspection/analyze', fd, { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 180000 })
      const iid = r.data?.inspection_id
      if (!iid) throw new Error('Backend did not return an inspection ID')
      setBusy('Step 5/5: Opening results...')
      nav(`/inspection/${iid}`, { replace: true })
    } catch (e: any) { setErr(e?.response?.data?.detail || e?.message || 'Analysis failed. Is backend running on :8000?'); setBusy('') }
  }
  return (
    <div className="flex bg-slate-100 min-h-screen"><Sidebar />
      <main className="flex-1 p-6"><Topbar />
        <h2 className="text-4xl font-extrabold mb-4">➕ New Inspection</h2>
        <div className="card mb-4"><label className="text-xl font-bold">Product name hint (optional)</label>
          <input value={hint} onChange={e => setHint(e.target.value)} placeholder="e.g. Aashirvaad Atta 5kg" className="w-full text-xl border-2 rounded-2xl px-4 py-3 mt-2" /></div>
        <div className="grid grid-cols-3 gap-4">
          <Pick label="Front Image" file={front} set={setFront} />
          <Pick label="Back Image" file={back} set={setBack} />
          <Pick label="Side Image" file={side} set={setSide} />
        </div>
        <button onClick={analyze} disabled={!!busy} className="big-btn bg-blue-600 text-white w-full mt-6 disabled:opacity-60">{busy ? '⏳ ANALYZING...' : '🔍 ANALYZE PACKAGE'}</button>
        {busy && <div className="card mt-4 text-2xl font-bold text-navy">⏳ {busy}</div>}
        {err && <div className="card mt-4 text-xl font-bold text-red-700">⚠ {err}</div>}
        <div className="mt-3 text-lg opacity-70">Pipeline: OpenCV quality → PaddleOCR → Gemini JSON → Rules → PASS/FAIL/REVIEW → PDF</div>
      </main></div>
  )
}
