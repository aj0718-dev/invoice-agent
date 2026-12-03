import { useEffect, useReducer, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft, Bot, ChevronDown, CircleCheck, ClipboardList, Clock, ExternalLink, FileText,
  Gavel, Info, LoaderCircle, ScanLine, Trash2,
} from 'lucide-react'
import { api, ms, when } from '../api'
import { Badge, Button, DECISION_STYLE, RuleRow, Spinner, StatusIcon } from '../components/ui'
import StageDetails from '../components/StageDetails'

const DEFAULT_STAGES = [
  ['ingest', 'Ingest', 'Receive the PDF; text or scanned?'],
  ['extract', 'Extract', 'Read the fields, with confidence scores'],
  ['validate', 'Validate', 'Does the invoice add up on its own?'],
  ['vendor', 'Vendor check', 'Is the seller an approved vendor?'],
  ['po_match', 'PO match', 'Which PO, and how much is left on it?'],
  ['duplicates', 'Duplicate check', 'Have we booked this already?'],
  ['decision', 'Decision', 'Rules decide: approve, hold or reject'],
].map(([key, label, description]) => ({ key, label, description, status: 'pending', logs: [] }))

// Turn the stream of events into the current state of every stage.
function reducer(state, ev) {
  if (ev.reset) return { stages: DEFAULT_STAGES.map((s) => ({ ...s, logs: [] })), decision: null, done: false, error: null, processingMs: null }
  const stages = state.stages.map((s) => ({ ...s }))
  const st = stages.find((s) => s.key === ev.stage)
  const p = ev.payload || {}
  switch (ev.type) {
    case 'stage_started': if (st) { st.status = 'running'; st.startedAt = Date.now() } break
    case 'log': if (st) st.logs = [...st.logs, p.message]; break
    case 'stage_completed': if (st) Object.assign(st, { status: p.status, summary: p.summary, details: p.details, rules: p.rules, duration: p.duration_ms }); break
    case 'run_completed': return { ...state, stages, decision: p.decision, processingMs: p.processing_ms, done: true }
    case 'explanation': return state.decision ? { ...state, decision: { ...state.decision, explanation: p.explanation,
      explanation_source: p.source, explanation_pending: false, explanation_error: p.error } } : state
    case 'run_failed': return { ...state, stages, error: p.error, done: true }
    default: break
  }
  return { ...state, stages }
}

function DecisionCard({ d, processingMs }) {
  const s = DECISION_STYLE[d.decision]
  const Icon = s.icon
  const sub = d.decision === 'HOLD' ? 'text-neutral-950/70' : 'text-white/85'
  return (
    <section className={`fade-in overflow-hidden rounded-xl border bg-white shadow-xs ${s.ring}`}>
      <div className="grid md:grid-cols-[240px_1fr]">
        <div className={`flex flex-col justify-center gap-1.5 px-6 py-6 ${s.panel}`}>
          <Icon size={32} strokeWidth={2.2} />
          <div className="text-2xl font-semibold tracking-tight">{d.decision === 'HOLD' ? 'HOLD FOR REVIEW' : d.decision}</div>
          <div className={`num text-xs ${sub}`}>{d.counts?.pass} checks passed · {d.notes?.length || 0} note{d.notes?.length === 1 ? '' : 's'} · {d.blocking?.length || 0} blocking</div>
          {processingMs !== null && <div className={`num text-xs ${sub}`}>processed in {ms(processingMs)}</div>}
        </div>
        <div className="space-y-4 px-6 py-5">
          <div>
            <h2 className="text-lg font-semibold tracking-tight">{d.headline}</h2>
            <p key={d.explanation_source} className="fade-in mt-1.5 text-sm leading-relaxed text-neutral-600">{d.explanation}</p>
            <p className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-neutral-400">
              <Gavel size={12} /> Decided by the {d.decided_by}.
              {d.explanation_pending ? <span className="inline-flex items-center gap-1 text-neutral-600"><LoaderCircle size={12} className="animate-spin" />Gemini is rewording this explanation (the decision won't change)…</span>
                : d.explanation_source === 'ai' ? <><Bot size={12} className="ml-1" /> Wording by AI from the rule results.</>
                  : <> Explanation from template{d.explanation_error ? ' (AI wording unavailable)' : ''}.</>}
            </p>
          </div>
          {d.blocking?.length > 0 && (
            <div>
              <h3 className="text-xs font-medium uppercase tracking-wide text-neutral-500">Why</h3>
              <ul className="divide-y divide-neutral-100">{d.blocking.map((r) => <RuleRow key={r.rule} r={{ ...r, next_action: null }} />)}</ul>
            </div>
          )}
          {d.next_actions?.length > 0 && (
            <div className="rounded-lg border border-neutral-200 bg-neutral-50 p-3">
              <h3 className="mb-1.5 flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-neutral-500"><ClipboardList size={13} />Next steps for a person</h3>
              <ol className="list-decimal space-y-1 pl-5 text-sm text-neutral-800">{d.next_actions.map((a, i) => <li key={i}>{a}</li>)}</ol>
            </div>
          )}
          {d.decision === 'APPROVE' && d.notes?.length > 0 && (
            <div>
              <h3 className="text-xs font-medium uppercase tracking-wide text-neutral-500">Notes (did not block approval)</h3>
              <ul className="divide-y divide-neutral-100">{d.notes.map((r) => <RuleRow key={r.rule} r={r} />)}</ul>
            </div>
          )}
          {d.posted_to_ledger && (
            <p className="flex items-center gap-1.5 text-xs text-neutral-500"><CircleCheck size={13} className="text-approve" />Posted to the invoice ledger{d.po_after?.summary ? `: ${d.po_after.summary}.` : '.'}</p>
          )}
        </div>
      </div>
    </section>
  )
}

// Seven-segment progress bar: one segment per stage, coloured by its result.
function StageProgress({ stages }) {
  const color = { passed: 'bg-approve', warning: 'bg-hold', failed: 'bg-reject', skipped: 'bg-neutral-300', running: 'bg-neutral-900 animate-pulse', pending: 'bg-neutral-200' }
  return (
    <div className="flex gap-1" aria-hidden>
      {stages.map((s) => <div key={s.key} title={`${s.label}: ${s.status}`} className={`h-1.5 flex-1 rounded-full transition-colors ${color[s.status]}`} />)}
    </div>
  )
}

// Live "12.4 s" counter while a stage runs (the AI call can take a while).
function Elapsed({ since }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 200); return () => clearInterval(t) }, [])
  return <span className="num shrink-0 pt-0.5 text-xs font-medium text-neutral-900">{((now - since) / 1000).toFixed(1)} s</span>
}

