export type Money = string | number
export type Mode = 'PAPER' | 'APPROVAL' | 'AUTONOMOUS'

export interface Portfolio {
  initial_capital: Money
  available_cash: Money
  capital_deployed: Money
  market_value: Money
  realized_pnl: Money
  unrealized_pnl: Money
  total_portfolio_value: Money
  today_pnl: Money
  total_return: Money
}

export interface Position {
  symbol: string
  company?: string
  quantity: number
  average_entry?: Money
  average_price?: Money
  current_price?: Money
  market_value?: Money
  unrealized_pnl?: Money
  pnl_percentage?: Money
  percentage_pnl?: Money
  portfolio_weight?: Money
  latest_ai_view?: string
}

export interface Snapshot {
  timestamp?: string
  created_at?: string
  total_portfolio_value?: Money
  portfolio_value?: Money
  benchmark_value?: Money | null
}

export interface RiskCheck { name: string; status: string; reason?: string }
export interface RiskEvaluation { passed: boolean; checks: RiskCheck[] }

export interface Proposal {
  proposal_id?: string
  id?: string
  cycle_id?: string
  timestamp?: string
  symbol: string
  action: string
  confidence?: Money
  current_price?: Money
  proposed_quantity?: number
  estimated_order_value?: Money
  maximum_entry_price?: Money
  thesis?: string
  why_now?: string
  fundamental_view?: string
  technical_view?: string
  news_view?: string
  quant_view?: string
  portfolio_context?: string
  bull_case?: string
  base_case?: string
  bear_case?: string
  supporting_factors?: string[]
  major_risks?: string[]
  entry_conditions?: string[]
  invalidation_conditions?: string[]
  expected_holding_period?: string
  source_ids?: string[]
  status?: string
  risk?: RiskEvaluation
}

export interface ResearchBundle {
  symbol: string
  generated_at?: string
  timestamp?: string
  fundamental?: Record<string, unknown>
  technical?: Record<string, unknown>
  news?: Record<string, unknown>
  quant?: Record<string, unknown>
  portfolio_risk?: Record<string, unknown>
  decision?: Proposal | Record<string, unknown>
  sources?: Array<Record<string, unknown> | string>
  data_freshness?: {
    market_timestamp?: string
    market_age_seconds?: number
    analysis_generated_at?: string
  }
  [key: string]: unknown
}

export interface Activity {
  event_id?: string
  timestamp: string
  event_type: string
  cycle_id?: string | null
  proposal_id?: string | null
  symbol?: string | null
  message: string
  metadata?: Record<string, unknown>
}

export interface Order {
  order_id?: string
  id?: string
  symbol: string
  action?: string
  side?: string
  quantity: number
  price?: Money
  value?: Money
  filled_price?: Money
  status: string
  created_at?: string
  timestamp?: string
  proposal_id?: string
  [key: string]: unknown
}

export interface Settings {
  mode: Mode
  strategy_capital: Money
  universe: string[]
  max_position_percentage: Money
  max_single_order_percentage: Money
  minimum_cash_reserve_percentage: Money
  max_open_positions: number
  max_trades_per_day: number
  max_daily_loss_percentage: Money
  max_total_drawdown_percentage: Money
  minimum_confidence_threshold: Money
  maximum_market_data_age: number
  max_price_deviation_percentage?: Money
  stop_loss_percentage?: Money | null
  take_profit_percentage?: Money | null
  trailing_stop_percentage?: Money | null
  max_holding_days?: number | null
  reentry_cooldown_days?: number | null
  trading_hours_only?: boolean
  simulate_costs?: boolean
  brokerage_per_order?: Money
  slippage_bps?: number
  scheduler_enabled?: boolean
  scheduler_interval_minutes?: number
  llm_provider?: string
  market_data_provider?: string
  broker_provider?: string
  [key: string]: unknown
}

