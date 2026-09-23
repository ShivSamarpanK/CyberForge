import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, clearAuth } from '../services/api'
const items = [
  { s: 'Dashboard', to: '/' },
  { s: 'INSPECTIONS', h: 1 },
  { s: '➕ New Inspection', to: '/new' },
  { s: '🟢 Active Inspections', to: '/active' },
  { s: '📋 Inspection History', to: '/history' },
  { s: 'EVIDENCE', h: 1 },
  { s: '🖼️ Evidence Repository', to: '/evidence' },
  { s: 'COMPLIANCE', h: 1 },
  { s: '📖 Rule Library', to: '/rules' },
  { s: '⚠️ Violation Categories', to: '/analytics' },
  { s: 'REPORTS', h: 1 },
  { s: '📄 Inspection Reports', to: '/reports' },
  { s: '📊 Analytics', to: '/analytics' },
  { s: 'SETTINGS', h: 1 },
  { s: '⚙️ System Settings', to: '/settings' },
]
export default function Sidebar() {
  const loc = useLocation(); const nav = useNavigate()
  const officer = localStorage.getItem('officer') || 'Officer'
  return (
    <aside className="w-72 shrink-0 bg-navy text-white min-h-screen p-6 flex flex-col gap-1">
      <div className="mb-6"><div className="text-3xl font-extrabold">⚖️ MetriSure</div>
        <div className="text-base opacity-80">Legal Metrology Compliance</div></div>
      {items.map((it: any, i) => it.h
        ? <div key={i} className="mt-4 text-sm tracking-widest opacity-60 font-bold">{it.s}</div>
        : <Link key={i} to={it.to} className={`text-lg rounded-xl px-4 py-3 block ${loc.pathname === it.to ? 'bg-white text-navy font-bold' : 'hover:bg-navy2'}`}>{it.s}</Link>)}
      <div className="mt-auto pt-6 border-t border-white/20">
        <div className="text-lg">👮 {officer}</div>
        <button onClick={async () => { try { await api.post('/auth/logout') } catch { /* session ends client-side anyway */ } clearAuth(); nav('/login') }} className="mt-2 text-base underline opacity-80">Logout</button>
      </div>
    </aside>
  )
}
