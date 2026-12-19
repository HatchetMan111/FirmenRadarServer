import { useCallback, useEffect, useState } from 'react'
import {
  Building2,
  Search as SearchIcon,
  Eye,
  Bell,
  ArrowRight,
  Sparkles,
  Database,
  Clock,
  TrendingUp,
  MapPin,
  PieChart as PieIcon,
  Scale,
} from 'lucide-react'
import { api } from '../api'
import { Card, ErrorBanner, EmptyState, Skeleton, Badge, Spinner } from '../components/ui'
import Chart from '../components/Chart'
import { trendOption, hbarOption, donutOption, gaugeOption } from '../charts'
import { FIELD_LABELS, fmtDateTime, fmtRelative, formatChangeValue } from '../format'

export default function Dashboard({ meta, navigate, openSearch, toast, dark, refreshMeta }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [seeding, setSeeding] = useState(false)

  const load = useCallback(async () => {
    setError('')
    try {
      const result = await api('/api/stats/dashboard?days=30')
      setData(result)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const seedDemo = async () => {
    setSeeding(true)
    try {
      const res = await api('/api/demo/seed', { method: 'POST' })
      toast(`${res.companies} Demo-Unternehmen geladen`, 'success')
      await load()
      refreshMeta?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setSeeding(false)
    }
  }

  if (loading) {
    return (
      <div className="page">
        <div className="page-head">
          <div>
            <Skeleton height={30} width={220} />
            <Skeleton height={16} width={320} style={{ marginTop: 10 }} />
          </div>
        </div>
        <div className="kpi-grid">
          {[0, 1, 2, 3].map((i) => (
            <Card key={i} className="kpi-card">
              <Skeleton height={14} width="50%" />
              <Skeleton height={34} width="40%" style={{ marginTop: 14 }} />
              <Skeleton height={12} width="70%" style={{ marginTop: 12 }} />
            </Card>
          ))}
        </div>
        <Card className="chart-card">
          <Skeleton height={280} />
        </Card>
      </div>
    )
  }

  if (error && !data) {
    return (
      <div className="page">
        <ErrorBanner message={error} onRetry={load} />
      </div>
    )
  }

  const overview = data.overview
  const quota = overview.quota
  const isEmpty = overview.companies_total === 0 && overview.searches_total === 0 && !overview.demo_seeded

  if (isEmpty) {
    return (
      <div className="page">
        <div className="page-head">
          <div>
            <h1>Übersicht</h1>
            <p>Handelsregister-Recherche &amp; Firmenanalyse auf einen Blick.</p>
          </div>
        </div>
        <Card className="onboarding-card">
          <div className="onboarding-icon">
            <Sparkles size={26} />
          </div>
          <h2>Willkommen bei FirmenRadar</h2>
          <p>
            Noch sind keine Unternehmen erfasst. Starte mit einer Firmensuche im Handelsregister – oder lade
            Demo-Daten, um Dashboard und Auswertungen sofort auszuprobieren.
          </p>
          <div className="onboarding-actions">
            <button type="button" className="btn btn-primary" onClick={() => navigate('search')}>
              <SearchIcon size={17} /> Erste Firma suchen
            </button>
            <button type="button" className="btn btn-secondary" onClick={seedDemo} disabled={seeding}>
              {seeding ? <Spinner /> : <Database size={17} />} Demo-Daten laden
            </button>
          </div>
          <div className="onboarding-note">
            <Clock size={14} /> Das Registerportal erlaubt max. 60 Abrufe/Stunde. FirmenRadar cacht Suchen und
            verwaltet das Kontingent automatisch ({quota.limit} Live-Suchen/Std.).
          </div>
        </Card>
      </div>
    )
  }

  const breakdowns = data.breakdowns || {}
  const series = data.timeseries?.series?.length ? data.timeseries.series : []

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Übersicht</h1>
          <p>Handelsregister-Recherche &amp; Firmenanalyse der letzten 30 Tage.</p>
        </div>
        <div className="page-actions">
          {overview.demo_seeded && <Badge tone="amber">Demo-Daten aktiv</Badge>}
          <button type="button" className="btn btn-primary" onClick={() => navigate('search')}>
            <SearchIcon size={17} /> Neue Suche
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <div className="kpi-grid">
        <Card className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Erfasste Unternehmen</span>
            <span className="kpi-icon blue">
              <Building2 size={18} />
            </span>
          </div>
          <div className="kpi-value">{overview.companies_total.toLocaleString('de-DE')}</div>
          <div className="kpi-sub">+{overview.companies_new} in 30 Tagen</div>
        </Card>
        <Card className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Suchen (30 Tage)</span>
            <span className="kpi-icon violet">
              <TrendingUp size={18} />
            </span>
          </div>
          <div className="kpi-value">{overview.searches_total.toLocaleString('de-DE')}</div>
          <div className="kpi-sub">
            {overview.searches_live} live · {overview.searches_cached} aus Cache ({overview.cache_hit_rate}%)
          </div>
        </Card>
        <Card className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Beobachtungsliste</span>
            <span className="kpi-icon green">
              <Eye size={18} />
            </span>
          </div>
          <div className="kpi-value">{overview.watchlist_total}</div>
          <div className="kpi-sub">{overview.changes_open} offene Änderungen</div>
        </Card>
        <Card className="kpi-card">
          <div className="kpi-top">
            <span className="kpi-label">Erkannte Änderungen</span>
            <span className="kpi-icon amber">
              <Bell size={18} />
            </span>
          </div>
          <div className="kpi-value">{overview.changes_total}</div>
          <div className="kpi-sub">
            {overview.portal_errors_24h > 0
              ? `${overview.portal_errors_24h} Portal-Fehler (24 h)`
              : `${overview.portal_requests_24h} Portal-Abrufe (24 h)`}
          </div>
        </Card>
      </div>

      <div className="grid-main-side">
        <Card className="chart-card">
          <div className="chart-head">
            <div>
              <h3>Aktivität der letzten 30 Tage</h3>
              <p>Suchen (live vs. Cache), neue Unternehmen und Änderungen</p>
            </div>
          </div>
          {series.length ? (
            <Chart option={trendOption(series, dark)} height={290} label="Aktivitätsverlauf" />
          ) : (
            <EmptyState icon={TrendingUp} title="Noch keine Aktivität" text="Starte eine Suche, um den Verlauf zu sehen." />
          )}
        </Card>
        <Card className="quota-card">
          <div className="chart-head">
            <div>
              <h3>Portal-Kontingent</h3>
              <p>Live-Suchen in der letzten Stunde</p>
            </div>
          </div>
          <Chart option={gaugeOption(quota, dark)} height={165} label="Quota-Auslastung" />
          <div className="quota-stats">
            <div>
              <span className="quota-num">{quota.remaining}</span>
              <span className="quota-label">frei</span>
            </div>
            <div>
              <span className="quota-num">{quota.used}</span>
              <span className="quota-label">genutzt</span>
            </div>
            <div>
              <span className="quota-num">{quota.limit}</span>
              <span className="quota-label">Limit/h</span>
            </div>
          </div>
          {quota.reset_at && <p className="muted small">Nächste Freigabe: {fmtRelative(quota.reset_at)}</p>}
          <p className="quota-hint">
            Treffer aus dem Cache verbrauchen kein Kontingent. Portal-Limit: max. 60 Abrufe/Stunde.
          </p>
        </Card>
      </div>

      <div className="chart-grid-3">
        <Card className="chart-card">
          <div className="chart-head">
            <div>
              <h3>Bundesländer</h3>
              <p>Erfasste Unternehmen nach Sitz</p>
            </div>
            <span className="chip-icon">
              <MapPin size={15} />
            </span>
          </div>
          {breakdowns.state?.length ? (
            <Chart option={hbarOption(breakdowns.state.slice(0, 8), dark, '#38bdf8')} height={250} label="Bundesländer" />
          ) : (
            <EmptyState icon={MapPin} title="Keine Daten" />
          )}
        </Card>
        <Card className="chart-card">
          <div className="chart-head">
            <div>
              <h3>Registerarten</h3>
              <p>HRA, HRB, GnR, VR, PR &amp; Co.</p>
            </div>
            <span className="chip-icon">
              <PieIcon size={15} />
            </span>
          </div>
          {breakdowns.register_type?.length ? (
            <Chart option={donutOption(breakdowns.register_type, dark)} height={250} label="Registerarten" />
          ) : (
            <EmptyState icon={PieIcon} title="Keine Daten" />
          )}
        </Card>
        <Card className="chart-card">
          <div className="chart-head">
            <div>
              <h3>Rechtsformen</h3>
              <p>Verteilung nach Firmenform</p>
            </div>
            <span className="chip-icon">
              <Scale size={15} />
            </span>
          </div>
          {breakdowns.legal_form?.length ? (
            <Chart option={hbarOption(breakdowns.legal_form.slice(0, 8), dark, '#a78bfa')} height={250} label="Rechtsformen" />
          ) : (
            <EmptyState icon={Scale} title="Keine Daten" />
          )}
        </Card>
      </div>

      <div className="grid-2">
        <Card>
          <div className="section-head-row">
            <div>
              <h3>Letzte Änderungen</h3>
              <p className="muted small">Automatisch erkannt bei beobachteten Firmen</p>
            </div>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate('watchlist')}>
              Alle ansehen <ArrowRight size={15} />
            </button>
          </div>
          {overview.recent_changes?.length ? (
            <div className="change-list">
              {overview.recent_changes.slice(0, 5).map((c) => (
                <div className="change-item" key={c.id}>
                  <div className="change-head">
                    <span className="change-company">{c.company_name}</span>
                    <span className="muted small">{fmtRelative(c.detected_at)}</span>
                  </div>
                  <div className="change-meta">
                    <Badge tone="amber">{FIELD_LABELS[c.field] || c.field}</Badge>
                    <span className="change-inline">
                      {formatChangeValue(c.field, c.old_value)} → <b>{formatChangeValue(c.field, c.new_value)}</b>
                    </span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState icon={Bell} title="Keine Änderungen" text="Beobachte Unternehmen, um Änderungen zu erkennen." />
          )}
        </Card>
        <Card>
          <div className="section-head-row">
            <div>
              <h3>Letzte Suchen</h3>
              <p className="muted small">Klicke einen Begriff, um erneut zu suchen</p>
            </div>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate('history')}>
              Verlauf <ArrowRight size={15} />
            </button>
          </div>
          {overview.recent_searches?.length ? (
            <div className="search-list">
              {overview.recent_searches.slice(0, 6).map((s) => (
                <button
                  type="button"
                  className="search-row"
                  key={s.id}
                  onClick={() => openSearch(s.q)}
                >
                  <span className="search-row-main">
                    <SearchIcon size={15} />
                    <span className="search-term">{s.q || '—'}</span>
                  </span>
                  <span className="search-row-meta">
                    <Badge tone={s.cached ? 'violet' : 'blue'}>{s.cached ? 'Cache' : 'Live'}</Badge>
                    <span className="muted small">{s.result_count} Treffer</span>
                    <span className="muted small">{fmtRelative(s.ts)}</span>
                  </span>
                </button>
              ))}
            </div>
          ) : (
            <EmptyState icon={SearchIcon} title="Noch keine Suchen" text="Starte eine Firmensuche." />
          )}
        </Card>
      </div>
    </div>
  )
}
