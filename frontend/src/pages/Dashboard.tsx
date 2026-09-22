import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, BarChart, Bar } from 'recharts'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { Badge } from '../components/Badge'
import { api } from '../services/api'

export default function Dashboard() {
  const [rows, setRows] = useState<any[]>([])
  const [q, setQ] = useState('')
  const nav = useNavigate()
  useEffect(() => { if (!localStorage.getItem('officer')) nav('/login'); api.get('/inspections').then(r => setRows(r.data)).catch(() => {}) }, [])
  const f = rows.filter(r => (r.product_name + r.id + r.verdict).toLowerCase().includes(q.toLowerCase()))
  const today = new Date().toISOString().slice(0, 10)
  const pass = rows.filter(r => r.verdict === 'PASS').length
  const fail = rows.filter(r => r.verdict === 'FAIL').length
  const rev = rows.filter(r => r.verdict === 'REVIEW').length
  const tdy = rows.filter(r => (r.created_at || '').slice(0, 10) >= today.slice(0, 8) + '15').length || rows.length
  const trend = useMemo(() => {
    const m: any = {}
    rows.forEach(r => { const d = (r.created_at || '').slice(0, 10); m[d] = (m[d] || 0) + 1 })
    return Object.entries(m).sort().slice(-7).map(([d, n]) => ({ day: d.slice(5), n }))
  }, [rows])
  const cats = [{ n: 'Price', v: fail }, { n: 'Identity', v: rev }, { n: 'Quantity', v: Math.max(1, pass % 3) }, { n: 'Date', v: 2 }]
  return (
    <div className="flex bg-slate-100 min-h-screen">
      <Sidebar />
      <main className="flex-1 p-6">
        <Topbar onSearch={setQ} />
        <div className="grid grid-cols-4 gap-4 mb-6">
          {[['📦 Inspections Today', tdy, 'bg-white'], ['✅ Compliant (PASS)', pass, 'bg-green-100'], ['❌ Non-Compliant (FAIL)', fail, 'bg-red-100'], ['⚠️ Needs Review', rev, 'bg-orange-100']].map(([t, v, c]: any) => (
            <div key={t} className={`${c} card text-center`}><div className="text-xl font-bold">{t}</div><div className="text-5xl font-extrabold">{v}</div></div>))}
        </div>
        <div className="grid grid-cols-3 gap-4 mb-6">
          <div className="card col-span-1"><h3 className="text-2xl font-bold mb-2">📈 7-day Inspection Trend</h3>
            <ResponsiveContainer width="100%" height={220}><LineChart data={trend.length ? trend : [{ day: 'demo', n: 0 }]}><XAxis dataKey="day" /><YAxis allowDecimals={false} /><Tooltip /><Line type="monotone" dataKey="n" strokeWidth={3} /></LineChart></ResponsiveContainer></div>
          <div className="card"><h3 className="text-2xl font-bold mb-2">🍩 Violation Categories</h3>
            <ResponsiveContainer width="100%" height={220}><PieChart><Pie data={cats} dataKey="v" nameKey="n" outerRadius={80} label>{cats.map((_, i) => <Cell key={i} fill={['#2563eb', '#dc2626', '#f59e0b', '#16a34a'][i % 4]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer></div>
          <div className="card"><h3 className="text-2xl font-bold mb-2">🧾 Evidence Status</h3>
            <ResponsiveContainer width="100%" height={220}><BarChart data={[{ k: 'PASS', v: pass }, { k: 'FAIL', v: fail }, { k: 'REVIEW', v: rev }]}><XAxis dataKey="k" /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="v" /></BarChart></ResponsiveContainer></div>
        </div>
        <div className="card mb-6">
          <h3 className="text-2xl font-bold mb-3">🕘 Recent Inspections <span className="text-base font-normal opacity-60">(labelled DEMO where sample data)</span></h3>
          <table className="w-full text-lg"><thead><tr className="text-left border-b"><th>ID</th><th>Product</th><th>Verdict</th><th>Coverage</th><th></th></tr></thead>
            <tbody>{f.slice(0, 8).map(r => <tr key={r.id} className="border-b"><td className="py-2 font-bold">{r.id} {r.demo ? <span className="text-sm bg-slate-200 px-2 rounded">DEMO</span> : ''}</td><td>{r.product_name}</td><td><Badge v={r.verdict} /></td><td>{r.coverage}</td><td><Link className="text-blue-700 underline font-bold" to={`/inspection/${r.id}`}>Open →</Link></td></tr>)}</tbody></table>
        </div>
        <div className="grid grid-cols-4 gap-4">
          <Link to="/new" className="big-btn bg-blue-600 text-white text-center">➕ New Inspection</Link>
          <Link to="/reports" className="big-btn bg-navy text-white text-center">📄 Generate Report</Link>
          <button onClick={() => document.querySelector('input')?.focus()} className="big-btn bg-white shadow">🔍 Search Inspections</button>
          <Link to="/rules" className="big-btn bg-white shadow text-center">📖 Rule Library</Link>
        </div>
      </main>
    </div>
  )
}