export interface Analytics {
  trade_count?: number
  win_rate?: Money | null
  average_gain?: Money | null
  average_loss?: Money | null
  profit_factor?: Money | null
  maximum_drawdown?: Money | null
  benchmark_return?: Money | null
  performance?: AgentPerformance
  benchmark?: Benchmark | null
  [key: string]: unknown
}

export interface Benchmark { name: string; symbols: string[]; since: string; until: string; benchmark_return: Money; strategy_return: Money; excess_return: Money; note: string }

export interface ClosedTrade { timestamp: string; symbol: string; quantity: number; exit_price: Money; fees: Money; realized_pnl: Money; reason: string }
export interface ExitBucket { count: number; wins: number; losses: number; realized_pnl: Money }
export interface AgentPerformance {
  total_fees: Money
  filled_orders: number
  closed_trades: ClosedTrade[]
  exits_by_reason: Record<string, ExitBucket>
  decisions: Record<string, number>
  proposal_outcomes: Record<string, number>
  top_risk_blocks: Array<{ check: string; count: number }>
}

export interface Dashboard {
  portfolio: Portfolio
  positions: Position[]
  snapshots: Snapshot[]
  latest_decision: Proposal | null
  mode: Mode
  kill_switch: boolean
  agent_status: string
  data_mode: string
  last_refreshed: string
  settings: Settings
  supported_symbols?: Array<{ symbol: string; name: string; sector: string }>
  analytics: Analytics
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } })
  } catch {
    throw new Error('Cannot reach the backend. Start the FastAPI server on port 8010.')
  }
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`
    try {
      const body = await response.json() as { detail?: string | Array<{ msg?: string }> }
      if (typeof body.detail === 'string') detail = body.detail
      else if (Array.isArray(body.detail)) detail = body.detail.map(item => item.msg).filter(Boolean).join('; ')
    } catch { /* Keep HTTP status */ }
    throw new Error(detail)
  }
  return response.json() as Promise<T>
}

export const api = {
  agentControl: (action: 'START' | 'PAUSE' | 'STOP') => request<Record<string, unknown>>('/agent/control', { method: 'POST', body: JSON.stringify({ action }) }),
  dashboard: () => request<Dashboard>('/dashboard'),
  research: () => request<ResearchBundle[]>('/research'),
  activity: () => request<Activity[]>('/activity'),
  proposals: () => request<Proposal[]>('/proposals'),
  orders: () => request<Order[]>('/orders'),
  settings: () => request<Settings>('/settings'),
  updateSettings: (settings: Settings & { confirm: boolean }) => request<Settings>('/settings', { method: 'PUT', body: JSON.stringify(settings) }),
  runCycle: () => request<Record<string, unknown>>('/cycles/run', { method: 'POST' }),
  analyzeSymbol: (symbol: string) => request<ResearchBundle>(`/research/${encodeURIComponent(symbol)}/analyze`, { method: 'POST' }),
  runBacktest: (input: { symbol: string; strategy: 'sma_20_50' | 'agent_rules'; start_date: string; end_date: string }) => request<Record<string, unknown>>('/backtests/run', { method: 'POST', body: JSON.stringify(input) }),
  killSwitch: (enabled: boolean) => request<{ enabled: boolean }>('/kill-switch', { method: 'POST', body: JSON.stringify({ enabled }) }),
  approve: (id: string) => request<Record<string, unknown>>(`/proposals/${encodeURIComponent(id)}/approve`, { method: 'POST' }),
  reject: (id: string) => request<Record<string, unknown>>(`/proposals/${encodeURIComponent(id)}/reject`, { method: 'POST' }),
}

export function number(value: Money | null | undefined): number {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}
export const inr = (value: Money | null | undefined, digits = 2) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: digits, maximumFractionDigits: digits }).format(number(value))
export const percent = (value: Money | null | undefined, digits = 2) => `${number(value).toFixed(digits)}%`
export const ratioPercent = (value: Money | null | undefined, digits = 2) => `${(number(value) * 100).toFixed(digits)}%`
export const when = (value?: string | null) => value ? new Date(value).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) : '—'
export const time = (value?: string | null) => value ? new Date(value).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false }) : '—'
