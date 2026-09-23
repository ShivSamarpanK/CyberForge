export function Badge({ v }: { v: string }) {
  const c = v === 'PASS' ? 'bg-green-600' : v === 'FAIL' ? 'bg-red-600' : 'bg-orange-500'
  const icon = v === 'PASS' ? '✓' : v === 'FAIL' ? '✕' : '⚠'
  return <span className={`${c} text-white badge-t px-4 py-1 rounded-full`}>{icon} {v}</span>
}
