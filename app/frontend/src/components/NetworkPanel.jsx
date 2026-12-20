import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Network as NetworkIcon,
  Plus,
  Trash2,
  Link2,
  Users,
  ArrowRight,
  ArrowLeft,
  Info,
  ExternalLink,
} from 'lucide-react'
import { api } from '../api'
import Chart from './Chart'
import { Badge, EmptyState, Spinner } from './ui'
import { networkOption } from '../charts'

const EMPTY_REL = { related_company_id: '', related_name: '', relation_type: 'subsidiary', share_percent: '', since: '', notes: '' }
const EMPTY_PERSON = { name: '', role: 'Geschäftsführung', since: '', until: '', notes: '' }

export default function NetworkPanel({ companyId, companyName, network, meta, toast, onReload, dark = true, onOpenCompany }) {
  const graph = network?.graph || { nodes: [], edges: [] }
  const relations = network?.relations || []
  const people = network?.people || []
  const [companies, setCompanies] = useState([])
  const [relForm, setRelForm] = useState(EMPTY_REL)
  const [personForm, setPersonForm] = useState(EMPTY_PERSON)
  const [relOpen, setRelOpen] = useState(false)
  const [personOpen, setPersonOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [busyId, setBusyId] = useState(null)

  const relationTypes = meta?.relation_types || [
    { value: 'subsidiary', label: 'Tochtergesellschaft / Beteiligung', short: 'Beteiligung' },
    { value: 'parent', label: 'Muttergesellschaft / Holding', short: 'Holding' },
    { value: 'shareholder', label: 'Gesellschafter', short: 'Gesellschafter' },
    { value: 'supplier', label: 'Lieferant', short: 'Lieferant' },
    { value: 'customer', label: 'Kunde', short: 'Kunde' },
    { value: 'competitor', label: 'Mitbewerber', short: 'Mitbewerber' },
    { value: 'partner', label: 'Kooperation / Partner', short: 'Partner' },
    { value: 'other', label: 'Sonstige Verbindung', short: 'Verbunden' },
  ]
  const personRoles = meta?.person_roles || ['Geschäftsführung', 'Vorstand', 'Aufsichtsrat', 'Prokurist', 'Gesellschafter', 'Sonstige']

  useEffect(() => {
    let active = true
    api('/api/companies?limit=500')
      .then((res) => {
        if (active) setCompanies((res.items || []).filter((c) => c.id !== companyId))
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [companyId])

  const option = useMemo(() => networkOption(graph, dark), [graph, dark])

  const addRelation = async (e) => {
    e.preventDefault()
    if (!relForm.related_company_id && !relForm.related_name.trim()) {
      toast('Bitte Ziel-Unternehmen wählen oder einen externen Namen angeben.', 'error')
      return
    }
    setBusy(true)
    try {
      const payload = {
        related_company_id: relForm.related_company_id ? Number(relForm.related_company_id) : null,
        related_name: relForm.related_company_id ? '' : relForm.related_name.trim(),
        relation_type: relForm.relation_type,
        share_percent: relForm.share_percent === '' ? null : relForm.share_percent,
        since: relForm.since,
        notes: relForm.notes,
      }
      await api(`/api/companies/${companyId}/relations`, { method: 'POST', body: JSON.stringify(payload) })
      toast('Beziehung hinzugefügt', 'success')
      setRelForm(EMPTY_REL)
      setRelOpen(false)
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const addPerson = async (e) => {
    e.preventDefault()
    if (!personForm.name.trim()) {
      toast('Bitte Namen der Schlüsselperson angeben.', 'error')
      return
    }
    setBusy(true)
    try {
      await api(`/api/companies/${companyId}/people`, { method: 'POST', body: JSON.stringify(personForm) })
      toast('Schlüsselperson hinzugefügt', 'success')
      setPersonForm(EMPTY_PERSON)
      setPersonOpen(false)
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const removeRelation = async (id) => {
    if (!window.confirm('Beziehung wirklich löschen?')) return
    setBusyId(`rel-${id}`)
    try {
      await api(`/api/relations/${id}`, { method: 'DELETE' })
      toast('Beziehung gelöscht', 'info')
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusyId(null)
    }
  }

  const removePerson = async (id) => {
    if (!window.confirm('Schlüsselperson wirklich löschen? (Wird als Management-Änderung protokolliert)')) return
    setBusyId(`person-${id}`)
    try {
      await api(`/api/people/${id}`, { method: 'DELETE' })
      toast('Schlüsselperson gelöscht', 'info')
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusyId(null)
    }
  }

  const handleChartClick = (params) => {
    if (params?.dataType === 'node' && params.data?.companyId && onOpenCompany) {
      onOpenCompany(params.data.companyId)
    }
  }

  return (
    <div className="network-panel">
      <p className="panel-hint">
        <Info size={13} /> Netzwerkdaten (Beteiligungen, Kunden/Lieferanten, Schlüsselpersonen) werden lokal gepflegt.
        Die Handelsregister-Suche liefert keine Gesellschafterlisten – Beziehungen können aus Registerdokumenten oder
        anderen Quellen ergänzt werden.
      </p>

      <div className="chart-card network-chart-card">
        <div className="chart-card-head">
          <div>
            <h3>Netzwerk-Grafik</h3>
            <p className="muted small">
              {graph.nodes?.length || 0} Knoten · {graph.edges?.length || 0} Verbindungen
              {companyName ? ` · Fokus: ${companyName}` : ''}
            </p>
          </div>
          <div className="network-legend">
            <span><i className="n-dot company" /> Unternehmen</span>
            <span><i className="n-dot person" /> Personen</span>
            <span><i className="n-dot external" /> Externe</span>
          </div>
        </div>
        {(graph.nodes || []).length > 0 ? (
          <Chart option={option} height={400} label="Netzwerk-Grafik" onClick={handleChartClick} />
        ) : (
          <EmptyState
            icon={NetworkIcon}
            title="Noch keine Verbindungen"
            text="Lege Beteiligungen, Kunden-/Lieferantenbeziehungen oder Schlüsselpersonen an, um das Netzwerk aufzubauen."
          />
        )}
      </div>

      <div className="network-grid">
        <div className="network-list-card">
          <div className="chart-card-head">
            <div>
              <h3><Link2 size={16} /> Beziehungen ({relations.length})</h3>
              <p className="muted small">Beteiligungen, Holding, Kunden, Lieferanten &amp; Partner</p>
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setRelOpen((o) => !o)}>
              <Plus size={15} /> Beziehung
            </button>
          </div>
          {relOpen && (
            <form className="panel-form compact-form" onSubmit={addRelation}>
              <div className="form-grid form-grid-2">
                <div className="field">
                  <label htmlFor="rel-type">Beziehungstyp</label>
                  <select id="rel-type" className="input" value={relForm.relation_type} onChange={(e) => setRelForm((f) => ({ ...f, relation_type: e.target.value }))}>
                    {relationTypes.map((rt) => (
                      <option key={rt.value} value={rt.value}>{rt.label}</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="rel-company">Bestehende Firma (optional)</label>
                  <select
                    id="rel-company"
                    className="input"
                    value={relForm.related_company_id}
                    onChange={(e) => setRelForm((f) => ({ ...f, related_company_id: e.target.value }))}
                  >
                    <option value="">– externe Organisation / Freitext –</option>
                    {companies.map((c) => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </div>
                {!relForm.related_company_id && (
                  <div className="field">
                    <label htmlFor="rel-name">Externer Name *</label>
                    <input id="rel-name" className="input" placeholder="z. B. Muster Holding GmbH" value={relForm.related_name} onChange={(e) => setRelForm((f) => ({ ...f, related_name: e.target.value }))} />
                  </div>
                )}
                <div className="field">
                  <label htmlFor="rel-share">Anteil (%)</label>
                  <input id="rel-share" className="input" inputMode="decimal" placeholder="z. B. 51" value={relForm.share_percent} onChange={(e) => setRelForm((f) => ({ ...f, share_percent: e.target.value }))} />
                </div>
                <div className="field">
                  <label htmlFor="rel-since">Seit</label>
                  <input id="rel-since" className="input" placeholder="z. B. 2021" value={relForm.since} onChange={(e) => setRelForm((f) => ({ ...f, since: e.target.value }))} />
                </div>
                <div className="field">
                  <label htmlFor="rel-notes">Notiz</label>
                  <input id="rel-notes" className="input" value={relForm.notes} onChange={(e) => setRelForm((f) => ({ ...f, notes: e.target.value }))} />
                </div>
              </div>
              <div className="panel-form-actions">
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setRelOpen(false)}>Abbrechen</button>
                <button type="submit" className="btn btn-primary btn-sm" disabled={busy}>{busy ? <Spinner /> : <Plus size={15} />} Hinzufügen</button>
              </div>
            </form>
          )}
          {relations.length === 0 ? (
            <p className="muted small">Noch keine Beziehungen erfasst.</p>
          ) : (
            <ul className="entity-list">
              {relations.map((r) => (
                <li key={`${r.id}-${r.direction}`} className="entity-item">
                  <span className={`entity-dir ${r.direction}`} title={r.direction === 'outgoing' ? 'gehende Beziehung' : 'eingehende Beziehung'}>
                    {r.direction === 'outgoing' ? <ArrowRight size={15} /> : <ArrowLeft size={15} />}
                  </span>
                  <div className="entity-main">
                    <div className="entity-title">
                      <Badge tone="blue">{r.relation_label}</Badge>
                      {r.other_company_id && onOpenCompany ? (
                        <button type="button" className="link-btn entity-link" onClick={() => onOpenCompany(r.other_company_id)}>
                          {r.other_name || r.display_name} <ExternalLink size={12} />
                        </button>
                      ) : (
                        <strong>{r.other_name || r.display_name}</strong>
                      )}
                      {r.share_percent !== null && r.share_percent !== undefined && <span className="muted small">{r.share_percent} %</span>}
                    </div>
                    {(r.since || r.notes) && (
                      <div className="entity-sub muted small">
                        {r.since && <span>seit {r.since}</span>}
                        {r.since && r.notes && <span> · </span>}
                        {r.notes}
                      </div>
                    )}
                  </div>
                  <button type="button" className="icon-btn icon-btn-sm danger" onClick={() => removeRelation(r.id)} disabled={busyId === `rel-${r.id}`} title="Beziehung löschen">
                    {busyId === `rel-${r.id}` ? <Spinner size={14} /> : <Trash2 size={15} />}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="network-list-card">
          <div className="chart-card-head">
            <div>
              <h3><Users size={16} /> Schlüsselpersonen ({people.length})</h3>
              <p className="muted small">Geschäftsführung, Vorstand, Aufsichtsrat, Gesellschafter</p>
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setPersonOpen((o) => !o)}>
              <Plus size={15} /> Person
            </button>
          </div>
          {personOpen && (
            <form className="panel-form compact-form" onSubmit={addPerson}>
              <div className="form-grid form-grid-2">
                <div className="field">
                  <label htmlFor="person-name">Name *</label>
                  <input id="person-name" className="input" placeholder="z. B. Dr. Julia Hartmann" value={personForm.name} onChange={(e) => setPersonForm((f) => ({ ...f, name: e.target.value }))} />
                </div>
                <div className="field">
                  <label htmlFor="person-role">Rolle</label>
                  <select id="person-role" className="input" value={personForm.role} onChange={(e) => setPersonForm((f) => ({ ...f, role: e.target.value }))}>
                    {personRoles.map((role) => (
                      <option key={role} value={role}>{role}</option>
                    ))}
                  </select>
                </div>
                <div className="field">
                  <label htmlFor="person-since">Seit</label>
                  <input id="person-since" className="input" placeholder="z. B. 2021" value={personForm.since} onChange={(e) => setPersonForm((f) => ({ ...f, since: e.target.value }))} />
                </div>
                <div className="field">
                  <label htmlFor="person-until">Bis (optional)</label>
                  <input id="person-until" className="input" placeholder="z. B. 2024" value={personForm.until} onChange={(e) => setPersonForm((f) => ({ ...f, until: e.target.value }))} />
                </div>
                <div className="field form-span-2">
                  <label htmlFor="person-notes">Notiz</label>
                  <input id="person-notes" className="input" value={personForm.notes} onChange={(e) => setPersonForm((f) => ({ ...f, notes: e.target.value }))} />
                </div>
              </div>
              <div className="panel-form-actions">
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => setPersonOpen(false)}>Abbrechen</button>
                <button type="submit" className="btn btn-primary btn-sm" disabled={busy}>{busy ? <Spinner /> : <Plus size={15} />} Hinzufügen</button>
              </div>
            </form>
          )}
          {people.length === 0 ? (
            <p className="muted small">Noch keine Schlüsselpersonen erfasst.</p>
          ) : (
            <ul className="entity-list">
              {people.map((p) => (
                <li key={p.id} className="entity-item">
                  <span className={`entity-dir person`}><Users size={15} /></span>
                  <div className="entity-main">
                    <div className="entity-title">
                      <strong>{p.name}</strong>
                      <Badge tone="violet">{p.role}</Badge>
                    </div>
                    {(p.since || p.until || p.notes) && (
                      <div className="entity-sub muted small">
                        {p.since && <span>seit {p.since}</span>}
                        {p.until && <span> · bis {p.until}</span>}
                        {p.notes && <span> · {p.notes}</span>}
                      </div>
                    )}
                  </div>
                  <button type="button" className="icon-btn icon-btn-sm danger" onClick={() => removePerson(p.id)} disabled={busyId === `person-${p.id}`} title="Person löschen">
                    {busyId === `person-${p.id}` ? <Spinner size={14} /> : <Trash2 size={15} />}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  )
}
