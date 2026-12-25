import {
  BarController, BarElement, CategoryScale, Chart, Filler, LinearScale, LineController, LineElement, PointElement, Tooltip,
} from 'chart.js'
import { useReducedMotion } from 'motion/react'
import { useEffect, useEffectEvent, useRef } from 'react'
import { formatCompact, formatValue, title } from '../lib/format.js'

const MAX_BARS = 20
const COLORS = { coal: '#272E2E', lime: '#F3FD4A', faded: '#BFC1BA', line: '#D3D3CA', text: '#1D2322', muted: '#595E5B' }
const FONT = { family: "'Instrument Sans Variable', sans-serif", size: 13 }

/** A hatched track behind every bar, so its length reads against the full width. */
const tracks = {
  id: 'tracks',
  beforeDatasetsDraw(chart) {
    if (chart.config.type !== 'bar') return
    const { ctx, chartArea } = chart
    const tile = document.createElement('canvas')
    tile.width = tile.height = 8
    const pen = tile.getContext('2d')
    pen.strokeStyle = '#DAD9D1'
    pen.lineWidth = 1.5
    pen.beginPath()
    for (const at of [-8, 0, 8]) {
      pen.moveTo(at, 8)
      pen.lineTo(at + 8, 0)
    }
    pen.stroke()
    ctx.save()
    ctx.fillStyle = ctx.createPattern(tile, 'repeat')
    for (const bar of chart.getDatasetMeta(0).data) {
      ctx.beginPath()
      ctx.roundRect(chartArea.left, bar.y - bar.height / 2, chartArea.width, bar.height, bar.height / 2)
      ctx.fill()
    }
    ctx.restore()
  },
}

Chart.register(BarController, BarElement, CategoryScale, Filler, LinearScale, LineController, LineElement, PointElement, Tooltip, tracks)

/** Horizontal bars or a line. Clicking a bar or point calls onSelect with its label. */
export default function ResultChart({ type, columns, rows, x, y, onSelect, selected }) {
  const canvas = useRef(null)
  const reduced = useReducedMotion()
  const select = useEffectEvent((label) => onSelect?.(label))

  const labelOf = (row) => x.map((i) => formatValue(row[i], columns[i].name) || 'empty').join(' ')
  const bars = type === 'bar'
  const visible = bars ? rows.slice(0, MAX_BARS) : rows
  // Strings, so the chart is only rebuilt when the picture would change.
  const labels = JSON.stringify(visible.map(labelOf))
  const values = JSON.stringify(visible.map((row) => row[y]))
  const measure = title(columns[y].name)

  useEffect(() => {
    const names = JSON.parse(labels)
    const isPhone = canvas.current.clientWidth < 480
    const cut = (text, max) => (text.length > max ? `${text.slice(0, max - 1)}…` : text)
    const category = {
      grid: { display: false },
      border: { color: COLORS.line },
      ticks: {
        color: COLORS.text, font: FONT, maxRotation: 0, autoSkip: !bars,
        callback: (_value, i) => cut(names[i] ?? '', bars ? (isPhone ? 14 : 28) : 12),
      },
    }
    const data = JSON.parse(values)
    const present = data.filter((value) => value !== null)
    const top = Math.max(...present)
    // The biggest bar is lime, or the one the user picked.
    const fills = names.map((name, i) => {
      if (selected !== null) return name === selected ? COLORS.lime : COLORS.faded
      return data[i] === top ? COLORS.lime : COLORS.coal
    })
    // Shade under a line only when its axis starts at zero, or the area would mislead.
    const fromZero = Math.min(...present) >= 0 && Math.min(...present) < top / 2
    const amount = {
      beginAtZero: bars || fromZero,
      grid: { color: COLORS.line, display: !bars },
      border: { display: false },
      ticks: { color: COLORS.muted, font: FONT, maxTicksLimit: 6, callback: formatCompact },
    }
    const chart = new Chart(canvas.current, {
      type: bars ? 'bar' : 'line',
      data: {
        labels: names,
        datasets: [{
          label: measure,
          data,
          backgroundColor: bars ? fills : 'rgb(243 253 74 / 0.75)',
          hoverBackgroundColor: COLORS.lime,
          borderColor: COLORS.coal,
          borderWidth: bars ? names.map((_name, i) => (fills[i] === COLORS.lime ? 1.5 : 0)) : 2,
          hoverBorderWidth: bars ? 1.5 : 2,
          borderSkipped: false,
          borderRadius: 99,
          maxBarThickness: 24,
          fill: !bars && fromZero,
          tension: 0.3,
          cubicInterpolationMode: 'monotone',
          pointRadius: names.length > 60 ? 0 : 4,
          pointHoverRadius: 7,
          pointBackgroundColor: names.map((name) => (name === selected ? COLORS.lime : COLORS.coal)),
          pointHoverBackgroundColor: COLORS.lime,
        }],
      },
      options: {
        indexAxis: bars ? 'y' : 'x',
        responsive: true,
        maintainAspectRatio: false,
        animation: reduced ? false : { duration: 650, easing: 'easeOutCubic' },
        interaction: bars ? { mode: 'nearest', intersect: true } : { mode: 'index', intersect: false },
        onClick: (_event, hits) => hits.length && select(names[hits[0].index]),
        onHover: (event, hits) => {
          event.native.target.style.cursor = hits.length ? 'pointer' : 'default'
        },
        plugins: {
          tooltip: {
            backgroundColor: COLORS.coal, titleFont: { ...FONT, weight: 600 }, bodyFont: FONT, padding: { x: 14, y: 10 }, cornerRadius: 18, displayColors: false,
            callbacks: { label: (item) => `${measure}: ${formatValue(item.raw) || 'empty'}` },
          },
        },
        scales: bars ? { y: category, x: amount } : { x: category, y: amount },
      },
    })
    return () => chart.destroy()
  }, [labels, values, measure, bars, reduced, selected])

  return (
    <div data-still>
      <div style={{ height: bars ? visible.length * 36 + 40 : 280 }}>
        <canvas ref={canvas} role="img" aria-label={`${bars ? 'Bar' : 'Line'} chart of ${measure}. Switch to Table for the values.`} />
      </div>
      {visible.length < rows.length && (
        <p className="mt-1 text-sm text-muted">
          Showing the first {MAX_BARS} of {rows.length}. Switch to Table to see all.
        </p>
      )}
    </div>
  )
}
