import { useState } from 'react'
import { api, inr, number, ratioPercent, percent, type AgentPerformance, type Analytics, type Benchmark, type Portfolio } from '../api'
import { Empty, Label, Panel, SectionHeading } from './Ui'

function Metric({ name, value, foot }: { name: string; value: string; foot?: string }) { return <div className="analytics-metric"><Label>{name}</Label><strong>{value}</strong>{foot && <small>{foot}</small>}</div> }

function BacktestEquityChart({ curve }: { curve: number[] }) {
  const [hover, setHover] = useState<number | null>(null)
  if (!curve || curve.length < 2) return null
  const W = 700, H = 150, pad = 12
  const min = Math.min(...curve, 0.95), max = Math.max(...curve, 1.05)
  const range = max - min || 1
  const coords = curve.map((v, i) => ({
    x: pad + (i / (curve.length - 1)) * (W - pad * 2),
    y: H - pad - ((v - min) / range) * (H - pad * 2),
    v,
  }))
  const pathD = coords.map((c, i) => `${i === 0 ? 'M' : 'L'}${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(' ')
  const baseCoordY = H - pad - ((1.0 - min) / range) * (H - pad * 2)
  const current = hover !== null ? coords[hover] : coords[coords.length - 1]
  const pct = ((current.v - 1) * 100).toFixed(2)
  const accent = Number(pct) >= 0 ? '#49c9ad' : '#ea5b8b'

  return (
    <div className="backtest-chart" style={{ marginTop: '1rem', padding: '0.75rem', background: '#090909', border: '1px solid #262626', borderRadius: '4px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.5rem', fontSize: '11px', color: '#888' }}>
        <span>SIMULATED STRATEGY TRAJECTORY ({curve.length} SESSIONS)</span>
        <span style={{ color: accent, fontWeight: 'bold' }}>{current.v.toFixed(3)}x ({Number(pct) >= 0 ? '+' : ''}{pct}%)</span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: '150px', overflow: 'visible' }}>
        <line x1={pad} y1={baseCoordY} x2={W - pad} y2={baseCoordY} stroke="#333" strokeDasharray="3 3" />
        <path d={pathD} fill="none" stroke={accent} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        {current && (
          <>
            <line x1={current.x} y1={pad} x2={current.x} y2={H - pad} stroke="#444" strokeDasharray="2 2" />
            <circle cx={current.x} cy={current.y} r="4" fill={accent} stroke="#090909" strokeWidth="2" />
          </>
        )}
        {coords.map((c, i) => (
          <circle key={i} cx={c.x} cy={c.y} r="8" fill="transparent" style={{ cursor: 'pointer' }}
            role="button" tabIndex={0} aria-label={`Session ${i + 1}: ${c.v.toFixed(3)} times initial capital`}
            onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}
            onFocus={() => setHover(i)} onBlur={() => setHover(null)} />
        ))}
      </svg>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '0.25rem', fontSize: '10px', color: '#666' }}>
        <span>START (1.00x)</span>
        <span>FINAL ({curve[curve.length - 1].toFixed(2)}x)</span>
      </div>
    </div>
  )
}

const reasonLabel = (reason: string) => reason === 'AI_DECISION' ? 'AI decision' : reason.replace(/_/g, ' ').toLowerCase().replace(/^./, c => c.toUpperCase())
const counts = (values: Record<string, number>) => Object.entries(values).map(([key, count]) => `${key} ${count}`).join(' · ') || 'None yet'

function AgentPerformancePanel({ performance, benchmark }: { performance: AgentPerformance; benchmark?: Benchmark | null }) {
  const reasons = Object.entries(performance.exits_by_reason)
  return <Panel><SectionHeading eyebrow="AUTONOMOUS AGENT" title="Agent performance" /><div className="analytics-grid"><Metric name="CHARGES PAID" value={inr(performance.total_fees)} foot="Simulated STT, exchange, stamp duty, DP, GST and brokerage" /><Metric name="FILLED ORDERS" value={String(performance.filled_orders)} /><Metric name="CLOSED TRADES" value={String(reasons.reduce((total, [, bucket]) => total + bucket.count, 0))} />{benchmark ? <><Metric name="STRATEGY (SAME PERIOD)" value={ratioPercent(benchmark.strategy_return)} foot={`Since ${new Date(benchmark.since).toLocaleDateString()}, after charges`} /><Metric name="BUY & HOLD BENCHMARK" value={ratioPercent(benchmark.benchmark_return)} foot={`Equal weight: ${benchmark.symbols.join(', ')}`} /><Metric name="EXCESS RETURN" value={ratioPercent(benchmark.excess_return)} foot="Strategy minus benchmark" /></> : <Metric name="BENCHMARK" value="Pending" foot="Needs two completed cycles with prices" />}</div>
    <p className="backtest-note">AI decisions: {counts(performance.decisions)}. Proposal outcomes: {counts(performance.proposal_outcomes)}.{performance.top_risk_blocks.length ? ` Most common risk blocks: ${performance.top_risk_blocks.map(block => `${block.check} (${block.count})`).join(', ')}.` : ''}</p>
    {reasons.length ? <><div className="table-scroll"><table><thead><tr><th>EXIT REASON</th><th>TRADES</th><th>WINS</th><th>LOSSES</th><th>REALIZED P&L</th></tr></thead><tbody>{reasons.map(([reason, bucket]) => <tr key={reason}><td><strong>{reasonLabel(reason)}</strong></td><td>{bucket.count}</td><td>{bucket.wins}</td><td>{bucket.losses}</td><td className={number(bucket.realized_pnl) >= 0 ? 'positive' : 'negative'}>{inr(bucket.realized_pnl)}</td></tr>)}</tbody></table></div>
    <div className="table-scroll" style={{ marginTop: 20 }}><table><thead><tr><th>CLOSED</th><th>SYMBOL</th><th>QTY</th><th>EXIT PRICE</th><th>CHARGES</th><th>REALIZED P&L</th><th>REASON</th></tr></thead><tbody>{performance.closed_trades.map(trade => <tr key={trade.timestamp + trade.symbol}><td>{new Date(trade.timestamp).toLocaleString()}</td><td><strong>{trade.symbol}</strong></td><td>{trade.quantity}</td><td>{inr(trade.exit_price)}</td><td>{inr(trade.fees)}</td><td className={number(trade.realized_pnl) >= 0 ? 'positive' : 'negative'}>{inr(trade.realized_pnl)}</td><td>{reasonLabel(trade.reason)}</td></tr>)}</tbody></table></div></>
    : <Empty title="No closed trades yet" body="Exits by stop loss, take profit, trailing stop, holding period or AI decision will be compared here." />}</Panel>
}

export function AnalyticsView({ analytics, portfolio, universe }: { analytics: Analytics; portfolio: Portfolio; universe: string[] }) {
  const tradeCount = Number(analytics.trade_count ?? 0)
  const [symbol, setSymbol] = useState(universe[0] ?? 'ITC')
  const [strategy, setStrategy] = useState<'sma_20_50' | 'agent_rules'>('sma_20_50')
  const [start, setStart] = useState('2024-01-01')
  const [end, setEnd] = useState('2025-12-31')
  const [backtest, setBacktest] = useState<Record<string, unknown> | null>(null)
  const [backtestError, setBacktestError] = useState('')
  const [running, setRunning] = useState(false)
  async function runBacktest() {
    setRunning(true); setBacktestError('')
    try { setBacktest(await api.runBacktest({ symbol, strategy, start_date: start, end_date: end })) }
    catch (err) { setBacktestError(err instanceof Error ? err.message : String(err)) }
    finally { setRunning(false) }
  }
  return <div className="view-stack"><div className="page-intro"><div><div className="eyebrow">DETERMINISTIC ACCOUNTING</div><h1>Performance analytics</h1><p>Metrics are calculated by the backend from saved fills and portfolio marks.</p></div></div>
    <Panel><SectionHeading eyebrow="STRATEGY PERFORMANCE" title="Capital & returns" /><div className="analytics-grid"><Metric name="STARTING CAPITAL" value={inr(portfolio.initial_capital)} /><Metric name="CURRENT VALUE" value={inr(portfolio.total_portfolio_value)} /><Metric name="ABSOLUTE P&L" value={inr(number(portfolio.total_portfolio_value) - number(portfolio.initial_capital))} /><Metric name="TOTAL RETURN" value={percent(portfolio.total_return)} /><Metric name="REALIZED P&L" value={inr(portfolio.realized_pnl)} /><Metric name="UNREALIZED P&L" value={inr(portfolio.unrealized_pnl)} /></div></Panel>
    <Panel><SectionHeading eyebrow="TRADE STATISTICS" title="Execution outcomes" />{tradeCount ? <div className="analytics-grid"><Metric name="TRADES" value={String(tradeCount)} /><Metric name="WIN RATE" value={analytics.win_rate == null ? '—' : ratioPercent(analytics.win_rate)} /><Metric name="AVERAGE GAIN" value={analytics.average_gain == null ? '—' : inr(analytics.average_gain)} /><Metric name="AVERAGE LOSS" value={analytics.average_loss == null ? '—' : inr(analytics.average_loss)} /><Metric name="PROFIT FACTOR" value={analytics.profit_factor == null ? '—' : number(analytics.profit_factor).toFixed(2)} /><Metric name="MAX DRAWDOWN" value={analytics.maximum_drawdown == null ? '—' : ratioPercent(analytics.maximum_drawdown)} /><Metric name="BENCHMARK RETURN" value={analytics.benchmark_return == null ? 'Unavailable' : ratioPercent(analytics.benchmark_return)} foot="Equal-weight buy-and-hold of the configured symbols" /></div> : <Empty title="Trade metrics need fills" body="The strategy has no completed trades yet. Return, drawdown, and win metrics will be based on recorded history." />}</Panel>
    {analytics.performance && <AgentPerformancePanel performance={analytics.performance} benchmark={analytics.benchmark} />}
    <Panel><SectionHeading eyebrow="HISTORICAL REPLAY" title="Backtesting" /><p className="section-description">Run the backend’s 20/50 moving average backtest, or replay the agent’s rule-based policy with your saved exit rules, trading costs and order limits. History provenance is shown with each result; historical performance is not a forecast.</p><div className="backtest-form"><label className="field"><Label>SYMBOL</Label><select value={symbol} onChange={e => setSymbol(e.target.value)}>{(universe.length ? universe : ['ITC']).map(item => <option key={item}>{item}</option>)}</select></label><label className="field"><Label>STRATEGY</Label><select aria-label="Backtest strategy" value={strategy} onChange={e => { setStrategy(e.target.value as 'sma_20_50' | 'agent_rules'); setBacktest(null) }}><option value="sma_20_50">20 / 50 moving average</option><option value="agent_rules">Agent rules (exits, costs, sizing)</option></select></label><label className="field"><Label>START DATE</Label><input type="date" value={start} max={end} onChange={e => setStart(e.target.value)} /></label><label className="field"><Label>END DATE</Label><input type="date" value={end} min={start} onChange={e => setEnd(e.target.value)} /></label><button className="button button-primary" disabled={running} onClick={() => void runBacktest()}>{running ? 'Calculating…' : 'Run backtest'}</button></div>{backtestError && <div className="inline-error">{backtestError}</div>}{backtest && <div className="backtest-results"><div className="backtest-label">{backtest.mock === false ? 'EXTERNAL HISTORY · COMPUTED BY PYTHON' : 'SYNTHETIC HISTORY · COMPUTED BY PYTHON'}</div><div className="analytics-grid"><Metric name="TRADES" value={String(backtest.trades ?? backtest.number_of_trades ?? '—')} /><Metric name="WIN RATE" value={ratioPercent(backtest.win_rate as string | number)} /><Metric name="TOTAL RETURN" value={ratioPercent(backtest.total_return as string | number)} /><Metric name="BENCHMARK RETURN" value={ratioPercent(backtest.benchmark_return as string | number)} /><Metric name="MAX DRAWDOWN" value={ratioPercent(backtest.max_drawdown as string | number)} /><Metric name="PROFIT FACTOR" value={backtest.profit_factor == null ? '—' : number(backtest.profit_factor as string | number).toFixed(2)} />{backtest.strategy === 'agent_rules' && <><Metric name="AVERAGE EXPOSURE" value={ratioPercent(backtest.average_exposure as string)} foot="Share of capital held in the stock" /><Metric name="CHARGES PAID" value={inr(backtest.fees_paid as string)} foot={`Final value ${inr(backtest.final_value as string)}`} /></>}</div>{Array.isArray(backtest.equity_curve) && <BacktestEquityChart curve={backtest.equity_curve as number[]} />}{Array.isArray(backtest.weaknesses) && <p className="backtest-note">Limitations: {backtest.weaknesses.join(' · ')}</p>}</div>}</Panel>
  </div>
}
