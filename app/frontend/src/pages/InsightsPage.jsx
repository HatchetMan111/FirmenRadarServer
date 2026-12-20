import { useCallback, useEffect, useState } from 'react'
import {
  Sparkles,
  RefreshCw,
  CheckCheck,
  Check,
  TriangleAlert,
  Info,
  ExternalLink,
  Bot,
  Eye,
  Clock,
  Wallet,
  Activity,
  ShieldAlert,
  Lightbulb,
  Filter,
} from 'lucide-react'
import { api } from '../api'
import { Badge, Card, EmptyState, ErrorBanner, Skeleton, Spinner } from '../components/ui'
import { fmtDateTime, fmtRelative } from '../format'

const SEVERITY_ICON = { critical: ShieldAlert, warning: TriangleAlert, info: Info, positive: Lightbulb }

function SeverityBadge({ severity }) {
  const tone = severity === 'critical' ? 'red' : severity === 'warning' ? 'amber' : 'blue'
  const label = severity === 'critical' ? 'Kritisch' : severity === 'warning' ? 'Warnung' : 'Info'
  return <Badge tone={tone}>{label}</Badge>
}

export default function InsightsPage({ meta, toast, openCompany, navigate, refreshMeta }) {
  const [feed, setFeed] = useState(null)
  const [watchlist, setWatchlist] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')
  const [category, setCategory] = useState('all')
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [readingId, setReadingId] = useState(null)

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true)
    setError('')
    try {
      const params = new URLSearchParams()
      if (category !== 'all') params.set('category', category)
      if (unreadOnly) params.set('unread_only', 'true')
      const [ins, wl] = await Promise.all([
        api(`/api/insights?limit=300${params.toString() ? `&${params.toString()}` : ''}`),
        api('/api/watchlist'),
      ])
      setFeed(ins)
      setWatchlist(wl.items || [])
    } catch (err) {
      setError(err.message)
    } finally {
      if (!silent) setLoading(false)
    }
  }, [category, unreadOnly])

  useEffect(() => {
    load()
  }, [load])

  const runAgent = async () => {
    setBusy('run')
    try {
      const res = await api('/api/insights/run', { method: 'POST' })
      toast(`Insight Agent geprüft: ${res.companies} Unternehmen, ${res.insights} aktive Regel-Hinweise`, 'success')
      await load(true)
      refreshMeta?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const readAll = async () => {
    if (!window.confirm('Alle Hinweise und Änderungen als gelesen markieren?')) return
    setBusy('all')
    try {
      const res = await api('/api/insights/read-all', { method: 'POST' })
      toast(`${res.insights} Hinweise und ${res.changes} Änderungen als gelesen markiert`, 'success')
      await load(true)
      refreshMeta?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusy('')
    }
  }

  const markRead = async (item) => {
    setReadingId(item.id)
    try {
      await api(`/api/insights/${encodeURIComponent(item.id)}/read`, { method: 'POST' })
      await load(true)
      refreshMeta?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setReadingId(null)
    }
  }

  if (loading) {
    return (
      <div className="page">
        <div className="page-head"><Skeleton height={32} width={240} /></div>
        <div className="kpi-grid">
          {[0, 1, 2, 3].map((i) => <Card key={i}><Skeleton height={80} /></Card>)}
        </div>
        <Card><Skeleton height={280} /></Card>
      </div>
    )
  }

  const summary = feed?.summary || { total: 0, unread: 0, critical: 0, warning: 0, info: 0 }
  const categories = feed?.categories || meta?.insight_categories || []
  const items = feed?.items || []

  return (
    <div className="page insights-page">
      <div className="page-head">
        <div>
          <h1>Insight Agent</h1>
          <p>Dein persönlicher Monitoring-Agent: beobachtet Firmen, erkennt Änderungen und Finanzrisiken – automatisch im Hintergrund.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-secondary" onClick={() => load()} disabled={busy !== ''}>
            <RefreshCw size={16} /> Aktualisieren
          </button>
          <button type="button" className="btn btn-primary" onClick={runAgent} disabled={busy !== ''}>
            {busy === 'run' ? <Spinner /> : <Sparkles size={16} />} Agent jetzt prüfen
          </button>
          <button type="button" className="btn btn-ghost" onClick={readAll} disabled={busy !== '' || summary.unread === 0}>
            {busy === 'all' ? <Spinner /> : <CheckCheck size={16} />} Alle gelesen
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => load()} />}

      <div className="kpi-grid">
        <Card className="kpi-card">
          <span className="kpi-icon blue"><Bot size={18} /></span>
          <div>
            <span className="kpi-label">Aktive Hinweise</span>
            <strong className="kpi-value">{summary.total}</strong>
            <span className="kpi-sub">{summary.unread} ungelesen</span>
          </div>
        </Card>
        <Card className="kpi-card">
          <span className="kpi-icon red"><ShieldAlert size={18} /></span>
          <div>
            <span className="kpi-label">Kritisch</span>
            <strong className="kpi-value">{summary.critical}</strong>
            <span className="kpi-sub">insolvenz-/risikorelevante Signale</span>
          </div>
        </Card>
        <Card className="kpi-card">
          <span className="kpi-icon amber"><TriangleAlert size={18} /></span>
          <div>
            <span className="kpi-label">Warnungen</span>
            <strong className="kpi-value">{summary.warning}</strong>
            <span className="kpi-sub">Status, Kapital, Management, Finanzen</span>
          </div>
        </Card>
        <Card className="kpi-card">
          <span className="kpi-icon green"><Eye size={18} /></span>
          <div>
            <span className="kpi-label">Beobachtete Firmen</span>
            <strong className="kpi-value">{watchlist.length}</strong>
            <span className="kpi-sub">automatischer Abgleich alle {meta?.settings?.watch_interval_hours || 24} h</span>
          </div>
        </Card>
      </div>

      <Card className="agent-explain">
        <div className="settings-head">
          <span className="kpi-icon violet"><Bot size={18} /></span>
          <div>
            <h3>So arbeitet der Insight Agent</h3>
            <p className="muted small">
              Der Hintergrund-Worker prüft fällige Watchlist-Firmen quota-schonend über das Registerportal und
              klassifiziert Änderungen (Status, Management, Kapital, Struktur, Dokumente). Zusätzlich werden erfasste
              Finanzkennzahlen regelbasiert auf Risikosignale geprüft (Eigenkapital, Marge, Liquidität, Umsatztrend).
              Alles läuft lokal – kein Cloud-Zugriff.
            </p>
          </div>
        </div>
        <div className="agent-steps">
          <div><span>1</span> Firmen beobachten (Watchlist) &amp; Tags wie <em>kunde</em>, <em>lieferant</em>, <em>mitbewerber</em> pflegen</div>
          <div><span>2</span> Änderungen &amp; Finanzdaten werden laufend ausgewertet und hier priorisiert</div>
          <div><span>3</span> Offene Punkte als gelesen markieren – oder direkt ins Firmenprofil springen</div>
        </div>
      </Card>

      <Card>
        <div className="insight-filter-row">
          <div className="filter-chips">
            <button type="button" className={`chip-btn ${category === 'all' ? 'active' : ''}`} onClick={() => setCategory('all')}>
              Alle
            </button>
            {categories.map((c) => (
              <button key={c.value} type="button" className={`chip-btn ${category === c.value ? 'active' : ''}`} onClick={() => setCategory(c.value)}>
                {c.label}
              </button>
            ))}
          </div>
          <label className="check">
            <input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} />
            <Filter size={14} /> Nur ungelesen
          </label>
        </div>

        {items.length === 0 ? (
          <EmptyState
            icon={Sparkles}
            title="Keine Hinweise in dieser Ansicht"
            text="Beobachte Firmen in der Watchlist, erfasse Finanzdaten oder lade Demo-Daten – der Agent meldet relevante Signale automatisch hier."
          >
            <div className="quick-terms">
              <button type="button" className="chip-btn" onClick={() => navigate('watchlist')}>Zur Watchlist</button>
              <button type="button" className="chip-btn" onClick={runAgent}>Agent jetzt prüfen</button>
            </div>
          </EmptyState>
        ) : (
          <ul className="insight-feed">
            {items.map((item) => {
              const Icon = SEVERITY_ICON[item.severity] || Info
              return (
                <li key={item.id} className={`insight-item severity-${item.severity} ${item.read ? 'is-read' : ''}`}>
                  <span className={`insight-icon tone-${item.severity}`}><Icon size={17} /></span>
                  <div className="insight-main">
                    <div className="insight-head">
                      <div className="badge-row">
                        <SeverityBadge severity={item.severity} />
                        <Badge tone="neutral">{item.category_label || item.category}</Badge>
                        {!item.read && <Badge tone="blue">neu</Badge>}
                      </div>
                      <span className="muted small">{fmtDateTime(item.created_at)} · {fmtRelative(item.created_at)}</span>
                    </div>
                    <h4 className="insight-title">{item.title}</h4>
                    <p className="insight-body">{item.body}</p>
                    <div className="insight-actions">
                      {item.company_id && (
                        <button type="button" className="link-btn" onClick={() => openCompany?.(item.company_id)}>
                          <ExternalLink size={14} /> Firmenprofil öffnen
                        </button>
                      )}
                      {!item.read && (
                        <button type="button" className="btn btn-ghost btn-sm" onClick={() => markRead(item)} disabled={readingId === item.id}>
                          {readingId === item.id ? <Spinner size={14} /> : <Check size={14} />} Als gelesen markieren
                        </button>
                      )}
                    </div>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </Card>
    </div>
  )
}
