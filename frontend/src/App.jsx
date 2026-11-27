import { useEffect, useState } from 'react'
import { NavLink, Route, Routes } from 'react-router-dom'
import { Bot, Database, FileUp, LayoutDashboard, Receipt } from 'lucide-react'
import { api } from './api'
import NewRun from './pages/NewRun.jsx'
import RunView from './pages/RunView.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Reference from './pages/Reference.jsx'

function NavItem({ to, icon: Icon, children, end }) {
  return (
    <NavLink to={to} end={end}
      className={({ isActive }) => `flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
        isActive ? 'bg-indigo-50 text-indigo-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'}`}>
      <Icon size={16} />{children}
    </NavLink>
  )
}

function AiStatus({ health }) {
  if (!health) return null
  const on = health.ai?.available
  return (
    <span title={on ? 'Invoices are read by the AI; decisions are made by rules.' : 'No AI key configured: text PDFs use the offline reader; scanned PDFs go to HOLD.'}
      className={`hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ring-inset sm:inline-flex ${
        on ? 'bg-emerald-50 text-emerald-700 ring-emerald-600/20' : 'bg-amber-50 text-amber-800 ring-amber-600/25'}`}>
      <Bot size={14} />
      {on ? `AI reader: ${health.ai.model}` : 'AI off: offline reader'}
    </span>
  )
}

export default function App() {
  const [health, setHealth] = useState(null)
  useEffect(() => { api('/api/health').then(setHealth).catch(() => setHealth(null)) }, [])

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-4">
          <div className="flex items-center gap-2">
            <div className="grid h-8 w-8 place-items-center rounded-lg bg-indigo-700 text-white"><Receipt size={17} /></div>
            <div className="leading-tight">
              <div className="text-sm font-semibold text-slate-900">AP Invoice Agent</div>
              <div className="text-[11px] text-slate-500">Kaveri Consumer Goods · Accounts Payable</div>
            </div>
          </div>
          <nav className="flex items-center gap-1">
            <NavItem to="/" icon={FileUp} end>New run</NavItem>
            <NavItem to="/dashboard" icon={LayoutDashboard}>Dashboard</NavItem>
            <NavItem to="/reference" icon={Database}>Reference data</NavItem>
          </nav>
          <div className="ml-auto"><AiStatus health={health} /></div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        <Routes>
          <Route path="/" element={<NewRun health={health} />} />
          <Route path="/runs/:runId" element={<RunView />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/reference" element={<Reference />} />
          <Route path="*" element={<p className="text-slate-500">Page not found.</p>} />
        </Routes>
      </main>
    </div>
  )
}
