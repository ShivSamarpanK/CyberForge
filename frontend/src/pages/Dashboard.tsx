import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { Badge } from '../components/Badge'
import { api } from '../services/api'

function greeting() {
  const h = new Date().getHours()
  if (h < 12) return 'GOOD MORNING'
  if (h < 17) return 'GOOD AFTERNOON'
  return 'GOOD EVENING'
}

export default function Dashboard() {
  const [rows, setRows] = useState<any[]>([])
  const [queueCount, setQueueCount] = useState<number | null>(null)
  const [todayCount, setTodayCount] = useState<number | null>(null)
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [errMsg, setErrMsg] = useState('')
  const officer = localStorage.getItem('officer') || 'Officer'
  useEffect(() => {
    setState('loading')
    Promise.all([api.get('/inspections'), api.get('/review-queue'), api.get('/dashboard/stats')])
      .then(([ri, rq, rs]) => { setRows(ri.data); setQueueCount(rq.data.count ?? 0); setTodayCount(rs.data.today_count ?? 0); setState('ready') })
      .catch((e: any) => { setErrMsg(e?.response?.data?.detail || e?.message || 'Could not reach backend'); setState('error') })
  }, [])
  const findings = rows.filter(r => (r.findings || []).some((x: any) => x.status === 'FAIL')).length
  const recent = rows.slice(0, 5)
  return (
    <div className="flex bg-slate-100 min-h-screen">
      <Sidebar />
      <main className="flex-1 p-6">
        <Topbar />
        <h2 className="page-h mb-1">{greeting()}, OFFICER</h2>
        <div className="secondary-t opacity-70 mb-4">{officer} · Legal Metrology field workstation · {new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</div>
        {state === 'loading' && <div className="card body-t">⏳ Loading command center...</div>}
        {state === 'error' && <div className="card sec-h text-red-700"><b>⚠ Command center failed to load.</b><div className="mt-2 body-t font-normal">{errMsg}</div></div>}
        {state === 'ready' && <>
          <h3 className="sec-h mb-3">TODAY'S WORK</h3>
          <div className="grid grid-cols-4 gap-4 mb-6">
            <div className="card text-center"><div className="kpi-title">📊 Total Inspected Today</div><div className="kpi-num text-navy">{todayCount ?? '—'}</div><div className="secondary-t opacity-70">inspections</div></div>
            <Link to="/review" className="card text-center hover:shadow-lg"><div className="kpi-title">🔶 Review Queue</div><div className="kpi-num text-orange-600">{queueCount ?? '—'}</div><div className="secondary-t opacity-70">items need review</div></Link>
            <div className="card text-center"><div className="kpi-title">⚠ Potential Findings</div><div className="kpi-num text-red-600">{findings}</div><div className="secondary-t opacity-70">inspections with FAIL findings</div></div>
            <Link to="/reports" className="card text-center hover:shadow-lg"><div className="kpi-title">📄 Reports Ready</div><div className="kpi-num text-navy">{rows.length}</div><div className="secondary-t opacity-70">inspections reportable</div></Link>
          </div>
          <div className="card mb-6">
            <h3 className="sec-h mb-3">🕘 Recent inspections</h3>
            {recent.length === 0
              ? <div className="body-t opacity-70">No inspections yet — start the first one above.</div>
              : <>{recent.map(r => <div key={r.id} className="flex items-center gap-4 body-t border-b py-2"><b>{r.id}</b><span className="flex-1">{r.product_name} {r.demo ? <span className="meta-t bg-slate-200 px-2 rounded">DEMO</span> : ''}</span><Badge v={r.verdict} /><Link className="text-blue-700 underline font-bold" to={`/inspection/${r.id}`}>Open →</Link></div>)}</>}
          </div>
        </>}
      </main>
    </div>
  )
}
