import { PinOff } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Folder from '../components/Folder.jsx'
import Page from '../components/Page.jsx'
import ResultView, { TypeToggle } from '../components/ResultView.jsx'
import { DriftCard, Empty, ErrorNote, IconButton } from '../components/ui.jsx'
import { runPinnedSql } from '../lib/api.js'
import { formatValue, title } from '../lib/format.js'
import { useWorkspace } from '../state/context.js'

export default function Dashboard() {
  const { pins } = useWorkspace()
  return (
    <Page title="Dashboard">
      <p className="pt-5 pb-6 text-muted">Pinned charts, worked out again from your current data.</p>
      {pins.length ? (
        <div className="grid items-start gap-x-5 gap-y-6 pb-8 lg:grid-cols-2">
          {pins.map((pin) => <PinnedCard key={pin.id} pin={pin} />)}
        </div>
      ) : (
        <Empty title="Nothing pinned yet">
          Use the pin button on an answer in <Link to="/app" className="font-medium text-ink underline">Chat</Link> to keep its chart here.
        </Empty>
      )}
    </Page>
  )
}

function Figure({ answer }) {
  const { result, chart } = answer
  const row = result.rows[0]
  return (
    <div>
      <p className="text-5xl font-medium tracking-tight">{formatValue(row[chart.y[0]]) || 'empty'}</p>
      <p className="text-muted">
        {[...chart.x.map((i) => formatValue(row[i], result.columns[i].name)), title(result.columns[chart.y[0]].name)].join(', ')}
      </p>
    </div>
  )
}

function PinnedCard({ pin }) {
  const { unpin, updatePin, changes, datasets } = useWorkspace()
  const [answer, setAnswer] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let current = true
    runPinnedSql(pin.sql).then(
      (fresh) => current && (setAnswer(fresh), setError(null)),
      (problem) => current && setError(problem),
    )
    return () => { current = false }
  }, [pin.sql, changes, datasets])

  const type = answer?.chart.options.includes(pin.type) ? pin.type : answer?.chart.type
  return (
    <DriftCard className="min-w-0">
      <Folder
        tab={<h2 className="text-lg leading-snug font-medium [overflow-wrap:anywhere]">{pin.heading}</h2>}
        aside={<IconButton label={`Unpin ${pin.heading}`} onClick={() => unpin((p) => p.id === pin.id)}><PinOff size={17} /></IconButton>}
        bodyClass="flex flex-col gap-4 px-5 pt-2 pb-5 sm:px-6"
      >
      {answer && !error && (
        <div className="flex">
          <TypeToggle options={answer.chart.options} value={type} onChange={(next) => updatePin(pin.id, { type: next })} />
        </div>
      )}
      {error && <ErrorNote error={error} />}
      {!answer && !error && <p className="py-10 text-center text-muted" role="status">Loading</p>}
      {answer && !error && type === 'value' && <Figure answer={answer} />}
      {answer && !error && type !== 'value' && (
        <ResultView result={answer.result} chart={answer.chart} type={type} measure={pin.measure} onMeasure={(measure) => updatePin(pin.id, { measure })} />
      )}
      </Folder>
    </DriftCard>
  )
}
