// The expandable detail panel for each pipeline stage.
import { Check, X } from 'lucide-react'
import { day, inr, pct } from '../api'
import { Chip, ConfidenceBar, KV, SectionTitle, Table } from './ui'

const td = 'px-3 py-2 align-top'
const tdr = 'px-3 py-2 text-right align-top num'

function IngestDetails({ d }) {
  return (
    <KV rows={[
      ['File', d.file_name],
      ['Size', d.size_kb !== undefined ? `${d.size_kb} KB` : d.size_mb !== undefined ? `${d.size_mb} MB` : null],
      d.page_count !== undefined && ['Pages', d.page_count],
      d.input_type && ['Type', d.input_type === 'scanned'
        ? <Chip tone="sky">Scanned image: needs AI vision</Chip> : <Chip tone="emerald">Text PDF: selectable text</Chip>],
      d.readable_chars_per_page && ['Readable characters', `${d.readable_chars_per_page.join(', ')} per page (below ${d.scan_threshold_chars} = scanned)`],
      d.fingerprint_sha256 && ['Fingerprint (SHA-256)', <code className="text-xs text-neutral-500">{d.fingerprint_sha256.slice(0, 24)}…</code>],
      d.problem && ['Problem', <span className="text-reject-ink">{d.problem}</span>],
    ]} />
  )
}

function fmtField(name, f) {
  const v = f.value
  if (v === null || v === undefined) return null
  if (['subtotal', 'cgst', 'sgst', 'igst', 'tax_total', 'total'].includes(name)) return <span className="num">{inr(v)}</span>
  if (name === 'invoice_date') return day(v)
  if (typeof v === 'boolean') return v ? 'Yes' : 'No'
  return String(v)
}

const REQUIRED = ['vendor_name', 'invoice_number', 'invoice_date', 'total']

function ExtractDetails({ d }) {
  if (!d.fields) return <p className="text-sm text-neutral-500">{d.error || 'No data extracted.'}</p>
  const methodChip = { ai_text: <Chip tone="indigo">AI · text</Chip>, ai_vision: <Chip tone="indigo">AI · vision</Chip>,
    offline_rules: <Chip tone="amber">Offline reader (no AI)</Chip> }[d.method]
  const scanned = d.method === 'ai_vision'
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-neutral-500">
        {methodChip}
        {d.meta?.model && <span>model <code>{d.meta.model}</code></span>}
        {d.meta?.seconds && <span>· {d.meta.seconds}s</span>}
        {d.meta?.attempts > 1 && <span>· {d.meta.attempts} attempts</span>}
        {d.meta?.input_tokens && <span>· {d.meta.input_tokens} in / {d.meta.output_tokens} out tokens</span>}
      </div>
      <Table fixed
        head={[{ label: 'Field', w: '22%' }, { label: 'Value', w: '30%' }, { label: 'Confidence', w: '18%' },
          { label: scanned ? 'In PDF text?' : 'Found in PDF?', w: '12%' }, { label: 'Read from', w: '18%' }]}
        rows={Object.entries(d.fields).map(([name, f]) => {
          const val = fmtField(name, f)
          return (
            <tr key={name} className={f.flags?.length ? 'bg-hold/10' : ''}>
              <td className={`${td} font-medium text-neutral-700`}>{f.label}</td>
              <td className={`${td} break-words`}>
                {val ?? <span className={REQUIRED.includes(name) ? 'font-medium text-reject' : 'text-neutral-400'}>— not on invoice</span>}
                {f.flags?.map((fl) => <div key={fl} className="text-[11px] text-hold-ink">⚠ {fl}</div>)}
              </td>
              <td className={td}>{f.value !== null && f.value !== undefined ? <ConfidenceBar value={f.confidence} /> : <span className="text-neutral-300">—</span>}</td>
              <td className={td}>
                {f.grounded === true ? <Check size={15} className="text-approve" />
                  : f.grounded === false ? <X size={15} className="text-reject" />
                    : <span className="text-xs text-neutral-400">{f.derived ? 'calculated' : scanned && f.value != null ? 'n/a (scan)' : '—'}</span>}
              </td>
              <td className={`${td} truncate text-xs text-neutral-500`} title={f.source || ''}>{f.source || ''}</td>
            </tr>
          )
        })} />
      <SectionTitle>Line items ({d.line_items?.length || 0})</SectionTitle>
      {d.line_items?.length ? (
        <Table head={['#', 'Description', { label: 'Qty', right: true }, { label: 'Unit price', right: true }, { label: 'Amount', right: true }, 'Conf.']}
          rows={d.line_items.map((it, i) => (
            <tr key={i}>
              <td className={td}>{i + 1}</td>
              <td className={td}>{it.description}{it.grounded === false && <div className="text-[11px] text-hold-ink">⚠ amount not found in PDF text</div>}</td>
              <td className={tdr}>{it.quantity ?? '—'}</td>
              <td className={tdr}>{inr(it.unit_price)}</td>
              <td className={tdr}>{inr(it.amount)}</td>
              <td className={td}><ConfidenceBar value={it.confidence} /></td>
            </tr>
          ))} />
      ) : <p className="text-sm text-neutral-500">No itemised lines.</p>}
      {d.notes?.length > 0 && (
        <>
          <SectionTitle>Reader notes</SectionTitle>
          <ul className="list-disc space-y-0.5 pl-5 text-sm text-neutral-600">{d.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
        </>
      )}
    </div>
  )
}

