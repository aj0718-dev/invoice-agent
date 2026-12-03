// Reusable visual building blocks, styled after shadcn/ui (dashboard-01 block, MIT).
import {
  CircleCheck, CircleX, CirclePause, TriangleAlert, Circle, CircleMinus, LoaderCircle, Info,
} from 'lucide-react'

// ------------------------------------------------------------- decisions --
export const DECISION_STYLE = {
  APPROVE: { label: 'Approved', short: 'Approve', icon: CircleCheck, color: '#0aac23',
    ink: 'text-approve-ink', panel: 'bg-approve text-white', ring: 'border-approve/40' },
  HOLD: { label: 'Hold for review', short: 'Hold', icon: CirclePause, color: '#fbb315',
    ink: 'text-hold-ink', panel: 'bg-hold text-neutral-950', ring: 'border-hold/50' },
  REJECT: { label: 'Rejected', short: 'Reject', icon: CircleX, color: '#dc3c3d',
    ink: 'text-reject-ink', panel: 'bg-reject text-white', ring: 'border-reject/40' },
}

// Status badge: coloured icon + neutral label (colour never carries meaning alone).
export function DecisionBadge({ decision, size = 'sm' }) {
  if (!decision) {
    return <Badge><LoaderCircle size={12} className="animate-spin text-neutral-500" />Running</Badge>
  }
  const s = DECISION_STYLE[decision]
  const Icon = s.icon
  return (
    <Badge className={size === 'lg' ? 'px-2.5 py-1 text-sm' : ''}>
      <Icon size={size === 'lg' ? 15 : 13} style={{ color: s.color }} strokeWidth={2.4} />{s.short}
    </Badge>
  )
}

// ------------------------------------------------------------ primitives --
export function Badge({ children, className = '', variant = 'outline', ...rest }) {
  const v = {
    outline: 'border-neutral-200 bg-white text-neutral-700',
    secondary: 'border-transparent bg-neutral-100 text-neutral-800',
    dark: 'border-transparent bg-neutral-900 text-white',
  }[variant]
  return (
    <span {...rest} className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-1.5 py-0.5 text-xs font-medium ${v} ${className}`}>
      {children}
    </span>
  )
}

// Small coloured tag (kept for things like "Scanned", "note", "REJECT")
export function Chip({ children, tone = 'slate', className = '' }) {
  const tones = {
    slate: 'border-neutral-200 bg-neutral-50 text-neutral-700',
    indigo: 'border-neutral-300 bg-neutral-900 text-white',
    emerald: 'border-approve/30 bg-approve/10 text-approve-ink',
    amber: 'border-hold/40 bg-hold/15 text-hold-ink',
    rose: 'border-reject/30 bg-reject/10 text-reject-ink',
    sky: 'border-sky-200 bg-sky-50 text-sky-800',
  }
  return <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-1.5 py-0.5 text-[11px] font-medium ${tones[tone]} ${className}`}>{children}</span>
}

export function Button({ children, variant = 'outline', size = 'sm', className = '', as: As = 'button', ...rest }) {
  const v = {
    primary: 'bg-neutral-900 text-white shadow-xs hover:bg-neutral-800',
    outline: 'border border-neutral-200 bg-white text-neutral-900 shadow-xs hover:bg-neutral-100',
    ghost: 'text-neutral-700 hover:bg-neutral-100 hover:text-neutral-900',
    destructive: 'border border-reject/30 bg-white text-reject-ink shadow-xs hover:bg-reject/5',
  }[variant]
  const s = { sm: 'h-8 px-3 text-sm gap-1.5', md: 'h-9 px-4 text-sm gap-2', icon: 'h-8 w-8 justify-center' }[size]
  return (
    <As {...rest} className={`inline-flex items-center rounded-md font-medium whitespace-nowrap transition-colors disabled:pointer-events-none disabled:opacity-50 ${v} ${s} ${className}`}>
      {children}
    </As>
  )
}

// Segmented tabs (shadcn Tabs look)
export function Tabs({ value, onChange, items, className = '' }) {
  return (
    <div className={`inline-flex h-9 items-center rounded-lg bg-neutral-100 p-[3px] text-neutral-500 ${className}`}>
      {items.map(([v, label, count]) => (
        <button key={v} onClick={() => onChange(v)}
          className={`inline-flex h-full items-center gap-1.5 rounded-md px-2.5 text-sm font-medium transition ${
            value === v ? 'bg-white text-neutral-950 shadow-sm' : 'hover:text-neutral-800'}`}>
          {label}
          {count !== undefined && <span className={`num rounded-full px-1.5 text-[11px] ${value === v ? 'bg-neutral-100' : 'bg-neutral-200/70'}`}>{count}</span>}
        </button>
      ))}
    </div>
  )
}

// ----------------------------------------------------------------- cards --
export function Card({ title, description, icon: Icon, actions, children, className = '', bodyClass = 'px-5 pb-5' }) {
  return (
    <section className={`rounded-xl border border-neutral-200 bg-white text-neutral-950 shadow-xs ${className}`}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 px-5 pb-4 pt-5">
          <div>
            <h2 className="flex items-center gap-2 font-semibold leading-none">{Icon && <Icon size={16} className="text-neutral-500" />}{title}</h2>
            {description && <p className="mt-1.5 text-sm text-neutral-500">{description}</p>}
          </div>
          {actions}
        </header>
      )}
      <div className={title || actions ? bodyClass : 'p-5'}>{children}</div>
    </section>
  )
}

