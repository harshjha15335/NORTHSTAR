import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Check, LockKeyhole, Save, Shield } from 'lucide-react'
import { number, type Settings } from '../api'
import { Label, Panel, Pill, SectionHeading } from './Ui'

const fallbackSupported = ['ITC', 'TATAMOTORS', 'HDFCLIFE', 'INFY', 'RELIANCE'].map(symbol => ({ symbol, name: symbol, sector: '' }))
const riskFields: Array<{ key: keyof Settings; label: string; unit: '%' | 'count' | 'seconds'; description: string }> = [
  { key: 'max_position_percentage', label: 'Max position size', unit: '%', description: 'Limit on a single holding' },
  { key: 'max_single_order_percentage', label: 'Max order size', unit: '%', description: 'Limit per order' },
  { key: 'minimum_cash_reserve_percentage', label: 'Cash reserve', unit: '%', description: 'Cash kept uninvested' },
  { key: 'max_open_positions', label: 'Max open positions', unit: 'count', description: 'Portfolio capacity' },
  { key: 'max_trades_per_day', label: 'Max trades per day', unit: 'count', description: 'Daily execution cap' },
  { key: 'max_daily_loss_percentage', label: 'Daily loss limit', unit: '%', description: 'Block orders after loss threshold' },
  { key: 'max_total_drawdown_percentage', label: 'Total drawdown limit', unit: '%', description: 'Block orders after strategy drawdown' },
  { key: 'minimum_confidence_threshold', label: 'Minimum confidence', unit: '%', description: 'Informational proposal threshold' },
  { key: 'maximum_market_data_age', label: 'Market data age', unit: 'seconds', description: 'Maximum observation age' },
  { key: 'max_price_deviation_percentage', label: 'Price deviation', unit: '%', description: 'Maximum price variance at execution' },
]

const exitFields: Array<{ key: keyof Settings; label: string; unit: '%' | 'days'; fallback: number; description: string }> = [
  { key: 'stop_loss_percentage', label: 'Stop loss', unit: '%', fallback: 0.05, description: 'Sell when price falls this far below average cost' },
  { key: 'take_profit_percentage', label: 'Take profit', unit: '%', fallback: 0.1, description: 'Sell when price rises this far above average cost' },
  { key: 'trailing_stop_percentage', label: 'Trailing stop', unit: '%', fallback: 0.04, description: 'Sell when price falls this far from its peak while in profit' },
  { key: 'max_holding_days', label: 'Max holding period', unit: 'days', fallback: 30, description: 'Sell once a position has been held this long' },
  { key: 'reentry_cooldown_days', label: 'Re-entry cooldown', unit: 'days', fallback: 5, description: 'No buying a stock again this soon after selling it' },
]

