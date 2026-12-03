// Dashboard, laid out like the shadcn/ui "dashboard-01" block:
// KPI section cards -> chart card -> data table with tabs, search and pagination.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronLeft, ChevronRight, Clock, RefreshCw, RotateCcw, ScanLine, Search, Trash2 } from 'lucide-react'
import { api, day, inr, ms, when } from '../api'
import DecisionChart, { ChartLegend } from '../components/DecisionChart'
import { Badge, Button, Card, DECISION_STYLE, DecisionBadge, KpiCard, PageHeader, Spinner, Table, Tabs } from '../components/ui'

const plural = (n = 0) => `${n} invoice${n === 1 ? '' : 's'}`
const PAGE = 8

export default function Dashboard() {
  const nav = useNavigate()
  const [stats, setStats] = useState(null)
  const [runs, setRuns] = useState(null)
  const [filter, setFilter] = useState('')
  const [q, setQ] = useState('')
  const [range, setRange] = useState('all')
  const [page, setPage] = useState(0)
  const [msg, setMsg] = useState(null)

  const load = useCallback(() => {
    api('/api/runs?limit=500').then(setRuns)
    api('/api/stats').then(setStats)
  }, [])
  useEffect(() => { load() }, [load])
  useEffect(() => {                         // keep fresh while runs are still in progress
    if (!runs?.some((r) => r.status === 'running')) return
    const t = setTimeout(load, 1500)
    return () => clearTimeout(t)
  }, [runs, load])
  useEffect(() => setPage(0), [filter, q])

  async function reset(clearRuns) {
    const what = clearRuns ? 'reset the reference data AND delete all run history, including uploaded PDFs' : 'reset vendors, POs and the invoice ledger to the original seed data (run history is kept)'
    if (!window.confirm(`This will ${what}. Continue?`)) return
    await api(`/api/admin/reset?clear_runs=${clearRuns}`, { method: 'POST' })
    setMsg(clearRuns ? 'Demo data reset and run history cleared.' : 'Demo data reset: PO balances and ledger restored.')
    load()
  }

  const shown = useMemo(() => {
    if (!runs) return []
    const needle = q.trim().toLowerCase()
    return runs.filter((r) => (!filter || r.decision === filter) && (!needle ||
      [r.vendor_name, r.invoice_number, r.file_name, r.po_number].some((v) => (v || '').toLowerCase().includes(needle))))
  }, [runs, filter, q])
  const pages = Math.max(1, Math.ceil(shown.length / PAGE))
  const slice = shown.slice(page * PAGE, page * PAGE + PAGE)

  const c = stats?.counts || {}
  const p = stats?.percent || {}
  const kpiBadge = (d) => <DecisionBadge decision={d} />

  return (
    <div className="space-y-6">
      <PageHeader title="Dashboard" description="Every invoice processed, with its decision and reasons. Click a row to open the full run."
        actions={<>
          <Button onClick={load}><RefreshCw size={14} />Refresh</Button>
          <Button onClick={() => reset(false)} title="Restore PO balances and the ledger to the seed data"><RotateCcw size={14} />Reset demo data</Button>
          <Button variant="destructive" onClick={() => reset(true)}><Trash2 size={14} />Clear history</Button>
        </>} />
      {msg && <p className="rounded-lg border border-approve/30 bg-approve/10 px-3 py-2 text-sm text-approve-ink">{msg}</p>}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Invoices processed" value={stats?.total_runs ?? '—'}
          badge={<Badge><Clock size={12} />{stats?.avg_processing_ms ? `avg ${ms(stats.avg_processing_ms)}` : 'no runs'}</Badge>}
          footTitle="Since the last reset" footText="Uploads and sample runs" />
        <KpiCard label="Auto-approved" value={`${p.APPROVE ?? 0}%`} badge={kpiBadge('APPROVE')}
          footTitle={`${plural(c.APPROVE)} · ${inr(stats?.value_approved)}`} footText="Passed every blocking rule, posted to ledger" />
        <KpiCard label="On hold" value={`${p.HOLD ?? 0}%`} badge={kpiBadge('HOLD')}
          footTitle={`${plural(c.HOLD)} · ${inr(stats?.value_on_hold)}`} footText="Waiting for a reviewer, with next steps" />
        <KpiCard label="Rejected" value={`${p.REJECT ?? 0}%`} badge={kpiBadge('REJECT')}
          footTitle={plural(c.REJECT)} footText="Unapproved vendor or confirmed duplicate" />
      </div>

      <Card title="Invoices processed" description="Decisions over time: each bar is one time slot, split by outcome"
        actions={<div className="flex flex-col items-end gap-2">
          <Tabs value={range} onChange={setRange} items={[['all', 'All runs'], ['24h', 'Last 24 h'], ['7d', 'Last 7 days']]} />
          <ChartLegend />
        </div>}>
        {runs ? <DecisionChart runs={runs} range={range} /> : <Spinner label="Loading…" />}
      </Card>

      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Tabs value={filter} onChange={setFilter} items={[
            ['', 'All runs', runs?.length ?? 0], ['APPROVE', 'Approved', c.APPROVE ?? 0],
            ['HOLD', 'On hold', c.HOLD ?? 0], ['REJECT', 'Rejected', c.REJECT ?? 0]]} />
          <label className="relative">
            <Search size={15} className="absolute left-2.5 top-2.5 text-neutral-400" />
            <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search vendor, invoice no., PO, file…"
              className="h-9 w-72 rounded-md border border-neutral-200 bg-white pl-8 pr-3 text-sm shadow-xs outline-none placeholder:text-neutral-400 focus:border-neutral-400 focus:ring-3 focus:ring-neutral-200" />
          </label>
        </div>

        {!runs ? <Spinner label="Loading runs…" /> : shown.length === 0 ? (
          <div className="rounded-xl border border-dashed border-neutral-300 py-12 text-center text-sm text-neutral-500">
            No runs yet{filter || q ? ' matching this filter' : ''}. Start one from <b>New run</b>.
          </div>
        ) : (
          <>
            <Table head={['Vendor', 'Invoice', { label: 'Amount', right: true }, 'PO', 'Decision', 'Reason', { label: 'Took', right: true }, 'Time']}
              rows={slice.map((r) => (
                <tr key={r.run_id} onClick={() => nav(`/runs/${r.run_id}`)} className="cursor-pointer hover:bg-neutral-50">
                  <td className="px-3 py-2.5">
                    <div className="font-medium text-neutral-900">{r.vendor_name || '—'}</div>
                    <div className="flex items-center gap-1 text-[11px] text-neutral-400">{r.input_type === 'scanned' && <ScanLine size={11} />}{r.file_name}</div>
                  </td>
                  <td className="px-3 py-2.5">
                    <div className="text-neutral-800">{r.invoice_number || <span className="text-neutral-400">—</span>}</div>
                    <div className="text-[11px] text-neutral-400">{day(r.invoice_date)}</div>
                  </td>
                  <td className="num whitespace-nowrap px-3 py-2.5 text-right font-medium">{inr(r.total)}</td>
                  <td className="whitespace-nowrap px-3 py-2.5 font-mono text-xs text-neutral-600">{r.po_number || '—'}</td>
                  <td className="px-3 py-2.5"><DecisionBadge decision={r.status === 'running' ? null : r.decision} /></td>
                  <td className="max-w-xs px-3 py-2.5 text-xs text-neutral-600">{r.headline}</td>
                  <td className="num whitespace-nowrap px-3 py-2.5 text-right text-xs text-neutral-500">{ms(r.duration_ms)}</td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-xs text-neutral-500">{when(r.created_at)}</td>
                </tr>
              ))} />
            <div className="flex items-center justify-between text-sm text-neutral-500">
              <span>{shown.length} run{shown.length === 1 ? '' : 's'}{filter ? ` · ${DECISION_STYLE[filter].label.toLowerCase()}` : ''}</span>
              <div className="flex items-center gap-2">
                <span className="num">Page {page + 1} of {pages}</span>
                <Button size="icon" onClick={() => setPage((x) => Math.max(0, x - 1))} disabled={page === 0} title="Previous page"><ChevronLeft size={15} /></Button>
                <Button size="icon" onClick={() => setPage((x) => Math.min(pages - 1, x + 1))} disabled={page >= pages - 1} title="Next page"><ChevronRight size={15} /></Button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
