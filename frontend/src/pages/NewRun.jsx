import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CirclePlay, ExternalLink, FileText, FileUp, Gavel, ScanLine, Sparkles } from 'lucide-react'
import { api, inr } from '../api'
import { Badge, Button, Card, DecisionBadge, PageHeader, Spinner, Tabs } from '../components/ui'

const STAGES = [
  ['Ingest', 'Text or scanned PDF?'], ['Extract', 'AI reads fields + confidence'],
  ['Validate', 'Does it add up?'], ['Vendor check', 'Approved supplier?'],
  ['PO match', 'Which PO, what’s left?'], ['Duplicate check', 'Booked already?'],
  ['Decision', 'Rules: approve / hold / reject'],
]

function Dropzone({ onFile, busy }) {
  const input = useRef(null)
  const [over, setOver] = useState(false)
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true) }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files?.[0]; if (f) onFile(f) }}
      onClick={() => input.current?.click()}
      className={`flex h-full min-h-56 cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed px-6 py-10 text-center transition ${
        over ? 'border-neutral-900 bg-neutral-100' : 'border-neutral-300 bg-neutral-50/60 hover:border-neutral-400 hover:bg-neutral-50'}`}>
      <input ref={input} type="file" accept="application/pdf,.pdf" className="hidden"
        onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = '' }} />
      <div className="mb-3 grid h-11 w-11 place-items-center rounded-full border border-neutral-200 bg-white shadow-xs"><FileUp size={20} /></div>
      {busy ? <Spinner label="Uploading…" /> : (
        <>
          <p className="text-sm font-medium">Drop an invoice PDF here, or click to choose</p>
          <p className="mt-1 text-xs text-neutral-500">Text or scanned PDF · up to 15 MB</p>
          <span className="mt-4 inline-flex h-8 items-center rounded-md bg-neutral-900 px-3 text-sm font-medium text-white shadow-xs">Choose file</span>
        </>
      )}
    </div>
  )
}

function SampleCard({ s, onRun, busy }) {
  const num = s.id.split('_')[0]
  return (
    <div className="card-tint flex flex-col rounded-xl border border-neutral-200 p-5 shadow-xs transition hover:border-neutral-300 hover:shadow-sm">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <Badge variant="secondary" className="font-mono">{num}</Badge>
          {s.input_type === 'scanned'
            ? <Badge><ScanLine size={12} />Scanned</Badge>
            : <Badge><FileText size={12} />Text PDF</Badge>}
        </div>
        <div className="flex items-center gap-1.5 text-xs text-neutral-500">expects <DecisionBadge decision={s.expected_decision} /></div>
      </div>
      <h3 className="font-semibold leading-snug">{s.title}</h3>
      <p className="mt-1.5 line-clamp-4 flex-1 text-sm leading-relaxed text-neutral-500" title={s.tests}>{s.tests}</p>
      <div className="mt-4 flex items-center justify-between gap-2 border-t border-neutral-100 pt-3">
        <span className="num truncate text-xs text-neutral-500">{s.vendor_on_invoice} · {inr(s.total)}</span>
        <div className="flex shrink-0 items-center gap-1">
          <Button as="a" variant="ghost" size="icon" href={`/api/samples/${s.id}/file`} target="_blank" rel="noreferrer" title="Open the PDF"><ExternalLink size={15} /></Button>
          <Button variant="primary" disabled={busy} onClick={() => onRun(s)}><CirclePlay size={14} />Run</Button>
        </div>
      </div>
    </div>
  )
}

export default function NewRun({ health }) {
  const nav = useNavigate()
  const [samples, setSamples] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [tab, setTab] = useState('all')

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

  const list = (samples || []).filter((s) => tab === 'all' || (tab === 'happy' ? s.id.startsWith('01') : !s.id.startsWith('01')))

  return (
    <div className="space-y-6">
      <PageHeader title="Process an invoice"
        description="Upload a vendor invoice and watch it go through seven checks, from reading the PDF to a decision with reasons. Every step is shown live and saved to the dashboard." />

      <div className="grid gap-4 lg:grid-cols-5">
        <Card className="lg:col-span-3" title="How it works" description="Seven stages, every one visible while it runs">
          <ol className="grid gap-2 sm:grid-cols-2">
            {STAGES.map(([name, what], i) => (
              <li key={name} className="flex items-center gap-3 rounded-lg border border-neutral-200 bg-neutral-50/60 px-3 py-2">
                <span className="num grid h-6 w-6 shrink-0 place-items-center rounded-full bg-neutral-900 text-xs font-medium text-white">{i + 1}</span>
                <div className="min-w-0 leading-tight">
                  <div className="text-sm font-medium">{name}</div>
                  <div className="truncate text-xs text-neutral-500">{what}</div>
                </div>
              </li>
            ))}
          </ol>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <div className="flex gap-2.5 rounded-lg border border-neutral-200 p-3">
              <Sparkles size={16} className="mt-0.5 shrink-0" />
              <div className="text-sm"><div className="font-medium">AI reads</div>
                <div className="text-neutral-500">Gemini extracts fields with a confidence score. Missing values are flagged, never guessed.</div></div>
            </div>
            <div className="flex gap-2.5 rounded-lg border border-neutral-200 p-3">
              <Gavel size={16} className="mt-0.5 shrink-0" />
              <div className="text-sm"><div className="font-medium">Rules decide</div>
                <div className="text-neutral-500">Approve, hold or reject comes from fixed rules in one config file. Same input, same answer.</div></div>
            </div>
          </div>
        </Card>
        <Card className="lg:col-span-2" title="Upload an invoice" description="Your own PDF, read exactly like the samples" bodyClass="px-5 pb-5 h-[calc(100%-4.75rem)]">
          <Dropzone onFile={upload} busy={busy} />
        </Card>
      </div>

      {health && !health.ai?.available && (
        <p className="rounded-lg border border-hold/40 bg-hold/10 px-3 py-2 text-sm text-hold-ink">
          AI reader is not configured: text PDFs use the offline pattern reader, and scanned PDFs will be held.
        </p>
      )}
      {error && <p className="rounded-lg border border-reject/30 bg-reject/5 px-3 py-2 text-sm text-reject-ink">{error}</p>}

      <section className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="font-semibold">Sample invoices</h2>
            <p className="text-sm text-neutral-500">Prepared test cases: a happy path and the edge cases, each with the decision it should get.</p>
          </div>
          <Tabs value={tab} onChange={setTab} items={[['all', 'All', samples?.length ?? 0], ['happy', 'Happy path', 1], ['edge', 'Edge cases', samples ? samples.length - 1 : 0]]} />
        </div>
        {!samples ? <Spinner label="Loading samples…" /> : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {list.map((s) => <SampleCard key={s.id} s={s} onRun={runSample} busy={busy} />)}
          </div>
        )}
      </section>
    </div>
  )
}
