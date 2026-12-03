import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { RefreshCw, RotateCcw, ScanLine, Search } from 'lucide-react'
import { api, day, inr, ms, when } from '../api'
import { DECISION_STYLE, DecisionBadge, Spinner, Table } from '../components/ui'

function Tile({ label, value, sub, accent }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`num mt-1 text-2xl font-semibold ${accent || 'text-slate-900'}`}>{value}</div>
      {sub && <div className="mt-0.5 text-xs text-slate-500">{sub}</div>}
    </div>
  )
}

const plural = (n = 0) => `${n} invoice${n === 1 ? '' : 's'}`

const FILTERS = [['', 'All'], ['APPROVE', 'Approved'], ['HOLD', 'On hold'], ['REJECT', 'Rejected']]

export default function Dashboard() {
  const nav = useNavigate()
  const [stats, setStats] = useState(null)
  const [runs, setRuns] = useState(null)
  const [filter, setFilter] = useState('')
  const [q, setQ] = useState('')
  const [msg, setMsg] = useState(null)

  const load = useCallback(() => {
    const params = new URLSearchParams()
    if (filter) params.set('decision', filter)
    if (q) params.set('q', q)
    api(`/api/runs?${params}`).then(setRuns)
    api('/api/stats').then(setStats)
  }, [filter, q])

  useEffect(() => { load() }, [load])
  // keep the table fresh while runs are still in progress
  useEffect(() => {
    if (!runs?.some((r) => r.status === 'running')) return
    const t = setTimeout(load, 1500)
    return () => clearTimeout(t)
  }, [runs, load])

  async function reset(clearRuns) {
    const what = clearRuns ? 'reset the reference data AND delete all run history, including uploaded PDFs' : 'reset vendors, POs and the invoice ledger to the original seed data (run history is kept)'
    if (!window.confirm(`This will ${what}. Continue?`)) return
    await api(`/api/admin/reset?clear_runs=${clearRuns}`, { method: 'POST' })
    setMsg(clearRuns ? 'Demo data reset and run history cleared.' : 'Demo data reset: PO balances and ledger restored.')
    load()
  }

  const p = stats?.percent || {}
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Dashboard</h1>
          <p className="text-sm text-slate-600">Every invoice processed, with its decision and reasons. Click a row to open the full run.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={load} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"><RefreshCw size={14} />Refresh</button>
          <button onClick={() => reset(false)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50" title="Restore PO balances and the ledger to the seed data"><RotateCcw size={14} />Reset demo data</button>
          <button onClick={() => reset(true)} className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-sm text-rose-700 hover:bg-rose-50">Clear history</button>
        </div>
      </div>
      {msg && <p className="rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-800">{msg}</p>}

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        <Tile label="Total runs" value={stats?.total_runs ?? '—'} sub={stats?.avg_processing_ms ? `avg ${ms(stats.avg_processing_ms)} each` : null} />
        <Tile label="Auto-approved" value={`${p.APPROVE ?? 0}%`} sub={plural(stats?.counts?.APPROVE)} accent={DECISION_STYLE.APPROVE.text} />
        <Tile label="On hold" value={`${p.HOLD ?? 0}%`} sub={plural(stats?.counts?.HOLD)} accent={DECISION_STYLE.HOLD.text} />
        <Tile label="Rejected" value={`${p.REJECT ?? 0}%`} sub={plural(stats?.counts?.REJECT)} accent={DECISION_STYLE.REJECT.text} />
        <Tile label="Value approved" value={inr(stats?.value_approved)} />
        <Tile label="Value on hold" value={inr(stats?.value_on_hold)} />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5">
          {FILTERS.map(([v, label]) => (
            <button key={label} onClick={() => setFilter(v)}
              className={`rounded-md px-3 py-1 text-sm font-medium ${filter === v ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>{label}</button>
          ))}
        </div>
        <label className="relative">
          <Search size={15} className="absolute left-2.5 top-2 text-slate-400" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search vendor, invoice no., PO, file…"
            className="w-72 rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-sm outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100" />
        </label>
      </div>

      {!runs ? <Spinner label="Loading runs…" /> : runs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white py-12 text-center text-sm text-slate-500">
          No runs yet{filter || q ? ' matching this filter' : ''}. Start one from <b>New run</b>.
        </div>
      ) : (
        <Table head={['Time', 'Vendor', 'Invoice no.', { label: 'Amount', right: true }, 'PO', 'Decision', 'Reason', { label: 'Took', right: true }]}
          rows={runs.map((r) => (
            <tr key={r.run_id} onClick={() => nav(`/runs/${r.run_id}`)} className="cursor-pointer hover:bg-indigo-50/40">
              <td className="whitespace-nowrap px-3 py-2.5 text-xs text-slate-500">{when(r.created_at)}</td>
              <td className="px-3 py-2.5">
                <div className="font-medium text-slate-800">{r.vendor_name || '—'}</div>
                <div className="flex items-center gap-1 text-[11px] text-slate-400">{r.input_type === 'scanned' && <ScanLine size={11} />}{r.file_name}</div>
              </td>
              <td className="px-3 py-2.5">
                <div className="text-slate-700">{r.invoice_number || <span className="text-slate-400">—</span>}</div>
                <div className="text-[11px] text-slate-400">{day(r.invoice_date)}</div>
              </td>
              <td className="num whitespace-nowrap px-3 py-2.5 text-right">{inr(r.total)}</td>
              <td className="whitespace-nowrap px-3 py-2.5 text-xs text-slate-600">{r.po_number || '—'}</td>
              <td className="px-3 py-2.5"><DecisionBadge decision={r.status === 'running' ? null : r.decision} /></td>
              <td className="max-w-xs px-3 py-2.5 text-xs text-slate-600">{r.headline}</td>
              <td className="num whitespace-nowrap px-3 py-2.5 text-right text-xs text-slate-500">{ms(r.duration_ms)}</td>
            </tr>
          ))} />
      )}
    </div>
  )
}
