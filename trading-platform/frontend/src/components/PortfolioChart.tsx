import { useMemo, useState, type PointerEvent } from 'react'
import { inr, type Snapshot } from '../api'
import './chart-detail.css'

const ranges = ['1D', '1W', '1M', '3M', 'ALL'] as const
type Range = typeof ranges[number]
type Point = { date: Date; value: number; benchmark: number | null }
const W = 800, H = 250, L = 14, R = 786, T = 22, B = 218
const shortDate = (date: Date) => date.toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false })

function windowStart(end: Date, range: Range) {
  if (range === 'ALL') return -Infinity
  const start = new Date(end)
  if (range === '1D') start.setDate(start.getDate() - 1)
  if (range === '1W') start.setDate(start.getDate() - 7)
  if (range === '1M') start.setMonth(start.getMonth() - 1)
  if (range === '3M') start.setMonth(start.getMonth() - 3)
  return start.getTime()
}

export function PortfolioChart({ snapshots }: { snapshots: Snapshot[] }) {
  const [range, setRange] = useState<Range>('ALL')
  const [hover, setHover] = useState<number | null>(null)
  const data = useMemo(() => snapshots.flatMap(snapshot => {
    const rawDate = snapshot.timestamp ?? snapshot.created_at
    const rawValue = snapshot.total_portfolio_value ?? snapshot.portfolio_value
    const date = rawDate ? new Date(rawDate) : null
    const value = rawValue == null ? NaN : Number(rawValue)
    if (!date || !Number.isFinite(date.getTime()) || !Number.isFinite(value)) return []
    const rawBenchmark = snapshot.benchmark_value
    const benchmark = rawBenchmark == null ? null : Number(rawBenchmark)
    return [{ date, value, benchmark: benchmark != null && Number.isFinite(benchmark) ? benchmark : null }]
  }).sort((a, b) => a.date.getTime() - b.date.getTime()), [snapshots])
  const visible = useMemo(() => {
    if (!data.length) return []
    const start = windowStart(data[data.length - 1].date, range)
    return data.filter(point => point.date.getTime() >= start)
  }, [data, range])
  const chart = useMemo(() => {
    if (!visible.length) return null
    const values = visible.flatMap(point => [point.value, ...(point.benchmark == null ? [] : [point.benchmark])])
    const low = Math.min(...values), high = Math.max(...values)
    const padding = Math.max((high - low) * 0.12, Math.abs(high) * 0.015, 1)
    const min = low - padding, max = high + padding
    const start = visible[0].date.getTime()
    const span = visible[visible.length - 1].date.getTime() - start
    const x = (point: Point, index: number) => span === 0
      ? L + (visible.length === 1 ? (R - L) / 2 : index / (visible.length - 1) * (R - L))
      : L + (point.date.getTime() - start) / span * (R - L)
    const y = (value: number) => B - (value - min) / (max - min) * (B - T)
    const coords = visible.map((point, index) => ({ x: x(point, index), y: y(point.value) }))
    const line = coords.map((point, index) => `${index ? 'L' : 'M'}${point.x.toFixed(2)},${point.y.toFixed(2)}`).join(' ')
    const benchmark = visible.every(point => point.benchmark != null)
      ? visible.map((point, index) => `${index ? 'L' : 'M'}${x(point, index).toFixed(2)},${y(point.benchmark!).toFixed(2)}`).join(' ')
      : null
    return { coords, line, benchmark, min, max }
  }, [visible])
  const currentIndex = hover != null && hover < visible.length ? hover : visible.length - 1
  const current = visible[currentIndex], currentCoord = chart?.coords[currentIndex]
  const change = visible.length > 1 ? visible[visible.length - 1].value - visible[0].value : 0
  const accent = change < 0 ? '#ea5b8b' : '#49c9ad'

  function onPointerMove(event: PointerEvent<SVGSVGElement>) {
    if (!chart) return
    const rect = event.currentTarget.getBoundingClientRect()
    const pointerX = (event.clientX - rect.left) / rect.width * W
    let nearest = 0
    for (let index = 1; index < chart.coords.length; index++)
      if (Math.abs(chart.coords[index].x - pointerX) < Math.abs(chart.coords[nearest].x - pointerX)) nearest = index
    setHover(nearest)
  }

  return <section className="terminal-chart" aria-label="Balance history">
    <div className="terminal-chart-header"><div><div className="terminal-chart-kicker">// BALANCE HISTORY</div><div className="terminal-chart-meta">{data.length ? `${data.length} SAVED SNAPSHOT${data.length === 1 ? '' : 'S'}` : 'NO SAVED SNAPSHOTS'}</div></div>
      <div className="terminal-chart-ranges" role="group" aria-label="Balance history range">{ranges.map(option => <button type="button" key={option} className={range === option ? 'active' : ''} aria-pressed={range === option} onClick={() => { setRange(option); setHover(null) }}>{option}</button>)}</div>
    </div>
    {chart && current && currentCoord ? <>
      <div className="terminal-chart-current"><strong>{inr(current.value)}</strong><span>{shortDate(current.date)}</span></div>
      <div className="terminal-chart-plot"><div className="terminal-chart-y"><span>{inr(chart.max, 0)}</span><span>{inr(chart.min, 0)}</span></div>
        <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="group" aria-label={`Portfolio balance from ${shortDate(visible[0].date)} to ${shortDate(visible[visible.length - 1].date)}`} onPointerMove={onPointerMove} onPointerLeave={() => setHover(null)}>
          <path d={`M${L},${T} H${R} M${L},${(T + B) / 2} H${R} M${L},${B} H${R}`} stroke="#262626" strokeWidth="1" vectorEffect="non-scaling-stroke" />
          {chart.benchmark && <path d={chart.benchmark} fill="none" stroke="#636363" strokeWidth="1" strokeDasharray="4 5" vectorEffect="non-scaling-stroke" />}
          {visible.length > 1 && <path d={chart.line} fill="none" stroke="#d7d7d7" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />}
          <path d={`M${currentCoord.x},${currentCoord.y} V${B}`} stroke="#454545" strokeWidth="1" strokeDasharray="3 4" vectorEffect="non-scaling-stroke" />
          {chart.coords.map((point, index) => <circle key={`${visible[index].date.getTime()}-${index}`} cx={point.x} cy={point.y} r={index === currentIndex ? 5 : 9} fill={index === currentIndex ? accent : 'transparent'} stroke={index === currentIndex ? '#090909' : 'none'} strokeWidth="2" tabIndex={0} role="button" aria-label={`${shortDate(visible[index].date)}: ${inr(visible[index].value)}`} onFocus={() => setHover(index)} onBlur={() => setHover(null)} />)}
        </svg>
        <div className="terminal-chart-point-label" style={{ left: `${Math.max(12, Math.min(83, currentCoord.x / W * 100))}%`, top: `${Math.max(0, currentCoord.y / H * 100 - 15)}%`, color: accent }}>{inr(current.value)}</div>
      </div>
      <div className="terminal-chart-dates"><span>{shortDate(visible[0].date)}</span><span>{shortDate(visible[visible.length - 1].date)}</span></div>
      {chart.benchmark && <div className="terminal-chart-key">— PORTFOLIO <span>┄ BENCHMARK</span></div>}
    </> : <div className="terminal-chart-empty">NO BALANCE DATA IN THIS RANGE<br /><span>{data.length ? 'CHOOSE A WIDER RANGE' : 'A SAVED PORTFOLIO SNAPSHOT WILL APPEAR HERE AFTER A CYCLE'}</span></div>}
  </section>
}
