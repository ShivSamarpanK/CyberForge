import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom'
import type { ReactElement } from 'react'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import NewInspection from './pages/NewInspection'
import Workspace from './pages/Workspace'
import ReviewQueue from './pages/ReviewQueue'
import { History, EvidenceRepo, Rules, Reports, Analytics, Settings } from './pages/Misc'
import { isAuthed } from './services/api'

function ProtectedRoute({ children }: { children: ReactElement }) {
  const loc = useLocation()
  if (!isAuthed()) return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  return children
}
const guard = (el: ReactElement) => <ProtectedRoute>{el}</ProtectedRoute>

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/" element={guard(<Dashboard />)} />
        <Route path="/new" element={guard(<NewInspection />)} />
        <Route path="/inspection/:id" element={guard(<Workspace />)} />
        <Route path="/history" element={guard(<History />)} />
        <Route path="/review" element={guard(<ReviewQueue />)} />
        <Route path="/active" element={guard(<History activeOnly />)} />
        <Route path="/evidence" element={guard(<EvidenceRepo />)} />
        <Route path="/rules" element={guard(<Rules />)} />
        <Route path="/reports" element={guard(<Reports />)} />
        <Route path="/analytics" element={guard(<Analytics />)} />
        <Route path="/settings" element={guard(<Settings />)} />
      </Routes>
    </BrowserRouter>
  )
}
