import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { api } from '../services/api'

const FILTERS = ['ALL', 'CONFLICTS', 'LOW_CONFIDENCE', 'VISUAL', 'MISSING_EVIDENCE'] as const
const KIND_ICON: Record<string, string> = {
  CONFLICTS: '🟠', LOW_CONFIDENCE: '🟡', VISUAL: '🟠', MISSING_EVIDENCE: '🟠',
}
const KIND_LABEL: Record<string, string> = {
  CONFLICTS: 'Conflict', LOW_CONFIDENCE: 'Low confidence',
  VISUAL: 'Visual check', MISSING_EVIDENCE: 'Missing evidence',
}

export default function ReviewQueue() {
  const [items, setItems] = useState<any[]>([])
  const [filter, setFilter] = useState<string>('ALL')
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading')
  const [errMsg, setErrMsg] = useState('')
  useEffect(() => {
    api.get('/review-queue')
      .then(r => { setItems(r.data.items || []); setState('ready') })
      .catch((e: any) => { setErrMsg(e?.response?.data?.detail || e?.message || 'Could not reach backend'); setState('error') })
  }, [])
  const shown = useMemo(() => filter === 'ALL' ? items : items.filter(i => i.kind === filter), [items, filter])
  // One package → one review card. Items for the same inspection are grouped
  // so a single package never produces a wall of repeated prompts.
  const groups = useMemo(() => {
    const m = new Map<string, { inspection_id: string; product: string; items: any[] }>()
    for (const it of shown) {
      const g = m.get(it.inspection_id) || { inspection_id: it.inspection_id, product: it.product, items: [] as any[] }
      g.items.push(it)
      m.set(it.inspection_id, g)
    }
    return [...m.values()]
  }, [shown])
  return (
    <div className="flex bg-slate-100 min-h-screen">
      <Sidebar />
      <main className="flex-1 p-6">
        <Topbar />
        <h2 className="page-h mb-1">🔶 Review Queue</h2>
        <div className="secondary-t opacity-70 mb-4">NEEDS REVIEW — {state === 'ready' ? items.length : '…'}</div>
        <div className="flex gap-2 flex-wrap mb-4">
          {FILTERS.map(f => (
            <button key={f} onClick={() => setFilter(f)}
              className={`btn-t px-5 py-2 rounded-full ${filter === f ? 'bg-navy text-white' : 'bg-white shadow'}`}>
              {f.replace('_', ' ')}{f === 'ALL' && state === 'ready' ? ` (${items.length})` : ''}
            </button>))}
        </div>
        {state === 'loading' && <div className="card body-t">⏳ Loading review items...</div>}
        {state === 'error' && <div className="card sec-h text-red-700"><b>⚠ Review queue failed to load.</b><div className="mt-2 body-t font-normal">{errMsg}</div></div>}
        {state === 'ready' && shown.length === 0 && (
          <div className="card body-t opacity-70">{items.length === 0 ? '✅ Nothing needs review — all inspections are resolved.' : 'No items under this filter.'}</div>)}
        {state === 'ready' && groups.map((g) => (
          <div key={g.inspection_id} className="card mb-3">
            <div className="flex items-center gap-3 flex-wrap">
              <b className="hero-h flex-1">{g.product || g.inspection_id}</b>
              <span className="badge-t bg-orange-100 text-orange-800 px-3 py-1 rounded-full">
                {g.items.length} review{g.items.length === 1 ? '' : 's'}
              </span>
            </div>
            <div className="flex gap-2 flex-wrap mt-2">
              {[...new Set(g.items.map((it: any) => it.kind))].map((k: any) => (
                <span key={k} className="meta-t bg-slate-100 px-2 py-1 rounded-full">{KIND_ICON[k] || '🟠'} {KIND_LABEL[k] || k}</span>))}
            </div>
            <ul className="mt-2 space-y-1">
              {g.items.slice(0, 3).map((it: any, i: number) => (
                <li key={i} className="body-t"><b>{it.title}</b> <span className="opacity-70">— {it.detail}</span></li>))}
              {g.items.length > 3 && <li className="secondary-t opacity-70">+{g.items.length - 3} more…</li>}
            </ul>
            <div className="meta-t opacity-60 mt-1">{g.inspection_id}</div>
            <Link to={`/inspection/${g.inspection_id}`} className="inline-block mt-2 btn-t text-white bg-blue-600 px-6 py-2 rounded-2xl">OPEN INSPECTION →</Link>
          </div>))}
      </main>
    </div>
  )
}
