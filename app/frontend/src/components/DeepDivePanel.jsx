import { useState } from 'react'
import {
  BrainCircuit,
  RefreshCw,
  Sparkles,
  Building2,
  Target,
  Users,
  ShieldCheck,
  TriangleAlert,
  Lightbulb,
  HelpCircle,
  Gauge,
  Info,
} from 'lucide-react'
import { api } from '../api'
import { Badge, Spinner } from './ui'
import { fmtDateTime } from '../format'

function ListBlock({ title, icon: Icon, items, tone }) {
  const list = items || []
  return (
    <div className={`deep-list deep-list-${tone || 'neutral'}`}>
      <h4><Icon size={15} /> {title}</h4>
      {list.length === 0 ? (
        <p className="muted small">Keine Einträge.</p>
      ) : (
        <ul>
          {list.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default function DeepDivePanel({ companyId, companyName = '', analysis, meta, toast, onReload }) {
  const [busy, setBusy] = useState(false)
  const llm = meta?.settings?.llm || { configured: false }
  const a = analysis || {}
  const isLlm = a.provider === 'llm' || a.mode === 'llm'
  const bm = a.business_model || {}
  const market = a.market || {}
  const pos = a.positioning || {}
  const customers = a.customers || {}
  const dataQuality = a.data_quality ?? 0

  const generate = async () => {
    setBusy(true)
    try {
      const res = await api(`/api/companies/${companyId}/analysis`, {
        method: 'POST',
        body: JSON.stringify({ refresh: true }),
      })
      toast(
        res.provider === 'llm'
          ? `Deep Dive mit KI (${res.model}) erstellt`
          : res.llm_fallback
            ? 'KI nicht erreichbar – regelbasierter Deep Dive erstellt'
            : 'Deep Dive aktualisiert',
        res.llm_fallback ? 'warning' : 'success'
      )
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="deep-dive-panel">
      <div className="deep-head">
        <div className="deep-head-main">
          <div className="badge-row">
            <Badge tone={isLlm ? 'violet' : 'blue'}>
              {isLlm ? <Sparkles size={12} /> : <BrainCircuit size={12} />} {isLlm ? `KI-gestützt · ${a.model || 'LLM'}` : 'Regelbasierte Analyse'}
            </Badge>
            {a.cached && <Badge tone="neutral">aus Cache</Badge>}
            {a.generated_at && <span className="muted small">Stand {fmtDateTime(a.generated_at)}</span>}
          </div>
          <p className="panel-hint deep-hint">
            <Info size={13} /> {isLlm
              ? 'Die KI formuliert ausschließlich auf Basis der übergebenen Register-, Finanz- und Netzwerkdaten; Ergebnisse an den Fakten prüfen.'
              : 'Deterministische Auswertung aus Registerprofil, Finanzkennzahlen, Netzwerk und Publikationen – ohne externe KI und ohne erfundene Fakten.'}
          </p>
        </div>
        <div className="deep-actions">
          <button type="button" className="btn btn-primary btn-sm" onClick={generate} disabled={busy}>
            {busy ? <Spinner /> : <RefreshCw size={15} />} Deep Dive aktualisieren
          </button>
        </div>
      </div>

      {!llm.configured && (
        <div className="banner banner-info">
          <Sparkles size={16} />
          <div className="banner-body">
            Optionaler KI-Assistent ist nicht konfiguriert. In den Einstellungen kann ein OpenAI-kompatibler Endpunkt
            (z. B. lokales Ollama oder OpenRouter) hinterlegt werden. Bis dahin läuft der Deep Dive regelbasiert.
          </div>
        </div>
      )}
      {a.llm_fallback && (
        <div className="banner banner-warn">
          <TriangleAlert size={16} />
          <div className="banner-body">
            KI-Aufruf fehlgeschlagen – regelbasierter Deep Dive verwendet. Details: {a.llm_fallback}
          </div>
        </div>
      )}

      <div className="deep-grid">
        <section className="deep-card deep-summary">
          <h3>Kurzprofil &amp; Einordnung</h3>
          <p>{a.summary || 'Noch keine Analyse vorhanden.'}</p>
          {a.provider_note && <p className="muted small">{a.provider_note}</p>}
        </section>

        <section className="deep-card deep-quality">
          <h3><Gauge size={16} /> Datenqualität</h3>
          <div className="quality-row">
            <strong>{dataQuality}/100</strong>
            <div className="quality-bar">
              <span style={{ width: `${Math.min(100, dataQuality)}%` }} />
            </div>
          </div>
          <p className="muted small">
            Vollständigkeitsmaß aus Registerhistorie, Dokumenten, Finanzjahren, Netzwerk und Publikationen – kein Bonitätsurteil.
          </p>
          {a.facts_used && (
            <div className="facts-grid">
              <span>Finanzjahre: <strong>{(a.facts_used.financial_years || []).length}</strong></span>
              <span>Beziehungen: <strong>{a.facts_used.network_relations ?? 0}</strong></span>
              <span>Personen: <strong>{a.facts_used.key_people ?? 0}</strong></span>
              <span>Publikationen: <strong>{a.facts_used.publications ?? 0}</strong></span>
              <span>Historie: <strong>{a.facts_used.history_entries ?? 0}</strong></span>
            </div>
          )}
        </section>

        <section className="deep-card">
          <h3><Building2 size={16} /> Geschäftsmodell</h3>
          <p>{bm.summary || '–'}</p>
          {bm.legal_form && <p className="deep-sub">{bm.legal_form}</p>}
          {bm.register_activity && <p className="muted small">{bm.register_activity}</p>}
        </section>

        <section className="deep-card">
          <h3><Target size={16} /> Marktumfeld</h3>
          <p className="deep-sub"><strong>Heimatmarkt:</strong> {market.home_market || '–'}</p>
          {market.location_hint && <p className="muted small">{market.location_hint}</p>}
          <p>{market.assessment || '–'}</p>
        </section>

        <section className="deep-card">
          <h3><ShieldCheck size={16} /> Positionierung</h3>
          {pos.assessment && <p>{pos.assessment}</p>}
          {pos.status_signal && <p className="deep-sub">{pos.status_signal}</p>}
          {pos.legal_form_positioning && <p>{pos.legal_form_positioning}</p>}
          {pos.transparency && <p className="muted small">{pos.transparency}</p>}
        </section>

        <section className="deep-card">
          <h3><Users size={16} /> Kundenstruktur</h3>
          <p>{customers.hypothesis || '–'}</p>
          {(customers.segments || []).length > 0 && (
            <div className="chip-row">
              {customers.segments.map((s) => (
                <span className="tag-chip" key={s}>{s}</span>
              ))}
            </div>
          )}
        </section>

        <ListBlock title="Stärken" icon={ShieldCheck} items={a.strengths} tone="green" />
        <ListBlock title="Risiken & Datenlücken" icon={TriangleAlert} items={a.risks} tone="red" />
        <ListBlock title="Chancen / nächste Schritte" icon={Lightbulb} items={a.opportunities} tone="amber" />
        <ListBlock title="Offene Fragen" icon={HelpCircle} items={a.questions} tone="blue" />
      </div>

      {a.disclaimer && (
        <p className="deep-disclaimer">
          <Info size={13} /> {a.disclaimer}
        </p>
      )}
    </div>
  )
}
