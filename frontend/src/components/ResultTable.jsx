import { useState } from 'react'
import { formatCount, formatValue, title } from '../lib/format.js'

const PAGE = 50

export default function ResultTable({ columns, rows, truncated = false }) {
  const [shown, setShown] = useState(PAGE)
  return (
    <div data-still>
      <div className="max-h-96 overflow-auto rounded-2xl bg-white">
        <table className="w-full border-collapse text-sm">
          <thead className="sticky top-0 bg-white">
            <tr>
              {columns.map((column, i) => (
                <th key={i} scope="col" className="border-b border-line px-4 py-3 text-left font-medium text-muted whitespace-nowrap">
                  {title(column.name)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, shown).map((row, r) => (
              <tr key={r} className="border-b border-line/50 last:border-0">
                {row.map((cell, c) => (
                  <td key={c} className={`max-w-72 truncate px-4 py-2 ${typeof cell === 'number' ? 'tabular-nums' : ''}`} title={cell === null ? undefined : String(cell)}>
                    {cell === null ? <span className="text-muted">empty</span> : formatValue(cell, columns[c].name)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {(rows.length > shown || truncated) && (
        <p className="mt-2 flex flex-wrap gap-x-3 text-sm text-muted">
          Showing {Math.min(shown, rows.length)} of {truncated ? 'more than ' : ''}
          {formatCount(rows.length, 'row')}
          {rows.length > shown && (
            <button type="button" className="font-medium text-ink underline" onClick={() => setShown(shown + 200)}>
              Show more
            </button>
          )}
        </p>
      )}
    </div>
  )
}
