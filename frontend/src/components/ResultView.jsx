import { ChartBarBig, ChartLine, Hash, Table2 } from 'lucide-react'
import { title } from '../lib/format.js'
import ResultChart from './ResultChart.jsx'
import ResultTable from './ResultTable.jsx'

const TYPES = {
  bar: { label: 'Bars', icon: ChartBarBig },
  line: { label: 'Line', icon: ChartLine },
  value: { label: 'Figure', icon: Hash },
  table: { label: 'Table', icon: Table2 },
}

/** Switch between the chart types that suit the result. */
export function TypeToggle({ options, value, onChange, activeClass = 'bg-white text-ink' }) {
  if (options.length < 2) return null
  return (
    <div role="group" aria-label="Show as" className="flex gap-1">
      {options.map((option) => {
        const { label, icon: Icon } = TYPES[option]
        return (
          <button
            key={option}
            type="button"
            aria-pressed={value === option}
            onClick={() => onChange(option)}
            className={`flex h-10 items-center gap-1.5 rounded-full px-3.5 text-sm font-medium transition-colors ${value === option ? activeClass : 'bg-pill text-muted hover:text-ink'}`}
          >
            <Icon size={15} />
            <span className="max-sm:sr-only">{label}</span>
          </button>
        )
      })}
    </div>
  )
}

/** A result as a chart or table. A single figure has no chart: the headline shows it. */
export default function ResultView({ result, chart, type, measure, onMeasure, onSelect, selected = null }) {
  if (type === 'value') return null
  if (type === 'table')
    return <ResultTable columns={result.columns} rows={result.rows} truncated={result.truncated} />
  const y = chart.y.includes(measure) ? measure : chart.y[0]
  return (
    <div>
      {chart.y.length > 1 && (
        <label className="mb-2 flex items-center gap-2 text-sm text-muted">
          Show
          <select value={y} onChange={(event) => onMeasure(Number(event.target.value))} className="rounded-full bg-white px-3 py-1.5 text-ink">
            {chart.y.map((i) => (
              <option key={i} value={i}>{title(result.columns[i].name)}</option>
            ))}
          </select>
        </label>
      )}
      <ResultChart type={type} columns={result.columns} rows={result.rows} x={chart.x} y={y} onSelect={onSelect} selected={selected} />
    </div>
  )
}