function ValidateDetails({ d }) {
  const c = d.calculations || {}
  const rows = [
    c.sum_of_lines !== undefined && ['Sum of line amounts', inr(c.sum_of_lines)],
    c.expected_total !== undefined && ['Subtotal + GST', inr(c.expected_total)],
    c.total_difference !== undefined && ['Difference vs. total', inr(c.total_difference)],
    c.effective_gst_rate_pct !== undefined && ['Effective GST rate', `${c.effective_gst_rate_pct}%`],
    c.invoice_age_days !== undefined && ['Invoice age', `${c.invoice_age_days} days`],
  ].filter(Boolean)
  return rows.length ? <><SectionTitle>Calculations</SectionTitle><KV rows={rows} /></> : null
}

function VendorDetails({ d }) {
  const m = d.matched_vendor
  return (
    <div className="space-y-3">
      <KV rows={[
        ['On the invoice', d.invoice_vendor_name],
        ['Cleaned up as', <code className="text-xs">{d.normalised_name}</code>],
        ['Invoice GSTIN', d.invoice_gstin],
        m && ['Matched vendor', <span><b>{m.legal_name}</b> <span className="text-neutral-500">({m.vendor_id}, {m.category})</span></span>],
        m && ['GSTIN on file', m.gstin],
        m && ['Status', <Chip tone={m.status === 'active' ? 'emerald' : 'rose'}>{m.status}</Chip>],
        m && ['Matched by', m.match_method === 'gstin' ? 'exact GSTIN' : `name similarity ${m.match_score}/100`],
      ]} />
      {d.top_candidates && (
        <>
          <SectionTitle>Closest vendors on file (auto-match ≥ {d.thresholds?.auto_match}, probable ≥ {d.thresholds?.probable_match})</SectionTitle>
          <Table head={['Vendor', 'GSTIN', 'Status', 'Name similarity']}
            rows={d.top_candidates.map((v) => (
              <tr key={v.vendor_id}>
                <td className={td}>{v.legal_name}</td>
                <td className={`${td} text-xs ${d.invoice_gstin && v.gstin === d.invoice_gstin ? 'font-semibold text-approve-ink' : 'text-neutral-500'}`}>{v.gstin}</td>
                <td className={td}>{v.status}</td>
                <td className={td}><ConfidenceBar value={v.score / 100} /></td>
              </tr>
            ))} />
        </>
      )}
    </div>
  )
}

function BalanceBar({ b }) {
  if (!b || !b.po_total) return null
  const total = b.po_total
  const scale = Math.max(total, b.already_invoiced + (b.this_invoice || 0))
  const w = (x) => `${Math.max(0, (x / scale) * 100)}%`
  const within = Math.min(b.this_invoice || 0, Math.max(b.remaining_before, 0))
  const over = Math.max(0, (b.this_invoice || 0) - Math.max(b.remaining_before, 0))
  return (
    <div className="my-2">
      <div className="relative flex h-5 overflow-hidden rounded-md bg-neutral-100 ring-1 ring-neutral-200">
        <div className="bg-neutral-400" style={{ width: w(b.already_invoiced) }} title="Already invoiced" />
        <div className="bg-neutral-900" style={{ width: w(within) }} title="This invoice" />
        <div className="bg-reject" style={{ width: w(over) }} title="Over the PO" />
        <div className="absolute inset-y-0 border-r-2 border-neutral-900" style={{ left: w(total) }} title="PO value" />
      </div>
      <div className="mt-1 flex flex-wrap gap-3 text-[11px] text-neutral-500">
        <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-neutral-400" />already invoiced</span>
        <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-neutral-900" />this invoice</span>
        {over > 0 && <span className="flex items-center gap-1"><i className="h-2 w-2 rounded-sm bg-reject" />over the PO</span>}
        <span className="flex items-center gap-1"><i className="h-3 w-0.5 bg-neutral-900" />PO value</span>
      </div>
    </div>
  )
}

