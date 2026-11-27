import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CirclePlay, ExternalLink, FileText, FileUp, Gavel, ScanLine, Sparkles } from 'lucide-react'
import { api, inr } from '../api'
import { Chip, DecisionBadge, Spinner } from '../components/ui'

function Dropzone({ onFile, busy }) {
  const input = useRef(null)
  const [over, setOver] = useState(false)
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true) }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files?.[0]; if (f) onFile(f) }}
      onClick={() => input.current?.click()}
      className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition ${
        over ? 'border-indigo-400 bg-indigo-50' : 'border-slate-300 bg-white hover:border-indigo-300 hover:bg-slate-50'}`}>
      <input ref={input} type="file" accept="application/pdf,.pdf" className="hidden"
        onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = '' }} />
      <div className="mb-3 grid h-12 w-12 place-items-center rounded-full bg-indigo-50 text-indigo-600"><FileUp size={22} /></div>
      {busy ? <Spinner label="Uploading…" /> : (
        <>
          <p className="text-sm font-semibold text-slate-800">Drop an invoice PDF here, or click to choose</p>
          <p className="mt-1 text-xs text-slate-500">Text or scanned PDF · up to 15 MB</p>
        </>
      )}
    </div>
  )
}

function SampleCard({ s, onRun, busy }) {
  const num = s.id.split('_')[0]
  return (
    <div className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-sm transition hover:border-indigo-200 hover:shadow">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="grid h-7 min-w-7 place-items-center rounded-md bg-slate-100 px-1 text-xs font-bold text-slate-600">{num}</span>
          {s.input_type === 'scanned'
            ? <Chip tone="sky"><ScanLine size={11} />Scanned</Chip>
            : <Chip><FileText size={11} />Text PDF</Chip>}
        </div>
        <div className="flex items-center gap-1 text-[11px] text-slate-500">expects <DecisionBadge decision={s.expected_decision} /></div>
      </div>
      <h3 className="text-sm font-semibold leading-snug text-slate-900">{s.title}</h3>
      <p className="mt-1.5 line-clamp-4 flex-1 text-xs leading-relaxed text-slate-600" title={s.tests}>{s.tests}</p>
      <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3">
        <span className="num text-xs text-slate-500">{s.vendor_on_invoice.length > 26 ? s.vendor_on_invoice.slice(0, 25) + '…' : s.vendor_on_invoice} · {inr(s.total)}</span>
        <div className="flex items-center gap-1">
          <a href={`/api/samples/${s.id}/file`} target="_blank" rel="noreferrer"
            className="rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700" title="Open the PDF">
            <ExternalLink size={15} />
          </a>
          <button disabled={busy} onClick={() => onRun(s)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50">
            <CirclePlay size={14} />Run
          </button>
        </div>
      </div>
    </div>
  )
}

const STAGES = ['Ingest', 'Extract', 'Validate', 'Vendor check', 'PO match', 'Duplicate check', 'Decision']

export default function NewRun({ health }) {
  const nav = useNavigate()
  const [samples, setSamples] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => { api('/api/samples').then(setSamples).catch((e) => setError(e.message)) }, [])

  async function start(promise) {
    setBusy(true); setError(null)
    try { const { run_id } = await promise; nav(`/runs/${run_id}`) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const upload = (file) => {
    const fd = new FormData(); fd.append('file', file)
    start(api('/api/runs', { method: 'POST', body: fd }))
  }
  const runSample = (s) => start(api(`/api/runs/sample/${s.id}`, { method: 'POST' }))

  const happy = samples?.filter((s) => s.id.startsWith('01')) ?? []
  const edges = samples?.filter((s) => !s.id.startsWith('01')) ?? []

  return (
    <div className="space-y-8">
      <section className="grid gap-6 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Process an invoice</h1>
          <p className="mt-1 max-w-xl text-sm text-slate-600">
            Upload a vendor invoice and watch it go through seven checks, from reading the PDF to a final decision
            with reasons. Every step is shown live and saved to the dashboard.
          </p>
          <div className="mt-4 flex flex-wrap gap-1.5">
            {STAGES.map((s, i) => (
              <span key={s} className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-600">
                <span className="font-semibold text-indigo-600">{i + 1}</span>{s}
              </span>
            ))}
          </div>
          <div className="mt-4 grid max-w-xl grid-cols-2 gap-3 text-xs">
            <div className="flex gap-2 rounded-lg border border-slate-200 bg-white p-3">
              <Sparkles size={16} className="mt-0.5 shrink-0 text-indigo-500" />
              <div><div className="font-semibold text-slate-800">AI reads</div>
                <div className="text-slate-500">Extracts fields with confidence scores. Missing values are flagged, never guessed.</div></div>
            </div>
            <div className="flex gap-2 rounded-lg border border-slate-200 bg-white p-3">
              <Gavel size={16} className="mt-0.5 shrink-0 text-indigo-500" />
              <div><div className="font-semibold text-slate-800">Rules decide</div>
                <div className="text-slate-500">Approve / hold / reject come from fixed rules in one config file. Same input, same answer.</div></div>
            </div>
          </div>
          {health && !health.ai?.available && (
            <p className="mt-3 max-w-xl rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-amber-600/20">
              AI reader is not configured: text PDFs use the offline pattern reader, and scanned PDFs will be held.
            </p>
          )}
        </div>
        <Dropzone onFile={upload} busy={busy} />
      </section>

      {error && <p className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</p>}

      {!samples ? <Spinner label="Loading samples…" /> : (
        <>
          <section>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">Happy path</h2>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {happy.map((s) => <SampleCard key={s.id} s={s} onRun={runSample} busy={busy} />)}
            </div>
          </section>
          <section>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-500">Edge cases</h2>
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {edges.map((s) => <SampleCard key={s.id} s={s} onRun={runSample} busy={busy} />)}
            </div>
          </section>
        </>
      )}
    </div>
  )
}
