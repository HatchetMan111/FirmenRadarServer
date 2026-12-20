import { useCallback, useEffect, useMemo, useState } from 'react'
import { Network as NetworkIcon, Route, ArrowRight, Info, ExternalLink, RefreshCw, Users, Building2 } from 'lucide-react'
import { api } from '../api'
import Chart from '../components/Chart'
import NetworkPanel from '../components/NetworkPanel'
import { Badge, Card, EmptyState, ErrorBanner, Skeleton, Spinner } from '../components/ui'
import { networkOption } from '../charts'

export default function NetworkPage({ meta, toast, openCompany, dark }) {
  const [overview, setOverview] = useState(null)
  const [selectedId, setSelectedId] = useState('')
  const [selectedData, setSelectedData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [selectedLoading, setSelectedLoading] = useState(false)
  const [error, setError] = useState('')
  const [fromId, setFromId] = useState('')
  const [toId, setToId] = useState('')
  const [pathBusy, setPathBusy] = useState(false)
  const [pathResult, setPathResult] = useState(null)
  const [pathError, setPathError] = useState('')

  const loadOverview = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const res = await api('/api/network')
      setOverview(res)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  const loadSelected = useCallback(async (id) => {
    if (!id) {
      setSelectedData(null)
      return
    }
    setSelectedLoading(true)
    try {
      const res = await api(`/api/network?company_id=${id}&depth=2`)
      setSelectedData(res)
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setSelectedLoading(false)
    }
  }, [toast])

  useEffect(() => {
    loadOverview()
  }, [loadOverview])

  useEffect(() => {
    loadSelected(selectedId)
  }, [selectedId, loadSelected])

  const companies = overview?.companies || []
  const globalGraph = overview?.graph || { nodes: [], edges: [] }
  const globalOption = useMemo(() => networkOption(globalGraph, dark), [globalGraph, dark])
  const selectedOption = useMemo(() => networkOption(selectedData?.graph || { nodes: [], edges: [] }, dark), [selectedData, dark])

  const computePath = async (e) => {
    e.preventDefault()
    if (!fromId || !toId) {
      setPathError('Bitte Start- und Zielunternehmen wählen.')
      return
    }
    setPathBusy(true)
    setPathError('')
    setPathResult(null)
    try {
      const res = await api(`/api/network/path?from_id=${fromId}&to_id=${toId}`)
      setPathResult(res)
    } catch (err) {
      setPathError(err.message)
    } finally {
      setPathBusy(false)
    }
  }

  const swapPath = () => {
    setFromId(toId)
    setToId(fromId)
    setPathResult(null)
  }

  if (loading) {
    return (
      <div className="page">
        <div className="page-head"><Skeleton height={32} width={220} /></div>
        <Card><Skeleton height={160} /></Card>
        <Card><Skeleton height={360} /></Card>
      </div>
    )
  }

  return (
    <div className="page network-page">
      <div className="page-head">
        <div>
          <h1>Netzwerk</h1>
          <p>Beteiligungen, Tochtergesellschaften, Schlüsselpersonen und kürzeste Verbindungspfade – Warm-Intro statt Kaltakquise.</p>
        </div>
        <div className="page-actions">
          <button type="button" className="btn btn-secondary" onClick={loadOverview}>
            <RefreshCw size={16} /> Aktualisieren
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} onRetry={loadOverview} />}

      <Card>
        <div className="section-head-row">
          <div>
            <h3><Route size={17} /> Verbindungspfad finden</h3>
            <p className="muted small">Kürzester Weg zwischen zwei Unternehmen – über Beziehungen und gemeinsame Schlüsselpersonen.</p>
          </div>
          {pathResult?.connected && <Badge tone={pathResult.warm_intro ? 'green' : 'blue'}>{pathResult.hops} Schritte</Badge>}
        </div>
        <form className="path-form" onSubmit={computePath}>
          <div className="field">
            <label htmlFor="path-from">Von Unternehmen</label>
            <select id="path-from" className="input" value={fromId} onChange={(e) => setFromId(e.target.value)}>
              <option value="">– Start wählen –</option>
              {companies.map((c) => (
                <option key={c.id} value={c.id}>{c.name}{c.seat ? ` (${c.seat})` : ''}</option>
              ))}
            </select>
          </div>
          <button type="button" className="btn btn-ghost path-swap" onClick={swapPath} title="Start und Ziel tauschen">
            ⇄
          </button>
          <div className="field">
            <label htmlFor="path-to">Zu Unternehmen</label>
            <select id="path-to" className="input" value={toId} onChange={(e) => setToId(e.target.value)}>
              <option value="">– Ziel wählen –</option>
              {companies.map((c) => (
                <option key={c.id} value={c.id}>{c.name}{c.seat ? ` (${c.seat})` : ''}</option>
              ))}
            </select>
          </div>
          <button type="submit" className="btn btn-primary path-submit" disabled={pathBusy}>
            {pathBusy ? <Spinner /> : <Route size={16} />} Pfad berechnen
          </button>
        </form>
        {pathError && <div className="banner banner-error" role="alert"><div className="banner-body">{pathError}</div></div>}
        {pathResult && !pathResult.connected && (
          <div className="banner banner-warn">
            <Info size={16} />
            <div className="banner-body">{pathResult.message}</div>
          </div>
        )}
        {pathResult?.connected && (
          <div className="path-result">
            <div className={`path-summary ${pathResult.warm_intro ? 'warm' : ''}`}>
              <strong>{pathResult.message}</strong>
              {pathResult.warm_intro && <span>Warm-Intro über <b>{pathResult.warm_intro}</b> – gemeinsamen Kontakt als Türöffner nutzen.</span>}
            </div>
            <div className="path-chain">
              {pathResult.nodes.map((node, i) => (
                <div className="path-fragment" key={node.id}>
                  <div className={`path-node kind-${node.kind}`}>
                    <span className="path-node-icon">
                      {node.kind === 'company' ? <Building2 size={16} /> : node.kind === 'person' ? <Users size={16} /> : <NetworkIcon size={16} />}
                    </span>
                    <div>
                      <strong>{node.label}</strong>
                      <span className="muted small">{node.kind_label}</span>
                    </div>
                    {node.company_id && openCompany && (
                      <button type="button" className="icon-btn icon-btn-sm" onClick={() => openCompany(node.company_id)} title="Profil öffnen">
                        <ExternalLink size={14} />
                      </button>
                    )}
                  </div>
                  {i < pathResult.steps.length && (
                    <div className="path-edge">
                      <ArrowRight size={15} />
                      <span>{pathResult.steps[i].label}</span>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </Card>

      <Card>
        <div className="section-head-row">
          <div>
            <h3><NetworkIcon size={17} /> Netzwerk erkunden</h3>
            <p className="muted small">Firma auswählen, um Beziehungen und Schlüsselpersonen zu pflegen – oder gesamtes Netzwerk anzeigen.</p>
          </div>
          <div className="network-select-wrap">
            <select
              className="input"
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
              aria-label="Firma für Netzwerkansicht wählen"
            >
              <option value="">Gesamtes Netzwerk ({globalGraph.nodes?.length || 0} Knoten)</option>
              {companies.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
            {selectedId && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => openCompany?.(Number(selectedId))}>
                Profil öffnen
              </button>
            )}
          </div>
        </div>

        {selectedId ? (
          selectedLoading || !selectedData ? (
            <Skeleton height={380} />
          ) : (
            <NetworkPanel
              companyId={Number(selectedId)}
              companyName={companies.find((c) => String(c.id) === String(selectedId))?.name || ''}
              network={selectedData}
              meta={meta}
              toast={toast}
              onReload={() => loadSelected(selectedId)}
              dark={dark}
              onOpenCompany={openCompany}
            />
          )
        ) : (globalGraph.nodes || []).length === 0 ? (
          <EmptyState
            icon={NetworkIcon}
            title="Noch kein Netzwerk vorhanden"
            text="Firmen suchen und im Firmenprofil unter „Netzwerk“ Beziehungen und Schlüsselpersonen anlegen – oder Demo-Daten laden."
          />
        ) : (
          <>
            <p className="panel-hint">
              <Info size={13} /> Klicke auf eine Firmen-Knoten, um das Profil zu öffnen. Für Pflege der Beziehungen oben eine Firma auswählen.
            </p>
            <Chart
              option={globalOption}
              height={440}
              label="Gesamtes Firmennetzwerk"
              onClick={(p) => {
                if (p?.dataType === 'node' && p.data?.companyId) openCompany?.(p.data.companyId)
              }}
            />
            <div className="network-legend">
              <span><i className="n-dot company" /> Unternehmen</span>
              <span><i className="n-dot person" /> Personen</span>
              <span><i className="n-dot external" /> Externe</span>
            </div>
          </>
        )}
      </Card>
    </div>
  )
}