function PoDetails({ d }) {
  const inf = d.inference
  const b = d.balance
  return (
    <div className="space-y-3">
      <KV rows={[
        ['PO on invoice', d.po_number_on_invoice || <span className="text-neutral-400">— none (will try to infer)</span>],
        d.po && ['Matched PO', <span><b>{d.po.po_number}</b>: {d.po.description} <span className="text-neutral-500">({d.po.department}, raised {day(d.po.po_date)})</span></span>],
        d.po && ['PO status', <Chip tone={d.po.status === 'open' ? 'emerald' : 'rose'}>{d.po.status}</Chip>],
      ]} />
      {inf && (
        <>
          <SectionTitle>PO inference: confidence {pct(inf.confidence)} (needs {pct(d.inference_min_confidence)})</SectionTitle>
          <p className="mb-2 text-xs text-neutral-500">Score = 50% amount fit + 40% item fit + 10% date fit. Confidence is reduced when the runner-up scores close to the best.</p>
          {inf.candidates.length ? (
            <Table head={['PO', 'Description', { label: 'Remaining', right: true }, 'Amount fit', 'Item fit', 'Date', { label: 'Score', right: true }]}
              rows={inf.candidates.map((c, i) => (
                <tr key={c.po_number} className={i === 0 ? 'bg-neutral-50' : ''}>
                  <td className={`${td} font-medium`}>{c.po_number}</td>
                  <td className={`${td} text-xs`}>{c.description}</td>
                  <td className={tdr}>{inr(c.remaining)}</td>
                  <td className={td}><ConfidenceBar value={c.amount_fit} /></td>
                  <td className={td}><ConfidenceBar value={c.item_fit} /></td>
                  <td className={td}>{c.date_fit === 1 ? '✓' : c.date_fit === 0 ? '✗' : '?'}</td>
                  <td className={tdr}><b>{c.score.toFixed(2)}</b></td>
                </tr>
              ))} />
          ) : <p className="text-sm text-neutral-500">This vendor has no open POs with a balance left.</p>}
        </>
      )}
      {b && (
        <>
          <SectionTitle>Balance check (split billing)</SectionTitle>
          <BalanceBar b={b} />
          <KV rows={[
            ['PO value', <span className="num">{inr(b.po_total)}</span>],
            ['Already invoiced', <span className="num">{inr(b.already_invoiced)}{b.previous_invoices?.length > 0 &&
              <span className="text-neutral-500"> ({b.previous_invoices.map((p) => `${p.invoice_number} ${inr(p.total)}`).join('; ')})</span>}</span>],
            ['Remaining before', <span className="num font-semibold">{inr(b.remaining_before)}</span>],
            ['This invoice', <span className="num">{inr(b.this_invoice)}</span>],
            b.over_by !== undefined && ['Over / (under)', <span className={`num font-semibold ${b.over_by > 1 ? 'text-reject-ink' : 'text-approve-ink'}`}>
              {b.over_by > 0 ? '+' : ''}{inr(b.over_by)}{b.over_pct !== null && b.over_pct !== undefined && b.over_by > 0 ? ` (${b.over_pct}%)` : ''}</span>],
            b.tolerance_inr !== undefined && ['Tolerance allowed', <span className="num">{inr(b.tolerance_inr)}</span>],
          ]} />
        </>
      )}
      {d.po_lines?.length > 0 && (
        <>
          <SectionTitle>PO lines</SectionTitle>
          <Table head={['#', 'Description', { label: 'Qty', right: true }, { label: 'Unit price', right: true }, { label: 'Amount (pre-GST)', right: true }]}
            rows={d.po_lines.map((l) => (
              <tr key={l.line_no}><td className={td}>{l.line_no}</td><td className={td}>{l.description}</td>
                <td className={tdr}>{l.quantity} {l.unit}</td><td className={tdr}>{inr(l.unit_price)}</td><td className={tdr}>{inr(l.amount)}</td></tr>
            ))} />
        </>
      )}
    </div>
  )
}

function DuplicateDetails({ d }) {
  return (
    <div className="space-y-3">
      <KV rows={[
        d.normalised_invoice_number !== undefined && ['Invoice no. normalised to', <code className="text-xs">{d.normalised_invoice_number || '—'}</code>],
        d.ledger_size !== undefined && ['Invoices in ledger', d.ledger_size],
        d.vendor_invoices_in_ledger !== undefined && ['From this vendor', d.vendor_invoices_in_ledger],
      ]} />
      {d.matches?.length > 0 && (
        <Table head={['Booked invoice', 'Normalised', 'Date', { label: 'Total', right: true }, 'Match']}
          rows={d.matches.map((m, i) => (
            <tr key={i} className="bg-reject/5">
              <td className={`${td} font-medium`}>{m.invoice_number}</td>
              <td className={td}><code className="text-xs">{m.invoice_number_key}</code></td>
              <td className={td}>{day(m.invoice_date)}</td>
              <td className={tdr}>{inr(m.total)}</td>
              <td className={td}><Chip tone="rose">{m.match}</Chip></td>
            </tr>
          ))} />
      )}
    </div>
  )
}

export default function StageDetails({ stageKey, details }) {
  if (!details) return null
  if (details.traceback) return <pre className="overflow-x-auto rounded bg-neutral-950 p-3 text-xs text-neutral-100">{details.traceback}</pre>
  switch (stageKey) {
    case 'ingest': return <IngestDetails d={details} />
    case 'extract': return <ExtractDetails d={details} />
    case 'validate': return <ValidateDetails d={details} />
    case 'vendor': return <VendorDetails d={details} />
    case 'po_match': return <PoDetails d={details} />
    case 'duplicates': return <DuplicateDetails d={details} />
    default: return null
  }
}