// KPI card in the template's "section cards" style
export function KpiCard({ label, value, badge, footTitle, footText, accent }) {
  return (
    <div className="card-tint flex flex-col gap-5 rounded-xl border border-neutral-200 py-5 shadow-xs">
      <div className="flex items-start justify-between gap-2 px-5">
        <div>
          <div className="text-sm text-neutral-500">{label}</div>
          <div className={`num mt-1.5 text-2xl font-semibold tracking-tight xl:text-3xl ${accent || ''}`}>{value}</div>
        </div>
        {badge}
      </div>
      <div className="flex flex-col gap-1 px-5 text-sm">
        <div className="flex items-center gap-1.5 font-medium">{footTitle}</div>
        <div className="text-neutral-500">{footText}</div>
      </div>
    </div>
  )
}

export function PageHeader({ title, description, actions }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-neutral-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

// ---------------------------------------------------------- stage status --
// pending | running | passed | warning | failed | skipped
export const STATUS_STYLE = {
  pending: { icon: Circle, color: 'text-neutral-300', label: 'Pending' },
  running: { icon: LoaderCircle, color: 'text-neutral-900 animate-spin', label: 'Running' },
  passed: { icon: CircleCheck, color: 'text-approve', label: 'Passed' },
  warning: { icon: TriangleAlert, color: 'text-hold', label: 'Warning' },
  failed: { icon: CircleX, color: 'text-reject', label: 'Failed' },
  skipped: { icon: CircleMinus, color: 'text-neutral-400', label: 'Skipped' },
}

export function StatusIcon({ status, size = 20 }) {
  const s = STATUS_STYLE[status] || STATUS_STYLE.pending
  const Icon = s.icon
  return <Icon size={size} className={s.color} aria-label={s.label} />
}

// One rule result: pass / warn (note) / fail / skipped
export function RuleRow({ r }) {
  const map = {
    pass: { icon: CircleCheck, c: 'text-approve', tag: null },
    warn: { icon: Info, c: 'text-hold', tag: <Chip tone="amber">note</Chip> },
    fail: { icon: r.severity === 'WARN' ? TriangleAlert : CircleX,
      c: r.severity === 'REJECT' ? 'text-reject' : 'text-hold',
      tag: <Chip tone={r.severity === 'REJECT' ? 'rose' : 'amber'}>{r.severity === 'WARN' ? 'warning' : r.severity}</Chip> },
    skipped: { icon: CircleMinus, c: 'text-neutral-400', tag: <Chip>skipped</Chip> },
  }[r.outcome]
  const Icon = map.icon
  return (
    <li className="flex gap-2.5 py-2.5">
      <Icon size={16} className={`mt-0.5 shrink-0 ${map.c}`} />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-medium text-neutral-900">{r.title}</span>
          {map.tag}
          <code className="font-mono text-[10px] text-neutral-400">{r.rule}</code>
        </div>
        <p className="mt-0.5 text-sm text-neutral-600">{r.detail}</p>
        {r.next_action && <p className="mt-1 text-xs text-neutral-500"><span className="font-semibold text-neutral-700">Next step:</span> {r.next_action}</p>}
      </div>
    </li>
  )
}

export function ConfidenceBar({ value }) {
  if (value === null || value === undefined) return <span className="text-neutral-400">—</span>
  const pctv = Math.round(value * 100)
  const color = value >= 0.85 ? 'bg-neutral-900' : value >= 0.7 ? 'bg-neutral-500' : value >= 0.5 ? 'bg-hold' : 'bg-reject'
  return (
    <div className="flex items-center gap-2" title={`${pctv}% confidence`}>
      <div className="h-1.5 w-14 overflow-hidden rounded-full bg-neutral-200">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pctv}%` }} />
      </div>
      <span className="num w-8 text-xs text-neutral-600">{pctv}%</span>
    </div>
  )
}

export function KV({ rows }) {
  return (
    <dl className="grid grid-cols-[minmax(110px,max-content)_1fr] gap-x-4 gap-y-1.5 text-sm">
      {rows.filter(Boolean).map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-neutral-500">{k}</dt>
          <dd className="min-w-0 break-words text-neutral-900">{v ?? '—'}</dd>
        </div>
      ))}
    </dl>
  )
}

export function Table({ head, rows, className = '', fixed = false }) {
  // fixed=true: columns get the widths given in head[i].w and never overflow the card
  return (
    <div className={`overflow-x-auto rounded-lg border border-neutral-200 ${className}`}>
      <table className={`${fixed ? 'w-full table-fixed' : 'min-w-full'} text-sm`}>
        <thead className="bg-neutral-50">
          <tr className="border-b border-neutral-200">{head.map((h, i) => (
            <th key={i} style={h.w ? { width: h.w } : undefined}
              className={`h-10 px-3 text-left align-middle text-xs font-medium whitespace-nowrap text-neutral-600 ${h.right ? 'text-right' : ''}`}>{h.label ?? h}</th>
          ))}</tr>
        </thead>
        <tbody className="divide-y divide-neutral-100 bg-white [&_tr]:transition-colors">{rows}</tbody>
      </table>
    </div>
  )
}

export function Spinner({ label }) {
  return <div className="flex items-center gap-2 text-sm text-neutral-500"><LoaderCircle size={16} className="animate-spin" />{label}</div>
}

export function SectionTitle({ children }) {
  return <h3 className="mb-2 mt-5 text-xs font-medium uppercase tracking-wide text-neutral-500 first:mt-0">{children}</h3>
}
