import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, BarChart, Bar } from 'recharts'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { Badge } from '../components/Badge'
import { api } from '../services/api'

const COLORS = ['#2563eb', '#dc2626', '#f59e0b', '#16a34a', '#7c3aed', '#0d9488']

export default function Dashboard() {
  const [rows, setRows] = useState<any[]>([])
  const [stats, setStats] = useState<any>(null)
  const [q, setQ] = useState('')
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [errMsg, setErrMsg] = useState('')
  useEffect(() => {
    setState('loading')
    Promise.all([api.get('/inspections'), api.get('/dashboard/stats')])
      .then(([ri, rs]) => { setRows(ri.data); setStats(rs.data); setState('ready') })
      .catch((e: any) => { setErrMsg(e?.response?.data?.detail || e?.message || 'Could not reach backend'); setState('error') })
  }, [])
  // Search covers inspection ID, product, verdict AND rule IDs/references in findings.
  const f = useMemo(() => {
    const needle = q.trim().toLowerCase()
    if (!needle) return rows
    return rows.filter(r => {
      const hay = `${r.product_name || ''} ${r.id || ''} ${r.verdict || ''}`.toLowerCase()
      if (hay.includes(needle)) return true
      return (r.findings || []).some((x: any) =>
        `${x.rule_id || ''} ${x.reference || ''} ${x.name || ''}`.toLowerCase().includes(needle))
    })
  }, [rows, q])
  const pass = stats?.pass ?? 0, fail = stats?.fail ?? 0, rev = stats?.review ?? 0
  const cats = stats?.categories ?? []
  const ev = stats?.evidence ?? { with_evidence: 0, without_evidence: 0 }
  return (
    <div className="flex bg-slate-100 min-h-screen">
      <Sidebar />
      <main className="flex-1 p-6">
        <Topbar onSearch={setQ} />
        {state === 'loading' && <div className="card text-2xl">⏳ Loading dashboard...</div>}
        {state === 'error' && <div className="card text-2xl text-red-700"><b>⚠ Dashboard failed to load.</b><div className="mt-2">{errMsg}</div></div>}
        {state === 'ready' && <>
          <div className="grid grid-cols-4 gap-4 mb-6">
            {[['📦 Inspections Today', stats?.today_count ?? 0, 'bg-white'], ['✅ Compliant (PASS)', pass, 'bg-green-100'], ['❌ Non-Compliant (FAIL)', fail, 'bg-red-100'], ['⚠️ Needs Review', rev, 'bg-orange-100']].map(([t, v, c]: any) => (
              <div key={t} className={`${c} card text-center`}><div className="text-xl font-bold">{t}</div><div className="text-5xl font-extrabold">{v}</div></div>))}
          </div>
          <div className="grid grid-cols-3 gap-4 mb-6">
            <div className="card col-span-1"><h3 className="text-2xl font-bold mb-2">📈 7-day Inspection Trend</h3>
              {(stats?.trend ?? []).every((d: any) => !d.n)
                ? <div className="text-lg opacity-70 py-10 text-center">No inspections in the last 7 days.</div>
                : <ResponsiveContainer width="100%" height={220}><LineChart data={stats.trend}><XAxis dataKey="day" /><YAxis allowDecimals={false} /><Tooltip /><Line type="monotone" dataKey="n" strokeWidth={3} /></LineChart></ResponsiveContainer>}</div>
            <div className="card"><h3 className="text-2xl font-bold mb-2">🍩 Violation Categories (real findings)</h3>
              {cats.length === 0
                ? <div className="text-lg opacity-70 py-10 text-center">No FAIL/REVIEW findings recorded.</div>
                : <ResponsiveContainer width="100%" height={220}><PieChart><Pie data={cats} dataKey="v" nameKey="n" outerRadius={80} label>{cats.map((_: any, i: number) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer>}</div>
            <div className="card"><h3 className="text-2xl font-bold mb-2">🧾 Evidence Status (real findings)</h3>
              <ResponsiveContainer width="100%" height={220}><BarChart data={[{ k: 'With boxes', v: ev.with_evidence }, { k: 'No boxes', v: ev.without_evidence }]}><XAxis dataKey="k" /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="v" /></BarChart></ResponsiveContainer></div>
          </div>
          <div className="card mb-6">
            <h3 className="text-2xl font-bold mb-3">🕘 Recent Inspections <span className="text-base font-normal opacity-60">(labelled DEMO where sample data)</span></h3>
            {f.length === 0
              ? <div className="text-lg opacity-70">{rows.length === 0 ? 'No inspections yet — create the first one with New Inspection.' : 'No inspections match this search.'}</div>
              : <table className="w-full text-lg"><thead><tr className="text-left border-b"><th>ID</th><th>Product</th><th>Verdict</th><th>Coverage</th><th></th></tr></thead>
                <tbody>{f.slice(0, 8).map(r => <tr key={r.id} className="border-b"><td className="py-2 font-bold">{r.id} {r.demo ? <span className="text-sm bg-slate-200 px-2 rounded">DEMO</span> : ''}</td><td>{r.product_name}</td><td><Badge v={r.verdict} /></td><td>{r.coverage}</td><td><Link className="text-blue-700 underline font-bold" to={`/inspection/${r.id}`}>Open →</Link></td></tr>)}</tbody></table>}
          </div>
          <div className="grid grid-cols-4 gap-4">
            <Link to="/new" className="big-btn bg-blue-600 text-white text-center">➕ New Inspection</Link>
            <Link to="/reports" className="big-btn bg-navy text-white text-center">📄 Generate Report</Link>
            <button onClick={() => document.querySelector('input')?.focus()} className="big-btn bg-white shadow">🔍 Search Inspections</button>
            <Link to="/rules" className="big-btn bg-white shadow text-center">📖 Rule Library</Link>
          </div>
        </>}
      </main>
    </div>
  )
}