function StageCard({ s, index, last, open, onToggle }) {
  const active = s.status === 'running'
  const logs = s.logs || []
  return (
    <li className="relative pl-10">
      {!last && <span className="absolute left-[13px] top-9 h-[calc(100%-20px)] w-px bg-neutral-200" />}
      <span className="absolute left-0 top-3 grid h-7 w-7 place-items-center rounded-full bg-white ring-1 ring-neutral-200">
        <StatusIcon status={s.status} size={18} />
      </span>
      <div className={`mb-3 rounded-xl border bg-white transition ${active ? 'border-neutral-900 shadow-md' : 'border-neutral-200 shadow-xs'}`}>
        <button onClick={onToggle} disabled={s.status === 'pending'}
          className="flex w-full items-start gap-3 px-4 py-3 text-left disabled:cursor-default">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-baseline gap-x-2">
              <span className={`text-sm font-semibold ${s.status === 'pending' ? 'text-neutral-400' : 'text-neutral-950'}`}>{index + 1} · {s.label}</span>
              <span className="text-xs text-neutral-400">{s.description}</span>
            </div>
            <p className={`mt-0.5 text-sm ${s.status === 'failed' ? 'text-reject-ink' : s.status === 'warning' ? 'text-hold-ink' : 'text-neutral-600'}`}>
              {s.summary || (active ? (logs[logs.length - 1] || 'Working…') : s.status === 'pending' ? 'Waiting' : '')}
            </p>
          </div>
          {active && s.startedAt && <Elapsed since={s.startedAt} />}
          {s.duration !== undefined && <span className="num shrink-0 pt-0.5 text-xs text-neutral-400">{ms(s.duration)}</span>}
          {s.status !== 'pending' && <ChevronDown size={16} className={`mt-0.5 shrink-0 text-neutral-400 transition ${open ? 'rotate-180' : ''}`} />}
        </button>
        {open && s.status !== 'pending' && (
          <div className="fade-in space-y-3 border-t border-neutral-100 px-4 py-3">
            {logs.length > 0 && (
              <div className="rounded-lg bg-neutral-950 px-3 py-2 font-mono text-[11.5px] leading-relaxed text-neutral-200">
                {logs.map((l, i) => <div key={i}><span className="text-neutral-500">›</span> {l}</div>)}
                {active && <div className="animate-pulse text-neutral-500">…</div>}
              </div>
            )}
            {s.rules?.length > 0 && <ul className="divide-y divide-neutral-100">{s.rules.map((r) => <RuleRow key={r.rule} r={r} />)}</ul>}
            {s.key !== 'decision' ? <StageDetails stageKey={s.key} details={s.details} />
              : <p className="text-sm text-neutral-500">The rules engine combined the results of all {index} stages above. See the decision card at the top for the outcome, reasons and next steps.</p>}
          </div>
        )}
      </div>
    </li>
  )
}

