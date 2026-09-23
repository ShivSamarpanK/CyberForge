import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useState } from 'react'
import { api, clearAuth } from '../services/api'
// Primary inspector navigation. Secondary/admin pages stay reachable under
// MORE without being deleted; all existing routes keep working.
const primary = [
  { section: 'METRISURE' },
  { s: '🏠 Home', to: '/' },
  { section: 'INSPECTION' },
  { s: '➕ New Inspection', to: '/new' },
  { s: '🔶 Review Queue', to: '/review' },
  { s: '📋 Inspection History', to: '/history' },
  { section: 'KNOWLEDGE' },
  { s: '📖 Rule Library', to: '/rules' },
  { section: 'OUTPUT' },
  { s: '📄 Reports', to: '/reports' },
]
const secondary = [
  { s: '🟢 Active Inspections', to: '/active' },
  { s: '🖼️ Evidence Repository', to: '/evidence' },
  { s: '📊 Analytics', to: '/analytics' },
  { s: '⚙️ System Settings', to: '/settings' },
]
export default function Sidebar() {
  const loc = useLocation(); const nav = useNavigate()
  const officer = localStorage.getItem('officer') || 'Officer'
  const linkCls = (to: string) => `text-[14px] rounded-xl px-4 py-3 block ${loc.pathname === to ? 'bg-white text-navy font-bold' : 'hover:bg-navy2'}`
  // Expanded state is initialized from the current route (Sidebar remounts on
  // navigation), so MORE stays open on its submenu pages and after refresh.
  // Manual toggle still works; navigating to a primary section remounts closed.
  const moreRoutes = secondary.map(it => it.to)
  const [moreOpen, setMoreOpen] = useState(moreRoutes.includes(loc.pathname))
  return (
    <aside className="w-72 shrink-0 bg-navy text-white min-h-screen p-6 flex flex-col gap-1">
      <div className="mb-6"><div className="text-3xl font-extrabold">⚖️ MetriSure</div>
        <div className="text-base opacity-80">Inspector Workstation</div></div>
      {primary.map((it: any, i) => it.section
        ? <div key={i} className="mt-4 side-sec opacity-60">{it.section === 'METRISURE' ? 'METRISURE' : it.section}</div>
        : <Link key={i} to={it.to} className={linkCls(it.to)}>{it.s}</Link>)}
      <details className="mt-4 opacity-80" open={moreOpen} onToggle={e => setMoreOpen((e.target as HTMLDetailsElement).open)}>
        <summary className="side-sec cursor-pointer px-4 py-2">MORE {moreOpen ? '▾' : '▸'}</summary>
        {secondary.map((it: any, i) => <Link key={i} to={it.to} className={linkCls(it.to)}>{it.s}</Link>)}
      </details>
      <div className="mt-auto pt-6 border-t border-white/20">
        <div className="text-[14px]">👮 {officer}</div>
        <button onClick={async () => { try { await api.post('/auth/logout') } catch { /* session ends client-side anyway */ } clearAuth(); nav('/login') }} className="mt-2 meta-t underline opacity-80">Logout</button>
      </div>
    </aside>
  )
}
