const escape = (value) => {
  const text = value === null || value === undefined ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value)
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}

/** CSV text for a result. Quotes, commas and line breaks are escaped, headers included. */
export const toCsv = (columns, rows) =>
  [columns.map((column) => column.name), ...rows].map((row) => row.map(escape).join(',')).join('\r\n')

/** A file name made from a heading. */
export const fileName = (text) =>
  (text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '').slice(0, 60) || 'result') + '.csv'
