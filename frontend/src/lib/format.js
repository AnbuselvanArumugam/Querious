const number = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })
const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 1 })

const isLabelNumber = (name) => /(^|_)(id|year|month|day|week|quarter|code|zip|phone)$/i.test(name)

/** A table cell or chart label as text. Ids and years are shown without commas. */
export function formatValue(value, column = '') {
  if (value === null || value === undefined) return ''
  if (typeof value === 'boolean') return value ? 'yes' : 'no'
  if (typeof value === 'number') return isLabelNumber(column) ? String(value) : number.format(value)
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

export const formatCompact = (value) => compact.format(value)
export const formatCount = (count, noun) => `${number.format(count)} ${noun}${count === 1 ? '' : 's'}`
export const title = (name) => {
  const text = String(name).replaceAll('_', ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function formatWhen(iso) {
  const date = new Date(iso)
  const time = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  if (date.toDateString() === new Date().toDateString()) return time
  return `${date.toLocaleDateString([], { day: 'numeric', month: 'short' })}, ${time}`
}
