import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { Badge } from '../components/Badge'
import { api } from '../services/api'

function Shell({ title, children }: any) {
  return <div className="flex bg-slate-100 min-h-screen"><Sidebar /><main className="flex-1 p-6"><Topbar /><h2 className="text-4xl font-extrabold mb-4">{title}</h2>{children}</main></div>
}

export function History() {
  const [rows, setRows] = useState<any[]>([])
  useEffect(() => { api.get('/inspections').then(r => setRows(r.data)) }, [])
  return <Shell title="📋 Inspection History (Active + Past)">{rows.map(r => (
    <div key={r.id} className="card mb-3 flex items-center gap-4 text-xl"><b>{r.id}</b><span className="flex-1">{r.product_name} {r.demo && <span className="text-sm bg-slate-200 px-2 rounded">DEMO</span>}</span><Badge v={r.verdict} /><Link className="text-blue-700 underline font-bold" to={`/inspection/${r.id}`}>Open →</Link></div>))}</Shell>
}

export function EvidenceRepo() {
  const [rows, setRows] = useState<any[]>([])
  useEffect(() => { api.get('/inspections').then(r => setRows(r.data)) }, [])
  return <Shell title="🖼️ Evidence Repository">{rows.map(r => (
    <div key={r.id} className="card mb-3 text-xl"><b>{r.id}</b> — {r.product_name} — coverage {r.coverage} <Link className="text-blue-700 underline font-bold ml-3" to={`/inspection/${r.id}`}>View evidence →</Link></div>))}</Shell>
}

export function Rules() {
  const [rows, setRows] = useState<any[]>([]); const [q, setQ] = useState('')
  useEffect(() => { api.get('/rules').then(r => setRows(r.data)) }, [])
  const f = rows.filter(r => (r.rule_id + r.name + r.reference + r.category).toLowerCase().includes(q.toLowerCase()))
  return <Shell title="📖 Rule Library — Legal Metrology (Packaged Commodities) Rules, 2011">
    <input value={q} onChange={e => setQ(e.target.value)} placeholder="Search rule ID, name, category..." className="w-full text-xl border-2 rounded-2xl px-5 py-3 mb-4" />
    <div className="card"><table className="w-full text-lg"><thead><tr className="text-left border-b"><th>Rule ID</th><th>Reference</th><th>Name</th><th>Category</th><th>Severity</th><th>Applicability</th><th>Status</th></tr></thead>
      <tbody>{f.map(r => <tr key={r.rule_id} className="border-b"><td className="font-bold">{r.rule_id}</td><td>{r.reference}</td><td>{r.name}<div className="text-sm opacity-60">{r.description}</div></td><td>{r.category}</td><td>{r.severity}</td><td>{r.applicability}</td><td>{r.active ? '🟢 Active' : '⚪ Off'}</td></tr>)}</tbody></table></div></Shell>
}

export function Reports() {
  const [rows, setRows] = useState<any[]>([])
  useEffect(() => { api.get('/inspections').then(r => setRows(r.data)) }, [])
  const pdf = async (id: string) => { const r = await api.post(`/report/${id}`, {}, { responseType: 'blob' }); const u = URL.createObjectURL(r.data); const a = document.createElement('a'); a.href = u; a.download = `${id}.pdf`; a.click() }
  return <Shell title="📄 Inspection Reports">{rows.map(r => (
    <div key={r.id} className="card mb-3 flex items-center gap-4 text-xl"><b>{r.id}</b><span className="flex-1">{r.product_name}</span><Badge v={r.verdict} /><button onClick={() => pdf(r.id)} className="font-bold text-blue-700 underline">⬇ Download PDF</button></div>))}</Shell>
}

export function Analytics() {
  const [rows, setRows] = useState<any[]>([])
  useEffect(() => { api.get('/inspections').then(r => setRows(r.data)) }, [])
  const p = rows.filter(r => r.verdict === 'PASS').length, fl = rows.filter(r => r.verdict === 'FAIL').length, rv = rows.filter(r => r.verdict === 'REVIEW').length
  return <Shell title="📊 Analytics & Violation Categories">
    <div className="grid grid-cols-3 gap-4">{[['PASS', p, 'bg-green-100'], ['FAIL', fl, 'bg-red-100'], ['REVIEW', rv, 'bg-orange-100']].map(([k, v, c]: any) => <div key={k} className={`${c} card text-center`}><div className="text-2xl font-bold">{k}</div><div className="text-5xl font-extrabold">{v}</div></div>)}</div>
    <div className="card mt-4 text-xl">Evidence Coverage is shown per inspection (e.g. 8/10). No arbitrary legal-compliance score is used — by design.</div></Shell>
}

export function Settings() {
  return <Shell title="⚙️ System Settings"><div className="card text-xl space-y-3">
    <div><b>Backend:</b> http://localhost:8000 (see /docs)</div>
    <div><b>GEMINI_API_KEY:</b> set env var to enable Gemini structuring; else regex fallback.</div>
    <div><b>PaddleOCR:</b> optional; mock OCR fallback keeps demo working.</div>
    <div><b>Officer:</b> single-login prototype — no RBAC. {localStorage.getItem('officer')}</div></div></Shell>
}