export function SettingsView({ settings, onSave, busy, dataMode, supportedSymbols }: { dataMode: string; settings: Settings; onSave: (settings: Settings) => Promise<boolean>; busy: boolean; supportedSymbols?: Array<{ symbol: string; name: string; sector: string }> }) {
  const supported = supportedSymbols?.length ? supportedSymbols : fallbackSupported
  const [draft, setDraft] = useState<Settings>(settings)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const cancelRef = useRef<HTMLButtonElement>(null)
  const previousFocus = useRef<HTMLElement | null>(null)
  useEffect(() => setDraft(settings), [settings])
  useEffect(() => {
    if (!confirmOpen) return
    previousFocus.current = document.activeElement as HTMLElement | null
    cancelRef.current?.focus()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { setConfirmOpen(false); return }
      if (event.key !== 'Tab') return
      const dialog = cancelRef.current?.closest<HTMLElement>('[role="dialog"]')
      const controls = dialog?.querySelectorAll<HTMLElement>('button:not([disabled]),input:not([disabled]),select:not([disabled]),a[href]')
      if (!controls?.length) return
      const first = controls[0], last = controls[controls.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
      if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('keydown', onKey); previousFocus.current?.focus() }
  }, [confirmOpen])
  const changed = JSON.stringify(draft) !== JSON.stringify(settings)
  const set = (key: keyof Settings, value: unknown) => setDraft(previous => ({ ...previous, [key]: value }))
  const confirmSave = async () => { if (await onSave(draft)) setConfirmOpen(false) }
  return <div className="view-stack"><div className="page-intro"><div><div className="eyebrow">OPERATOR CONTROL / SERVER PERSISTED</div><h1>Strategy settings</h1><p>Risk limits are enforced by backend code. The agent cannot edit these settings.</p></div><Pill tone="mint"><LockKeyhole size={13} /> OPERATOR ONLY</Pill></div>
    <div className="settings-grid"><Panel><SectionHeading eyebrow="EXECUTION ENVIRONMENT" title="Operating mode" /><div className="mode-grid">{(['PAPER', 'APPROVAL', 'AUTONOMOUS'] as const).map(mode => <button key={mode} className={`mode-option ${draft.mode === mode ? 'selected' : ''}`} onClick={() => set('mode', mode)}><span className="mode-radio">{draft.mode === mode && <Check size={12} />}</span><strong>{mode}</strong><small>{mode === 'PAPER' ? 'Simulated execution through PaperBroker' : mode === 'APPROVAL' ? 'Human authorization before execution' : 'Requires explicit live configuration; disabled in this build'}</small></button>)}</div><div className="inline-note"><AlertTriangle size={16} /> Real broker execution is disabled. Selecting an unsupported mode will be rejected by the server.</div></Panel>
      <Panel><SectionHeading eyebrow="CAPITAL BOUNDARY" title="Strategy allocation" /><div className="field"><Label>ALLOCATED CAPITAL / INR</Label><input aria-label="Allocated capital in INR" type="number" min="1" step="100" value={draft.strategy_capital} onChange={e => set('strategy_capital', e.target.value)} /><small>Only this amount belongs to the strategy ledger.</small></div><div className="field"><Label>NSE CASH EQUITY UNIVERSE</Label><div className="universe-list">{supported.map(({ symbol, name, sector }) => <label key={symbol} title={sector ? `${name} · ${sector}` : name} className={`universe-chip ${draft.universe.includes(symbol) ? 'selected' : ''}`}><input type="checkbox" checked={draft.universe.includes(symbol)} onChange={e => set('universe', e.target.checked ? [...draft.universe, symbol] : draft.universe.filter(item => item !== symbol))} />{symbol}</label>)}</div><small>Only configured symbols can be considered for orders. With live data, each extra symbol costs provider credits every cycle, and your data plan must cover it.</small></div></Panel></div>
    <Panel><SectionHeading eyebrow="DETERMINISTIC RISK ENGINE" title="Hard limits" aside={<Shield size={20} className="mint" />} /><div className="risk-fields">{riskFields.map(field => { const value = draft[field.key]; return <label className="field" key={field.key}><Label>{field.label.toUpperCase()}</Label><div className="input-unit"><input type="number" min={field.unit === '%' ? '0' : '1'} max={field.unit === '%' ? '100' : undefined} step={field.unit === '%' ? '0.1' : '1'} value={field.unit === '%' ? Number((number(value as string | number) * 100).toFixed(4)) : value as number} onChange={e => set(field.key, field.unit === '%' ? Number(e.target.value) / 100 : Number(e.target.value))} /><span>{field.unit}</span></div><small>{field.description}</small></label> })}</div></Panel>
    <Panel><SectionHeading eyebrow="CHECKED EVERY CYCLE BEFORE NEW TRADES" title="Automatic exits" aside={<Shield size={20} className="mint" />} /><div className="risk-fields">{exitFields.map(field => { const value = draft[field.key] as string | number | null | undefined; const enabled = value !== null && value !== undefined; return <label className="field" key={field.key}><span className="toggle-row"><Label>{field.label.toUpperCase()}</Label><input type="checkbox" aria-label={`Enable ${field.label.toLowerCase()}`} checked={enabled} onChange={e => set(field.key, e.target.checked ? field.fallback : null)} /></span><div className="input-unit"><input type="number" aria-label={field.label} disabled={!enabled} min={field.unit === '%' ? '0.1' : '1'} step={field.unit === '%' ? '0.1' : '1'} placeholder="Off" value={enabled ? (field.unit === '%' ? Number((number(value) * 100).toFixed(4)) : Number(value)) : ''} onChange={e => set(field.key, field.unit === '%' ? Number(e.target.value) / 100 : Number(e.target.value))} /><span>{field.unit}</span></div><small>{field.description}</small></label> })}</div><div className="inline-note"><AlertTriangle size={16} /> Exits are rule-based sells that still pass every risk check. Sells are exempt from the daily loss, drawdown and trade-count limits so losing positions can always be closed.</div></Panel>
    <div className="settings-grid"><Panel><SectionHeading eyebrow="SCHEDULE" title="Agent cadence" /><label className="toggle-row"><div><strong>Scheduled monitoring</strong><small>Cycles may legitimately return NO_ACTION.</small></div><input type="checkbox" checked={Boolean(draft.scheduler_enabled)} onChange={e => set('scheduler_enabled', e.target.checked)} /></label><label className="toggle-row"><div><strong>NSE hours only</strong><small>With live data, skip scheduled cycles outside 09:15–15:30 IST on weekdays.</small></div><input type="checkbox" checked={draft.trading_hours_only ?? true} onChange={e => set('trading_hours_only', e.target.checked)} /></label><label className="field"><Label>INTERVAL / MINUTES</Label><input type="number" min="1" max="1440" value={draft.scheduler_interval_minutes ?? 15} onChange={e => set('scheduler_interval_minutes', Number(e.target.value))} /></label></Panel><Panel><SectionHeading eyebrow="PROVIDER BOUNDARIES" title="Data & execution" /><div className="provider-row"><span>LLM provider</span><select aria-label="LLM provider" value={draft.llm_provider ?? 'mock'} onChange={e => set('llm_provider', e.target.value)}><option value="mock">Mock AI</option><option value="rules">Rule-based trend policy</option><option value="xai">Configured external AI</option></select></div><div className="provider-row"><span>Market data</span><strong>{dataMode === 'LIVE' ? 'Live external data' : 'Mock synthetic data'}</strong></div><div className="provider-row"><span>Broker</span><strong>PaperBroker</strong></div><label className="toggle-row" style={{ marginTop: 14 }}><div><strong>Simulate trading costs</strong><small>STT, exchange, SEBI, stamp duty, DP charge and GST on paper fills.</small></div><input type="checkbox" checked={draft.simulate_costs ?? true} onChange={e => set('simulate_costs', e.target.checked)} /></label><div className="risk-fields" style={{ gridTemplateColumns: 'repeat(2,minmax(0,1fr))', marginTop: 14 }}><label className="field"><Label>BROKERAGE / ORDER</Label><div className="input-unit"><input type="number" aria-label="Brokerage per order" min="0" step="1" disabled={!(draft.simulate_costs ?? true)} value={number(draft.brokerage_per_order ?? 0)} onChange={e => set('brokerage_per_order', Number(e.target.value))} /><span>INR</span></div><small>Many brokers charge nothing for delivery</small></label><label className="field"><Label>SLIPPAGE</Label><div className="input-unit"><input type="number" aria-label="Slippage in basis points" min="0" max="500" step="1" disabled={!(draft.simulate_costs ?? true)} value={draft.slippage_bps ?? 5} onChange={e => set('slippage_bps', Number(e.target.value))} /><span>bps</span></div><small>Worse fill price than the quote</small></label></div></Panel></div>
    <div className="save-bar"><span>{changed ? 'Unsaved changes to server risk configuration' : 'Settings match server configuration'}</span><button className="button button-primary" disabled={!changed || busy} onClick={() => setConfirmOpen(true)}><Save size={16} /> Review & save</button></div>
    {confirmOpen && <div className="modal-backdrop" role="presentation" onMouseDown={() => setConfirmOpen(false)}><div className="confirm-modal" role="dialog" aria-modal="true" aria-labelledby="confirm-title" onMouseDown={e => e.stopPropagation()}><div className="modal-symbol"><Shield size={25} /></div><h2 id="confirm-title">Confirm strategy changes</h2><p>These settings change capital allocation, mode, or deterministic risk limits. They will be saved to the server and used for future cycles.</p><div className="modal-actions"><button ref={cancelRef} className="button button-outline" onClick={() => setConfirmOpen(false)}>Cancel</button><button className="button button-primary" disabled={busy} onClick={confirmSave}>Confirm changes</button></div></div></div>}
  </div>
}
