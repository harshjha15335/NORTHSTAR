import { useState } from 'react'
import { BookOpen, ExternalLink, Search } from 'lucide-react'
import { when, type Proposal, type ResearchBundle } from '../api'
import { Empty, Label, Panel, Pill, SectionHeading } from './Ui'

const tabs = ['Fundamentals', 'Technicals', 'News', 'Quant', 'Portfolio impact', 'Final decision', 'Sources'] as const
type Tab = typeof tabs[number]
const keys: Record<Tab, keyof ResearchBundle> = { Fundamentals: 'fundamental', Technicals: 'technical', News: 'news', Quant: 'quant', 'Portfolio impact': 'portfolio_risk', 'Final decision': 'decision', Sources: 'sources' }

function titleize(value: string) { return value.replaceAll('_', ' ').replace(/\b\w/g, letter => letter.toUpperCase()) }

function DataValue({ value, depth = 0 }: { value: unknown; depth?: number }) {
  if (value == null || value === '') return <span className="muted">—</span>
  if (typeof value === 'boolean') return <Pill tone={value ? 'mint' : 'amber'}>{value ? 'Yes' : 'No'}</Pill>
  if (Array.isArray(value)) return value.length ? <div className="value-list">{value.map((item, i) => <div key={i} className="value-list-item">{typeof item === 'object' && item !== null ? <DataValue value={item} depth={depth + 1} /> : String(item)}</div>)}</div> : <span className="muted">No entries</span>
  if (typeof value === 'object') return <div className={`data-fields ${depth > 0 ? 'nested' : ''}`}>{Object.entries(value as Record<string, unknown>).filter(([key]) => !['id', 'raw_payload'].includes(key)).map(([key, val]) => <div className="data-field" key={key}><Label>{titleize(key)}</Label><div><DataValue value={val} depth={depth + 1} /></div></div>)}</div>
  return <span>{String(value)}</span>
}

export function ResearchView({ bundles }: { bundles: ResearchBundle[] }) {
  const [selected, setSelected] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('Fundamentals')
  const [query, setQuery] = useState('')
  const filtered = bundles.filter(b => b.symbol.toLowerCase().includes(query.toLowerCase()))
  const current = bundles.find(b => b.symbol === selected) ?? filtered[0]
  const content = current?.[keys[tab]]
  return <div className="view-stack"><div className="page-intro"><div><div className="eyebrow">EVIDENCE BEFORE EXECUTION</div><h1>Research desk</h1><p>Inspect each analysis layer, its observations, and its source trail.</p></div><Pill tone="amber">{current ? current.mock === false ? 'LIVE EVIDENCE · SAVED SNAPSHOT' : 'MOCK EVIDENCE · SAVED SNAPSHOT' : 'NO EVIDENCE'}</Pill></div>
    <div className="research-layout"><Panel className="research-list"><div className="search-box"><Search size={17} /><input aria-label="Search research" placeholder="Search NSE symbol" value={query} onChange={e => setQuery(e.target.value)} />{query && <button type="button" aria-label="Clear search" onClick={() => setQuery('')} style={{ background: 'none', border: 'none', color: '#888', cursor: 'pointer', padding: '0 4px' }}>✕</button>}</div><div className="research-items">{filtered.length ? filtered.map(b => <button key={b.symbol} className={`research-item ${current?.symbol === b.symbol ? 'selected' : ''}`} onClick={() => { setSelected(b.symbol); setTab('Fundamentals') }}><div><strong>{b.symbol}</strong><span>{when(b.generated_at ?? b.timestamp)}</span></div><BookOpen size={17} /></button>) : <div className="list-empty">{query ? <>No results for "{query}".<br /><button type="button" className="text-button" onClick={() => setQuery('')} style={{ marginTop: '0.5rem', color: '#49c9ad', background: 'none', border: 'none', cursor: 'pointer', textDecoration: 'underline' }}>Clear filter</button></> : 'No research found.'}</div>}</div></Panel>
      <Panel className="research-detail">{current ? <><SectionHeading eyebrow={`NSE / ${current.symbol}`} title={`${current.symbol} research file`} aside={<span className="timestamp">Recorded {when(current.generated_at ?? current.timestamp)}</span>} /><div className="tabs" role="tablist">{tabs.map(t => <button role="tab" aria-selected={tab === t} className={tab === t ? 'active' : ''} onClick={() => setTab(t)} key={t}>{t}</button>)}</div><div className="research-content" role="tabpanel">{content == null || (Array.isArray(content) && !content.length) ? <Empty title="No record for this layer" body="This analysis has not been recorded for the selected research cycle." /> : tab === 'Sources' && Array.isArray(content) ? <div className="sources-list">{content.map((s, i) => { const source = typeof s === 'string' ? { title: s } : s; let url: string | undefined; if (typeof (source.url ?? source.source_reference) === 'string') { try { const parsed = new URL(String(source.url ?? source.source_reference)); if (['http:', 'https:'].includes(parsed.protocol)) url = parsed.href } catch { /* Untrusted source URL */ } } return <div key={i} className="source-card"><div><Label>SOURCE {String(i + 1).padStart(2, '0')}</Label><strong>{String(source.title ?? source.name ?? source.source ?? source.id ?? 'Reference')}</strong><small>{String(source.published_at ?? source.retrieved_at ?? '')}</small></div>{url && <a href={url} target="_blank" rel="noopener noreferrer" aria-label="Open source"><ExternalLink size={17} /></a>}</div> })}</div> : <DataValue value={content as Proposal | Record<string, unknown>} />}</div></> : query ? <Empty title="No matching research file" body={`No saved research file matches "${query}". Clear the search query to view all available files.`} /> : <Empty title="No research snapshots" body="Run an agent cycle to generate and save structured research for the configured universe." />}</Panel></div>
  </div>
}
