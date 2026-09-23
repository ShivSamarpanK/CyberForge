import { useState } from 'react'
import { useNavigate, useLocation } from 'react-router-dom'
import { api, setAuth } from '../services/api'
export default function Login() {
  const [email, setEmail] = useState('officer@metrisure.in')
  const [pw, setPw] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const nav = useNavigate()
  const loc = useLocation() as any
  const go = async () => {
    if (busy) return
    setErr(''); setBusy(true)
    try {
      const r = await api.post('/auth/login', { email: email.trim(), password: pw })
      setAuth(r.data.token, r.data.officer, r.data.email, r.data.expires_at)
      nav(loc.state?.from || '/', { replace: true })
    } catch (e: any) {
      setErr(e?.response?.data?.detail || 'Login failed. Check email/password and backend connection.')
    } finally { setBusy(false) }
  }
  return (
    <div className="min-h-screen bg-navy flex items-center justify-center p-6">
      <div className="bg-white rounded-3xl shadow-2xl p-10 w-full max-w-xl">
        <div className="text-4xl font-extrabold text-navy">⚖️ MetriSure</div>
        <div className="text-xl mb-6">AI-powered Legal Metrology inspection</div>
        <label className="text-xl font-bold">Email / Username</label>
        <input value={email} onChange={e => setEmail(e.target.value)} className="w-full text-xl border-2 rounded-2xl px-4 py-3 mb-4" />
        <label className="text-xl font-bold">Password</label>
        <input type="password" value={pw} onChange={e => setPw(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') go() }} className="w-full text-xl border-2 rounded-2xl px-4 py-3 mb-4" />
        {err && <div className="text-red-600 text-lg mb-3">{err}</div>}
        <button onClick={go} disabled={busy} className="big-btn w-full bg-blue-600 text-white disabled:opacity-60">{busy ? '⏳ Signing in...' : '🔑 LOGIN'}</button>
        <div className="mt-3 text-base opacity-70">DEMO login: officer@metrisure.in / metrisure123</div>
      </div>
    </div>
  )
}
