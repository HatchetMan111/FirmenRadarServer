import { useCallback, useEffect, useState } from 'react'
import {
  ArrowLeft,
  Building2,
  MapPin,
  Landmark,
  Scale,
  FileText,
  History as HistoryIcon,
  StickyNote,
  Eye,
  EyeOff,
  ExternalLink,
  RefreshCw,
  Check,
  Clock,
  Hash,
  Wallet,
  Network as NetworkIcon,
  Newspaper,
  BrainCircuit,
  Sparkles,
  Users,
  Link2,
  Lightbulb,
  TriangleAlert,
  Info,
  Activity,
  ArrowUpRight,
} from 'lucide-react'
import { api } from '../api'
import { Badge, Card, EmptyState, ErrorBanner, Skeleton, Spinner } from '../components/ui'
import FinancePanel from '../components/FinancePanel'
import NetworkPanel from '../components/NetworkPanel'
import PublicationsPanel from '../components/PublicationsPanel'
import DeepDivePanel from '../components/DeepDivePanel'
import { FIELD_LABELS, fmtDateTime, fmtDate, formatChangeValue, statusTone, fmtMoney, fmtPercent, riskTone, RISK_LABELS } from '../format'

const TABS = [
  { id: 'overview', label: 'Übersicht', icon: Building2 },
  { id: 'finance', label: 'Finanzen', icon: Wallet },
  { id: 'deep', label: 'Deep Dive', icon: BrainCircuit },
  { id: 'network', label: 'Netzwerk', icon: NetworkIcon },
  { id: 'publications', label: 'Publikationen', icon: Newspaper },
  { id: 'chronicle', label: 'Chronik', icon: HistoryIcon },
]

function TimelineIcon({ kind }) {
  if (kind === 'finance') return <Wallet size={14} />
  if (kind === 'publication') return <Newspaper size={14} />
  if (kind === 'person') return <Users size={14} />
  if (kind === 'relation') return <Link2 size={14} />
  if (kind === 'change') return <Activity size={14} />
  return <HistoryIcon size={14} />
}

