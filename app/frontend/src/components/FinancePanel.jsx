import { useMemo, useRef, useState } from 'react'
import {
  Calculator,
  Upload,
  Download,
  Plus,
  Trash2,
  TrendingUp,
  TriangleAlert,
  CheckCircle2,
  RefreshCw,
  ExternalLink,
  Info,
} from 'lucide-react'
import { api } from '../api'
import Chart from './Chart'
import { Badge, EmptyState, Spinner } from './ui'
import { quadrantOption } from '../charts'
import { fmtMoney, fmtPercent, fmtNumber, riskTone, RISK_LABELS, QUADRANT_TONES } from '../format'

const EMPTY_FORM = {
  year: new Date().getFullYear(),
  revenue: '',
  ebit: '',
  ebitda: '',
  net_income: '',
  equity: '',
  total_assets: '',
  current_assets: '',
  current_liabilities: '',
  cash: '',
  receivables: '',
  inventory: '',
  employees: '',
  source: '',
  source_url: '',
  notes: '',
}

const CSV_TEMPLATE =
  'jahr;umsatz;ebit;jahresueberschuss;eigenkapital;bilanzsumme;umlaufvermoegen;kurzfristige_verbindlichkeiten;kasse;mitarbeiter;quelle;quelle_url;notiz\n' +
  '2024;12500000;950000;610000;4200000;9800000;5600000;3100000;1400000;84;Jahresabschluss 2024;https://www.bundesanzeiger.de/;Beispielzeile\n'

function FlagIcon({ severity }) {
  if (severity === 'critical' || severity === 'warning') return <TriangleAlert size={15} />
  if (severity === 'positive') return <CheckCircle2 size={15} />
  return <Info size={15} />
}

