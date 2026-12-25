import { Download, Pin, PinOff, X } from 'lucide-react'
import { useState } from 'react'
import { saveFile } from '../lib/api.js'
import { fileName, toCsv } from '../lib/csv.js'
import { title } from '../lib/format.js'
import { useWorkspace } from '../state/context.js'
import ResultView, { TypeToggle } from './ResultView.jsx'
import SqlEditor from './SqlEditor.jsx'
import Folder from './Folder.jsx'
import { Button, DriftCard, IconButton } from './ui.jsx'

// Outside the component, so it only runs when the panel appears.
const reveal = (panel) => panel?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })

export default function AnswerCard({ message }) {
  const { ask, busy, runEditedSql, isPinned, pin, unpin } = useWorkspace()
  const { result, chart, sql } = message
  const [choice, setChoice] = useState(null)
  const [measure, setMeasure] = useState(null)
  const [selected, setSelected] = useState(null)
  // Edited SQL can return a different shape, so a choice only holds while it fits.
  const type = chart.options.includes(choice) ? choice : chart.type
  const pinned = isPinned(sql)

  const run = async (draft) => {
    await runEditedSql(message.id, draft)
    setChoice(null)
    setSelected(null)
  }
  const download = () =>
    saveFile(new Blob(['\ufeff', toCsv(result.columns, result.rows)], { type: 'text/csv;charset=utf-8' }), fileName(message.heading))
  const togglePin = () =>
    pinned ? unpin((p) => p.sql === sql) : pin({ sql, heading: message.heading, type, measure })
  const askAbout = (question) => ask(question) && setSelected(null)
  const field = chart.x.map((i) => title(result.columns[i].name).toLowerCase()).join(' and ')

  const controls = (
    <>
      <TypeToggle options={chart.options} value={type} onChange={setChoice} />
      {result.rows.length > 0 && (
        <>
          <IconButton
            label={pinned ? 'Unpin from dashboard' : 'Pin to dashboard'}
            onClick={togglePin}
            className={pinned ? 'bg-lime text-ink' : undefined}
          >
            {pinned ? <PinOff size={17} /> : <Pin size={17} />}
          </IconButton>
          <IconButton label="Download as CSV" onClick={download}>
            <Download size={17} />
          </IconButton>
        </>
      )}
    </>
  )

  return (
    <Folder
      tab={<h2 className="text-lg leading-snug font-medium">{message.heading}</h2>}
      aside={<div className="hidden items-center gap-1.5 sm:flex">{controls}</div>}
      bodyClass="flex flex-col gap-5 px-5 pt-2 pb-5 sm:px-6 sm:pb-6"
    >
      <div>
        <p className="text-5xl leading-tight font-medium tracking-tight [overflow-wrap:anywhere]">{message.headline}</p>
        <p className="mt-1 max-w-prose leading-relaxed text-muted">{message.explanation}</p>
      </div>
      {/* Beside the tab on wide screens; there is no room for them there on phones. */}
      <div className="flex flex-wrap items-center gap-1.5 sm:hidden">{controls}</div>

      {result.rows.length > 0 && (
        <ResultView result={result} chart={chart} type={type} measure={measure} onMeasure={setMeasure} onSelect={setSelected} selected={selected} />
      )}
      {selected !== null && type !== 'table' && (
        <div
          ref={reveal}
          className="flex scroll-mb-4 flex-wrap items-center gap-2 rounded-[26px] bg-lime py-2 pr-2 pl-5 text-sm"
        >
          <span className="mr-auto font-medium">{selected}</span>
          <Button disabled={busy} onClick={() => askAbout(`Show only the rows where ${field} is ${selected}`)}>
            Filter to this
          </Button>
          <Button disabled={busy} onClick={() => askAbout(`Break down ${selected} in more detail`)}>
            Drill down
          </Button>
          <IconButton label="Clear selection" onClick={() => setSelected(null)}>
            <X size={16} />
          </IconButton>
        </div>
      )}

      {/* A new key resets the editor when the stored SQL changes. */}
      <SqlEditor key={sql} sql={sql} onRun={run} initiallyOpen={Boolean(message.edited)} />

      {message.follow_ups?.length > 0 && (
        <div className="grid gap-2.5 sm:grid-cols-3">
          {message.follow_ups.map((question) => (
            <DriftCard
              as="button"
              type="button"
              key={question}
              disabled={busy}
              onClick={() => ask(question)}
              className="rounded-3xl bg-white px-4.5 py-3.5 text-left text-sm leading-snug disabled:opacity-60"
            >
              {question}
            </DriftCard>
          ))}
        </div>
      )}
    </Folder>
  )
}
