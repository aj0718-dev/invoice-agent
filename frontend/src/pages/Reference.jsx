import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api, day, inr } from '../api'
import { Chip, Spinner, Table } from '../components/ui'

const TABS = [['pos', 'Purchase orders'], ['vendors', 'Approved vendors'], ['ledger', 'Invoice ledger'], ['rules', 'Rules (config)']]
const td = 'px-3 py-2 align-top'
const tdr = 'px-3 py-2 text-right align-top num'

function Remaining({ p }) {
  const used = Math.min(100, (p.invoiced / p.total) * 100)
  return (
    <div className="w-36">
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-200"><div className="h-full bg-indigo-500" style={{ width: `${used}%` }} /></div>
      <div className="mt-0.5 text-[11px] text-slate-500">{used.toFixed(0)}% billed</div>
    </div>
  )
}

export default function Reference() {
  const [data, setData] = useState(null)
  const [tab, setTab] = useState('pos')
  const [reloadMsg, setReloadMsg] = useState(null)
  const load = () => api('/api/reference').then(setData)
  useEffect(() => { load() }, [])

  async function reloadRules() {
    const res = await fetch('/api/admin/reload-rules', { method: 'POST' })
    const body = await res.json()
    setReloadMsg(body.ok ? { ok: true, text: 'Rules reloaded from config/rules.yaml. New runs use the new values.' } : { ok: false, text: body.error })
    load()
  }

  if (!data) return <Spinner label="Loading reference data…" />
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Reference data</h1>
        <p className="text-sm text-slate-600">The records the agent checks invoices against, the same "spreadsheets" an AP clerk would open. Balances update live as invoices are approved.</p>
      </div>
      <div className="flex gap-1 border-b border-slate-200">
        {TABS.map(([k, label]) => (
          <button key={k} onClick={() => setTab(k)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${tab === k ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-800'}`}>{label}</button>
        ))}
      </div>

      {tab === 'pos' && (
        <Table head={['PO', 'Vendor', 'Description', 'Dept', 'Status', { label: 'PO value', right: true }, { label: 'Invoiced', right: true }, { label: 'Remaining', right: true }, 'Billed']}
          rows={data.purchase_orders.map((p) => (
            <tr key={p.po_number}>
              <td className={`${td} whitespace-nowrap font-medium`}>{p.po_number}<div className="text-[11px] font-normal text-slate-400">{day(p.po_date)}</div></td>
              <td className={td}>{p.vendor_name}</td>
              <td className={td}>{p.description}<div className="text-[11px] text-slate-400">{p.lines.map((l) => `${l.quantity} × ${l.description}`).join(' · ')}</div></td>
              <td className={td}>{p.department}</td>
              <td className={td}><Chip tone={p.status === 'open' ? 'emerald' : p.status === 'closed' ? 'slate' : 'rose'}>{p.status}</Chip></td>
              <td className={tdr}>{inr(p.total)}</td>
              <td className={tdr}>{inr(p.invoiced)}</td>
              <td className={`${tdr} font-semibold`}>{inr(p.remaining)}</td>
              <td className={td}><Remaining p={p} /></td>
            </tr>
          ))} />
      )}

      {tab === 'vendors' && (
        <Table head={['ID', 'Legal name', 'GSTIN', 'Location', 'Category', 'Status', 'Terms']}
          rows={data.vendors.map((v) => (
            <tr key={v.vendor_id}>
              <td className={td}>{v.vendor_id}</td>
              <td className={`${td} font-medium`}>{v.legal_name}</td>
              <td className={`${td} font-mono text-xs`}>{v.gstin}</td>
              <td className={td}>{v.city}, {v.state}</td>
              <td className={td}>{v.category}</td>
              <td className={td}><Chip tone={v.status === 'active' ? 'emerald' : 'rose'}>{v.status}</Chip></td>
              <td className={td}>{v.payment_terms_days} days</td>
            </tr>
          ))} />
      )}

      {tab === 'ledger' && (
        <Table head={['Invoice no.', 'Vendor', 'Date', 'PO', { label: 'Total', right: true }, 'Status', 'Source']}
          rows={data.ledger.map((l) => (
            <tr key={l.id} className={l.source === 'run' ? 'bg-indigo-50/40' : ''}>
              <td className={`${td} font-medium`}>{l.invoice_number}<div className="text-[11px] font-normal text-slate-400"><code>{l.invoice_number_key}</code></div></td>
              <td className={td}>{l.vendor_name}</td>
              <td className={td}>{day(l.invoice_date)}</td>
              <td className={td}>{l.po_number}</td>
              <td className={tdr}>{inr(l.total)}</td>
              <td className={td}>{l.status}</td>
              <td className={td}>{l.source === 'run' ? <Chip tone="indigo">approved by agent</Chip> : <Chip>history</Chip>}</td>
            </tr>
          ))} />
      )}

      {tab === 'rules' && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-600">All thresholds and rule severities live in <code>config/rules.yaml</code>. Edit the file, then reload; the app validates it first.</p>
            <button onClick={reloadRules} className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-semibold text-white hover:bg-indigo-700"><RefreshCw size={14} />Reload rules</button>
          </div>
          {reloadMsg && <p className={`rounded-lg px-3 py-2 text-sm ${reloadMsg.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-rose-50 text-rose-700'}`}>{reloadMsg.text}</p>}
          <pre className="max-h-[70vh] overflow-auto rounded-xl bg-slate-900 p-4 text-[12.5px] leading-relaxed text-slate-100">{data.rules_yaml}</pre>
        </div>
      )}
    </div>
  )
}
