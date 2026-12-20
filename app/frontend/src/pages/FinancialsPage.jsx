import { useEffect, useMemo, useState } from 'react'
import { Wallet, TrendingUp, TriangleAlert, ShieldCheck, ExternalLink, RefreshCw, Info, Calculator } from 'lucide-react'
import { api } from '../api'
import Chart from '../components/Chart'
import { Badge, Card, EmptyState, ErrorBanner, Skeleton, Spinner } from '../components/ui'
import { quadrantOption } from '../charts'
import { fmtMoney, fmtPercent, fmtNumber, riskTone, RISK_LABELS, QUADRANT_LABELS, QUADRANT_TONES } from '../format'

export default function FinancialsPage({ meta, openCompany, navigate, dark }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [quadrantFilter, setQuadrantFilter] = useState('all')
  const [riskFilter, setRiskFilter] = useState('all')
  const [query, setQuery] = useState('')

  const load = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api('/api/financials')
      setData(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const thresholds = data?.thresholds || meta?.financial_thresholds || { equity: 30, margin: 5 }
  const items = data?.items || []

  const points = useMemo(
    () =>
      items
        .filter((it) => it.latest?.metrics?.equity_ratio !== null && it.latest?.metrics?.equity_ratio !== undefined && it.latest?.metrics?.margin !== null && it.latest?.metrics?.margin !== undefined)
        .map((it) => ({
          name: it.company.name,
          label: it.company.name.length > 18 ? `${it.company.name.slice(0, 17)}…` : it.company.name,
          year: it.latest.year,
          x: it.latest.metrics.equity_ratio,
          y: it.latest.metrics.margin,
          quadrant: it.quadrant?.key,
          companyId: it.company.id,
        })),
    [items]
  )
  const option = useMemo(() => quadrantOption(points, thresholds, dark), [points, thresholds, dark])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return items.filter((it) => {
      if (quadrantFilter !== 'all' && it.quadrant?.key !== quadrantFilter) return false
      if (riskFilter !== 'all' && it.risk?.level !== riskFilter) return false
      if (q && !`${it.company.name} ${it.company.seat} ${it.company.state}`.toLowerCase().includes(q)) return false
      return true
    })
  }, [items, quadrantFilter, riskFilter, query])

  if (loading) {
    return (
      <div className="page">
        <div className="page-head"><Skeleton height={32} width={220} /></div>
        <Card><Skeleton height={130} /></Card>
        <Card><Skeleton height={340} /></Card>
      </div>
    )
  }

  const summary = data?.summary || {}

  return (
    <div className="page financials-page">
      <div className="page-head">
        <div>
          <h1>Finanzen</h1>
          <p>Bilanzen &amp; Kennzahlen im Portfolio: Quadranten-Matrix, Risiko-Signale und operative Entwicklung.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-secondary" onClick={load}>
            <RefreshCw size={16} /> Aktualisieren
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      <div className="kpi-grid finance-portfolio-kpis">
        <Card className="kpi-card">
          <span className="kpi-icon blue"><Wallet size={18} /></span>
          <div>
            <span className="kpi-label">Unternehmen mit Finanzdaten</span>
            <strong className="kpi-value">{fmtNumber(summary.companies_with_data)}</strong>
            <span className="kpi-sub">{fmtNumber(summary.statements_total)} Jahresabschlüsse erfasst</span>
          </div>
        </Card>
        <Card className="kpi-card">
          <span className="kpi-icon green"><ShieldCheck size={18} /></span>
          <div>
            <span className="kpi-label">Solide Favoriten</span>
            <strong className="kpi-value">{fmtNumber(summary.quadrant_counts?.favorites || 0)}</strong>
            <span className="kpi-sub">EK-Quote ≥ {fmtNumber(thresholds.equity)} % &amp; Marge ≥ {fmtNumber(thresholds.margin)} %</span>
          </div>
        </Card>
        <Card className="kpi-card">
          <span className="kpi-icon amber"><TrendingUp size={18} /></span>
          <div>
            <span className="kpi-label">Ertragsperlen / Substanzstark</span>
            <strong className="kpi-value">
              {fmtNumber(summary.quadrant_counts?.profit_pearls || 0)} / {fmtNumber(summary.quadrant_counts?.substance || 0)}
            </strong>
            <span className="kpi-sub">Marge vs. Kapitalausstattung</span>
          </div>
        </Card>
        <Card className="kpi-card">
          <span className="kpi-icon red"><TriangleAlert size={18} /></span>
          <div>
            <span className="kpi-label">Erhöhtes Risiko</span>
            <strong className="kpi-value">{fmtNumber(summary.risk_counts?.high || 0)}</strong>
            <span className="kpi-sub">{fmtNumber(summary.risk_counts?.medium || 0)} mittel · {fmtNumber(summary.risk_counts?.low || 0)} gering</span>
          </div>
        </Card>
      </div>

      <p className="panel-hint">
        <Info size={13} /> Kennzahlen werden ausschließlich aus erfassten oder importierten Jahresabschlüssen berechnet.
        Finanzdaten pro Firma im Firmenprofil unter „Finanzen“ ergänzen – das Registerportal enthält keine Bilanzen.
      </p>

      {items.length === 0 ? (
        <Card>
          <EmptyState
            icon={Calculator}
            title="Noch keine Finanzdaten im Portfolio"
            text="Öffne ein Firmenprofil und erfasse unter „Finanzen“ einen Jahresabschluss oder importiere CSV/JSON. Zum Ausprobieren können in den Einstellungen Demo-Daten geladen werden."
          >
            <div className="quick-terms">
              <button type="button" className="chip-btn" onClick={() => navigate('search')}>Firmen suchen</button>
              <button type="button" className="chip-btn" onClick={() => navigate('settings')}>Demo-Daten laden</button>
            </div>
          </EmptyState>
        </Card>
      ) : (
        <>
          <Card>
            <div className="section-head-row">
              <div>
                <h3>Portfolio-Quadranten-Matrix</h3>
                <p className="muted small">
                  Jede Firma mit ihrem aktuellsten Jahresabschluss · Schwellen EK-Quote {fmtNumber(thresholds.equity)} % / Marge {fmtNumber(thresholds.margin)} %
                </p>
              </div>
            </div>
            <Chart
              option={option}
              height={400}
              label="Portfolio-Quadranten-Matrix"
              onClick={(p) => {
                if (p?.dataType === 'node' && p.data?.companyId) openCompany?.(p.data.companyId)
              }}
            />
            <div className="quadrant-legend wide">
              <span><i className="q-dot favorites" /> Solide Favoriten (hohe EK-Quote, hohe Marge)</span>
              <span><i className="q-dot profit_pearls" /> Ertragsperlen (dünne EK, hohe Marge)</span>
              <span><i className="q-dot substance" /> Substanzstark (hohe EK, schwache Marge)</span>
              <span><i className="q-dot critical" /> Kritisch prüfen (beides schwach)</span>
            </div>
          </Card>

          <Card>
            <div className="finance-filter-row">
              <div className="filter-chips">
                <button type="button" className={`chip-btn ${quadrantFilter === 'all' ? 'active' : ''}`} onClick={() => setQuadrantFilter('all')}>
                  Alle ({items.length})
                </button>
                {Object.entries(QUADRANT_LABELS).map(([key, label]) => {
                  const count = items.filter((i) => i.quadrant?.key === key).length
                  if (!count) return null
                  return (
                    <button key={key} type="button" className={`chip-btn ${quadrantFilter === key ? 'active' : ''}`} onClick={() => setQuadrantFilter(key)}>
                      {label} ({count})
                    </button>
                  )
                })}
              </div>
              <div className="finance-filter-controls">
                <input className="input" type="search" placeholder="Firma / Sitz suchen" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Firmen filtern" />
                <select className="input" value={riskFilter} onChange={(e) => setRiskFilter(e.target.value)} aria-label="Risiko filtern">
                  <option value="all">Alle Risikostufen</option>
                  <option value="low">Risiko gering</option>
                  <option value="medium">Risiko mittel</option>
                  <option value="high">Risiko erhöht</option>
                </select>
              </div>
            </div>

            {filtered.length === 0 ? (
              <EmptyState icon={Wallet} title="Keine Treffer" text="Filter zurücksetzen oder andere Suche versuchen." />
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Unternehmen</th>
                      <th>Jahr</th>
                      <th>Umsatz</th>
                      <th>Marge</th>
                      <th>EK-Quote</th>
                      <th>Quadrant</th>
                      <th>Risiko</th>
                      <th>Mitarb.</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((it) => (
                      <tr key={it.company.id}>
                        <td>
                          <button type="button" className="link-btn table-company-link" onClick={() => openCompany?.(it.company.id)}>
                            {it.company.name} <ExternalLink size={12} />
                          </button>
                          <div className="muted small">{it.company.seat || '–'}{it.company.is_demo ? ' · Demo' : ''}</div>
                        </td>
                        <td>{it.latest?.year || '–'}</td>
                        <td>{fmtMoney(it.latest?.revenue)}</td>
                        <td>{fmtPercent(it.latest?.metrics?.margin)}</td>
                        <td>{fmtPercent(it.latest?.metrics?.equity_ratio)}</td>
                        <td>
                          {it.quadrant ? <Badge tone={QUADRANT_TONES[it.quadrant.key] || 'neutral'}>{it.quadrant.label}</Badge> : '–'}
                        </td>
                        <td>
                          <Badge tone={riskTone(it.risk?.level)}>{RISK_LABELS[it.risk?.level] || 'Offen'}</Badge>
                          <span className="muted small"> {it.risk?.score ?? 0}/100</span>
                        </td>
                        <td>{it.latest?.employees !== null && it.latest?.employees !== undefined ? fmtNumber(it.latest.employees) : '–'}</td>
                        <td>
                          <button type="button" className="btn btn-ghost btn-sm" onClick={() => openCompany?.(it.company.id)}>
                            Profil
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  )
}
