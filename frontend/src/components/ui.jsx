// Reusable visual building blocks.
import {
  CircleCheck, CircleX, TriangleAlert, Circle, CircleMinus, LoaderCircle, Info,
} from 'lucide-react'

export const DECISION_STYLE = {
  APPROVE: { label: 'Approved', short: 'Approve', chip: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
    card: 'border-emerald-300 bg-emerald-50', text: 'text-emerald-700', solid: 'bg-emerald-600' },
  HOLD: { label: 'Hold for review', short: 'Hold', chip: 'bg-amber-50 text-amber-800 ring-amber-600/25',
    card: 'border-amber-300 bg-amber-50', text: 'text-amber-700', solid: 'bg-amber-500' },
  REJECT: { label: 'Rejected', short: 'Reject', chip: 'bg-rose-50 text-rose-700 ring-rose-600/20',
    card: 'border-rose-300 bg-rose-50', text: 'text-rose-700', solid: 'bg-rose-600' },
}

export function DecisionBadge({ decision, size = 'sm' }) {
  if (!decision) return <span className="text-xs text-slate-400">running…</span>
  const s = DECISION_STYLE[decision]
  const pad = size === 'lg' ? 'px-3 py-1 text-sm' : 'px-2 py-0.5 text-xs'
  return <span className={`inline-flex items-center rounded-full font-semibold ring-1 ring-inset ${pad} ${s.chip}`}>{s.short}</span>
}

export function Chip({ children, tone = 'slate', className = '' }) {
  const tones = {
    slate: 'bg-slate-100 text-slate-700 ring-slate-500/15',
    indigo: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
    emerald: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
    amber: 'bg-amber-50 text-amber-800 ring-amber-600/25',
    rose: 'bg-rose-50 text-rose-700 ring-rose-600/20',
    sky: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  }
  return <span className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium ring-1 ring-inset ${tones[tone]} ${className}`}>{children}</span>
}

// Stage status: pending | running | passed | warning | failed | skipped
export const STATUS_STYLE = {
  pending: { icon: Circle, color: 'text-slate-300', label: 'Pending' },
  running: { icon: LoaderCircle, color: 'text-indigo-500 animate-spin', label: 'Running' },
  passed: { icon: CircleCheck, color: 'text-emerald-600', label: 'Passed' },
  warning: { icon: TriangleAlert, color: 'text-amber-500', label: 'Warning' },
  failed: { icon: CircleX, color: 'text-rose-600', label: 'Failed' },
  skipped: { icon: CircleMinus, color: 'text-slate-400', label: 'Skipped' },
}

export function StatusIcon({ status, size = 20 }) {
  const s = STATUS_STYLE[status] || STATUS_STYLE.pending
  const Icon = s.icon
  return <Icon size={size} className={s.color} aria-label={s.label} />
}

// One rule result: pass / warn (note) / fail / skipped
export function RuleRow({ r }) {
  const map = {
    pass: { icon: CircleCheck, c: 'text-emerald-600', tag: null },
    warn: { icon: Info, c: 'text-amber-500', tag: <Chip tone="amber">note</Chip> },
    fail: { icon: r.severity === 'WARN' ? TriangleAlert : CircleX,
      c: r.severity === 'REJECT' ? 'text-rose-600' : r.severity === 'HOLD' ? 'text-amber-600' : 'text-amber-500',
      tag: <Chip tone={r.severity === 'REJECT' ? 'rose' : 'amber'}>{r.severity === 'WARN' ? 'warning' : r.severity}</Chip> },
    skipped: { icon: CircleMinus, c: 'text-slate-400', tag: <Chip>skipped</Chip> },
  }[r.outcome]
  const Icon = map.icon
  return (
    <li className="flex gap-2.5 py-2">
      <Icon size={16} className={`mt-0.5 shrink-0 ${map.c}`} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-medium text-slate-800">{r.title}</span>
          {map.tag}
          <code className="text-[10px] text-slate-400">{r.rule}</code>
        </div>
        <p className="mt-0.5 text-sm text-slate-600">{r.detail}</p>
        {r.next_action && <p className="mt-1 text-xs text-slate-500"><span className="font-semibold">Next step:</span> {r.next_action}</p>}
      </div>
    </li>
  )
}

export function ConfidenceBar({ value }) {
  if (value === null || value === undefined) return <span className="text-slate-400">—</span>
  const pctv = Math.round(value * 100)
  const color = value >= 0.85 ? 'bg-emerald-500' : value >= 0.7 ? 'bg-lime-500' : value >= 0.5 ? 'bg-amber-500' : 'bg-rose-500'
  return (
    <div className="flex items-center gap-2" title={`${pctv}% confidence`}>
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-200">
        <div className={`h-full ${color}`} style={{ width: `${pctv}%` }} />
      </div>
      <span className="num w-8 text-xs text-slate-600">{pctv}%</span>
    </div>
  )
}

export function Card({ title, icon: Icon, actions, children, className = '' }) {
  return (
    <section className={`rounded-xl border border-slate-200 bg-white shadow-sm ${className}`}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800">
            {Icon && <Icon size={16} className="text-slate-500" />}{title}
          </h2>
          {actions}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}

export function KV({ rows }) {
  return (
    <dl className="grid grid-cols-[minmax(110px,max-content)_1fr] gap-x-4 gap-y-1.5 text-sm">
      {rows.filter(Boolean).map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-slate-500">{k}</dt>
          <dd className="min-w-0 break-words text-slate-800">{v ?? '—'}</dd>
        </div>
      ))}
    </dl>
  )
}

export function Table({ head, rows, className = '', fixed = false }) {
  // fixed=true: columns get the widths given in head[i].w and never overflow the card
  return (
    <div className={`overflow-x-auto rounded-lg border border-slate-200 ${className}`}>
      <table className={`${fixed ? 'w-full table-fixed' : 'min-w-full'} divide-y divide-slate-200 text-sm`}>
        <thead className="bg-slate-50">
          <tr>{head.map((h, i) => (
            <th key={i} style={h.w ? { width: h.w } : undefined}
              className={`px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-500 ${h.right ? 'text-right' : ''}`}>{h.label ?? h}</th>
          ))}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100 bg-white">{rows}</tbody>
      </table>
    </div>
  )
}

export function Spinner({ label }) {
  return <div className="flex items-center gap-2 text-sm text-slate-500"><LoaderCircle size={16} className="animate-spin" />{label}</div>
}

export function SectionTitle({ children }) {
  return <h3 className="mb-2 mt-4 text-xs font-semibold uppercase tracking-wide text-slate-500 first:mt-0">{children}</h3>
}
