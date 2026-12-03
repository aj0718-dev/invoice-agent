// "Invoices processed" chart: stacked bars of decisions per time bucket.
// Follows the dataviz guide: fixed status colours (always with legend labels),
// thin bars with 4px rounded tops, 2px gaps between stacked segments, hairline
// grid, one y-axis, hover tooltip per bar. The bucket size adapts to the span of
// the data so a 10-minute demo still shows several bars.
import { useEffect, useMemo, useRef, useState } from 'react'
import { DECISION_STYLE } from './ui'

const ORDER = ['APPROVE', 'HOLD', 'REJECT']               // stacked bottom -> top
const MIN = 60e3
const STEPS = [MIN, 2 * MIN, 5 * MIN, 10 * MIN, 15 * MIN, 30 * MIN, 60 * MIN, 3 * 60 * MIN, 6 * 60 * MIN, 24 * 60 * MIN]
const GRID = '#e7e7e7'
const AXIS = '#c2c2c2'

function bucketize(runs, range) {
  const now = Date.now()
  const done = runs.filter((r) => r.decision && r.status !== 'running')
    .map((r) => ({ t: Date.parse(r.created_at), d: r.decision }))
  const earliest = done.length ? Math.min(...done.map((r) => r.t)) : now
  const start0 = range === '24h' ? now - 24 * 60 * MIN : range === '7d' ? now - 7 * 24 * 60 * MIN : earliest
  const span = Math.max(now - start0, 20 * MIN)
  const size = STEPS.find((s) => span / s <= 24) || STEPS[STEPS.length - 1]
  const offset = new Date().getTimezoneOffset() * MIN               // align buckets to local clock
  const start = Math.floor((now - span - offset) / size) * size + offset
  const n = Math.ceil((now - start) / size)
  const buckets = Array.from({ length: n }, (_, i) => ({ t0: start + i * size, t1: start + (i + 1) * size, APPROVE: 0, HOLD: 0, REJECT: 0, total: 0 }))
  for (const r of done) {
    const i = Math.floor((r.t - start) / size)
    if (i >= 0 && i < n) { buckets[i][r.d] += 1; buckets[i].total += 1 }
  }
  return { buckets, size }
}

const fmtTime = (t, size) => new Date(t).toLocaleString('en-IN', size >= 24 * 60 * MIN
  ? { day: '2-digit', month: 'short' } : { hour: '2-digit', minute: '2-digit' })

function topRounded(x, y, w, h, r) {
  r = Math.min(r, w / 2, h)
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`
}

export function ChartLegend() {
  return (
    <div className="flex flex-wrap items-center gap-3 text-xs text-neutral-600">
      {ORDER.map((d) => (
        <span key={d} className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-[3px]" style={{ background: DECISION_STYLE[d].color }} />{DECISION_STYLE[d].short}
        </span>
      ))}
    </div>
  )
}

export default function DecisionChart({ runs, range }) {
  const wrap = useRef(null)
  const [W, setW] = useState(640)
  const [hover, setHover] = useState(null)
  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setW(Math.max(280, e.contentRect.width)))
    if (wrap.current) ro.observe(wrap.current)
    return () => ro.disconnect()
  }, [])

  const { buckets, size } = useMemo(() => bucketize(runs, range), [runs, range])
  const H = 230, m = { l: 28, r: 6, t: 10, b: 26 }
  const pw = W - m.l - m.r, ph = H - m.t - m.b
  const max = Math.max(1, ...buckets.map((b) => b.total))
  const step = Math.max(1, Math.ceil(max / 4))
  const yMax = step * Math.ceil(max / step)
  const ticks = Array.from({ length: yMax / step + 1 }, (_, i) => i * step)
  const band = pw / buckets.length
  const barW = Math.max(4, Math.min(28, band * 0.58))
  const y = (v) => m.t + ph - (v / yMax) * ph
  const labelEvery = Math.max(1, Math.ceil(buckets.length / Math.max(2, Math.floor(pw / 80))))
  const total = buckets.reduce((s, b) => s + b.total, 0)

  return (
    <div ref={wrap} className="relative w-full">
      <svg width={W} height={H} role="img"
        aria-label={`Invoices processed over time: ${total} runs. ${ORDER.map((d) => `${DECISION_STYLE[d].short} ${buckets.reduce((s, b) => s + b[d], 0)}`).join(', ')}.`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={m.l} x2={W - m.r} y1={y(t)} y2={y(t)} stroke={t === 0 ? AXIS : GRID} strokeWidth={1} />
            <text x={m.l - 8} y={y(t)} dy="0.32em" textAnchor="end" className="fill-neutral-500 text-[11px] num">{t}</text>
          </g>
        ))}
        {buckets.map((b, i) => {
          const x = m.l + i * band + (band - barW) / 2
          let cursor = y(0)
          const segs = ORDER.filter((d) => b[d] > 0)
          const dim = hover !== null && hover !== i
          return (
            <g key={b.t0} opacity={dim ? 0.4 : 1}>
              {segs.map((d, k) => {
                const h = (b[d] / yMax) * ph
                const top = cursor - h
                const isTop = k === segs.length - 1
                const gap = k > 0 ? 2 : 0                       // 2px surface gap between stacked segments
                cursor = top
                return isTop
                  ? <path key={d} d={topRounded(x, top, barW, Math.max(1, h - gap), 4)} fill={DECISION_STYLE[d].color} />
                  : <rect key={d} x={x} y={top} width={barW} height={Math.max(1, h - gap)} fill={DECISION_STYLE[d].color} />
              })}
              {i % labelEvery === 0 && (
                <text x={m.l + i * band + band / 2} y={H - 8} textAnchor="middle" className="fill-neutral-500 text-[11px] num">{fmtTime(b.t0, size)}</text>
              )}
              {/* hit target: the whole column, bigger than the mark */}
              <rect x={m.l + i * band} y={m.t} width={band} height={ph} fill="transparent"
                onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} />
            </g>
          )
        })}
      </svg>
      {hover !== null && (() => {
        const b = buckets[hover]
        const left = Math.min(Math.max(m.l + hover * band + band / 2 - 80, 0), W - 168)
        return (
          <div className="pointer-events-none absolute top-2 z-10 w-40 rounded-lg border border-neutral-200 bg-white px-3 py-2 text-xs shadow-lg" style={{ left }}>
            <div className="mb-1.5 font-medium text-neutral-900">{fmtTime(b.t0, size)} – {fmtTime(b.t1, size)}</div>
            {ORDER.map((d) => (
              <div key={d} className="flex items-center justify-between gap-2 py-0.5 text-neutral-600">
                <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 rounded-[2px]" style={{ background: DECISION_STYLE[d].color }} />{DECISION_STYLE[d].short}</span>
                <span className="num font-medium text-neutral-900">{b[d]}</span>
              </div>
            ))}
            <div className="mt-1 flex justify-between border-t border-neutral-100 pt-1 text-neutral-600"><span>Total</span><span className="num font-medium text-neutral-900">{b.total}</span></div>
          </div>
        )
      })()}
    </div>
  )
}
