import { useCallback, useEffect, useRef, useState } from 'react'
import { Pause, Play, RotateCw, Square, X } from 'lucide-react'
import { api, time, type Activity, type Dashboard, type Order, type Proposal, type ResearchBundle, type Settings } from './api'
import { DashboardView } from './components/DashboardView'
import { ResearchView } from './components/ResearchView'
import { ActivityView } from './components/ActivityView'
import { OrdersView } from './components/OrdersView'
import { AnalyticsView } from './components/AnalyticsView'
import { SettingsView } from './components/SettingsView'
import { StockDetailDrawer } from './components/StockDetailDrawer'

const navigation = [{ id: 'overview', label: 'Overview' }, { id: 'research', label: 'Research' }, { id: 'orders', label: 'Proposals & orders' }, { id: 'activity', label: 'Activity & audit' }, { id: 'analytics', label: 'Analytics' }, { id: 'settings', label: 'Settings' }]

function parseHashView(): string {
  if (typeof window === 'undefined') return 'overview'
  const hash = window.location.hash.replace(/^#\/?/, '').toLowerCase()
  const valid = ['overview', 'research', 'orders', 'activity', 'analytics', 'settings']
  return valid.includes(hash) ? hash : 'overview'
}

export default function App() {
  const [view, setViewState] = useState<string>(parseHashView)
  const setView = useCallback((nextView: string) => {
    setViewState(nextView)
    if (typeof window !== 'undefined' && window.location.hash !== `#${nextView}`) {
      window.location.hash = `#${nextView}`
    }
  }, [])

  useEffect(() => {
    const onHashChange = () => setViewState(parseHashView())
    window.addEventListener('hashchange', onHashChange)
    window.addEventListener('popstate', onHashChange)
    return () => {
      window.removeEventListener('hashchange', onHashChange)
      window.removeEventListener('popstate', onHashChange)
    }
  }, [])

  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [research, setResearch] = useState<ResearchBundle[]>([])
  const [events, setEvents] = useState<Activity[]>([])
  const [proposals, setProposals] = useState<Proposal[]>([])
  const [orders, setOrders] = useState<Order[]>([])
  const [settings, setSettings] = useState<Settings | null>(null)
  const [busy, setBusy] = useState(false)
  const [controlBusy, setControlBusy] = useState(false)
  const [killBusy, setKillBusy] = useState(false)
  const [error, setError] = useState('')
  const [offline, setOffline] = useState(false)
  const [notice, setNotice] = useState('')
  const [selectedSymbol, setSelectedSymbol] = useState<string | null>(null)
  const revision = useRef(0)
  const refresh = useCallback(async () => {
    const id = ++revision.current
    const result = await Promise.allSettled([api.dashboard(), api.research(), api.activity(), api.proposals(), api.orders(), api.settings()])
    if (id !== revision.current) return
    const [d, r, a, p, o, s] = result
    if (d.status === 'fulfilled') setDashboard(d.value)
    if (r.status === 'fulfilled') setResearch(r.value)
    if (a.status === 'fulfilled') setEvents(a.value)
    if (p.status === 'fulfilled') setProposals(p.value)
    if (o.status === 'fulfilled') setOrders(o.value)
    if (s.status === 'fulfilled') setSettings(current => JSON.stringify(current) === JSON.stringify(s.value) ? current : s.value)
    setOffline(result.some(item => item.status === 'rejected'))
  }, [])
  useEffect(() => { void refresh(); const timer = setInterval(() => void refresh(), 2000); return () => { clearInterval(timer); revision.current++ } }, [refresh])
  async function action(work: () => Promise<unknown>, success: string) {
    setBusy(true); setError(''); setNotice('')
    try { await work(); setNotice(success); await refresh(); return true }
    catch (err) { await refresh(); setError(err instanceof Error ? err.message : String(err)); return false }
    finally { setBusy(false) }
  }
  async function control(command: 'START' | 'PAUSE' | 'STOP') {
    setControlBusy(true); setError('')
    try { await api.agentControl(command); await refresh(); setNotice(command === 'START' ? 'Scheduled research enabled. Run now starts an immediate cycle.' : command === 'PAUSE' ? 'Scheduled research paused. Any active cycle will finish.' : 'Agent stopped. Kill switch enabled; holdings retained.') }
    catch (err) { setError(err instanceof Error ? err.message : String(err)) }
    finally { setControlBusy(false) }
  }
  async function kill() {
    if (!dashboard || killBusy) return
    const enabled = !dashboard.kill_switch
    if (!enabled && !window.confirm('Disable the kill switch and allow paper orders again?')) return
    setKillBusy(true); setError('')
    try { await api.killSwitch(enabled); await refresh(); setNotice(enabled ? 'Kill switch enabled. No new orders; holdings retained.' : 'Kill switch disabled. Paper risk checks still apply.') }
    catch (err) { setError(err instanceof Error ? err.message : String(err)) }
    finally { setKillBusy(false) }
  }
  const runNow = () => action(async () => { const result = await api.runCycle(); if (result.status === 'FAILED') throw new Error(String(result.error || 'Cycle failed; inspect audit log.')) }, 'Cycle complete. Decisions and checks recorded.')
  const approveOrReject = (id: string, choice: 'approve' | 'reject') => {
    if (choice === 'approve' && !window.confirm('Approve after fresh server-side risk checks?')) return
    void action(async () => { const result = choice === 'approve' ? await api.approve(id) : await api.reject(id); if (choice === 'approve' && result.status !== 'FILLED') throw new Error(`Execution ${result.status}. Review the updated risk checks.`) }, choice === 'approve' ? 'Authorized paper order filled.' : 'Proposal rejected.')
  }
  const state = offline ? 'OFFLINE' : dashboard?.kill_switch ? 'STOPPED' : dashboard?.agent_status || 'CONNECTING'
  return <div className="terminal-shell">
    <header className="terminal-header"><div className="terminal-brand">NORTHSTAR <span>/ AI TRADER</span><i className={`status-led ${state === 'RUNNING' ? 'on' : ''}`} /><small>{state}</small></div><div className="terminal-header-meta"><span className="mode-tag">{dashboard?.mode || 'PAPER'}</span><span className="mock-tag">{dashboard?.data_mode || 'MOCK'} DATA</span><span>UPDATED <b>{time(dashboard?.last_refreshed)}</b></span><button aria-label="Refresh data" onClick={() => void refresh()}><RotateCw size={13} /></button></div></header>
    <div className="terminal-toolbar"><nav aria-label="Main navigation">{navigation.map(item => <button key={item.id} className={view === item.id ? 'selected' : ''} onClick={() => setView(item.id)}>{item.label}</button>)}</nav><div className="agent-controls"><button disabled={!dashboard || controlBusy || dashboard.kill_switch || !!settings?.scheduler_enabled} onClick={() => void control('START')}><Play size={11} />Start agent</button><button disabled={!dashboard || controlBusy || !settings?.scheduler_enabled} onClick={() => void control('PAUSE')}><Pause size={11} />Pause agent</button><button disabled={!dashboard || controlBusy || dashboard.kill_switch} onClick={() => void control('STOP')}><Square size={10} />Stop agent</button><button className="run-now" disabled={!dashboard || busy || dashboard.kill_switch || dashboard.agent_status === 'RUNNING'} onClick={() => void runNow()}>{busy ? 'Running…' : 'Run now'}</button></div></div>
    {(error || offline || notice) && <div className={`terminal-message ${error || offline ? 'warning' : ''}`} role="status"><span>{offline ? `PROVIDER OFFLINE / cached state shown. Last successful mark: ${time(dashboard?.last_refreshed)}. ` : ''}{error || notice}</span><button aria-label="Dismiss notification" onClick={() => { setError(''); setNotice('') }}><X size={12} /></button></div>}
    <main className="terminal-main">{dashboard ? <>
      {view === 'overview' && <DashboardView data={dashboard} events={events} orders={orders} proposals={proposals} onStock={setSelectedSymbol} onNavigate={setView} />}
      {view === 'research' && <ResearchView bundles={research} />}
      {view === 'orders' && <OrdersView proposals={proposals} orders={orders} onDecision={approveOrReject} busy={busy} />}
      {view === 'activity' && <ActivityView events={events} />}
      {view === 'analytics' && <AnalyticsView analytics={dashboard.analytics} portfolio={dashboard.portfolio} universe={settings?.universe ?? []} />}
      {view === 'settings' && settings && <SettingsView dataMode={dashboard.data_mode} supportedSymbols={dashboard.supported_symbols} settings={settings} onSave={draft => action(() => api.updateSettings({ ...draft, confirm: true }), 'Settings saved.')} busy={busy} />}
    </> : <div className="terminal-loading"><span>// {offline ? 'BACKEND UNAVAILABLE' : 'CONNECTING TO STRATEGY LEDGER'}</span><p>{offline ? 'Start the backend on port 8010. Retrying connection.' : 'Loading portfolio, research and audit state…'}</p></div>}</main>
    <footer className="terminal-footer"><span>NORTHSTAR · NSE CASH EQUITIES · ISOLATED STRATEGY LEDGER · NO REAL MONEY</span><div><span>{dashboard?.kill_switch ? 'KILL SWITCH ENABLED' : settings?.scheduler_enabled ? `MONITOR EVERY ${settings.scheduler_interval_minutes} MIN` : 'SCHEDULER PAUSED'}</span><button className="emergency-stop" disabled={!dashboard || killBusy} onClick={() => void kill()}>{dashboard?.kill_switch ? 'Resume orders' : 'Stop autonomous trading'}</button></div></footer>
    <StockDetailDrawer symbol={selectedSymbol} bundles={research} positions={dashboard?.positions ?? []} proposals={proposals} onAnalyzed={refresh} onClose={() => setSelectedSymbol(null)} />
  </div>
}
