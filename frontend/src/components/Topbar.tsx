// Compact top-right officer cluster. Search lives on the Inspection
// History page; the header stays clean.
export default function Topbar() {
  const officer = localStorage.getItem('officer') || 'Officer'
  return (
    <div className="flex justify-end mb-4">
      <div className="flex items-center gap-3 bg-white rounded-2xl shadow px-4 py-2">
        <div className="text-lg" title="Notifications">🔔</div>
        <div className="secondary-t font-bold">👮 {officer}</div>
      </div>
    </div>
  )
}
