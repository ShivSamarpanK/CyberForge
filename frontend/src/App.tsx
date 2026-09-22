import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import NewInspection from './pages/NewInspection'
import Workspace from './pages/Workspace'
import { History, EvidenceRepo, Rules, Reports, Analytics, Settings } from './pages/Misc'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/" element={<Dashboard />} />
        <Route path="/new" element={<NewInspection />} />
        <Route path="/inspection/:id" element={<Workspace />} />
        <Route path="/history" element={<History />} />
        <Route path="/evidence" element={<EvidenceRepo />} />
        <Route path="/rules" element={<Rules />} />
        <Route path="/reports" element={<Reports />} />
        <Route path="/analytics" element={<Analytics />} />
        <Route path="/settings" element={<Settings />} />
      </Routes>
    </BrowserRouter>
  )
}
