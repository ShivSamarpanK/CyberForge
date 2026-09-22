import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { Badge } from '../components/Badge'
import { api, imgUrl } from '../services/api'

export default function Workspace() {
  const { id } = useParams()
  const [d, setD] = useState<any>(null)
  const [sel, setSel] = useState<any>(null)
  const [listing, setListing] = useState({ product_name: '', net_quantity: '', mrp: '', manufacturer: '' })
  const [conf, setConf] = useState<any[]>([])
  const [phys, setPhys] = useState({ declared_quantity: '', actual_quantity: '' })
  const [pdiff, setPdiff] = useState<any>(null)
  const load = () => api.get(`/inspection/${id}`).then(r => setD(r.data))
  useEffect(() => { load() }, [id])
  if (!d) return <div className="p-10 text-2xl">Loading inspection...</div>
  const counts = { P: d.findings?.filter((x: any) => x.status === 'PASS').length || 0, F: d.findings?.filter((x: any) => x.status === 'FAIL').length || 0, R: d.findings?.filter((x: any) => x.status === 'REVIEW').length || 0 }
  const doCompare = async () => { const r = await api.post('/inspection/compare', { inspection_id: id, listing }); setConf(r.data.conflicts) }
  const doPhys = async () => { const r = await api.post('/inspection/physical', { inspection_id: id, ...phys }); setPdiff(r.data) }
  const pdf = async () => { const r = await api.post(`/report/${id}`, {}, { responseType: 'blob' }); const u = URL.createObjectURL(r.data); const a = document.createElement('a'); a.href = u; a.download = `${id}.pdf`; a.click() }
  return (
    <div className="flex bg-slate-100 min-h-screen"><Sidebar />
      <main className="flex-1 p-6"><Topbar />
        <div className="flex items-center gap-4 mb-4">
          <h2 className="text-4xl font-extrabold">{d.product_name}</h2><Badge v={d.verdict} />
          <span className="text-xl">ID: <b>{d.id}</b> | Evidence Coverage: <b>{d.coverage}</b></span>
        </div>
        <div className="grid grid-cols-4 gap-4 mb-4">
          <div className="card text-center text-xl">Applicable<b className="block text-4xl">{d.findings?.length}</b></div>
          <div className="card text-center text-xl text-green-700">Passed<b className="block text-4xl">{counts.P}</b></div>
          <div className="card text-center text-xl text-red-700">Failed<b className="block text-4xl">{counts.F}</b></div>
          <div className="card text-center text-xl text-orange-600">Review<b className="block text-4xl">{counts.R}</b></div>
        </div>
        <div className="card mb-4 text-xl"><b>➡️ Next Best Action:</b> {d.next_action}
          <button onClick={pdf} className="ml-4 big-btn bg-blue-600 text-white !py-2 !px-6">📄 Generate PDF Report</button></div>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <h3 className="text-2xl font-bold mb-2">Rule checks — click VIEW EVIDENCE</h3>
            {d.findings?.map((f: any, i: number) => (
              <div key={i} className="card mb-3">
                <div className="flex gap-3 items-center"><Badge v={f.status} /><b className="text-xl">{f.reference}</b><span className="text-lg opacity-70">{f.rule_id} — {f.name}</span></div>
                <div className="text-lg mt-2"><b>Detected:</b> {f.detected_value}</div>
                <div className="text-lg opacity-80">{f.explanation}</div>
                <button onClick={() => setSel(f)} className="mt-2 text-lg font-bold text-blue-700 underline">🔍 VIEW EVIDENCE ({(f.evidence || []).length} boxes)</button>
              </div>))}
          </div>
          <div>
            <div className="card mb-4"><h3 className="text-2xl font-bold">📋 Extracted declarations (Gemini-structured)</h3>
              <table className="w-full text-lg mt-2">{Object.entries(d.fields || {}).filter(([k]) => !k.startsWith('_')).map(([k, v]: any) => <tr key={k} className="border-b"><td className="font-bold py-1 pr-3">{k}</td><td>{v || '—'}</td></tr>)}</table></div>
            <div className="card mb-4"><h3 className="text-2xl font-bold">🖼️ Evidence images + OCR boxes</h3>
              {d.images?.map((im: any) => (
                <div key={im.id} className="mb-3"><div className="font-bold text-lg">{im.side}</div>
                  <div className="relative inline-block"><img src={imgUrl(JSON.parse(d.images_json || '[]').find((x: any) => x.side === im.side)?.url || '')} onError={(e: any) => e.target.style.display = 'none'} className="rounded-xl max-h-64" alt="" />
                    {(sel?.evidence || []).filter((e: any) => e.side === im.side).map((b: any, j: number) => {
                      const xs = b.box.map((p: any) => p[0]); const ys = b.box.map((p: any) => p[1])
                      return <div key={j} title={b.text} className="absolute border-4 border-yellow-400 bg-yellow-300/30" style={{ left: 0, top: 0, width: 120, height: 24 }} />
                    })}</div>
                  <div className="text-base opacity-70">Quality: {im.quality_json}</div></div>))}
              {sel && <div className="bg-yellow-100 rounded-xl p-3 text-lg"><b>Selected:</b> {sel.reference} — matched OCR text:<ul>{(sel.evidence || []).map((e: any, i: number) => <li key={i}>“{e.text}” ({(e.conf * 100).toFixed(0)}%) [{e.side}]</li>)}</ul></div>}</div>
            <div className="card mb-4"><h3 className="text-2xl font-bold">🔀 Cross-check vs product listing (conflicts → REVIEW)</h3>
              <div className="grid grid-cols-2 gap-2 mt-2">{Object.keys(listing).map(k => <input key={k} placeholder={k} value={(listing as any)[k]} onChange={e => setListing({ ...listing, [k]: e.target.value })} className="text-lg border-2 rounded-xl px-3 py-2" />)}</div>
              <button onClick={doCompare} className="big-btn bg-navy text-white mt-3 !py-2">Compare</button>
              {conf.map((c: any, i: number) => <div key={i} className="mt-2 text-lg bg-orange-100 rounded-xl p-2">⚠ {c.field}: pack “{c.package}” vs listing “{c.listing}” — {c.note}</div>)}</div>
            <div className="card"><h3 className="text-2xl font-bold">⚖️ Physical verification</h3>
              <div className="flex gap-2 mt-2"><input placeholder="Declared qty (e.g. 500)" value={phys.declared_quantity} onChange={e => setPhys({ ...phys, declared_quantity: e.target.value })} className="text-lg border-2 rounded-xl px-3 py-2 flex-1" />
                <input placeholder="Actual measured" value={phys.actual_quantity} onChange={e => setPhys({ ...phys, actual_quantity: e.target.value })} className="text-lg border-2 rounded-xl px-3 py-2 flex-1" /></div>
              <button onClick={doPhys} className="big-btn bg-green-700 text-white mt-3 !py-2">Check difference</button>
              {pdiff && <div className="mt-2 text-lg">Difference: <b>{pdiff.diff ?? '—'}</b>. {pdiff.note}</div>}</div>
          </div>
        </div>
      </main></div>
  )
}