export default function RunView() {
  const { runId } = useParams()
  const navigate = useNavigate()
  const [state, dispatch] = useReducer(reducer, null, () => reducer(null, { reset: true }))
  const [run, setRun] = useState(null)
  const [openKeys, setOpenKeys] = useState({})
  const touched = useRef({})

  // Live updates: Server-Sent Events. For finished runs the server replays every event instantly.
  useEffect(() => {
    dispatch({ reset: true }); setOpenKeys({}); touched.current = {}
    api(`/api/runs/${runId}`).then(setRun).catch(() => {})
    const es = new EventSource(`/api/runs/${runId}/events`)
    es.onmessage = (m) => {
      const ev = JSON.parse(m.data)
      dispatch(ev)
      if (ev.type === 'stage_completed' && ev.stage === 'ingest') api(`/api/runs/${runId}`).then(setRun).catch(() => {})
      if (ev.type === 'stage_started' && !touched.current[ev.stage]) setOpenKeys((o) => ({ ...o, [ev.stage]: true }))
      if (ev.type === 'stage_completed' && !touched.current[ev.stage]) {
        const keep = ev.stage !== 'decision' && (['failed', 'warning'].includes(ev.payload.status) || ev.stage === 'extract')
        setOpenKeys((o) => ({ ...o, [ev.stage]: keep }))
      }
      if (ev.type === 'run_completed' || ev.type === 'run_failed') api(`/api/runs/${runId}`).then(setRun).catch(() => {})
    }
    es.addEventListener('end', () => es.close())
    return () => es.close()
  }, [runId])

  const toggle = (k) => { touched.current[k] = true; setOpenKeys((o) => ({ ...o, [k]: !o[k] })) }
  const deleteRun = async () => {
    const approved = state.decision?.decision === 'APPROVE'
    if (!window.confirm(`Delete this run and its uploaded PDF from the server?${approved ? '\n\nIt was approved, so its ledger posting is removed too (the PO balance goes back).' : ''}`)) return
    await api(`/api/runs/${runId}`, { method: 'DELETE' })
    navigate('/dashboard')
  }
  const current = state.stages.find((s) => s.status === 'running')
  const doneCount = state.stages.filter((s) => !['pending', 'running'].includes(s.status)).length
  const extract = state.stages.find((s) => s.key === 'extract')?.details
  const inputType = run?.input_type || state.stages[0].details?.input_type

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <Link to="/" className="mb-1.5 inline-flex items-center gap-1 text-xs text-neutral-500 hover:text-neutral-900"><ArrowLeft size={13} />New run</Link>
          <h1 className="flex items-center gap-2 truncate text-xl font-semibold tracking-tight">
            <FileText size={19} className="shrink-0 text-neutral-400" />{run?.file_name || 'Loading…'}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-neutral-500">
            <Badge variant="secondary" className="font-mono">{runId}</Badge>
            {run?.created_at && <Badge><Clock size={12} />{when(run.created_at)}</Badge>}
            {inputType && (inputType === 'scanned' ? <Badge><ScanLine size={12} />Scanned</Badge> : <Badge><FileText size={12} />Text PDF</Badge>)}
            {extract?.method && <Badge variant={extract.method === 'offline_rules' ? 'outline' : 'dark'}>{extract.method === 'offline_rules' ? <Info size={12} /> : <Bot size={12} />}{extract.method_label}</Badge>}
          </div>
        </div>
        {run && (
          <div className="flex items-center gap-2">
            <Button as="a" href={`/api/runs/${runId}/file`} target="_blank" rel="noreferrer"><ExternalLink size={14} />Open original PDF</Button>
            {state.done && <Button variant="destructive" onClick={deleteRun} title="Delete this run, its uploaded PDF and previews"><Trash2 size={14} />Delete run</Button>}
          </div>
        )}
      </div>

      <StageProgress stages={state.stages} />

      {state.decision ? <DecisionCard d={state.decision} processingMs={state.processingMs} /> : (
        <div className="rounded-xl border border-neutral-200 bg-neutral-50 px-5 py-4">
          {state.error ? <p className="text-sm text-reject-ink">Processing error: {state.error}</p>
            : <Spinner label={current ? `Running stage ${state.stages.indexOf(current) + 1} of 7: ${current.label}…`
              : doneCount ? `Processing… ${doneCount} of 7 stages done` : 'Starting…'} />}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <ol className="lg:col-span-7">
          {state.stages.map((s, i) => (
            <StageCard key={s.key} s={s} index={i} last={i === state.stages.length - 1}
              open={!!openKeys[s.key]} onToggle={() => toggle(s.key)} />
          ))}
        </ol>
        <aside className="lg:col-span-5">
          <div className="sticky top-16 rounded-xl border border-neutral-200 bg-white p-3 shadow-xs">
            <div className="mb-2 flex items-center justify-between px-1">
              <h2 className="text-sm font-semibold">Original document</h2>
              {run?.page_count && <span className="text-xs text-neutral-400">{run.page_count} page(s)</span>}
            </div>
            <div className="max-h-[calc(100vh-9rem)] space-y-3 overflow-y-auto rounded-lg bg-neutral-100 p-2">
              {run?.previews?.length ? run.previews.map((src) => (
                <img key={src} src={src} alt="Invoice page" className="w-full rounded-md border border-neutral-200 bg-white shadow-xs" />
              )) : <div className="grid h-64 place-items-center text-sm text-neutral-400">Preview appears after ingest</div>}
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}
