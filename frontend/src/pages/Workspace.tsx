import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { Badge } from '../components/Badge'
import { api, imgUrl } from '../services/api'

const asArray = (v: any): any[] => {
  if (Array.isArray(v)) return v
  if (typeof v === 'string') { try { const p = JSON.parse(v); return Array.isArray(p) ? p : [] } catch { return [] } }
  return []
}
const asText = (v: any): string => {
  if (v == null) return ''
  if (typeof v === 'string') return v
  try { return JSON.stringify(v) } catch { return String(v) }
}
const FIELD_LABELS: Record<string, string> = {
  product_name: 'Common name of commodity', manufacturer: 'Manufacturer name',
  manufacturer_address: 'Manufacturer address', packer: 'Packer', importer: 'Importer',
  country_of_origin: 'Country of origin (imports)', net_quantity: 'Net quantity value',
  net_quantity_unit: 'Net quantity unit', mrp: 'MRP', unit_sale_price: 'Unit sale price',
  manufacture_date: 'Manufacture/pack date', best_before: 'Best before / use by',
  consumer_care: 'Consumer-care contact', phone: 'Phone', email: 'Email',
}
// Rich ({value,source,confidence,evidence}) or legacy plain-string shape.
const fieldVal = (fields: any, k: string): string => {
  const v = fields?.[k]
  if (v && typeof v === 'object') return String(v.value ?? '')
  return String(v ?? '')
}
const fieldMeta = (fields: any, k: string): any => {
  const v = fields?.[k]
  return v && typeof v === 'object' ? v : null
}

// Evidence image with TRUE OCR boxes (original-image coords scaled to display).
function OcrImage({ src, boxes, highlight, alt }: { src: string; boxes: any[]; highlight: any[]; alt: string }) {
  const ref = useRef<HTMLImageElement>(null)
  const [scale, setScale] = useState<{ x: number; y: number } | null>(null)
  const measure = () => {
    const el = ref.current
    if (el && el.naturalWidth) setScale({ x: el.clientWidth / el.naturalWidth, y: el.clientHeight / el.naturalHeight })
  }
  useEffect(() => { window.addEventListener('resize', measure); return () => window.removeEventListener('resize', measure) }, [])
  const isHl = (b: any) => (highlight || []).some(h => h.text === b.text && JSON.stringify(h.box) === JSON.stringify(b.box))
  const rect = (box: any) => {
    const xs = box.map((p: any) => p[0]); const ys = box.map((p: any) => p[1])
    return { l: Math.min(...xs), t: Math.min(...ys), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) }
  }
  return (
    <div className="relative inline-block">
      <img ref={ref} src={src} onLoad={measure} onError={(e: any) => { e.target.style.display = 'none' }} className="rounded-xl max-h-64" alt={alt} />
      {scale && (boxes || []).map((b: any, j: number) => {
        if (!b.box) return null
        const r = rect(b.box); const hl = isHl(b)
        return <div key={j} title={`${b.text} (${b.conf != null ? Math.round(Number(b.conf) * 100) : '—'}%)`}
          className={`absolute ${hl ? 'border-4 border-yellow-400 bg-yellow-300/40' : 'border-2 border-sky-400/70 bg-sky-300/10'}`}
          style={{ left: r.l * scale.x, top: r.t * scale.y, width: Math.max(4, r.w * scale.x), height: Math.max(4, r.h * scale.y) }} />
      })}
    </div>
  )
}

