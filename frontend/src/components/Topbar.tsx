import { useState } from 'react'
export default function Topbar({ onSearch }: { onSearch?: (q: string) => void }) {
  const [q, setQ] = useState('')
  const officer = localStorage.getItem('officer') || 'Officer'
  return (
    <header className="flex items-center gap-4 bg-white rounded-2xl shadow px-6 py-4 mb-6">
      <input value={q} onChange={e => { setQ(e.target.value); onSearch?.(e.target.value) }}
        placeholder="Search inspections, products, or rule IDs..." className="flex-1 text-xl border-2 rounded-2xl px-5 py-3" />
      <div className="text-2xl" title="Notifications">🔔</div>
      <div className="text-xl font-bold">👮 {officer}</div>
    </header>
  )
}
