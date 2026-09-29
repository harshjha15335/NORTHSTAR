import { useEffect, useMemo, useRef, useState } from 'react'
import { ExternalLink, X } from 'lucide-react'
import { api, inr, number, percent, when, type Position, type Proposal, type ResearchBundle } from '../api'
import './chart-detail.css'

type Holding = Position & { thesis?: string; invalidation_conditions?: string[]; invalidation?: string[] }
type Tab = 'Overview' | 'Proposal' | 'Fundamentals' | 'Technicals' | 'News' | 'Quant' | 'Portfolio impact' | 'Decision' | 'Sources'
const tabs: Tab[] = ['Overview', 'Proposal', 'Fundamentals', 'Technicals', 'News', 'Quant', 'Portfolio impact', 'Decision', 'Sources']
const researchKey: Partial<Record<Tab, keyof ResearchBundle>> = {
  Fundamentals: 'fundamental', Technicals: 'technical', News: 'news', Quant: 'quant',
  'Portfolio impact': 'portfolio_risk', Decision: 'decision', Sources: 'sources',
}
const label = (value: string) => value.replaceAll('_', ' ').replace(/\b\w/g, letter => letter.toUpperCase())
const dated = (value?: string) => {
  const time = value ? Date.parse(value) : NaN
  return Number.isFinite(time) ? time : -Infinity
}
const safeUrl = (value: unknown) => {
  if (typeof value !== 'string') return null
  try {
    const url = new URL(value)
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : null
  } catch { return null }
}
const money = (value: unknown) => value == null || value === '' ? '—' : inr(value as string | number)

function DetailValue({ value }: { value: unknown }) {
  if (value == null || value === '') return <span className="terminal-drawer-muted">NOT RECORDED</span>
  if (typeof value === 'boolean') return <span>{value ? 'YES' : 'NO'}</span>
  if (Array.isArray(value)) return value.length
    ? <div className="terminal-drawer-list">{value.map((item, index) => <div key={index}><DetailValue value={item} /></div>)}</div>
    : <span className="terminal-drawer-muted">NO ENTRIES</span>
  if (typeof value === 'object') return <div className="terminal-drawer-fields">{Object.entries(value as Record<string, unknown>).map(([key, item]) =>
    <div className="terminal-drawer-field" key={key}><span>{label(key)}</span><DetailValue value={item} /></div>)}</div>
  return <span>{String(value)}</span>
}

function Sources({ sources }: { sources: ResearchBundle['sources'] }) {
  if (!sources?.length) return <div className="terminal-drawer-empty">NO SOURCES RECORDED FOR THIS RESEARCH CYCLE</div>
  return <div className="terminal-drawer-sources">{sources.map((source, index) => {
    const entry: Record<string, unknown> = typeof source === 'string' ? { title: source } : source
    const url = safeUrl(entry.url ?? entry.source_reference)
    return <div className="terminal-drawer-source" key={index}>
      <span>SOURCE {String(index + 1).padStart(2, '0')}</span>
      <strong>{String(entry.title ?? entry.name ?? entry.source ?? entry.id ?? 'Reference')}</strong>
      {entry.published_at != null && <small>PUBLISHED {String(entry.published_at)}</small>}
      {entry.retrieved_at != null && <small>RETRIEVED {String(entry.retrieved_at)}</small>}
      {url && <a href={url} target="_blank" rel="noopener noreferrer">OPEN SOURCE <ExternalLink size={13} /></a>}
      {Object.entries(entry).filter(([key]) => !['title', 'name', 'source', 'id', 'url', 'published_at', 'retrieved_at'].includes(key)).length > 0 &&
        <DetailValue value={Object.fromEntries(Object.entries(entry).filter(([key]) => !['title', 'name', 'source', 'id', 'url', 'published_at', 'retrieved_at'].includes(key)))} />}
    </div>
  })}</div>
}