export default function Workspace() {
  const { id } = useParams()
  const [d, setD] = useState<any>(null)
  const [err, setErr] = useState('')
  const [sel, setSel] = useState<any>(null)
  const [listing, setListing] = useState({ product_name: '', net_quantity: '', mrp: '', manufacturer: '' })
  const [conf, setConf] = useState<any[]>([])
  const [phys, setPhys] = useState({ declared_quantity: '', actual_quantity: '' })
  const [pdiff, setPdiff] = useState<any>(null)
  const [edit, setEdit] = useState<any>(null)
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState('')

  const load = () => {
    setErr('')
    api.get(`/inspection/${id}`)
      .then(r => {
        setD(r.data); setEdit(null); setSel(null)
        const L = r.data?.listing_json?.listing
        if (L) setListing({ product_name: L.product_name || '', net_quantity: L.net_quantity || '', mrp: L.mrp || '', manufacturer: L.manufacturer || '' })
        setConf(r.data?.listing_json?.conflicts || [])
        setPdiff(r.data?.physical_json || null)
      })
      .catch((e: any) => setErr(e?.response?.data?.detail || e?.message || 'Failed to load inspection. Is backend running on :8000?'))
  }
  useEffect(load, [id])

  if (err) return (
    <div className="flex bg-slate-100 min-h-screen"><Sidebar />
      <main className="flex-1 p-6"><Topbar />
        <div className="card text-2xl text-red-700"><b>⚠ Could not open inspection {id}</b><div className="mt-2">{err}</div></div>
      </main></div>
  )
  if (!d) return <div className="p-10 text-2xl">Loading inspection...</div>

  const findings: any[] = asArray(d.findings)
  const images: any[] = asArray(d.images)
  const savedImgs: any[] = asArray(d.images_json)
  const ocrs: any[] = asArray(d.ocr)
  const fields: any = d.fields || {}
  const counts = { P: findings.filter(x => x.status === 'PASS').length, F: findings.filter(x => x.status === 'FAIL').length, R: findings.filter(x => x.status === 'REVIEW').length }
  const ocrEmpty = ocrs.length > 0 && !ocrs.some(o => (o.text || '').trim())
  const engines = [...new Set([...ocrs.map(o => o.engine).filter(Boolean), ...savedImgs.map(s => s.ocr_engine).filter(Boolean)])].join(', ') || 'unknown'
  const missing = Object.keys(FIELD_LABELS).filter(k => !fieldVal(fields, k).trim())
  const editing = edit ?? fields
  // OCR status per side (DB rows for new inspections carry status/variant).
  const sideInfo = (side: string) => {
    const o = ocrs.find((x: any) => x.side === side)
    const s = savedImgs.find((x: any) => x.side === side) || {}
    return {
      engine: o?.engine || s.ocr_engine || '',
      status: o?.status || s.ocr_status || (o?.text?.trim() ? 'SUCCESS' : ''),
      variant: o?.variant || s.ocr_variant || '',
      conf: o?.avg_conf ?? s.ocr_conf,
    }
  }
  const failedSides = images.map(im => ({ side: im.side, ...sideInfo(im.side) }))
    .filter(x => x.status && !['SUCCESS', 'NO_TEXT', ''].includes(x.status))
  // All OCR line boxes per side (true machine evidence, original coords).
  const boxesForSide = (side: string) => ocrs.filter((o: any) => o.side === side).flatMap((o: any) => asArray(o.boxes).map((b: any) => ({ ...b, side })))
  const selForSide = (side: string) => asArray(sel?.evidence).filter((e: any) => !e.side || e.side === side)
  const sideErrText = (side: string) => {
    const o = ocrs.find((x: any) => x.side === side)
    return o?.error || (o?.status === 'NO_TEXT' ? 'Ran but detected no text.' : o?.status === 'ENGINE_UNAVAILABLE' ? 'No OCR engine available.' : 'See raw OCR panel below.')
  }
  const ocrVariantText = () => {
    const v = [...new Set(ocrs.map((o: any) => o.variant).filter(Boolean))]
    return v.length ? ` (preprocessing: ${v.join(', ')})` : ''
  }

  const imgSrcFor = (im: any) => {
    const hit = savedImgs.find((x: any) => x.side === im.side)
    const rel = hit?.url || (im.url && String(im.url)) || (im.path ? `/uploads/${String(im.path).split(/[/\\]/).pop()}` : '')
    return imgUrl(rel)
  }
  const qualityText = (im: any) => {
    const q = im.quality_json
    if (!q) return '—'
    if (typeof q === 'string') { try { const p = JSON.parse(q); return `${p.status || ''} ${asText((p.reasons || []).join('; '))}`.trim() || q } catch { return q } }
    return `${q.status || ''} ${asText((q.reasons || []).join('; '))}`.trim()
  }

  const doCompare = async () => { try { const r = await api.post('/inspection/compare', { inspection_id: id, listing }); setConf(r.data.conflicts || []); if (r.data.verdict) setD({ ...d, verdict: r.data.verdict, next_action: 'Listing conflict needs officer review.' }) } catch (e: any) { alert(e?.response?.data?.detail || 'Compare failed') } }
  const doPhys = async () => { try { const r = await api.post('/inspection/physical', { inspection_id: id, ...phys }); setPdiff(r.data) } catch (e: any) { alert(e?.response?.data?.detail || 'Save failed') } }
  const doVerify = async (kind: string, val: boolean) => {
    try {
      const r = await api.post(`/inspection/${id}/verify`, { officer: localStorage.getItem('officer') || 'Officer', [kind === 'pdp' ? 'pdp_confirmed' : 'readability_confirmed']: val })
      setD(r.data)
    } catch (e: any) { alert(e?.response?.data?.detail || 'Verification save failed') }
  }
  const saveFields = async () => {
    setSaving(true); setMsg('')
    try {
      const clean: any = {}
      Object.keys(FIELD_LABELS).forEach(k => { clean[k] = fieldVal(editing, k).trim() })
      const r = await api.put(`/inspection/${id}/fields`, { fields: clean, officer: localStorage.getItem('officer') || 'Officer' })
      setD(r.data); setEdit(null); setMsg('✅ Saved. Rules re-evaluated with your verified values.')
    } catch (e: any) { setMsg('⚠ Save failed: ' + (e?.response?.data?.detail || e?.message)) }
    setSaving(false)
  }
  const pdf = async () => { try { const r = await api.post(`/report/${id}`, {}, { responseType: 'blob' }); const u = URL.createObjectURL(r.data); const a = document.createElement('a'); a.href = u; a.download = `${id}.pdf`; document.body.appendChild(a); a.click(); a.remove() } catch { alert('PDF failed. Is backend running?') } }

  return (
    <div className="flex bg-slate-100 min-h-screen"><Sidebar />
      <main className="flex-1 p-6"><Topbar />
        <div className="flex items-center gap-4 mb-4 flex-wrap">
          <h2 className="text-4xl font-extrabold">{d.product_name || 'Unknown product'}</h2><Badge v={d.verdict || 'REVIEW'} />
          <span className="text-xl">ID: <b>{d.id}</b> | Evidence Coverage: <b>{d.coverage || '—'}</b></span>
        </div>
        {failedSides.length > 0 && (
          <div className="card mb-4 text-xl bg-red-100 border-2 border-red-400">
            <b>⚠ OCR problem — no machine reading for: {failedSides.map(x => x.side).join(', ')}</b>
            {failedSides.map(x => <div key={x.side} className="mt-1">• <b>{x.side}</b> [{x.engine || 'no engine'}/{x.status}]: {sideErrText(x.side)}</div>)}
          </div>)}
        {ocrEmpty && failedSides.length === 0 && (
          <div className="card mb-4 text-xl bg-orange-100 border-2 border-orange-400">
            <b>⚠ OCR captured no readable text from the uploaded image(s)</b> (engine: {engines}).
            Nothing below is auto-declared — missing items are REVIEW. Please read the physical pack and type the values under “Extracted declarations”, or retake the photo clearly.
          </div>)}
        {!ocrEmpty && (
          <div className="card mb-4 text-lg">🔎 OCR engine: <b>{engines}</b>{ocrVariantText()} — raw machine-read text is shown per image below. Only what OCR actually read is used; nothing is invented.</div>)}
        <div className="grid grid-cols-4 gap-4 mb-4">
          <div className="card text-center text-xl">Applicable<b className="block text-4xl">{findings.length}</b></div>
          <div className="card text-center text-xl text-green-700">Passed<b className="block text-4xl">{counts.P}</b></div>
          <div className="card text-center text-xl text-red-700">Failed<b className="block text-4xl">{counts.F}</b></div>
          <div className="card text-center text-xl text-orange-600">Review<b className="block text-4xl">{counts.R}</b></div>
        </div>
        <div className="card mb-4 text-xl"><b>➡️ Next Best Action:</b> {d.next_action || '—'}
          <button onClick={pdf} className="ml-4 big-btn bg-blue-600 text-white !py-2 !px-6">📄 Generate PDF Report</button></div>
        <div className="grid grid-cols-2 gap-4">
          <div>
            <h3 className="text-2xl font-bold mb-2">Rule checks — click VIEW EVIDENCE</h3>
            {findings.map((f: any, i: number) => {
              const ev: any[] = asArray(f.evidence)
              const isOpen = !!sel?.rule_id && sel.rule_id === f.rule_id
              const toggle = () => setSel(isOpen ? null : { ...f, evidence: ev })
              const evSides = [...new Set(ev.map((e: any) => e.side).filter(Boolean))] as string[]
              return (
                <div key={i} className="card mb-3">
                  <div className="flex gap-3 items-center flex-wrap"><Badge v={f.status} /><b className="text-xl">{f.reference}</b><span className="text-lg opacity-70">{f.rule_id} — {f.name}</span></div>
                  <div className="text-lg mt-2"><b>Detected:</b> {asText(f.detected_value) || '—'}</div>
                  <div className="text-lg opacity-80">{asText(f.explanation)}</div>
                  <div className="text-base opacity-70">Evidence source: <b>{f.source || 'none'}</b>{f.confidence != null && Number(f.confidence) > 0 && <> · conf {Math.round(Number(f.confidence) * 100)}%</>}</div>
                  {ev.length > 0
                    ? <>
                      <button onClick={toggle} className="mt-2 text-lg font-bold text-blue-700 underline">🔍 {isOpen ? 'HIDE EVIDENCE' : `VIEW EVIDENCE (${ev.length} box${ev.length === 1 ? '' : 'es'})`}</button>
                      {isOpen && (
                        <div className="mt-3 bg-yellow-50 border-2 border-yellow-400 rounded-2xl p-3">
                          <div className="text-lg mb-2">Matched OCR text: {ev.map((e: any) => `“${e.text}”`).join(', ')}</div>
                          {(evSides.length ? evSides : [images[0]?.side].filter(Boolean)).map((side: string) => {
                            const im = images.find((x: any) => x.side === side) || images[0]
                            if (!im) return null
                            const sideEv = ev.filter((e: any) => !e.side || e.side === side)
                            return <div key={side} className="mb-2"><div className="text-base font-bold">{side} panel</div>
                              <OcrImage src={imgSrcFor(im)} boxes={sideEv} highlight={sideEv} alt={`evidence preview (${side})`} /></div>
                          })}
                        </div>)}
                    </>
                    : <div className="mt-2 text-lg font-bold text-orange-700">⚠ No machine evidence — officer verification required</div>}
                </div>)
            })}
          </div>
          <div>
            <div className="card mb-4">
              <h3 className="text-2xl font-bold">📋 Extracted declarations — verify against pack, edit if needed</h3>
              <div className="text-lg opacity-70 mb-2">Source: OCR text {fields._meta?.engine ? `(${fields._meta.engine}${fields._meta.gemini_used ? ', Gemini-structured' : ', Gemini not used'})` : ''}{fields._corrected_by_officer ? ' + officer-verified' : ''}. Type what you read on the physical pack for any wrong/missing value, then Save.</div>
              <table className="w-full text-lg mt-2"><tbody>
                {Object.keys(FIELD_LABELS).map(k => {
                  const meta = fieldMeta(editing, k)
                  const ev = meta?.evidence
                  return (
                    <tr key={k} className="border-b">
                      <td className="font-bold py-1 pr-3 w-1/3">{k}<div className="text-sm font-normal opacity-60">{FIELD_LABELS[k]}</div></td>
                      <td><input value={fieldVal(editing, k)} onChange={e => setEdit({ ...editing, [k]: e.target.value })}
                        placeholder={ocrEmpty ? 'Not read — type from pack' : '—'} className="w-full text-lg border-2 rounded-xl px-3 py-1 my-1" />
                        <div className="text-base opacity-70 mb-1">
                          {meta?.source ? <>source: <b>{meta.source}</b>{meta.confidence != null && <> · conf {Math.round(Number(meta.confidence) * 100)}%</>}</> : 'not found in OCR'}
                          {ev?.box && <button onClick={() => setSel({ reference: k, evidence: [{ ...ev, field: k }] })} className="ml-2 font-bold text-blue-700 underline">📍 show box</button>}
                        </div></td>
                    </tr>)
                })}
              </tbody></table>
              <button onClick={saveFields} disabled={saving} className="big-btn bg-blue-600 text-white mt-3 !py-2 disabled:opacity-60">{saving ? '⏳ Saving...' : '💾 Save & Re-evaluate Rules'}</button>
              {msg && <div className="mt-2 text-lg font-bold">{msg}</div>}
            </div>
            {missing.length > 0 && (
              <div className="card mb-4 bg-orange-50 border-2 border-orange-300">
                <h3 className="text-2xl font-bold">⚠️ Not found in OCR — needs officer review ({missing.length})</h3>
                <ul className="text-lg mt-2 list-disc ml-6">{missing.map(k => <li key={k}><b>{k}</b> — {FIELD_LABELS[k]}. Confirm on physical pack / listing / measurement.</li>)}</ul>
              </div>)}
            <div className="card mb-4"><h3 className="text-2xl font-bold">🔤 Raw OCR text — exactly what the machine read</h3>
              {ocrs.length === 0 && <div className="text-lg opacity-70">No OCR records stored.</div>}
              {ocrs.map((o: any, i: number) => {
                const info = sideInfo(o.side)
                return (
                  <div key={i} className="mt-2 text-lg"><b>{o.side}</b>{' '}
                    <span className="opacity-70">(engine {info.engine || '—'} · status {info.status || '—'}{info.variant ? ` · ${info.variant}` : ''} · conf {info.conf ?? '—'})</span>
                    <div className="bg-slate-100 rounded-xl p-3 mt-1 whitespace-pre-wrap">{o.text?.trim() || <i className="opacity-60">— no text read from this image —</i>}</div></div>)
              })}
            </div>
            <div className="card mb-4"><h3 className="text-2xl font-bold">🖼️ Evidence images + OCR boxes</h3>
              <div className="text-base opacity-70 mb-2">Blue = OCR lines · Yellow = selected evidence. Boxes scale to the original photo.</div>
              {images.length === 0 && <div className="text-lg opacity-70">No images stored for this inspection.</div>}
              {images.map((im: any) => (
                <div key={im.id ?? im.side} className="mb-3"><div className="font-bold text-lg">{im.side} <span className="font-normal opacity-60">({boxesForSide(im.side).length} OCR boxes)</span></div>
                  <OcrImage src={imgSrcFor(im)} boxes={boxesForSide(im.side)} highlight={selForSide(im.side)} alt={`${im.side} evidence`} />
                  <div className="text-base opacity-70">Quality: {qualityText(im)}</div></div>))}
              {sel && <div className="bg-yellow-100 rounded-xl p-3 text-lg"><b>Selected:</b> {sel.reference} — matched OCR text:
                <ul>{asArray(sel.evidence).map((e: any, i: number) => <li key={i}>“{e.text}” ({e.conf != null ? `${Math.round(Number(e.conf) * 100)}%` : '—'}) [{e.side || '?'}]{e.field ? ` · field: ${e.field}` : ''}</li>)}</ul></div>}</div>
            <div className="card mb-4"><h3 className="text-2xl font-bold">🔀 Cross-check vs product listing (conflicts → REVIEW)</h3>
              <div className="grid grid-cols-2 gap-2 mt-2">{Object.keys(listing).map(k => <input key={k} placeholder={k} value={(listing as any)[k]} onChange={e => setListing({ ...listing, [k]: e.target.value })} className="text-lg border-2 rounded-xl px-3 py-2" />)}</div>
              <button onClick={doCompare} className="big-btn bg-navy text-white mt-3 !py-2">Compare</button>
              {conf.map((c: any, i: number) => <div key={i} className="mt-2 text-lg bg-orange-100 rounded-xl p-2">⚠ {c.field}: pack “{c.package}” vs listing “{c.listing}” — {c.note}</div>)}
              {conf.length === 0 && <div className="mt-2 text-lg opacity-70">No listing conflicts recorded.</div>}</div>
            <div className="card mb-4"><h3 className="text-2xl font-bold">👁️ Visual verification (Rules 7 & 9)</h3>
              <div className="text-lg opacity-70 mb-2">OCR cannot prove panel placement or legal readability — confirm with your eyes on the pack.</div>
              {[['pdp', 'Rule 7 — declarations on principal display panel'], ['readability', 'Rule 9 — legible, prominent, indelible']].map(([kind, label]: any) => (
                <label key={kind} className="flex items-center gap-3 text-xl mt-2">
                  <input type="checkbox" className="w-7 h-7" checked={!!d.verifications?.[kind]?.confirmed}
                    onChange={e => doVerify(kind, e.target.checked)} /> {label}
                  {d.verifications?.[kind] && <span className="text-base opacity-60">({d.verifications[kind].officer}, {d.verifications[kind].checked_at})</span>}
                </label>))}</div>
            <div className="card"><h3 className="text-2xl font-bold">⚖️ Physical verification</h3>
              <div className="flex gap-2 mt-2"><input placeholder="Declared qty (e.g. 500 g)" value={phys.declared_quantity} onChange={e => setPhys({ ...phys, declared_quantity: e.target.value })} className="text-lg border-2 rounded-xl px-3 py-2 flex-1" />
                <input placeholder="Actual measured (e.g. 0.5 kg)" value={phys.actual_quantity} onChange={e => setPhys({ ...phys, actual_quantity: e.target.value })} className="text-lg border-2 rounded-xl px-3 py-2 flex-1" /></div>
              <button onClick={doPhys} className="big-btn bg-green-700 text-white mt-3 !py-2">Check difference</button>
              {pdiff && <div className="mt-2 text-lg">
                {pdiff.normalized_declared_value != null && pdiff.compatible
                  ? <>Normalized: <b>{pdiff.normalized_declared_value} vs {pdiff.normalized_actual_value} {pdiff.base_unit}</b> · abs diff <b>{pdiff.absolute_difference}</b>{pdiff.percentage_difference != null && <> ({pdiff.percentage_difference}%)</>}.</>
                  : <>Difference: <b>{pdiff.diff ?? pdiff.absolute_difference ?? '—'}</b>.</>} {pdiff.note}
                <div className="opacity-70">Outcome: <b>{pdiff.status || 'REVIEW'}</b></div></div>}</div>
          </div>
        </div>
      </main></div>
  )
}
