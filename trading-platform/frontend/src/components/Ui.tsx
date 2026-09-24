import type { ReactNode } from 'react'
import { ArrowUpRight } from 'lucide-react'
import { number, percent, type Money } from '../api'

export function Panel({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={`panel ${className}`}>{children}</section>
}

export function SectionHeading({ eyebrow, title, aside }: { eyebrow?: string; title: string; aside?: ReactNode }) {
  return <div className="section-heading"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h2>{title}</h2></div>{aside}</div>
}

export function Label({ children }: { children: ReactNode }) { return <span className="eyebrow">{children}</span> }

export function Pill({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'mint' | 'amber' | 'red' }) {
  return <span className={`pill pill-${tone}`}>{children}</span>
}

export function Change({ value, currency = false }: { value: Money | null | undefined; currency?: boolean }) {
  const n = number(value)
  return <span className={n > 0 ? 'positive' : n < 0 ? 'negative' : 'muted'}>{n > 0 ? '+' : ''}{currency ? new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' }).format(n) : percent(n)}</span>
}

export function Empty({ title, body }: { title: string; body: string }) {
  return <div className="empty"><div className="empty-icon"><ArrowUpRight size={20} /></div><strong>{title}</strong><p>{body}</p></div>
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="error-banner"><span><strong>Connection issue</strong> · {message}</span>{onRetry && <button className="text-button" onClick={onRetry}>Retry</button>}</div>
}
