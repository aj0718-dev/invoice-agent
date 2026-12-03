import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { api, day, inr } from '../api'
import { Badge, Button, Chip, PageHeader, Spinner, Table, Tabs } from '../components/ui'

const TABS = [['pos', 'Purchase orders'], ['vendors', 'Approved vendors'], ['ledger', 'Invoice ledger'], ['rules', 'Rules (config)']]
const td = 'px-3 py-2.5 align-top'
const tdr = 'px-3 py-2.5 text-right align-top num'

function Billed({ p }) {
  const used = Math.min(100, (p.invoiced / p.total) * 100)
  return (
    <div className="w-32">
      <div className="h-1.5 overflow-hidden rounded-full bg-neutral-200"><div className="h-full rounded-full bg-neutral-900" style={{ width: `${used}%` }} /></div>
      <div className="num mt-1 text-[11px] text-neutral-500">{used.toFixed(0)}% billed</div>
    </div>
  )
}

export default function Reference() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') || 'pos'
  const [data, setData] = useState(null)
  const [reloadMsg, setReloadMsg] = useState(null)
  const load = () => api('/api/reference').then(setData)
  useEffect(() => { load() }, [])

  async function reloadRules() {
    const res = await fetch('/api/admin/reload-rules', { method: 'POST' })
    const body = await res.json()
    setReloadMsg(body.ok ? { ok: true, text: 'Rules reloaded from config/rules.yaml. New runs use the new values.' } : { ok: false, text: body.error })
    load()
  }

  return (
    <div className="space-y-5">
      <PageHeader title="Reference data"
        description="The records the agent checks invoices against: the same &quot;spreadsheets&quot; an AP clerk would open. PO balances update live as invoices are approved." />
      <Tabs value={tab} onChange={(v) => setParams({ tab: v })} items={TABS.map(([k, l]) => [k, l,
        data ? { pos: data.purchase_orders.length, vendors: data.vendors.length, ledger: data.ledger.length, rules: undefined }[k] : undefined])} />

      {!data ? <Spinner label="Loading reference data…" /> : (
        <>
          {tab === 'pos' && (
            <Table head={['PO', 'Vendor', 'Description', 'Dept', 'Status', { label: 'PO value', right: true }, { label: 'Invoiced', right: true }, { label: 'Remaining', right: true }, 'Billed']}
              rows={data.purchase_orders.map((p) => (
                <tr key={p.po_number} className="hover:bg-neutral-50">
                  <td className={`${td} whitespace-nowrap font-mono text-xs font-medium`}>{p.po_number}<div className="font-sans text-[11px] font-normal text-neutral-400">{day(p.po_date)}</div></td>
                  <td className={td}>{p.vendor_name}</td>
                  <td className={td}>{p.description}<div className="text-[11px] text-neutral-400">{p.lines.map((l) => `${l.quantity} × ${l.description}`).join(' · ')}</div></td>
                  <td className={td}>{p.department}</td>
                  <td className={td}><Chip tone={p.status === 'open' ? 'emerald' : p.status === 'closed' ? 'slate' : 'rose'}>{p.status}</Chip></td>
                  <td className={tdr}>{inr(p.total)}</td>
                  <td className={tdr}>{inr(p.invoiced)}</td>
                  <td className={`${tdr} font-semibold`}>{inr(p.remaining)}</td>
                  <td className={td}><Billed p={p} /></td>
                </tr>
              ))} />
          )}

          {tab === 'vendors' && (
            <Table head={['ID', 'Legal name', 'GSTIN', 'Location', 'Category', 'Status', 'Terms']}
              rows={data.vendors.map((v) => (
                <tr key={v.vendor_id} className="hover:bg-neutral-50">
                  <td className={`${td} font-mono text-xs`}>{v.vendor_id}</td>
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
                <tr key={l.id} className={l.source === 'run' ? 'bg-neutral-50' : 'hover:bg-neutral-50'}>
                  <td className={`${td} font-medium`}>{l.invoice_number}<div className="font-mono text-[11px] font-normal text-neutral-400">{l.invoice_number_key}</div></td>
                  <td className={td}>{l.vendor_name}</td>
                  <td className={td}>{day(l.invoice_date)}</td>
                  <td className={`${td} font-mono text-xs`}>{l.po_number}</td>
                  <td className={tdr}>{inr(l.total)}</td>
                  <td className={td}>{l.status}</td>
                  <td className={td}>{l.source === 'run' ? <Badge variant="dark">approved by agent</Badge> : <Badge>history</Badge>}</td>
                </tr>
              ))} />
          )}

          {tab === 'rules' && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-neutral-500">All thresholds and rule severities live in <code className="font-mono">config/rules.yaml</code>. Edit the file, then reload; the app validates it first.</p>
                <Button variant="primary" onClick={reloadRules}><RefreshCw size={14} />Reload rules</Button>
              </div>
              {reloadMsg && <p className={`rounded-lg border px-3 py-2 text-sm ${reloadMsg.ok ? 'border-approve/30 bg-approve/10 text-approve-ink' : 'border-reject/30 bg-reject/5 text-reject-ink'}`}>{reloadMsg.text}</p>}
              <pre className="max-h-[70vh] overflow-auto rounded-xl bg-neutral-950 p-4 font-mono text-[12.5px] leading-relaxed text-neutral-100">{data.rules_yaml}</pre>
            </div>
          )}
        </>
      )}
    </div>
  )
}
