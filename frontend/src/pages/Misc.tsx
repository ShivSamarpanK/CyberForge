import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { Badge } from '../components/Badge'
import { api, backendLabel } from '../services/api'

function Shell({ title, children }: any) {
  return <div className="flex bg-slate-100 min-h-screen"><Sidebar /><main className="flex-1 p-6"><Topbar /><h2 className="page-h mb-4">{title}</h2>{children}</main></div>
}

function useRows(url: string) {
  const [rows, setRows] = useState<any[]>([])
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [errMsg, setErrMsg] = useState('')
  useEffect(() => {
    api.get(url)
      .then(r => { setRows(r.data); setState('ready') })
      .catch((e: any) => { setErrMsg(e?.response?.data?.detail || e?.message || 'Could not reach backend'); setState('error') })
  }, [url])
  return { rows, state, errMsg }
}

function StateMsg({ state, errMsg, emptyText }: any) {
  if (state === 'loading') return <div className="card body-t">⏳ Loading...</div>
  if (state === 'error') return <div className="card sec-h text-red-700"><b>⚠ Failed to load.</b> <span className="body-t font-normal">{errMsg}</span></div>
  return <div className="card body-t opacity-70">{emptyText}</div>
}

export function History({ activeOnly }: { activeOnly?: boolean }) {
  const { rows, state, errMsg } = useRows('/inspections')
  const [params] = useSearchParams()
  const [q, setQ] = useState(params.get('q') || '')
  useEffect(() => { setQ(params.get('q') || '') }, [params])
  const needle = q.trim().toLowerCase()
  const list = (activeOnly ? rows.filter(r => r.verdict === 'FAIL' || r.verdict === 'REVIEW') : rows)
    .filter(r => !needle
      || `${r.product_name || ''} ${r.id || ''} ${r.verdict || ''}`.toLowerCase().includes(needle)
      || (r.findings || []).some((x: any) => `${x.rule_id || ''} ${x.reference || ''} ${x.name || ''}`.toLowerCase().includes(needle)))
  return <Shell title={activeOnly ? '🟢 Active Inspections (FAIL / REVIEW need action)' : '📋 Inspection History'}>
    <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search inspections, products, or rule IDs..." className="w-full input-t border-2 rounded-2xl px-5 py-3 mb-4" />
    {state !== 'ready' || list.length === 0
      ? <StateMsg state={state} errMsg={errMsg} emptyText={rows.length === 0 ? 'No inspections yet.' : (activeOnly ? 'No active inspections — everything is compliant.' : 'No inspections match this search.')} />
      : <>{list.map(r => (
        <div key={r.id} className="card mb-3 flex items-center gap-4 body-t"><b>{r.id}</b><span className="flex-1">{r.product_name} {r.demo ? <span className="meta-t bg-slate-200 px-2 rounded">DEMO</span> : ''}</span><Badge v={r.verdict} /><Link className="text-blue-700 underline font-bold" to={`/inspection/${r.id}`}>Open →</Link></div>))}</>}
  </Shell>
}

export function EvidenceRepo() {
  const { rows, state, errMsg } = useRows('/inspections')
  return <Shell title="🖼️ Evidence Repository">
    {state !== 'ready' || rows.length === 0
      ? <StateMsg state={state} errMsg={errMsg} emptyText="No evidence yet — upload a package in New Inspection." />
      : <>{rows.map(r => (
        <div key={r.id} className="card mb-3 body-t"><b>{r.id}</b> — {r.product_name} — coverage {r.coverage} <Link className="text-blue-700 underline font-bold ml-3" to={`/inspection/${r.id}`}>View evidence →</Link></div>))}</>}
  </Shell>
}

export function Rules() {
  const { rows, state, errMsg } = useRows('/rules')
  const [q, setQ] = useState('')
  const f = rows.filter(r => (r.rule_id + r.name + r.reference + r.category).toLowerCase().includes(q.toLowerCase()))
  return <Shell title="📖 Rule Library — Legal Metrology (Packaged Commodities) Rules, 2011">
    <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search rule ID, name, category..." className="w-full input-t border-2 rounded-2xl px-5 py-3 mb-4" />
    {state === 'loading' ? <div className="card body-t">⏳ Loading rules...</div>
      : state === 'error' ? <div className="card sec-h text-red-700"><b>⚠ Failed to load rules.</b> <span className="body-t font-normal">{errMsg}</span></div>
        : <div className="card overflow-x-auto"><table className="w-full body-t table-fixed"><colgroup><col style={{ width: '150px' }} /><col /><col style={{ width: '120px' }} /><col style={{ width: '32%' }} /></colgroup><thead><tr className="text-left border-b"><th className="py-2 pr-3">Rule ID</th><th className="py-2 pr-3">Name</th><th className="py-2 pr-3">Category</th><th className="py-2">Applicability</th></tr></thead>
          <tbody>{f.map(r => <tr key={r.rule_id} className="border-b align-top"><td className="font-bold py-2 pr-3 whitespace-nowrap">{r.rule_id}</td><td className="py-2 pr-3">{r.name}<div className="meta-t opacity-60">{r.description}</div></td><td className="py-2 pr-3">{r.category}</td><td className="py-2">{r.applicability}</td></tr>)}</tbody></table></div>}
  </Shell>
}

