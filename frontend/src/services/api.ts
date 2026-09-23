import axios from 'axios'

// Base URL for the backend. Same-origin (empty) in local dev so requests go
// through the Vite proxy; set VITE_API_BASE_URL to the backend origin for
// production builds. See frontend/.env and README.
export const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export function getToken(): string {
  return localStorage.getItem('token') || ''
}
export function setAuth(token: string, officer: string, email: string, expiresAt: string) {
  localStorage.setItem('token', token)
  localStorage.setItem('officer', officer)
  localStorage.setItem('email', email)
  localStorage.setItem('token_expires_at', expiresAt)
}
export function clearAuth() {
  localStorage.removeItem('token')
  localStorage.removeItem('officer')
  localStorage.removeItem('email')
  localStorage.removeItem('token_expires_at')
}
export function isAuthed(): boolean {
  const t = getToken()
  if (!t) return false
  const exp = localStorage.getItem('token_expires_at')
  if (exp && new Date(exp).getTime() <= Date.now()) {
    clearAuth()
    return false
  }
  return true
}

export const api = axios.create({ baseURL: API_BASE })

api.interceptors.request.use(cfg => {
  const t = getToken()
  if (t) {
    cfg.headers = cfg.headers || {}
    ;(cfg.headers as any)['Authorization'] = `Bearer ${t}`
  }
  return cfg
})

let redirecting = false
api.interceptors.response.use(
  r => r,
  err => {
    if (err?.response?.status === 401 && !redirecting) {
      redirecting = true
      clearAuth()
      if (!window.location.pathname.startsWith('/login')) window.location.href = '/login'
      setTimeout(() => { redirecting = false }, 2000)
    }
    return Promise.reject(err)
  }
)

// Evidence image URL. <img> tags cannot send Authorization headers, so the
// session token travels as a query param (validated server-side like headers).
export const imgUrl = (u?: string) => {
  if (!u) return ''
  const t = getToken()
  const withToken = t ? `${u}${u.includes('?') ? '&' : '?'}token=${encodeURIComponent(t)}` : u
  if (u.startsWith('/uploads')) return `${API_BASE}${withToken}`
  return u
}
export const backendLabel = () => API_BASE || 'same origin (dev proxy)'