export function StockDetailDrawer({ symbol, bundles, positions, proposals, onAnalyzed, onClose }: {
  symbol: string | null
  bundles: ResearchBundle[]
  positions: Position[]
  proposals: Proposal[]
  onAnalyzed: () => Promise<void>
  onClose: () => void
}) {
  const [tab, setTab] = useState<Tab>('Overview')
  const [analyzing, setAnalyzing] = useState(false)
  const [analysisError, setAnalysisError] = useState('')
  const closeRef = useRef<HTMLButtonElement>(null)
  const previousFocus = useRef<HTMLElement | null>(null)
  const onCloseRef = useRef(onClose)
  onCloseRef.current = onClose
  const normalized = symbol?.toUpperCase() ?? null
  const position = positions.find(item => item.symbol.toUpperCase() === normalized) as Holding | undefined
  const bundle = useMemo(() => bundles.filter(item => item.symbol.toUpperCase() === normalized)
    .sort((a, b) => dated(b.generated_at ?? b.timestamp) - dated(a.generated_at ?? a.timestamp))[0], [bundles, normalized])
  const proposal = useMemo(() => proposals.filter(item => item.symbol.toUpperCase() === normalized)
    .sort((a, b) => dated(b.timestamp) - dated(a.timestamp))[0], [proposals, normalized])

  useEffect(() => { setTab('Overview') }, [normalized])
  useEffect(() => { setAnalysisError('') }, [normalized])
  useEffect(() => {
    if (!normalized) return
    previousFocus.current = document.activeElement as HTMLElement | null
    closeRef.current?.focus()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onCloseRef.current()
      if (event.key !== 'Tab') return
      const dialog = closeRef.current?.closest<HTMLElement>('[role="dialog"]')
      const focusable = dialog?.querySelectorAll<HTMLElement>('button:not([disabled]),a[href],input:not([disabled])')
      if (!focusable?.length) return
      const first = focusable[0], last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
      if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
    }
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('keydown', onKey); previousFocus.current?.focus() }
  }, [normalized])

  if (!normalized) return null
  const quote = position?.current_price ?? (bundle?.quote as { price?: string } | undefined)?.price ?? proposal?.current_price
  const quoteLabel = position?.current_price != null ? 'POSITION MARK' : proposal?.current_price != null ? 'PROPOSAL REFERENCE PRICE' : 'PRICE UNAVAILABLE'
  const invalidation = position?.invalidation_conditions ?? position?.invalidation
  const pnl = position?.unrealized_pnl
  const research = tab === 'Overview' || tab === 'Proposal' ? null : bundle?.[researchKey[tab]!]
  const analyze = async () => {
    setAnalyzing(true); setAnalysisError('')
    try { await api.analyzeSymbol(normalized); await onAnalyzed(); setTab('Decision') }
    catch (error) { setAnalysisError(error instanceof Error ? error.message : String(error)) }
    finally { setAnalyzing(false) }
  }

  return <div className="terminal-drawer-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) onClose() }}>
    <aside className="terminal-drawer" role="dialog" aria-modal="true" aria-label={`${normalized} stock details`}>
      <div className="terminal-drawer-top"><span>// STOCK INTELLIGENCE / NSE</span><button ref={closeRef} type="button" aria-label="Close stock details" onClick={onClose}><X size={20} /></button></div>
      <div className="terminal-drawer-title"><div><h2>{normalized}</h2><span>{position?.company ?? 'NSE EQUITY'}</span></div><div className="terminal-drawer-actions"><button type="button" className="terminal-analyze" disabled={analyzing} onClick={() => void analyze()}>{analyzing ? 'ANALYZING…' : 'ANALYZE'}</button><span className="terminal-drawer-state">{position ? 'OPEN POSITION' : 'RESEARCH FILE'}</span></div></div>
      {analysisError && <div className="terminal-drawer-analysis-error" role="alert">ANALYSIS FAILED · {analysisError}</div>}
      <div className="terminal-drawer-quote"><div><small>{quoteLabel}</small><strong>{money(quote)}</strong></div><div><small>UNREALIZED P&L</small><strong className={pnl == null ? '' : number(pnl) < 0 ? 'terminal-drawer-loss' : 'terminal-drawer-gain'}>{money(pnl)}</strong></div></div>
      <div className="terminal-drawer-tabs" role="tablist" aria-label="Stock detail sections">{tabs.map(item => <button key={item} type="button" role="tab" aria-selected={tab === item} className={tab === item ? 'active' : ''} onClick={() => setTab(item)}>{item.toUpperCase()}</button>)}</div>
      <div className="terminal-drawer-body" role="tabpanel">
        {tab === 'Overview' && <>
          <div className="terminal-drawer-section-title">// POSITION</div>
          {position ? <div className="terminal-drawer-metrics">
            <div><span>QUANTITY</span><strong>{position.quantity}</strong></div><div><span>AVERAGE ENTRY</span><strong>{money(position.average_entry ?? position.average_price)}</strong></div>
            <div><span>MARKET VALUE</span><strong>{money(position.market_value)}</strong></div><div><span>RETURN</span><strong className={number(position.percentage_pnl ?? position.pnl_percentage) < 0 ? 'terminal-drawer-loss' : 'terminal-drawer-gain'}>{position.percentage_pnl == null && position.pnl_percentage == null ? '—' : percent(position.percentage_pnl ?? position.pnl_percentage)}</strong></div>
            <div><span>PORTFOLIO WEIGHT</span><strong>{position.portfolio_weight == null ? '—' : percent(position.portfolio_weight)}</strong></div><div><span>LATEST AI VIEW</span><strong>{position.latest_ai_view ?? '—'}</strong></div>
          </div> : <div className="terminal-drawer-empty">NO OPEN POSITION</div>}
          <div className="terminal-drawer-section-title">// ORIGINAL POSITION THESIS</div>
          <p className="terminal-drawer-prose">{position?.thesis || 'No original position thesis recorded.'}</p>
          <div className="terminal-drawer-section-title">// INVALIDATION CONDITIONS</div>
          {invalidation?.length ? <DetailValue value={invalidation} /> : <p className="terminal-drawer-prose terminal-drawer-muted">No invalidation conditions recorded.</p>}
          <div className="terminal-drawer-section-title">// LATEST PROPOSAL</div>
          {proposal ? <div className="terminal-drawer-proposal"><div><strong>{proposal.action.replaceAll('_', ' ')}</strong><span>{when(proposal.timestamp)}</span></div><p>{proposal.thesis || 'No proposal thesis recorded.'}</p><button type="button" onClick={() => setTab('Proposal')}>VIEW FULL PROPOSAL →</button></div> : <div className="terminal-drawer-empty">NO PROPOSAL RECORDED</div>}
          <div className="terminal-drawer-section-title">// LATEST RESEARCH</div><p className="terminal-drawer-prose">{bundle?.mock === false ? 'LIVE EXTERNAL EVIDENCE' : 'MOCK EVIDENCE'} · PYTHON CALCULATIONS · AI INTERPRETATION · PAPER EXECUTION</p>
          <p className="terminal-drawer-prose">{bundle ? `RECORDED ${when(bundle.generated_at ?? bundle.timestamp)}${bundle.data_freshness?.market_timestamp ? ` · MARKET ${when(bundle.data_freshness.market_timestamp)}` : ''}` : 'No research bundle recorded.'}</p>
        </>}
        {tab === 'Proposal' && (proposal ? <><div className="terminal-drawer-record-date">RECORDED {when(proposal.timestamp)}</div><DetailValue value={proposal} /></> : <div className="terminal-drawer-empty">NO PROPOSAL RECORDED FOR {normalized}</div>)}
        {tab !== 'Overview' && tab !== 'Proposal' && (bundle ? <><div className="terminal-drawer-record-date">RESEARCH CYCLE {when(bundle.generated_at ?? bundle.timestamp)}</div>
          {tab === 'Sources' ? <Sources sources={bundle.sources} /> : research == null || Array.isArray(research) && research.length === 0
            ? <div className="terminal-drawer-empty">NO {tab.toUpperCase()} RECORD FOR THIS CYCLE</div>
            : <DetailValue value={research} />}</> : <div className="terminal-drawer-empty">NO RESEARCH BUNDLE RECORDED FOR {normalized}</div>)}
      </div>
    </aside>
  </div>
}