export default function FinancePanel({ companyId, companyName = '', financials, meta, toast, onReload, dark = true }) {
  const latest = financials?.latest
  const statements = financials?.statements || []
  const quadrant = financials?.quadrant
  const risk = financials?.risk || { score: 0, level: 'unknown', flags: [] }
  const thresholds = meta?.financial_thresholds || { equity: 30, margin: 5 }
  const [form, setForm] = useState({ ...EMPTY_FORM, year: (latest?.year || new Date().getFullYear()) + (latest ? 1 : 0) })
  const [formOpen, setFormOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
  const [importText, setImportText] = useState('')
  const [busy, setBusy] = useState(false)
  const [deleting, setDeleting] = useState(null)
  const fileRef = useRef(null)

  const points = useMemo(
    () =>
      statements
        .filter((s) => s.metrics?.equity_ratio !== null && s.metrics?.equity_ratio !== undefined && s.metrics?.margin !== null && s.metrics?.margin !== undefined)
        .map((s) => ({
          name: companyName || 'Unternehmen',
          label: String(s.year),
          year: s.year,
          x: s.metrics.equity_ratio,
          y: s.metrics.margin,
          highlight: s.year === latest?.year,
        })),
    [statements, latest, companyName]
  )

  const option = useMemo(() => quadrantOption(points, thresholds, dark), [points, thresholds, dark])

  const set = (key, value) => setForm((f) => ({ ...f, [key]: value }))

  const submitForm = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      const payload = { ...form }
      for (const key of Object.keys(payload)) {
        if (key !== 'year' && key !== 'source' && key !== 'source_url' && key !== 'notes' && payload[key] === '') {
          payload[key] = null
        }
      }
      await api(`/api/companies/${companyId}/financials`, { method: 'POST', body: JSON.stringify(payload) })
      toast('Jahresabschluss gespeichert', 'success')
      setFormOpen(false)
      setForm({ ...EMPTY_FORM, year: Number(form.year) + 1 })
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const submitImport = async (e) => {
    e.preventDefault()
    if (!importText.trim()) {
      toast('Bitte CSV- oder JSON-Daten einfügen oder eine Datei wählen.', 'error')
      return
    }
    setBusy(true)
    try {
      const trimmed = importText.trim()
      const format = trimmed.startsWith('[') || trimmed.startsWith('{') ? 'json' : 'csv'
      const res = await api(`/api/companies/${companyId}/financials/import`, {
        method: 'POST',
        body: JSON.stringify({ format, data: importText }),
      })
      toast(`${res.imported} Jahresabschluss/Jahresabschlüsse importiert (${res.years.join(', ')})`, 'success')
      setImportText('')
      setImportOpen(false)
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const onFile = (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => setImportText(String(reader.result || ''))
    reader.readAsText(file, 'utf-8')
    e.target.value = ''
  }

  const downloadTemplate = () => {
    const blob = new Blob([CSV_TEMPLATE], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'firmenradar-bilanz-vorlage.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  const removeYear = async (year) => {
    if (!window.confirm(`Jahresabschluss ${year} wirklich löschen?`)) return
    setDeleting(year)
    try {
      await api(`/api/companies/${companyId}/financials/${year}`, { method: 'DELETE' })
      toast(`Jahresabschluss ${year} gelöscht`, 'info')
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setDeleting(null)
    }
  }

  return (
    <div className="finance-panel">
      <div className="finance-top">
        <div className="finance-kpis">
          <div className="mini-kpi">
            <span className="mini-kpi-label">Umsatz {latest ? latest.year : ''}</span>
            <strong>{latest ? fmtMoney(latest.revenue) : '–'}</strong>
            {latest?.metrics?.revenue_growth !== null && latest?.metrics?.revenue_growth !== undefined ? (
              <span className={`mini-kpi-delta ${latest.metrics.revenue_growth >= 0 ? 'up' : 'down'}`}>
                <TrendingUp size={12} /> {fmtPercent(latest.metrics.revenue_growth)} ggü. Vorjahr
              </span>
            ) : (
              <span className="mini-kpi-sub">keine Vorjahresbasis</span>
            )}
          </div>
          <div className="mini-kpi">
            <span className="mini-kpi-label">Marge {latest?.metrics?.margin_basis ? `(${latest.metrics.margin_basis})` : ''}</span>
            <strong>{fmtPercent(latest?.metrics?.margin)}</strong>
            <span className="mini-kpi-sub">EBIT-Marge {fmtPercent(latest?.metrics?.ebit_margin)}</span>
          </div>
          <div className="mini-kpi">
            <span className="mini-kpi-label">Eigenkapitalquote</span>
            <strong>{fmtPercent(latest?.metrics?.equity_ratio)}</strong>
            <span className="mini-kpi-sub">Verschuldung {fmtPercent(latest?.metrics?.debt_ratio)}</span>
          </div>
          <div className="mini-kpi">
            <span className="mini-kpi-label">Risiko-Score</span>
            <strong>
              {risk.score ?? 0}/100 <Badge tone={riskTone(risk.level)}>{RISK_LABELS[risk.level] || risk.level}</Badge>
            </strong>
            <span className="mini-kpi-sub">regelbasiert aus Kennzahlen</span>
          </div>
          {financials?.employee_insight && (
            <div className="mini-kpi">
              <span className="mini-kpi-label">Mitarbeiter {financials.employee_insight.year}</span>
              <strong>{fmtNumber(financials.employee_insight.latest)}</strong>
              <span className="mini-kpi-sub">
                {financials.employee_insight.growth !== null && financials.employee_insight.growth !== undefined
                  ? `${fmtPercent(financials.employee_insight.growth)} ggü. Vorjahr`
                  : 'keine Vorjahresbasis'}
                {financials.employee_insight.revenue_per_employee
                  ? ` · ${fmtMoney(financials.employee_insight.revenue_per_employee)} / Kopf`
                  : ''}
              </span>
            </div>
          )}
        </div>
        <div className="finance-actions">
          <button type="button" className={`btn btn-sm ${formOpen ? 'btn-secondary' : 'btn-primary'}`} onClick={() => setFormOpen((o) => !o)}>
            <Plus size={15} /> Jahresabschluss
          </button>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setImportOpen((o) => !o)}>
            <Upload size={15} /> CSV/JSON-Import
          </button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={downloadTemplate}>
            <Download size={15} /> Vorlage
          </button>
          <a
            className="btn btn-ghost btn-sm"
            href="https://www.bundesanzeiger.de/"
            target="_blank"
            rel="noopener noreferrer"
          >
            <ExternalLink size={15} /> Bundesanzeiger
          </a>
        </div>
      </div>

      <p className="panel-hint">
        <Info size={13} /> Das Registerportal enthält keine Bilanzen. Finanzdaten werden hier manuell oder per CSV/JSON
        gepflegt und ausschließlich daraus berechnet – fehlende Werte bleiben leer und werden nicht geschätzt.
      </p>

      {formOpen && (
        <form className="panel-form" onSubmit={submitForm}>
          <h3>Jahresabschluss erfassen / aktualisieren</h3>
          <div className="form-grid form-grid-4">
            <div className="field">
              <label htmlFor="fin-year">Geschäftsjahr *</label>
              <input id="fin-year" className="input" type="number" min="1800" max="2200" value={form.year} onChange={(e) => set('year', e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="fin-revenue">Umsatzerlöse (€)</label>
              <input id="fin-revenue" className="input" inputMode="decimal" placeholder="12.500.000" value={form.revenue} onChange={(e) => set('revenue', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-ebit">EBIT (€)</label>
              <input id="fin-ebit" className="input" inputMode="decimal" placeholder="950.000" value={form.ebit} onChange={(e) => set('ebit', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-net">Jahresüberschuss (€)</label>
              <input id="fin-net" className="input" inputMode="decimal" placeholder="610.000" value={form.net_income} onChange={(e) => set('net_income', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-equity">Eigenkapital (€)</label>
              <input id="fin-equity" className="input" inputMode="decimal" value={form.equity} onChange={(e) => set('equity', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-assets">Bilanzsumme (€)</label>
              <input id="fin-assets" className="input" inputMode="decimal" value={form.total_assets} onChange={(e) => set('total_assets', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-current-assets">Umlaufvermögen (€)</label>
              <input id="fin-current-assets" className="input" inputMode="decimal" value={form.current_assets} onChange={(e) => set('current_assets', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-current-liab">Kurzfristige Verbindlichkeiten (€)</label>
              <input id="fin-current-liab" className="input" inputMode="decimal" value={form.current_liabilities} onChange={(e) => set('current_liabilities', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-cash">Kasse / Bank (€)</label>
              <input id="fin-cash" className="input" inputMode="decimal" value={form.cash} onChange={(e) => set('cash', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-employees">Mitarbeiter</label>
              <input id="fin-employees" className="input" type="number" min="0" value={form.employees} onChange={(e) => set('employees', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-source">Quelle</label>
              <input id="fin-source" className="input" placeholder="z. B. Jahresabschluss 2024" value={form.source} onChange={(e) => set('source', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="fin-source-url">Quelle-URL</label>
              <input id="fin-source-url" className="input" placeholder="https://…" value={form.source_url} onChange={(e) => set('source_url', e.target.value)} />
            </div>
            <div className="field form-span-2">
              <label htmlFor="fin-notes">Notiz</label>
              <input id="fin-notes" className="input" value={form.notes} onChange={(e) => set('notes', e.target.value)} />
            </div>
          </div>
          <div className="panel-form-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setFormOpen(false)}>
              Abbrechen
            </button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={busy}>
              {busy ? <Spinner /> : <CheckCircle2 size={15} />} Speichern
            </button>
          </div>
        </form>
      )}

      {importOpen && (
        <form className="panel-form" onSubmit={submitImport}>
          <h3>CSV / JSON importieren</h3>
          <p className="field-hint">
            CSV mit Semikolon oder Komma, Kopfzeile z. B. <code>jahr;umsatz;ebit;jahresueberschuss;eigenkapital;bilanzsumme;mitarbeiter</code>{' '}
            (deutsche Zahlen wie <code>2.500.000,50</code> werden erkannt). JSON: Liste von Objekten oder <code>{'{ "items": [...] }'}</code>.
          </p>
          <div className="import-tools">
            <input ref={fileRef} type="file" accept=".csv,.json,text/csv,application/json,text/plain" onChange={onFile} className="hidden-input" id="fin-file" />
            <label htmlFor="fin-file" className="btn btn-secondary btn-sm">
              <Upload size={15} /> Datei wählen
            </label>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setImportText(CSV_TEMPLATE.trim())}>
              CSV-Beispiel einfügen
            </button>
          </div>
          <textarea
            className="input mono"
            rows={7}
            placeholder="jahr;umsatz;ebit;jahresueberschuss;eigenkapital;bilanzsumme;mitarbeiter&#10;2024;12500000;950000;610000;4200000;9800000;84"
            value={importText}
            onChange={(e) => setImportText(e.target.value)}
            aria-label="CSV- oder JSON-Daten"
          />
          <div className="panel-form-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setImportOpen(false)}>
              Abbrechen
            </button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={busy}>
              {busy ? <Spinner /> : <Upload size={15} />} Importieren
            </button>
          </div>
        </form>
      )}

      {statements.length === 0 ? (
        <EmptyState
          icon={Calculator}
          title="Noch keine Finanzdaten"
          text="Erfasse einen Jahresabschluss oder importiere eine CSV/JSON-Datei. Danach erscheinen Kennzahlen, Risiko-Flags und die Quadranten-Matrix."
        />
      ) : (
        <>
          <div className="finance-matrix-grid">
            <div className="chart-card">
              <div className="chart-card-head">
                <div>
                  <h3>Quadranten-Matrix</h3>
                  <p className="muted small">Eigenkapitalquote (x) vs. Marge (y) – Schwellen {fmtNumber(thresholds.equity)} % / {fmtNumber(thresholds.margin)} %</p>
                </div>
                {quadrant && (
                  <Badge tone={QUADRANT_TONES[quadrant.key] || 'neutral'}>
                    {quadrant.label}
                  </Badge>
                )}
              </div>
              {points.length > 0 ? (
                <Chart option={option} height={330} label="Quadranten-Matrix der Finanzkennzahlen" />
              ) : (
                <p className="muted small">Für die Matrix fehlen Eigenkapitalquote und Marge (benötigt Eigenkapital, Bilanzsumme, Umsatz und EBIT/Gewinn).</p>
              )}
              {quadrant && <p className="quadrant-desc">{quadrant.description}</p>}
              <div className="quadrant-legend">
                <span><i className="q-dot favorites" /> Solide Favoriten</span>
                <span><i className="q-dot profit_pearls" /> Ertragsperlen</span>
                <span><i className="q-dot substance" /> Substanzstark</span>
                <span><i className="q-dot critical" /> Kritisch prüfen</span>
              </div>
            </div>
            <div className="risk-card">
              <div className="chart-card-head">
                <div>
                  <h3>Risiko-Signale</h3>
                  <p className="muted small">Regelbasiert aus den erfassten Kennzahlen</p>
                </div>
                <Badge tone={riskTone(risk.level)}>{RISK_LABELS[risk.level] || risk.level}</Badge>
              </div>
              {(risk.flags || []).length === 0 ? (
                <p className="muted small">Noch keine Bewertung – Finanzdaten erfassen.</p>
              ) : (
                <ul className="flag-list">
                  {risk.flags.map((flag) => (
                    <li key={flag.code} className={`flag-item flag-${flag.severity}`}>
                      <FlagIcon severity={flag.severity} />
                      <div>
                        <strong>{flag.label}</strong>
                        <span>{flag.detail}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Jahr</th>
                  <th>Umsatz</th>
                  <th>EBIT</th>
                  <th>Jahresüberschuss</th>
                  <th>EK-Quote</th>
                  <th>Marge</th>
                  <th>Current Ratio</th>
                  <th>Mitarbeiter</th>
                  <th>Quelle</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {[...statements].reverse().map((s) => (
                  <tr key={s.year}>
                    <td><strong>{s.year}</strong>{s.year === latest?.year && <Badge tone="blue">aktuell</Badge>}</td>
                    <td>{fmtMoney(s.revenue)}</td>
                    <td>{fmtMoney(s.ebit)}</td>
                    <td className={Number(s.net_income) < 0 ? 'text-red' : ''}>{fmtMoney(s.net_income)}</td>
                    <td>{fmtPercent(s.metrics?.equity_ratio)}</td>
                    <td>{fmtPercent(s.metrics?.margin)}</td>
                    <td>{s.metrics?.current_ratio !== null && s.metrics?.current_ratio !== undefined ? fmtNumber(s.metrics.current_ratio, 2) : '–'}</td>
                    <td>{s.employees !== null && s.employees !== undefined ? fmtNumber(s.employees) : '–'}</td>
                    <td className="table-source">{s.source || '–'}{s.is_demo && <Badge tone="amber">Demo</Badge>}</td>
                    <td>
                      <button type="button" className="icon-btn icon-btn-sm danger" onClick={() => removeYear(s.year)} disabled={deleting === s.year} title={`Jahr ${s.year} löschen`}>
                        {deleting === s.year ? <Spinner size={14} /> : <Trash2 size={15} />}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