export function Reports() {
  const { rows, state, errMsg } = useRows('/inspections')
  const [busy, setBusy] = useState('')
  const pdf = async (id: string) => {
    setBusy(id)
    try { const r = await api.post(`/report/${id}`, {}, { responseType: 'blob' }); const u = URL.createObjectURL(r.data); const a = document.createElement('a'); a.href = u; a.download = `${id}.pdf`; document.body.appendChild(a); a.click(); a.remove() }
    catch (e: any) { alert(e?.response?.data?.detail || 'Report failed. Is the backend running?') }
    finally { setBusy('') }
  }
  return <Shell title="📄 Inspection Reports">
    {state !== 'ready' || rows.length === 0
      ? <StateMsg state={state} errMsg={errMsg} emptyText="No inspections to report on yet." />
      : <>{rows.map(r => (
        <div key={r.id} className="card mb-3 flex items-center gap-4 body-t"><b>{r.id}</b><span className="flex-1">{r.product_name}</span><Badge v={r.verdict} /><button onClick={() => pdf(r.id)} className="font-bold text-blue-700 underline">{busy === r.id ? '⏳...' : '⬇ Download PDF'}</button></div>))}</>}
  </Shell>
}

export function Analytics() {
  const { rows, state, errMsg } = useRows('/inspections')
  const p = rows.filter(r => r.verdict === 'PASS').length, fl = rows.filter(r => r.verdict === 'FAIL').length, rv = rows.filter(r => r.verdict === 'REVIEW').length
  return <Shell title="📊 Analytics & Violation Categories">
    {state === 'loading' ? <div className="card body-t">⏳ Loading analytics...</div>
      : state === 'error' ? <div className="card sec-h text-red-700"><b>⚠ Failed to load.</b> <span className="body-t font-normal">{errMsg}</span></div>
        : <>
          <div className="grid grid-cols-3 gap-4">{[['PASS', p, 'bg-green-100'], ['FAIL', fl, 'bg-red-100'], ['REVIEW', rv, 'bg-orange-100']].map(([k, v, c]: any) => <div key={k} className={`${c} card text-center`}><div className="kpi-title">{k}</div><div className="kpi-num">{v}</div></div>)}</div>
          <div className="card mt-4 body-t">Counts come from real stored inspection verdicts. Evidence Coverage is shown per inspection (e.g. 8/10). No arbitrary legal-compliance score is used — by design.</div>
        </>}
  </Shell>
}

export function Settings() {
  const [h, setH] = useState<any>(null)
  const [herr, setHerr] = useState('')
  useEffect(() => { api.get('/system/health').then(r => setH(r.data)).catch((e: any) => setHerr(e?.response?.data?.detail || e?.message || 'unreachable')) }, [])
  const pill = (ok: boolean, t: string) => <span className={`${ok ? 'bg-green-600' : 'bg-red-600'} text-white px-3 py-1 rounded-full font-bold`}>{t}</span>
  return <Shell title="⚙️ System Settings"><div className="card body-t space-y-3">
    <div><b>Backend:</b> {backendLabel()} (see /docs)</div>
    <div><b>GEMINI_API_KEY:</b> set env var to enable Gemini structuring; else deterministic regex.</div>
    <div><b>Officer:</b> authenticated session — {localStorage.getItem('officer') || 'unknown'} ({localStorage.getItem('email') || ''})</div></div>
    <div className="card body-t space-y-3 mt-4">
      <div className="sec-h">🖥️ OCR / System status {h && <span className="meta-t font-normal opacity-60">(live from /system/health)</span>}</div>
      {herr && <div className="text-red-700 font-bold">⚠ Health check failed: {herr} — is the backend running?</div>}
      {h && <>
        <div>Database: {pill(!!h.database?.ok, h.database?.ok ? `CONNECTED (${h.database?.inspections ?? 0} inspections)` : 'ERROR')} <span className="opacity-70 secondary-t">{h.database?.backend || ''}</span></div>
        <div>Tesseract: {pill(h.tesseract_binary && h.tesseract_python, h.tesseract_binary && h.tesseract_python ? 'AVAILABLE' : !h.tesseract_binary ? 'NOT INSTALLED' : 'ERROR')}
          <span className="opacity-70 secondary-t"> {h.tesseract_version || ''}{h.tesseract_binary_source ? ` (via ${h.tesseract_binary_source})` : ''}</span>
          {h.tesseract_unavailable_reason && <div className="secondary-t text-red-700">{h.tesseract_unavailable_reason}</div>}</div>
        <div>PaddleOCR: {pill(h.paddleocr, h.paddleocr ? 'AVAILABLE' : 'NOT INSTALLED')}</div>
        <div>Gemini: {pill(h.gemini, h.gemini ? 'AVAILABLE' : 'NOT CONFIGURED')} <span className="opacity-70 secondary-t">{h.gemini_detail || ''}</span></div>
        <div>OpenCV: {pill(h.opencv, h.opencv ? `AVAILABLE${h.opencv_version ? ' ' + h.opencv_version : ''}` : 'ERROR')}</div>
        <div>Selected OCR engine: <b>{h.selected_ocr_engine}</b></div>
      </>}
    </div></Shell>
}
