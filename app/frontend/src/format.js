export const FIELD_LABELS = {
  name: 'Firmenname',
  seat: 'Sitz',
  state: 'Bundesland',
  court: 'Registergericht',
  register_number: 'Registernummer',
  register_type: 'Registerart',
  status: 'Status',
  legal_form: 'Rechtsform',
  documents: 'Dokumente',
  history: 'Historie',
}

export function fmtDateTime(iso) {
  if (!iso) return '–'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString('de-DE', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function fmtDate(iso) {
  if (!iso) return '–'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

export function fmtRelative(iso) {
  if (!iso) return '–'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const diff = Date.now() - d.getTime()
  const future = diff < 0
  const abs = Math.abs(diff)
  const mins = Math.round(abs / 60000)
  const hours = Math.round(abs / 3600000)
  const days = Math.round(abs / 86400000)
  let text
  if (mins < 1) text = 'gerade eben'
  else if (mins < 60) text = `${mins} Min.`
  else if (hours < 24) text = `${hours} Std.`
  else text = `${days} Tg.`
  if (text === 'gerade eben') return text
  return future ? `in ${text}` : `vor ${text}`
}

export function fmtBytes(n) {
  if (n === null || n === undefined) return '–'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(1)} MB`
}

export function truncate(value, max = 30) {
  const s = String(value ?? '')
  return s.length > max ? `${s.slice(0, max - 1)}…` : s
}

export function formatChangeValue(field, value) {
  if (value === null || value === undefined || value === '') return '–'
  try {
    if (field === 'history') {
      const arr = JSON.parse(value)
      if (Array.isArray(arr)) {
        if (arr.length === 0) return '–'
        return arr.map((h) => `${h.name}${h.seat ? ` (${h.seat})` : ''}`).join(' → ')
      }
    }
    if (field === 'documents') {
      const arr = JSON.parse(value)
      if (Array.isArray(arr)) return arr.length ? arr.join(', ') : '–'
    }
  } catch {
    /* normaler Text */
  }
  return String(value)
}

export function statusTone(status) {
  const s = (status || '').toLowerCase()
  if (s.includes('aktuell')) return 'green'
  if (s.includes('gelöscht') || s.includes('aufgehoben')) return 'red'
  if (s.includes('insolvenz')) return 'amber'
  return 'neutral'
}
