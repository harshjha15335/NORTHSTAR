import { useState } from 'react'
import { Search } from 'lucide-react'
import { when, type Activity } from '../api'
import { Empty, Panel, Pill, SectionHeading } from './Ui'

const filterTabs = ['ALL', 'CYCLE', 'RISK', 'ORDERS', 'AI'] as const
type FilterTab = typeof filterTabs[number]

export function ActivityView({ events }: { events: Activity[] }) {
  const [filter, setFilter] = useState<FilterTab>('ALL')
  const [query, setQuery] = useState('')

  const filtered = events.filter(e => {
    if (query) {
      const q = query.toLowerCase()
      const matchesMsg = (e.message || '').toLowerCase().includes(q)
      const matchesSym = (e.symbol || '').toLowerCase().includes(q)
      const matchesType = (e.event_type || '').toLowerCase().includes(q)
      if (!matchesMsg && !matchesSym && !matchesType) return false
    }
    if (filter === 'CYCLE') return e.event_type.includes('CYCLE') || e.event_type.includes('SCAN')
    if (filter === 'RISK') return e.event_type.includes('RISK') || e.event_type.includes('FAILED') || e.event_type.includes('REJECT') || e.event_type.includes('ERROR') || e.event_type.includes('KILL_SWITCH')
    if (filter === 'ORDERS') return e.event_type.includes('ORDER') || e.event_type.includes('FILL')
    if (filter === 'AI') return e.event_type.includes('AI') || e.event_type.includes('ANALYSIS')
    return true
  })

  return <div className="view-stack">
    <div className="page-intro">
      <div>
        <div className="eyebrow">EVERY MATERIAL STEP, RECORDED</div>
        <h1>Activity & audit</h1>
        <p>Cycles, decisions, risk checks, and rejected orders remain visible.</p>
      </div>
      <Pill tone="neutral">{events.length} TOTAL EVENTS</Pill>
    </div>

    <Panel>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
        <SectionHeading eyebrow="SERVER AUDIT LOG" title="Event timeline" aside={<span style={{ fontSize: '12px', color: '#888' }}>{filtered.length} shown</span>} />
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
          <div className="search-box" style={{ maxWidth: '220px' }}>
            <Search size={15} />
            <input aria-label="Filter audit events" placeholder="Filter symbol or message" value={query} onChange={e => setQuery(e.target.value)} />
            {query && <button type="button" aria-label="Clear filter" onClick={() => setQuery('')} style={{ background: 'none', border: 'none', color: '#888', cursor: 'pointer', padding: '0 4px' }}>✕</button>}
          </div>
          <div className="tabs" role="tablist" style={{ marginBottom: 0 }}>
            {filterTabs.map(t => (
              <button key={t} type="button" role="tab" aria-selected={filter === t} className={filter === t ? 'active' : ''} onClick={() => setFilter(t)}>{t}</button>
            ))}
          </div>
        </div>
      </div>

      {filtered.length ? (
        <div className="audit-list">
          {filtered.map((event, i) => (
            <div className="audit-event" key={event.event_id ?? `${event.timestamp}-${i}`}>
              <div className="audit-time">{when(event.timestamp)}</div>
              <div className={`audit-symbol ${event.event_type.includes('FAILED') || event.event_type.includes('REJECT') || event.event_type.includes('ERROR') ? 'alert' : ''}`} />
              <div className="audit-body">
                <div className="audit-head">
                  <strong>{event.message || event.event_type.replaceAll('_', ' ')}</strong>
                  <Pill tone={event.event_type.includes('FAILED') || event.event_type.includes('REJECT') || event.event_type.includes('ERROR') ? 'red' : 'neutral'}>
                    {event.event_type.replaceAll('_', ' ')}
                  </Pill>
                </div>
                <div className="audit-meta">
                  {event.symbol && <span>Symbol {event.symbol}</span>}
                  {event.cycle_id && <span>Cycle {event.cycle_id}</span>}
                  {event.proposal_id && <span>Proposal {event.proposal_id}</span>}
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : events.length ? (
        <Empty title="No matching audit events" body={`No events match your current filter (${filter}${query ? ` / "${query}"` : ''}).`} />
      ) : (
        <Empty title="No events recorded" body="The audit log will populate when the application runs its first cycle." />
      )}
    </Panel>
  </div>
}
