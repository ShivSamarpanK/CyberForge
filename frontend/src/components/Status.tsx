// Consistent inspector status language (display only).
// Underlying verdicts stay PASS / FAIL / REVIEW; nothing is relabelled
// into or out of a violation — uncertain evidence is never a violation.
export const STATUS_LABEL: Record<string, string> = {
  PASS: 'VERIFIED',
  FAIL: 'POTENTIAL VIOLATION',
  REVIEW: 'NEEDS REVIEW',
  MATCH: 'MATCH',
  CONFLICT: 'NEEDS REVIEW',
  SINGLE_VIEW: 'ONE VIEW ONLY',
  NOT_OBSERVED: 'NOT OBSERVED',
}
export const statusLabel = (s?: string) => STATUS_LABEL[s || ''] || 'NOT OBSERVED'

export const STATUS_STYLE: Record<string, string> = {
  PASS: 'bg-green-600', FAIL: 'bg-red-600', REVIEW: 'bg-orange-500',
  MATCH: 'bg-green-600', CONFLICT: 'bg-orange-500',
  SINGLE_VIEW: 'bg-slate-400', NOT_OBSERVED: 'bg-slate-300 text-slate-700',
}
export const statusStyle = (s?: string) =>
  `${STATUS_STYLE[s || ''] || 'bg-slate-300 text-slate-700'} text-white badge-t px-4 py-1 rounded-full`

export function StatusPill({ v }: { v?: string }) {
  const label = statusLabel(v)
  const icon = v === 'PASS' || v === 'MATCH' ? '✓' : v === 'FAIL' ? '⚠' : v === 'REVIEW' || v === 'CONFLICT' ? '⚠' : '?'
  return <span className={statusStyle(v)}>{icon} {label}</span>
}