export default function CompanyProfile({ companyId, meta, toast, navigate, openCompany, openSearchParams, refreshMeta, dark }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [tab, setTab] = useState('overview')
  const [note, setNote] = useState('')
  const [tags, setTags] = useState('')
  const [savingNote, setSavingNote] = useState(false)
  const [watchBusy, setWatchBusy] = useState(false)

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true)
      setError('')
      try {
        const res = await api(`/api/companies/${companyId}/profile`)
        setData(res)
        setNote(res.company?.note || '')
        setTags((res.company?.tags || []).join(', '))
        return res
      } catch (err) {
        setError(err.message)
        return null
      } finally {
        if (!silent) setLoading(false)
      }
    },
    [companyId]
  )

  useEffect(() => {
    load()
  }, [load])

  const toggleWatch = async () => {
    if (!data?.company) return
    const c = data.company
    setWatchBusy(true)
    try {
      if (c.watched) {
        await api(`/api/watchlist/${companyId}`, { method: 'DELETE' })
        toast('Von der Beobachtungsliste entfernt', 'info')
      } else {
        await api('/api/watchlist', { method: 'POST', body: JSON.stringify({ company_id: companyId }) })
        toast('Zur Beobachtungsliste hinzugefügt', 'success')
      }
      await load(true)
      refreshMeta?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setWatchBusy(false)
    }
  }

  const saveNote = async () => {
    setSavingNote(true)
    try {
      const tagList = tags.split(',').map((t) => t.trim()).filter(Boolean)
      await api(`/api/companies/${companyId}/notes`, {
        method: 'PATCH',
        body: JSON.stringify({ note, tags: tagList }),
      })
      toast('Notiz gespeichert', 'success')
      await load(true)
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setSavingNote(false)
    }
  }

  if (loading) {
    return (
      <div className="page">
        <Skeleton height={32} width={220} />
        <Card>
          <Skeleton height={130} />
        </Card>
        <Card>
          <Skeleton height={300} />
        </Card>
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="page">
        <button type="button" className="btn btn-ghost btn-sm profile-back" onClick={() => navigate('search')}>
          <ArrowLeft size={16} /> Zurück zur Suche
        </button>
        <ErrorBanner message={error || 'Profil nicht gefunden.'} onRetry={() => load()} />
      </div>
    )
  }

  const c = data.company
  const financials = data.financials || {}
  const latest = financials.latest
  const risk = financials.risk || { level: 'unknown', score: 0 }
  const relationCount = data.network?.relations?.length || 0
  const peopleCount = data.network?.people?.length || 0
  const pubCount = data.publications?.length || 0

  return (
    <div className="page company-profile">
      <div className="profile-top">
        <button type="button" className="btn btn-ghost btn-sm profile-back" onClick={() => navigate('search')}>
          <ArrowLeft size={16} /> Zurück
        </button>
        <div className="profile-actions">
          <button type="button" className={`btn btn-sm ${c.watched ? 'btn-watched' : 'btn-primary'}`} onClick={toggleWatch} disabled={watchBusy}>
            {watchBusy ? <Spinner /> : c.watched ? <EyeOff size={15} /> : <Eye size={15} />}
            {c.watched ? 'Beobachtet' : 'Beobachten'}
          </button>
          <a className="btn btn-secondary btn-sm" href={c.source_url || 'https://www.handelsregister.de/'} target="_blank" rel="noopener noreferrer">
            <ExternalLink size={15} /> Im Portal
          </a>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => load(true)} title="Profil neu laden">
            <RefreshCw size={15} />
          </button>
        </div>
      </div>

      <Card className="profile-head-card">
        <div className="profile-head-main">
          <div className="badge-row">
            <Badge tone="blue">{c.register_type || 'Register'}</Badge>
            <Badge tone={statusTone(c.status)}>{c.status || 'unbekannt'}</Badge>
            {c.legal_form && <Badge tone="violet">{c.legal_form}</Badge>}
            {c.is_demo && <Badge tone="amber">Demo</Badge>}
            {c.watched && <Badge tone="green"><Eye size={11} /> beobachtet</Badge>}
          </div>
          <h1 className="profile-name">{c.name}</h1>
          <div className="profile-sub">
            <span><MapPin size={14} /> {c.seat || '–'}{c.state ? `, ${c.state}` : ''}</span>
            <span><Landmark size={14} /> {c.court || '–'}</span>
            <span><Hash size={14} /> {c.register_number || '–'}</span>
          </div>
        </div>
        <div className="profile-quickstats">
          <button type="button" className="quickstat" onClick={() => setTab('finance')}>
            <span>Finanzen</span>
            {latest ? (
              <>
                <strong>{fmtMoney(latest.revenue)}</strong>
                <small>EK {fmtPercent(latest.metrics?.equity_ratio)} · Marge {fmtPercent(latest.metrics?.margin)}</small>
              </>
            ) : (
              <><strong>–</strong><small>keine Daten</small></>
            )}
          </button>
          <button type="button" className="quickstat" onClick={() => setTab('finance')}>
            <span>Risiko</span>
            <strong>{risk.score ?? 0}/100 <Badge tone={riskTone(risk.level)}>{RISK_LABELS[risk.level] || risk.level}</Badge></strong>
            <small>{financials.quadrant?.label || 'nicht bewertbar'}</small>
          </button>
          <button type="button" className="quickstat" onClick={() => setTab('network')}>
            <span>Netzwerk</span>
            <strong>{relationCount} / {peopleCount}</strong>
            <small>Beziehungen / Personen</small>
          </button>
          <button type="button" className="quickstat" onClick={() => setTab('publications')}>
            <span>Publikationen</span>
            <strong>{pubCount}</strong>
            <small>Dokumente &amp; News</small>
          </button>
        </div>
      </Card>

      <div className="profile-tabs" role="tablist" aria-label="Firmenprofil-Bereiche">
        {TABS.map((t) => {
          const Icon = t.icon
          const count =
            t.id === 'finance' && financials.available_years?.length
              ? financials.available_years.length
              : t.id === 'network'
                ? relationCount + peopleCount
                : t.id === 'publications'
                  ? pubCount
                  : t.id === 'chronicle'
                    ? (data.timeline || []).length
                    : null
          return (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={tab === t.id}
              className={`profile-tab ${tab === t.id ? 'active' : ''}`}
              onClick={() => setTab(t.id)}
            >
              <Icon size={15} /> {t.label}
              {count !== null && <span className="tab-count">{count}</span>}
            </button>
          )
        })}
      </div>

      {tab === 'overview' && (
        <div className="profile-tab-body">
          <div className="profile-grid-2">
            <Card>
              <div className="section-head-row">
                <h3>Stammdaten</h3>
                <span className="muted small">Erfasst {fmtDateTime(c.first_seen)} · Abruf {fmtDateTime(c.last_seen)} · {c.snapshots} Snapshot{c.snapshots === 1 ? '' : 's'}</span>
              </div>
              <div className="detail-grid">
                <div className="detail-item">
                  <span className="detail-label"><MapPin size={13} /> Sitz</span>
                  <span>{c.seat || '–'}</span>
                </div>
                <div className="detail-item">
                  <span className="detail-label"><Building2 size={13} /> Bundesland</span>
                  <span>{c.state || '–'}</span>
                </div>
                <div className="detail-item">
                  <span className="detail-label"><Landmark size={13} /> Registergericht</span>
                  <span>{c.court || '–'}</span>
                </div>
                <div className="detail-item">
                  <span className="detail-label"><Hash size={13} /> Registernummer</span>
                  <span>{c.register_number || '–'}</span>
                </div>
                <div className="detail-item">
                  <span className="detail-label"><Scale size={13} /> Rechtsform</span>
                  <span>{c.legal_form || '–'}</span>
                </div>
                <div className="detail-item">
                  <span className="detail-label"><FileText size={13} /> Dokumente</span>
                  <span className="chip-row">
                    {(c.documents || []).length ? c.documents.map((d) => <span className="doc-chip" key={d}>{d}</span>) : '–'}
                  </span>
                </div>
              </div>
              {c.watch && (
                <div className="info-strip" style={{ marginTop: 14 }}>
                  <Clock size={15} />
                  <span>Beobachtet seit {fmtDateTime(c.watch.created_at)} · nächste Prüfung {fmtDateTime(c.watch.next_check_at)}</span>
                </div>
              )}
              {(c.history || []).length > 0 && (
                <div className="profile-history">
                  <h4><HistoryIcon size={15} /> Registerhistorie ({c.history.length})</h4>
                  <ol className="timeline">
                    {c.history.map((h, i) => (
                      <li key={`${h.name}-${i}`}>
                        <span className="timeline-dot" />
                        <div>
                          <div className="timeline-main">{h.name}</div>
                          <div className="timeline-sub">{h.seat || '–'}</div>
                        </div>
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </Card>

            <Card>
              <h3><StickyNote size={16} /> Notiz &amp; Tags</h3>
              <label className="field-label" htmlFor="profile-note">Interne Notiz</label>
              <textarea id="profile-note" className="input" rows={4} placeholder="Ansprechpartner, Prüfvermerk, Vertragsstatus …" value={note} onChange={(e) => setNote(e.target.value)} />
              <label className="field-label" htmlFor="profile-tags">Tags (kommagetrennt – z. B. kunde, lieferant, mitbewerber)</label>
              <input id="profile-tags" className="input" placeholder="kunde, lieferant, prüfen" value={tags} onChange={(e) => setTags(e.target.value)} />
              <div className="detail-note-actions">
                {(c.tags || []).length > 0 && (
                  <div className="chip-row">
                    {c.tags.map((t) => <span className="tag-chip" key={t}>#{t}</span>)}
                  </div>
                )}
                <button type="button" className="btn btn-primary btn-sm" onClick={saveNote} disabled={savingNote}>
                  {savingNote ? <Spinner /> : <Check size={15} />} Speichern
                </button>
              </div>
              <div className="research-links">
                <h4><ExternalLink size={15} /> Externe Recherche</h4>
                <div className="chip-row">
                  <a className="chip-btn" href={c.source_url || 'https://www.handelsregister.de/'} target="_blank" rel="noopener noreferrer">Handelsregister</a>
                  <a className="chip-btn" href={`https://www.bundesanzeiger.de/pub/de/suchergebnis?4&suchbegriff=${encodeURIComponent(c.name)}`} target="_blank" rel="noopener noreferrer">Bundesanzeiger</a>
                  <a className="chip-btn" href={`https://www.unternehmensregister.de/ureg/?action=search&searchTerm=${encodeURIComponent(c.name)}`} target="_blank" rel="noopener noreferrer">Unternehmensregister</a>
                </div>
              </div>
            </Card>
          </div>

          <Card>
            <div className="section-head-row">
              <div>
                <h3><Sparkles size={16} /> Ähnliche Unternehmen (Lookalike)</h3>
                <p className="muted small">Lokal aus Namensbestandteilen, Rechtsform, Registerart und Region berechnet – ohne Portal-Kontingent.</p>
              </div>
              <div className="page-actions">
                {data.lookalikes?.search_params?.q && (
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => openSearchParams?.(data.lookalikes.search_params)}>
                    <ExternalLink size={15} /> Im Portal suchen
                  </button>
                )}
              </div>
            </div>
            {(data.lookalikes?.items || []).length === 0 ? (
              <p className="muted small">Keine ähnlichen Unternehmen im lokalen Bestand gefunden – Suche weitere Firmen über das Registerportal.</p>
            ) : (
              <div className="lookalike-grid">
                {data.lookalikes.items.slice(0, 6).map((item) => (
                  <button type="button" key={item.id} className="lookalike-card" onClick={() => openCompany?.(item.id)}>
                    <div className="lookalike-head">
                      <strong>{item.name}</strong>
                      <Badge tone="blue">{item.lookalike_score}</Badge>
                    </div>
                    <div className="muted small">{item.seat || '–'}{item.state ? `, ${item.state}` : ''} · {item.legal_form || item.register_type}</div>
                    <div className="lookalike-reasons">
                      {(item.reasons || []).slice(0, 2).map((r, i) => <span key={i}>{r}</span>)}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </Card>

          {(data.insights?.items || []).length > 0 && (
            <Card>
              <div className="section-head-row">
                <h3><Lightbulb size={16} /> Signale des Insight Agent ({data.insights.items.length})</h3>
                <button type="button" className="link-btn" onClick={() => navigate('insights')}>Alle Hinweise <ArrowUpRight size={14} /></button>
              </div>
              <ul className="mini-insights">
                {data.insights.items.slice(0, 5).map((i) => (
                  <li key={i.id}>
                    <Badge tone={i.severity === 'critical' ? 'red' : i.severity === 'warning' ? 'amber' : 'blue'}>
                      {i.category_label || i.category}
                    </Badge>
                    <div>
                      <strong>{i.title}</strong>
                      <span className="muted small">{i.body}</span>
                    </div>
                  </li>
                ))}
              </ul>
            </Card>
          )}

          {(c.changes || []).length > 0 && (
            <Card>
              <h3><Activity size={16} /> Erkannte Änderungen ({c.changes.length})</h3>
              <div className="change-list compact">
                {c.changes.map((ch) => (
                  <div className="change-item" key={ch.id}>
                    <div className="change-head">
                      <Badge tone={ch.acknowledged ? 'neutral' : 'amber'}>{FIELD_LABELS[ch.field] || ch.field}</Badge>
                      <span className="muted small">{fmtDateTime(ch.detected_at)}</span>
                    </div>
                    <div className="change-diff">
                      <span className="diff-old">{formatChangeValue(ch.field, ch.old_value)}</span>
                      <span className="diff-arrow">→</span>
                      <span className="diff-new">{formatChangeValue(ch.field, ch.new_value)}</span>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </div>
      )}

      {tab === 'finance' && (
        <Card>
          <FinancePanel
            companyId={companyId}
            companyName={c.name}
            financials={data.financials}
            meta={meta}
            toast={toast}
            onReload={() => load(true)}
            dark={dark}
          />
        </Card>
      )}

      {tab === 'deep' && (
        <Card>
          <DeepDivePanel
            companyId={companyId}
            companyName={c.name}
            analysis={data.analysis}
            meta={meta}
            toast={toast}
            onReload={() => load(true)}
          />
        </Card>
      )}

      {tab === 'network' && (
        <Card>
          <NetworkPanel
            companyId={companyId}
            companyName={c.name}
            network={data.network}
            meta={meta}
            toast={toast}
            onReload={() => load(true)}
            dark={dark}
            onOpenCompany={openCompany}
          />
          <div className="panel-foot-note">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => navigate('network')}>
              <NetworkIcon size={15} /> Verbindungspfade im Netzwerk berechnen <ArrowUpRight size={14} />
            </button>
          </div>
        </Card>
      )}

      {tab === 'publications' && (
        <Card>
          <PublicationsPanel
            companyId={companyId}
            companyName={c.name}
            publications={data.publications}
            meta={meta}
            toast={toast}
            onReload={() => load(true)}
          />
        </Card>
      )}

      {tab === 'chronicle' && (
        <Card>
          <div className="section-head-row">
            <div>
              <h3><HistoryIcon size={16} /> Firmenchronik</h3>
              <p className="muted small">Zusammengeführt aus Registerhistorie, Änderungsprotokoll, Finanzjahren, Publikationen, Personen und Beziehungen.</p>
            </div>
          </div>
          {(data.timeline || []).length === 0 ? (
            <EmptyState icon={HistoryIcon} title="Noch keine Chronik-Einträge" text="Erfasse Finanzen, Publikationen oder Netzwerkdaten – oder lade Demo-Daten." />
          ) : (
            <ol className="timeline full-timeline">
              {data.timeline.map((ev, i) => (
                <li key={`${ev.kind}-${i}`}>
                  <span className={`timeline-dot kind-${ev.kind}`}><TimelineIcon kind={ev.kind} /></span>
                  <div>
                    <div className="timeline-date">{ev.date ? fmtDate(ev.date) : 'ohne Datum'}</div>
                    <div className="timeline-main">{ev.title}</div>
                    {ev.detail && <div className="timeline-sub">{ev.detail}</div>}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </Card>
      )}
    </div>
  )
}
