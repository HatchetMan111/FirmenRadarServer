import { useCallback, useEffect, useState } from 'react'
import {
  BarChart3,
  Download,
  Building2,
  TrendingUp,
  Bell,
  RefreshCw,
  MapPin,
  Landmark,
  PieChart as PieIcon,
  Scale,
  CircleDot,
  Search as SearchIcon,
} from 'lucide-react'
import { api } from '../api'
import { Card, EmptyState, ErrorBanner, Skeleton } from '../components/ui'
import Chart from '../components/Chart'
import { trendOption, hbarOption, donutOption } from '../charts'

const RANGES = [
  { days: 7, label: '7 Tage' },
  { days: 30, label: '30 Tage' },
  { days: 90, label: '90 Tage' },
]

export default function Analytics({ dark }) {
  const [days, setDays] = useState(30)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async (rangeDays) => {
    setLoading(true)
    setError('')
    try {
      const res = await api(`/api/stats/dashboard?days=${rangeDays}`)
      setData(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(days)
  }, [days, load])

  const overview = data?.overview
  const breakdowns = data?.breakdowns || {}
  const series = data?.timeseries?.series || []

  const chartOrEmpty = (items, builder, icon, label, emptyText = 'Noch keine Daten vorhanden.') =>
    items?.length ? (
      <Chart option={builder(items)} height={270} label={label} />
    ) : (
      <EmptyState icon={icon} title="Keine Daten" text={emptyText} />
    )

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1>Auswertung</h1>
          <p>Gesammelte Handelsregister-Daten grafisch auswerten und exportieren.</p>
        </div>
        <div className="page-actions">
          <div className="segmented" role="group" aria-label="Zeitraum">
            {RANGES.map((r) => (
              <button
                key={r.days}
                type="button"
                className={days === r.days ? 'active' : ''}
                onClick={() => setDays(r.days)}
              >
                {r.label}
              </button>
            ))}
          </div>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => load(days)} aria-label="Neu laden">
            <RefreshCw size={15} />
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={() => load(days)} />}

      {loading && !data ? (
        <div className="kpi-grid">
          {[0, 1, 2, 3].map((i) => (
            <Card key={i} className="kpi-card">
              <Skeleton height={14} width="50%" />
              <Skeleton height={34} width="40%" style={{ marginTop: 14 }} />
            </Card>
          ))}
        </div>
      ) : overview ? (
        <>
          <div className="kpi-grid">
            <Card className="kpi-card">
              <div className="kpi-top">
                <span className="kpi-label">Suchen ({days} Tage)</span>
                <span className="kpi-icon blue">
                  <TrendingUp size={18} />
                </span>
              </div>
              <div className="kpi-value">{overview.searches_total.toLocaleString('de-DE')}</div>
              <div className="kpi-sub">
                {overview.searches_live} live · {overview.searches_cached} Cache ({overview.cache_hit_rate}%)
              </div>
            </Card>
            <Card className="kpi-card">
              <div className="kpi-top">
                <span className="kpi-label">Unternehmen</span>
                <span className="kpi-icon violet">
                  <Building2 size={18} />
                </span>
              </div>
              <div className="kpi-value">{overview.companies_total.toLocaleString('de-DE')}</div>
              <div className="kpi-sub">+{overview.companies_new} neu im Zeitraum</div>
            </Card>
            <Card className="kpi-card">
              <div className="kpi-top">
                <span className="kpi-label">Erkannte Änderungen</span>
                <span className="kpi-icon amber">
                  <Bell size={18} />
                </span>
              </div>
              <div className="kpi-value">{overview.changes_total}</div>
              <div className="kpi-sub">{overview.changes_open} noch offen</div>
            </Card>
            <Card className="kpi-card">
              <div className="kpi-top">
                <span className="kpi-label">Beobachtete Firmen</span>
                <span className="kpi-icon green">
                  <CircleDot size={18} />
                </span>
              </div>
              <div className="kpi-value">{overview.watchlist_total}</div>
              <div className="kpi-sub">
                Quota: {overview.quota.used}/{overview.quota.limit} Live-Abrufe/h
              </div>
            </Card>
          </div>

          <div className="export-row">
            <span className="muted small">
              <Download size={14} /> Export:
            </span>
            <a className="btn btn-secondary btn-sm" href="/api/export?kind=companies&fmt=csv" download>
              Unternehmen CSV
            </a>
            <a className="btn btn-secondary btn-sm" href="/api/export?kind=watchlist&fmt=csv" download>
              Watchlist CSV
            </a>
            <a className="btn btn-secondary btn-sm" href="/api/export?kind=changes&fmt=csv" download>
              Änderungen CSV
            </a>
            <a className="btn btn-ghost btn-sm" href="/api/export?kind=companies&fmt=json" download>
              JSON
            </a>
          </div>

          <Card className="chart-card chart-wide">
            <div className="chart-head">
              <div>
                <h3>Entwicklung ({days} Tage)</h3>
                <p>Live-Suchen, Cache-Treffer, neue Unternehmen und Änderungen</p>
              </div>
            </div>
            {series.length ? (
              <Chart option={trendOption(series, dark)} height={300} label="Entwicklung" />
            ) : (
              <EmptyState icon={TrendingUp} title="Keine Daten" />
            )}
          </Card>

          <div className="chart-grid-2">
            <Card className="chart-card">
              <div className="chart-head">
                <div>
                  <h3>Unternehmen nach Bundesland</h3>
                  <p>Alle erfassten Firmen</p>
                </div>
                <span className="chip-icon">
                  <MapPin size={15} />
                </span>
              </div>
              {chartOrEmpty(breakdowns.state?.slice(0, 10), (items) => hbarOption(items, dark, '#38bdf8'), MapPin, 'Bundesländer')}
            </Card>
            <Card className="chart-card">
              <div className="chart-head">
                <div>
                  <h3>Top Registergerichte</h3>
                  <p>Verteilung nach Amtsgericht</p>
                </div>
                <span className="chip-icon">
                  <Landmark size={15} />
                </span>
              </div>
              {chartOrEmpty(breakdowns.court?.slice(0, 10), (items) => hbarOption(items, dark, '#818cf8'), Landmark, 'Registergerichte')}
            </Card>
            <Card className="chart-card">
              <div className="chart-head">
                <div>
                  <h3>Registerarten</h3>
                  <p>HRA, HRB, GnR, VR, PR, GsR</p>
                </div>
                <span className="chip-icon">
                  <PieIcon size={15} />
                </span>
              </div>
              {chartOrEmpty(breakdowns.register_type, (items) => donutOption(items, dark), PieIcon, 'Registerarten')}
            </Card>
            <Card className="chart-card">
              <div className="chart-head">
                <div>
                  <h3>Status</h3>
                  <p>Aktive und gelöschte Einträge</p>
                </div>
                <span className="chip-icon">
                  <CircleDot size={15} />
                </span>
              </div>
              {chartOrEmpty(breakdowns.status, (items) => donutOption(items, dark), CircleDot, 'Status')}
            </Card>
            <Card className="chart-card">
              <div className="chart-head">
                <div>
                  <h3>Rechtsformen</h3>
                  <p>Heuristisch aus dem Firmennamen</p>
                </div>
                <span className="chip-icon">
                  <Scale size={15} />
                </span>
              </div>
              {chartOrEmpty(breakdowns.legal_form?.slice(0, 12), (items) => hbarOption(items, dark, '#a78bfa'), Scale, 'Rechtsformen')}
            </Card>
            <Card className="chart-card">
              <div className="chart-head">
                <div>
                  <h3>Top Sitze</h3>
                  <p>Firmensitze nach Ort</p>
                </div>
                <span className="chip-icon">
                  <Building2 size={15} />
                </span>
              </div>
              {chartOrEmpty(breakdowns.city?.slice(0, 10), (items) => hbarOption(items, dark, '#34d399'), Building2, 'Sitze')}
            </Card>
          </div>

          <Card className="chart-card">
            <div className="chart-head">
              <div>
                <h3>Top Suchbegriffe</h3>
                <p>Häufigste Suchanfragen im Zeitraum</p>
              </div>
              <span className="chip-icon">
                <SearchIcon size={15} />
              </span>
            </div>
            {overview.top_terms?.length ? (
              <Chart
                option={hbarOption(overview.top_terms.map((t) => ({ label: t.term, value: t.count })), dark, '#f59e0b', 28)}
                height={260}
                label="Top Suchbegriffe"
              />
            ) : (
              <EmptyState icon={SearchIcon} title="Keine Suchanfragen" text="Starte eine Suche, um Begriffe auszuwerten." />
            )}
          </Card>
        </>
      ) : !loading && !error ? (
        <Card>
          <EmptyState
            icon={BarChart3}
            title="Noch keine Auswertungsdaten"
            text="Suche Firmen oder lade in den Einstellungen Demo-Daten, um die Diagramme zu füllen."
          />
        </Card>
      ) : null}
    </div>
  )
}
