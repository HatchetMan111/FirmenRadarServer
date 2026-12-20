import { useState } from 'react'
import { Plus, Trash2, Newspaper, RefreshCw, ExternalLink, Calendar, Info } from 'lucide-react'
import { api } from '../api'
import { Badge, EmptyState, Spinner } from './ui'
import { fmtDate } from '../format'

const TONES = {
  jahresabschluss: 'blue',
  bekanntmachung: 'neutral',
  kapital: 'amber',
  management: 'violet',
  news: 'green',
  sonstiges: 'neutral',
}

const EMPTY = { pub_date: '', category: 'jahresabschluss', title: '', source: '', url: '', summary: '' }

export default function PublicationsPanel({ companyId, companyName = '', publications = [], meta, toast, onReload }) {
  const categories = meta?.publication_categories || [
    { value: 'jahresabschluss', label: 'Jahresabschluss' },
    { value: 'bekanntmachung', label: 'Bekanntmachung' },
    { value: 'kapital', label: 'Kapitalmaßnahme' },
    { value: 'management', label: 'Management / Personalie' },
    { value: 'news', label: 'News' },
    { value: 'sonstiges', label: 'Sonstiges' },
  ]
  const labels = Object.fromEntries(categories.map((c) => [c.value, c.label]))
  const [form, setForm] = useState(EMPTY)
  const [formOpen, setFormOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [newsBusy, setNewsBusy] = useState(false)
  const [deleting, setDeleting] = useState(null)
  const [filter, setFilter] = useState('all')

  const set = (key, value) => setForm((f) => ({ ...f, [key]: value }))

  const submit = async (e) => {
    e.preventDefault()
    if (!form.title.trim()) {
      toast('Bitte einen Titel angeben.', 'error')
      return
    }
    setBusy(true)
    try {
      await api(`/api/companies/${companyId}/publications`, { method: 'POST', body: JSON.stringify(form) })
      toast('Publikation gespeichert', 'success')
      setForm(EMPTY)
      setFormOpen(false)
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const refreshNews = async () => {
    setNewsBusy(true)
    try {
      const res = await api(`/api/companies/${companyId}/news/refresh`, { method: 'POST' })
      if (res.error) {
        toast(`News-Abruf nicht möglich: ${res.error}`, 'error')
      } else if (res.added > 0) {
        toast(`${res.added} neue News gefunden`, 'success')
      } else {
        toast(`Keine neuen News (${res.fetched} Treffer geprüft)`, 'info')
      }
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setNewsBusy(false)
    }
  }

  const remove = async (id) => {
    if (!window.confirm('Publikation wirklich löschen?')) return
    setDeleting(id)
    try {
      await api(`/api/publications/${id}`, { method: 'DELETE' })
      toast('Publikation gelöscht', 'info')
      await onReload?.()
    } catch (err) {
      toast(err.message, 'error')
    } finally {
      setDeleting(null)
    }
  }

  const shown = filter === 'all' ? publications : publications.filter((p) => p.category === filter)

  return (
    <div className="publications-panel">
      <div className="panel-head-row">
        <p className="panel-hint">
          <Info size={13} /> Jahresabschlüsse, Bekanntmachungen, Kapital-/Management-Ereignisse und News an einem Ort.
          News werden optional über die öffentliche Google-News-Suche geladen; alles andere pflegst du manuell.
        </p>
        <div className="page-actions">
          <button type="button" className="btn btn-secondary btn-sm" onClick={refreshNews} disabled={newsBusy}>
            {newsBusy ? <Spinner /> : <RefreshCw size={15} />} News aktualisieren
          </button>
          <button type="button" className={`btn btn-sm ${formOpen ? 'btn-secondary' : 'btn-primary'}`} onClick={() => setFormOpen((o) => !o)}>
            <Plus size={15} /> Publikation
          </button>
        </div>
      </div>

      {formOpen && (
        <form className="panel-form" onSubmit={submit}>
          <h3>Publikation / News erfassen</h3>
          <div className="form-grid form-grid-3">
            <div className="field">
              <label htmlFor="pub-title">Titel *</label>
              <input id="pub-title" className="input" placeholder="z. B. Jahresabschluss 2024" value={form.title} onChange={(e) => set('title', e.target.value)} required />
            </div>
            <div className="field">
              <label htmlFor="pub-category">Kategorie</label>
              <select id="pub-category" className="input" value={form.category} onChange={(e) => set('category', e.target.value)}>
                {categories.map((c) => (
                  <option key={c.value} value={c.value}>{c.label}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="pub-date">Datum</label>
              <input id="pub-date" className="input" type="date" value={form.pub_date} onChange={(e) => set('pub_date', e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="pub-source">Quelle</label>
              <input id="pub-source" className="input" placeholder="z. B. Bundesanzeiger" value={form.source} onChange={(e) => set('source', e.target.value)} />
            </div>
            <div className="field form-span-2">
              <label htmlFor="pub-url">URL</label>
              <input id="pub-url" className="input" placeholder="https://…" value={form.url} onChange={(e) => set('url', e.target.value)} />
            </div>
            <div className="field form-span-3">
              <label htmlFor="pub-summary">Zusammenfassung</label>
              <textarea id="pub-summary" className="input" rows={2} value={form.summary} onChange={(e) => set('summary', e.target.value)} />
            </div>
          </div>
          <div className="panel-form-actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setFormOpen(false)}>Abbrechen</button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={busy}>{busy ? <Spinner /> : <Plus size={15} />} Speichern</button>
          </div>
        </form>
      )}

      <div className="filter-chips">
        <button type="button" className={`chip-btn ${filter === 'all' ? 'active' : ''}`} onClick={() => setFilter('all')}>
          Alle ({publications.length})
        </button>
        {categories.map((c) => {
          const count = publications.filter((p) => p.category === c.value).length
          if (!count) return null
          return (
            <button key={c.value} type="button" className={`chip-btn ${filter === c.value ? 'active' : ''}`} onClick={() => setFilter(c.value)}>
              {c.label} ({count})
            </button>
          )
        })}
      </div>

      {shown.length === 0 ? (
        <EmptyState
          icon={Newspaper}
          title="Keine Publikationen"
          text={companyName ? `Für ${companyName} sind noch keine Publikationen oder News erfasst.` : 'Noch keine Publikationen erfasst.'}
        />
      ) : (
        <ul className="pub-list">
          {shown.map((p) => (
            <li key={p.id} className="pub-item">
              <div className="pub-head">
                <div className="pub-head-main">
                  <Badge tone={TONES[p.category] || 'neutral'}>{labels[p.category] || p.category}</Badge>
                  {p.is_demo && <Badge tone="amber">Demo</Badge>}
                  {p.pub_date && (
                    <span className="muted small pub-date">
                      <Calendar size={12} /> {fmtDate(p.pub_date)}
                    </span>
                  )}
                </div>
                <div className="pub-actions">
                  {p.url && (
                    <a className="icon-btn icon-btn-sm" href={p.url} target="_blank" rel="noopener noreferrer" title="Quelle öffnen">
                      <ExternalLink size={15} />
                    </a>
                  )}
                  <button type="button" className="icon-btn icon-btn-sm danger" onClick={() => remove(p.id)} disabled={deleting === p.id} title="Publikation löschen">
                    {deleting === p.id ? <Spinner size={14} /> : <Trash2 size={15} />}
                  </button>
                </div>
              </div>
              <h3 className="pub-title">{p.title}</h3>
              {p.source && <div className="pub-source muted small">{p.source}</div>}
              {p.summary && <p className="pub-summary">{p.summary}</p>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
