import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import Sidebar from '../components/Sidebar'
import Topbar from '../components/Topbar'
import { StatusPill, statusLabel } from '../components/Status'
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
const fieldVal = (fields: any, k: string): string => {
  const v = fields?.[k]
  if (v && typeof v === 'object') return String(v.value ?? '')
  return String(v ?? '')
}
const fieldMeta = (fields: any, k: string): any => {
  const v = fields?.[k]
  return v && typeof v === 'object' ? v : null
}
const KEY_DECLARATIONS = ['product_name', 'mrp', 'net_quantity', 'manufacturer', 'manufacturer_address', 'country_of_origin']

// Evidence image with TRUE OCR boxes (original-image coords scaled to display).
function OcrImage({ src, boxes, highlight, alt, tall }: { src: string; boxes: any[]; highlight: any[]; alt: string; tall?: boolean }) {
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
      <img ref={ref} src={src} onLoad={measure} onError={(e: any) => { e.target.style.display = 'none' }} className={`rounded-xl ${tall ? 'max-h-96' : 'max-h-64'}`} alt={alt} />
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

const TABS = ['OVERVIEW', 'EVIDENCE', 'DECLARATIONS', 'CROSS-CHECK', 'VERIFICATION', 'REPORT'] as const

export default function Workspace() {
  const { id } = useParams()
  const [d, setD] = useState<any>(null)
  const [err, setErr] = useState('')
  const [sel, setSel] = useState<any>(null)
  const [tab, setTab] = useState<string>('OVERVIEW')
  const [view, setView] = useState<string>('')
  const [faces, setFaces] = useState<any>(null)
  const [facesState, setFacesState] = useState('')
  const [listing, setListing] = useState({ product_name: '', net_quantity: '', mrp: '', manufacturer: '' })
  const [conf, setConf] = useState<any[]>([])
  const [phys, setPhys] = useState({ declared_quantity: '', actual_quantity: '' })
  const [pdiff, setPdiff] = useState<any>(null)
  const [comparedOnce, setComparedOnce] = useState(false)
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
        setComparedOnce(!!r.data?.listing_json)
        setPdiff(r.data?.physical_json || null)
        const sides = (r.data?.images || []).map((x: any) => x.side)
        if (sides.length && !sides.includes(view)) setView(sides[0])
      })
      .catch((e: any) => setErr(e?.response?.data?.detail || e?.message || 'Failed to load inspection. Is the backend running?'))
  }
  useEffect(load, [id])

  const loadFaces = () => {
    if (faces || facesState === 'loading') return
    setFacesState('loading')
    api.get(`/inspection/${id}/faces`)
      .then(r => { setFaces(r.data); setFacesState('ready') })
      .catch(() => setFacesState('error'))
  }
  useEffect(() => { if (tab === 'CROSS-CHECK') loadFaces() }, [tab])

  if (err) return (
    <div className="flex bg-slate-100 min-h-screen"><Sidebar />
      <main className="flex-1 p-6"><Topbar />
        <div className="card sec-h text-red-700"><b>⚠ Could not open inspection {id}</b><div className="mt-2 body-t font-normal">{err}</div></div>
      </main></div>
  )
  if (!d) return <div className="p-10 body-t">Loading inspection...</div>

  const findings: any[] = asArray(d.findings)
  const images: any[] = asArray(d.images)
  const savedImgs: any[] = asArray(d.images_json)
  const ocrs: any[] = asArray(d.ocr)
  const fields: any = d.fields || {}
  const resolved = findings.filter(x => x.status === 'PASS').length
  const needReview = findings.filter(x => x.status !== 'PASS').length
  const ocrEmpty = ocrs.length > 0 && !ocrs.some(o => (o.text || '').trim())
  const engines = [...new Set([...ocrs.map(o => o.engine).filter(Boolean), ...savedImgs.map(s => s.ocr_engine).filter(Boolean)])].join(', ') || 'unknown'
  const missing = Object.keys(FIELD_LABELS).filter(k => !fieldVal(fields, k).trim())
  const editing = edit ?? fields
  const sides = images.map(im => im.side)
  const curView = sides.includes(view) ? view : sides[0]
  const curImage = images.find(im => im.side === curView)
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
  const boxesForSide = (side: string) => ocrs.filter((o: any) => o.side === side).flatMap((o: any) => asArray(o.boxes).map((b: any) => ({ ...b, side })))
  const selForSide = (side: string) => asArray(sel?.evidence).filter((e: any) => !e.side || e.side === side)
  const failedSides = images.map(im => ({ side: im.side, ...sideInfo(im.side) }))
    .filter(x => x.status && !['SUCCESS', 'NO_TEXT', ''].includes(x.status))
  const imgSrcFor = (im: any) => {
    if (!im) return ''
    const hit = savedImgs.find((x: any) => x.side === im.side)
    const rel = hit?.url || (im.url && String(im.url)) || (im.path ? `/uploads/${String(im.path).split(/[/\\]/).pop()}` : '')
    return imgUrl(rel)
  }
  const qualityOf = (side: string) => {
    const entry = savedImgs.find((x: any) => x.side === side) || {}
    const q = entry.quality || {}
    return q.image_quality || q.status || '—'
  }
  const declSummary = (k: string) => {
    const v = fieldVal(fields, k).trim()
    if (v) return { icon: '✓', cls: 'text-green-700', text: k === 'net_quantity' ? `${v} ${fieldVal(fields, 'net_quantity_unit')}`.trim() : k === 'mrp' ? `₹${v}` : v }
    const needsReview = findings.some(f => f.status === 'REVIEW' && JSON.stringify(f).toLowerCase().includes(k.toLowerCase()))
    return needsReview
      ? { icon: '⚠', cls: 'text-orange-600', text: FIELD_LABELS[k] }
      : { icon: '?', cls: 'opacity-60', text: FIELD_LABELS[k] }
  }

  const doCompare = async () => { try { const r = await api.post('/inspection/compare', { inspection_id: id, listing }); setConf(r.data.conflicts || []); setComparedOnce(true); if (r.data.verdict) setD({ ...d, verdict: r.data.verdict, next_action: 'Listing conflict needs officer review.' }) } catch (e: any) { alert(e?.response?.data?.detail || 'Compare failed') } }
  const doPhys = async () => { try { const r = await api.post('/inspection/physical', { inspection_id: id, ...phys }); setPdiff(r.data); if (r.data.verdict) load() } catch (e: any) { alert(e?.response?.data?.detail || 'Save failed') } }
  const doVerify = async (kind: string, val: boolean) => {
    try {
      const r = await api.post(`/inspection/${id}/verify`, { officer: localStorage.getItem('officer') || 'Officer', [kind === 'pdp' ? 'pdp_confirmed' : 'readability_confirmed']: val })
      setD(r.data)
    } catch (e: any) { alert(e?.response?.data?.detail || 'Verification save failed') }
  }
  const confirmUnchanged = async () => {
    setSaving(true); setMsg('')
    try {
      const keys = Object.keys(FIELD_LABELS).filter(k => fieldVal(editing, k).trim())
      const r = await api.put(`/inspection/${id}/fields`, { fields: {}, confirm: keys })
      setD(r.data); setEdit(null); setMsg('✅ Values confirmed as verified. Rules re-evaluated.')
    } catch (e: any) { setMsg('⚠ Confirm failed: ' + (e?.response?.data?.detail || e?.message)) }
    setSaving(false)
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

  const findingCard = (f: any, i: number) => {
    const ev: any[] = asArray(f.evidence)
    const isOpen = !!sel?.rule_id && sel.rule_id === f.rule_id
    const toggle = () => setSel(isOpen ? null : { ...f, evidence: ev })
    return (
      <div key={i} className="card mb-3">
        <button onClick={toggle} className="w-full text-left">
          <div className="flex gap-3 items-center flex-wrap"><StatusPill v={f.status} /><b className="hero-h">{f.reference}</b><span className="body-t opacity-70">{f.name}</span></div>
          <div className="body-t mt-2"><b>Observed:</b> {asText(f.detected_value) || '—'}</div>
          <div className="body-t opacity-80"><b>Required:</b> {asText(f.explanation).split('.')[0]}.</div>
          <div className="meta-t opacity-70">Status: <b>{statusLabel(f.status)}</b> · Source: <b>{f.source || 'none'}</b>{f.confidence != null && Number(f.confidence) > 0 && <> · Confidence: {Math.round(Number(f.confidence) * 100)}%</>}</div>
          <div className="mt-2 btn-t text-blue-700 underline">{isOpen ? '▾ CLOSE FINDING' : 'REVIEW FINDING →'}</div>
        </button>
        {isOpen && (
          <div className="mt-3 bg-yellow-50 border-2 border-yellow-400 rounded-2xl p-3">
            <div className="body-t"><b>Rule:</b> {f.reference} — {f.name}</div>
            <div className="body-t mt-1"><b>Explanation:</b> {asText(f.explanation)}</div>
            <div className="body-t mt-1"><b>Recommended action:</b> {d.next_action || '—'}</div>
            {ev.length > 0 ? <>
              <div className="body-t mt-2 mb-1"><b>OCR text:</b> {ev.map((e: any) => `“${e.text}”`).join(', ')}</div>
              {[...new Set(ev.map((e: any) => e.side).filter(Boolean))].map((side: string) => {
                const im = images.find((x: any) => x.side === side) || images[0]
                if (!im) return null
                const sideEv = ev.filter((e: any) => !e.side || e.side === side)
                return <div key={side} className="mb-2"><div className="secondary-t font-bold">{side} panel</div>
                  <OcrImage src={imgSrcFor(im)} boxes={sideEv} highlight={sideEv} alt={`evidence (${side})`} /></div>
              })}
            </> : <div className="mt-2 body-t font-bold text-orange-700">⚠ No machine evidence — officer verification required</div>}
          </div>)}
      </div>)
  }

  const faceBlock = () => {
    if (facesState === 'loading') return <div className="body-t">⏳ Comparing package views...</div>
    if (facesState === 'error') return <div className="body-t text-red-700">⚠ Face comparison failed.</div>
    if (!faces) return null
    const fl = faces.fields || []
    return (<>
      <div className="grid gap-3" style={{ gridTemplateColumns: `repeat(${Math.max(faces.sides?.length || 1, 1)}, minmax(0,1fr))` }}>
        {(faces.sides || []).map((s: string) => <div key={s} className="hero-h uppercase text-center">{s}</div>)}
      </div>
      {fl.map((f: any) => (
        <div key={f.field} className="border-b py-2">
          <div className="grid gap-3 items-center" style={{ gridTemplateColumns: `repeat(${Math.max(faces.sides?.length || 1, 1)}, minmax(0,1fr))` }}>
            {(faces.sides || []).map((s: string) => (
              <div key={s} className="body-t"><div className="opacity-60 secondary-t">{f.label}</div><b>{f.values?.[s] || '—'}</b></div>))}
          </div>
          <div className="mt-1">{f.status === 'CONFLICT'
            ? <span className="body-t font-bold text-orange-700">⚠ CONFLICT — {f.label} differs between views (NEEDS REVIEW, not a violation)</span>
            : f.status === 'MATCH'
              ? <span className="body-t font-bold text-green-700">✓ MATCH</span>
              : <span className="meta-t opacity-60">{f.status === 'SINGLE_VIEW' ? 'Seen on one view only' : 'Not observed on any view'}</span>}</div>
        </div>))}
      <div className="mt-2 body-t font-bold">{faces.compared ?? 0} fields compared · {faces.conflicts ?? 0} conflict{(faces.conflicts ?? 0) === 1 ? '' : 's'}</div>
    </>)
  }

  const listingRows = [
    { k: 'mrp', label: 'MRP', pack: fieldVal(fields, 'mrp') ? `₹${fieldVal(fields, 'mrp')}` : '' },
    { k: 'net_quantity', label: 'Net Quantity', pack: `${fieldVal(fields, 'net_quantity')} ${fieldVal(fields, 'net_quantity_unit')}`.trim() },
    { k: 'product_name', label: 'Product', pack: fieldVal(fields, 'product_name') },
    { k: 'manufacturer', label: 'Manufacturer', pack: fieldVal(fields, 'manufacturer') },
  ]

  return (
    <div className="flex bg-slate-100 min-h-screen"><Sidebar />
      <main className="flex-1 p-6"><Topbar />
        <div className="flex items-center gap-4 mb-1 flex-wrap">
          <h2 className="page-h">{d.id}</h2><StatusPill v={d.verdict} />
        </div>
        <div className="sec-h mb-1">{d.product_name || 'Unknown product'}</div>
        <div className="body-t opacity-70 mb-4">Checks Resolved: <b>{resolved}/{findings.length}</b> · Review Required: <b>{needReview}</b> · Evidence Coverage: <b>{d.coverage || '—'}</b></div>
        {failedSides.length > 0 && (
          <div className="card mb-4 body-t bg-red-100 border-2 border-red-400">
            <b>⚠ OCR problem — no machine reading for: {failedSides.map(x => x.side).join(', ')}</b>
            <span className="opacity-70"> (engine: {engines})</span>
          </div>)}
        {ocrEmpty && failedSides.length === 0 && (
          <div className="card mb-4 body-t bg-orange-100 border-2 border-orange-400">
            <b>⚠ OCR captured no readable text.</b> Nothing is auto-declared — read the physical pack and verify under DECLARATIONS, or retake the photo.
          </div>)}

        <div className="flex gap-2 flex-wrap mb-4">
          {TABS.map(t => (
            <button key={t} onClick={() => { setTab(t); window.scrollTo(0, 0) }}
              className={`btn-t px-5 py-2 rounded-full ${tab === t ? 'bg-navy text-white' : 'bg-white shadow'}`}>{t}</button>))}
        </div>

        {tab === 'OVERVIEW' && (
          <div className="grid grid-cols-2 gap-4 items-start">
            <div className="lg:sticky lg:top-6 self-start">
              <h3 className="sec-h mb-2">PACKAGE VIEWER</h3>
              <div className="flex gap-2 mb-2">
                {sides.map((s: string) => (
                  <button key={s} onClick={() => setView(s)}
                    className={`btn-t px-5 py-2 rounded-full ${curView === s ? 'bg-navy text-white' : 'bg-white shadow'}`}>{s.toUpperCase()}</button>))}
              </div>
              {curImage ? (
                <div className="card">
                  <OcrImage src={imgSrcFor(curImage)} boxes={boxesForSide(curView)} highlight={selForSide(curView)} alt={`${curView} package view`} tall />
                  <div className="secondary-t opacity-70 mt-2">Quality: {qualityOf(curView) === 'OK' || qualityOf(curView) === 'GOOD' ? '✓ GOOD' : `⚠ ${qualityOf(curView)}`} · {boxesForSide(curView).length} OCR boxes</div>
                </div>)
                : <div className="card body-t opacity-70">No package image.</div>}
            </div>
            <div>
              <div className="card mb-4 bg-navy text-white !p-6">
                <div className="hero-h mb-1">🎯 NEXT BEST ACTION</div>
                <div className="body-t mb-4">{d.next_action || '—'}</div>
              </div>
              <div className="card mb-4">
                <h3 className="sec-h mb-2">DECLARATIONS</h3>
                {KEY_DECLARATIONS.map(k => {
                  const s = declSummary(k)
                  return <div key={k} className={`body-t py-1 border-b ${s.cls}`}><b className="mr-2">{s.icon}</b>{k === 'net_quantity' ? 'Net Quantity' : FIELD_LABELS[k]}: <b>{s.text}</b></div>
                })}
                <button onClick={() => setTab('DECLARATIONS')} className="mt-2 btn-t text-blue-700 underline">All declarations →</button>
              </div>
              <h3 className="sec-h mb-2">FINDINGS</h3>
              {findings.map(findingCard)}
            </div>
          </div>)}

        {tab === 'EVIDENCE' && (
          <div className="card mb-4"><h3 className="sec-h">🖼️ Evidence — package image + OCR boxes</h3>
            <div className="meta-t opacity-70 mb-2">Blue = OCR lines · Yellow = selected evidence. Boxes scale to the original photo.</div>
            <div className="flex gap-2 mb-3">
              {sides.map((s: string) => (
                <button key={s} onClick={() => setView(s)}
                  className={`btn-t px-5 py-2 rounded-full ${curView === s ? 'bg-navy text-white' : 'bg-white shadow'}`}>{s.toUpperCase()}</button>))}
            </div>
            {curImage && <OcrImage src={imgSrcFor(curImage)} boxes={boxesForSide(curView)} highlight={selForSide(curView)} alt={`${curView} evidence`} tall />}
            {sel && <div className="bg-yellow-100 rounded-xl p-3 body-t mt-3"><b>Selected:</b> {sel.reference} — matched OCR text:
              <ul>{asArray(sel.evidence).map((e: any, i: number) => <li key={i}>“{e.text}” ({e.conf != null ? `${Math.round(Number(e.conf) * 100)}%` : '—'}) [{e.side || '?'}]{e.field ? ` · field: ${e.field}` : ''}</li>)}</ul></div>}
            <details className="mt-4">
              <summary className="hero-h cursor-pointer">⚙ Machine extraction details ▸</summary>
              <div className="mt-2 body-t">🔎 OCR engine: <b>{engines}</b></div>
              {ocrs.map((o: any, i: number) => {
                const info = sideInfo(o.side)
                return (
                  <div key={i} className="mt-2 body-t"><b>{o.side}</b>{' '}
                    <span className="opacity-70">(engine {info.engine || '—'} · status {info.status || '—'}{info.variant ? ` · ${info.variant}` : ''} · conf {info.conf ?? '—'})</span>
                    <div className="bg-slate-100 rounded-xl p-3 mt-1 whitespace-pre-wrap">{o.text?.trim() || <i className="opacity-60">— no text read from this image —</i>}</div></div>)
              })}
            </details>
          </div>)}

        {tab === 'DECLARATIONS' && (<>
          <div className="card mb-4">
            <h3 className="sec-h">📋 Extracted declarations — verify against pack, edit if needed</h3>
            <div className="body-t opacity-70 mb-2">Source: OCR text {fields._meta?.engine ? `(${fields._meta.engine}${fields._meta.gemini_used ? ', Gemini-structured' : ', Gemini not used'})` : ''}{fields._corrected_by_officer ? ' + officer-verified' : ''}. Type what you read on the physical pack for any wrong/missing value, then Save.</div>
            <table className="w-full body-t mt-2"><tbody>
              {Object.keys(FIELD_LABELS).map(k => {
                const meta = fieldMeta(editing, k)
                const ev = meta?.evidence
                return (
                  <tr key={k} className="border-b">
                    <td className="font-bold py-1 pr-3 w-1/3">{k}<div className="meta-t font-normal opacity-60">{FIELD_LABELS[k]}</div></td>
                    <td><input value={fieldVal(editing, k)} onChange={e => setEdit({ ...editing, [k]: e.target.value })}
                      placeholder={ocrEmpty ? 'Not read — type from pack' : '—'} className="w-full input-t border-2 rounded-xl px-3 py-1 my-1" />
                      <div className="meta-t opacity-70 mb-1">
                        {meta?.source ? <>source: <b>{meta.source}</b>{meta.confidence != null && <> · conf {Math.round(Number(meta.confidence) * 100)}%</>}</> : 'not found in OCR'}
                        {ev?.box && <button onClick={() => { setSel({ reference: k, evidence: [{ ...ev, field: k }] }); setTab('EVIDENCE') }} className="ml-2 font-bold text-blue-700 underline">📍 show box</button>}
                      </div></td>
                  </tr>)
              })}
            </tbody></table>
            <button onClick={saveFields} disabled={saving} className="big-btn bg-blue-600 text-white mt-3 !py-2 disabled:opacity-60">{saving ? '⏳ Saving...' : '💾 Save & Re-evaluate Rules'}</button>
            <button onClick={confirmUnchanged} disabled={saving} className="big-btn bg-white shadow mt-3 ml-3 !py-2 disabled:opacity-60">✓ Confirm shown values as verified</button>
            {msg && <div className="mt-2 body-t font-bold">{msg}</div>}
          </div>
          {missing.length > 0 && (
            <div className="card mb-4 bg-orange-50 border-2 border-orange-300">
              <h3 className="sec-h">⚠️ Not found in OCR — needs officer review ({missing.length})</h3>
              <ul className="body-t mt-2 list-disc ml-6">{missing.map(k => <li key={k}><b>{k}</b> — {FIELD_LABELS[k]}. Confirm on physical pack / listing / measurement.</li>)}</ul>
            </div>)}
        </>)}

        {tab === 'CROSS-CHECK' && (<>
          <div className="card mb-4">
            <h3 className="sec-h mb-2">PACKAGE FACE COMPARISON</h3>
            <div className="meta-t opacity-70 mb-2">Same declaration read from different package views. Mismatches are NEEDS REVIEW inconsistencies — never automatic violations. All values from backend OCR.</div>
            {faceBlock()}
          </div>
          <div className="card mb-4"><h3 className="sec-h mb-2">PACKAGE DECLARATION vs PRODUCT LISTING</h3>
            <div className="grid grid-cols-3 gap-3 body-t font-bold border-b pb-2"><div>Field</div><div>Package</div><div>Listing (type to compare)</div></div>
            {listingRows.map(r => {
              const c = conf.find((x: any) => x.field === r.k)
              const typed = !!((listing as any)[r.k] || '').toString().trim()
              return (
                <div key={r.k} className="grid grid-cols-3 gap-3 body-t py-2 border-b items-center">
                  <div className="font-bold">{r.label}</div>
                  <div>{r.pack || '—'}</div>
                  <div>
                    <input placeholder={r.k} value={(listing as any)[r.k] || ''} onChange={e => setListing({ ...listing, [r.k]: e.target.value })} className="w-full input-t border-2 rounded-xl px-3 py-2" />
                    {c && <div className="mt-1 font-bold text-orange-700">⚠ MISMATCH</div>}
                    {!c && comparedOnce && typed && <div className="mt-1 font-bold text-green-700">✓ MATCH</div>}
                  </div>
                </div>)
            })}
            <button onClick={doCompare} className="big-btn bg-navy text-white mt-3 !py-2">Compare</button>
            {conf.map((c: any, i: number) => <div key={i} className="mt-2 body-t bg-orange-100 rounded-xl p-2">⚠ {c.field}: pack “{c.package}” vs listing “{c.listing}” — {c.note}</div>)}
            {conf.length === 0 && <div className="mt-2 body-t opacity-70">No listing conflicts recorded.</div>}
          </div>
        </>)}

        {tab === 'VERIFICATION' && (<>
          <div className="card mb-4"><h3 className="sec-h">👁️ VISUAL VERIFICATION</h3>
            <div className="body-t opacity-70 mb-2">OCR cannot prove panel placement or legal readability — confirm with your eyes on the pack.</div>
            {[['pdp', 'Rule 7 — Principal Display Panel'], ['readability', 'Rule 9 — Readability']].map(([kind, label]: any) => {
              const v = d.verifications?.[kind]
              return (
                <div key={kind} className="border-b py-3">
                  <div className="hero-h">{label} {v?.confirmed ? <span className="text-green-700">· ✓ CONFIRMED</span> : <span className="opacity-60">· pending</span>}</div>
                  <div className="flex gap-3 mt-2">
                    <button onClick={() => doVerify(kind, true)} className="big-btn bg-green-700 text-white !py-2 !px-6">[ ✓ CONFIRMED ]</button>
                    <button onClick={() => doVerify(kind, false)} className="big-btn bg-white shadow !py-2 !px-6">[ ✕ NOT CONFIRMED ]</button>
                  </div>
                  {v && <div className="meta-t opacity-60 mt-1">Officer: {v.officer} · Time: {v.checked_at}</div>}
                </div>)
            })}
          </div>
          <div className="card mb-4 opacity-90"><h3 className="sec-h">⚖️ ADVANCED PHYSICAL VERIFICATION</h3>
            <div className="body-t opacity-70 mb-2">Secondary check — weigh/measure the pack and compare with the declaration.</div>
            <label className="body-t font-bold">Declared quantity</label>
            <input placeholder="e.g. 500 g" value={phys.declared_quantity} onChange={e => setPhys({ ...phys, declared_quantity: e.target.value })} className="w-full input-t border-2 rounded-xl px-3 py-2 mt-1" />
            <label className="body-t font-bold mt-2 block">Measured quantity</label>
            <input placeholder="e.g. 498 g" value={phys.actual_quantity} onChange={e => setPhys({ ...phys, actual_quantity: e.target.value })} className="w-full input-t border-2 rounded-xl px-3 py-2 mt-1" />
            <button onClick={doPhys} className="big-btn bg-green-700 text-white mt-3 !py-2">Check difference</button>
            {pdiff && <div className="mt-3 body-t bg-slate-100 rounded-xl p-3">
              <div>Declared quantity <b className="float-right">{pdiff.declared_raw || `${pdiff.declared_value ?? ''} ${pdiff.declared_unit ?? ''}`}</b></div>
              <div>Measured quantity <b className="float-right">{pdiff.actual_raw || `${pdiff.actual_value ?? ''} ${pdiff.actual_unit ?? ''}`}</b></div>
              <div>Normalized <b className="float-right">{pdiff.normalized_declared_value != null ? `${pdiff.normalized_declared_value} vs ${pdiff.normalized_actual_value} ${pdiff.base_unit}` : '—'}</b></div>
              <div className="mt-1">Outcome <b className="float-right">{statusLabel(pdiff.status === 'FAIL' ? 'FAIL' : 'REVIEW')}</b></div>
              <div className="opacity-70 clear-both pt-1">Manual verification required{pdiff.note ? ` — ${pdiff.note}` : ''}</div>
            </div>}</div>
          {(d.audit || []).length > 0 && (
            <div className="card mb-4"><h3 className="sec-h">📝 Officer audit trail</h3>
              {(d.audit || []).map((a: any, i: number) => (
                <div key={i} className="body-t border-b py-1"><b>{a.field_name}</b>: “{a.old_value || '—'}” → “{a.new_value || '—'}” <span className="opacity-60">by {a.changed_by || a.officer || '?'} · {a.changed_at || ''}</span></div>))}
            </div>)}
        </>)}

        {tab === 'REPORT' && (
          <div className="card mb-4"><h3 className="sec-h">📄 Inspection report</h3>
            <div className="body-t opacity-70 mb-2">Generates a PDF with verdict <b>{statusLabel(d.verdict)}</b>, declarations + sources, findings, listing conflicts, physical verification, corrections and audit trail.</div>
            <button onClick={pdf} className="big-btn bg-blue-600 text-white !py-2 !px-6">📄 Generate PDF Report</button>
            <div className="meta-t opacity-60 mt-2">Report status: generated on demand · includes evidence images where available.</div>
          </div>)}
      </main></div>
  )
}