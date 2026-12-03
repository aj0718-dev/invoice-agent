// App shell in the style of the shadcn/ui "dashboard-01" block (MIT):
// inset sidebar on a neutral background, slim site header, content in a raised panel.
import { useEffect, useState } from 'react'
import { Link, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import {
  Bot, ChevronRight, Database, FileText, LayoutDashboard, PanelLeft, Plus, Receipt, ScrollText, Store, BookOpen,
} from 'lucide-react'
import { api } from './api'
import { DECISION_STYLE } from './components/ui'
import NewRun from './pages/NewRun.jsx'
import RunView from './pages/RunView.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Reference from './pages/Reference.jsx'

function SideLink({ to, icon: Icon, children, collapsed, end }) {
  const loc = useLocation()
  // Links like /reference?tab=pos are only "active" when the tab matches too.
  const [path, query] = to.split('?')
  const active = query
    ? loc.pathname === path && (new URLSearchParams(loc.search).get('tab') || 'pos') === new URLSearchParams(query).get('tab')
    : end ? loc.pathname === path : loc.pathname.startsWith(path)
  return (
    <Link to={to} title={collapsed ? children : undefined}
      className={`flex h-8 items-center gap-2 rounded-md px-2 text-sm transition-colors ${
        active ? 'bg-neutral-200/70 font-medium text-neutral-950' : 'text-neutral-600 hover:bg-neutral-200/50 hover:text-neutral-950'
      } ${collapsed ? 'justify-center' : ''}`}>
      {Icon && <Icon size={16} className="shrink-0" />}
      {!collapsed && <span className="truncate">{children}</span>}
    </Link>
  )
}

function GroupLabel({ children, collapsed }) {
  if (collapsed) return <div className="my-2 h-px bg-neutral-200" />
  return <div className="px-2 pb-1 pt-4 text-xs font-medium text-neutral-500">{children}</div>
}

function RecentRuns({ collapsed }) {
  const [runs, setRuns] = useState([])
  const loc = useLocation()
  useEffect(() => {
    let alive = true
    const load = () => api('/api/runs?limit=6').then((r) => alive && setRuns(r)).catch(() => {})
    load()
    const t = setInterval(load, 5000)
    return () => { alive = false; clearInterval(t) }
  }, [loc.pathname])
  if (collapsed) return null
  if (!runs.length) return <p className="px-2 py-1 text-xs text-neutral-400">No runs yet.</p>
  return (
    <div className="flex flex-col gap-0.5">
      {runs.map((r) => {
        const s = r.decision && r.status !== 'running' ? DECISION_STYLE[r.decision] : null
        const Icon = s?.icon
        return (
          <NavLink key={r.run_id} to={`/runs/${r.run_id}`}
            className={({ isActive }) => `flex h-8 items-center gap-2 rounded-md px-2 text-[13px] ${isActive ? 'bg-neutral-200/70 text-neutral-950' : 'text-neutral-600 hover:bg-neutral-200/50'}`}>
            {Icon ? <Icon size={14} style={{ color: s.color }} className="shrink-0" strokeWidth={2.4} />
              : <span className="h-3.5 w-3.5 shrink-0 animate-pulse rounded-full bg-neutral-300" />}
            <span className="truncate">{r.vendor_name || r.file_name}</span>
          </NavLink>
        )
      })}
    </div>
  )
}

function AiStatusCard({ health, collapsed }) {
  const on = health?.ai?.available
  return (
    <div title={on ? 'Invoices are read by Gemini; decisions are made by rules.' : 'No AI key configured: text PDFs use the offline reader; scanned PDFs are held.'}
      className={`flex items-center gap-2 rounded-lg p-2 ${collapsed ? 'justify-center' : 'border border-neutral-200 bg-white shadow-xs'}`}>
      <div className={`relative grid h-8 w-8 shrink-0 place-items-center rounded-lg ${on ? 'bg-neutral-900 text-white' : 'bg-neutral-200 text-neutral-500'}`}>
        <Bot size={16} />
        <span className={`absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full ring-2 ring-white ${on ? 'bg-approve' : 'bg-hold'}`} />
      </div>
      {!collapsed && (
        <div className="min-w-0 leading-tight">
          <div className="truncate text-sm font-medium">{on ? health.ai.model : 'AI reader off'}</div>
          <div className="truncate text-xs text-neutral-500">{on ? 'Gemini · reads invoices' : 'Offline reader in use'}</div>
        </div>
      )}
    </div>
  )
}

function Sidebar({ collapsed, health }) {
  return (
    <aside className={`sticky top-0 hidden h-screen shrink-0 flex-col gap-2 p-2 transition-[width] duration-200 md:flex ${collapsed ? 'w-14' : 'w-64'}`}>
      <Link to="/" className={`flex items-center gap-2 rounded-md p-1.5 hover:bg-neutral-200/50 ${collapsed ? 'justify-center' : ''}`}>
        <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-neutral-900 text-white"><Receipt size={16} /></div>
        {!collapsed && (
          <div className="min-w-0 leading-tight">
            <div className="truncate text-sm font-semibold">AP Invoice Agent</div>
            <div className="truncate text-xs text-neutral-500">Kaveri Consumer Goods</div>
          </div>
        )}
      </Link>

      <Link to="/" title="New run"
        className={`mt-1 flex h-8 items-center gap-2 rounded-md bg-neutral-900 px-2 text-sm font-medium text-white shadow-xs hover:bg-neutral-800 ${collapsed ? 'justify-center' : ''}`}>
        <Plus size={16} className="shrink-0" />{!collapsed && 'New run'}
      </Link>

      <nav className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        <GroupLabel collapsed={collapsed}>Accounts payable</GroupLabel>
        <SideLink to="/" end icon={FileText} collapsed={collapsed}>Process an invoice</SideLink>
        <SideLink to="/dashboard" icon={LayoutDashboard} collapsed={collapsed}>Dashboard</SideLink>

        <GroupLabel collapsed={collapsed}>Reference data</GroupLabel>
        <SideLink to="/reference?tab=pos" icon={ScrollText} collapsed={collapsed}>Purchase orders</SideLink>
        <SideLink to="/reference?tab=vendors" icon={Store} collapsed={collapsed}>Approved vendors</SideLink>
        <SideLink to="/reference?tab=ledger" icon={Database} collapsed={collapsed}>Invoice ledger</SideLink>
        <SideLink to="/reference?tab=rules" icon={BookOpen} collapsed={collapsed}>Rules (config)</SideLink>

        <GroupLabel collapsed={collapsed}>Recent runs</GroupLabel>
        <RecentRuns collapsed={collapsed} />
      </nav>

      <AiStatusCard health={health} collapsed={collapsed} />
    </aside>
  )
}

function useTitle() {
  const { pathname, search } = useLocation()
  if (pathname.startsWith('/runs/')) return ['Runs', pathname.split('/')[2]]
  if (pathname.startsWith('/dashboard')) return ['Dashboard']
  if (pathname.startsWith('/reference')) {
    const tab = new URLSearchParams(search).get('tab') || 'pos'
    return ['Reference data', { pos: 'Purchase orders', vendors: 'Approved vendors', ledger: 'Invoice ledger', rules: 'Rules' }[tab]]
  }
  return ['Process an invoice']
}

export default function App() {
  const [health, setHealth] = useState(null)
  const [collapsed, setCollapsed] = useState(() => window.innerWidth < 1180)
  const crumbs = useTitle()
  useEffect(() => { api('/api/health').then(setHealth).catch(() => setHealth(null)) }, [])

  return (
    <div className="flex min-h-screen bg-neutral-50">
      <Sidebar collapsed={collapsed} health={health} />
      <div className="flex min-w-0 flex-1 flex-col md:py-2 md:pr-2">
        <main className="flex min-h-[calc(100vh-1rem)] flex-1 flex-col rounded-none border-neutral-200 bg-white md:rounded-xl md:border md:shadow-xs">
          <header className="sticky top-0 z-20 flex h-12 shrink-0 items-center gap-2 rounded-t-xl border-b border-neutral-200 bg-white/90 px-3 backdrop-blur">
            <button onClick={() => setCollapsed((c) => !c)} title="Toggle sidebar"
              className="hidden h-7 w-7 place-items-center rounded-md text-neutral-600 hover:bg-neutral-100 md:grid">
              <PanelLeft size={16} />
            </button>
            <div className="mx-1 hidden h-4 w-px bg-neutral-200 md:block" />
            <nav className="flex min-w-0 items-center gap-1.5 text-sm">
              {crumbs.map((c, i) => (
                <span key={i} className="flex min-w-0 items-center gap-1.5">
                  {i > 0 && <ChevronRight size={14} className="shrink-0 text-neutral-400" />}
                  <span className={`truncate ${i === crumbs.length - 1 ? 'font-medium text-neutral-950' : 'text-neutral-500'} ${i > 0 && crumbs[0] === 'Runs' ? 'font-mono text-[13px]' : ''}`}>{c}</span>
                </span>
              ))}
            </nav>
            <div className="ml-auto flex items-center gap-2">
              <span className="hidden text-xs text-neutral-500 sm:inline">Demo data · fake vendors &amp; POs</span>
              <Link to="/" className="inline-flex h-7 items-center gap-1 rounded-md bg-neutral-900 px-2.5 text-xs font-medium text-white md:hidden"><Plus size={13} />New</Link>
            </div>
          </header>
          <div className="flex-1 p-4 lg:p-6">
            <Routes>
              <Route path="/" element={<NewRun health={health} />} />
              <Route path="/runs/:runId" element={<RunView />} />
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/reference" element={<Reference />} />
              <Route path="*" element={<p className="text-neutral-500">Page not found.</p>} />
            </Routes>
          </div>
        </main>
      </div>
    </div>
  )
}
