import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../services/api'
export default function Login() {
  const [email, setEmail] = useState('officer@metrisure.in')
  const [pw, setPw] = useState('metrisure123')
  const [err, setErr] = useState('')
  const nav = useNavigate()
  const go = async () => {
    try { const r = await api.post('/auth/login', { email, password: pw })
      localStorage.setItem('officer', r.data.officer); localStorage.setItem('email', email); nav('/')
    } catch { setErr('Login failed. Hint: password is metrisure123') }
  }
  return (
    <div className="min-h-screen bg-navy flex items-center justify-center p-6">
      <div className="bg-white rounded-3xl shadow-2xl p-10 w-full max-w-xl">
        <div className="text-4xl font-extrabold text-navy">⚖️ MetriSure</div>
        <div className="text-xl mb-6">AI-powered Legal Metrology inspection</div>
        <label className="text-xl font-bold">Email / Username</label>
        <input value={email} onChange={e => setEmail(e.target.value)} className="w-full text-xl border-2 rounded-2xl px-4 py-3 mb-4" />
        <label className="text-xl font-bold">Password</label>
        <input type="password" value={pw} onChange={e => setPw(e.target.value)} className="w-full text-xl border-2 rounded-2xl px-4 py-3 mb-4" />
        {err && <div className="text-red-600 text-lg mb-3">{err}</div>}
        <button onClick={go} className="big-btn w-full bg-blue-600 text-white">🔑 LOGIN</button>
        <div className="mt-3 text-base opacity-70">Demo: officer@metrisure.in / metrisure123</div>
      </div>
    </div>
  )
}
