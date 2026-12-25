import * as m from 'motion/react-m'
import { memo } from 'react'
import AnswerCard from './AnswerCard.jsx'
import { Avatar } from './Brand.jsx'
import EditCard from './EditCard.jsx'
import { Button, Card, ErrorNote } from './ui.jsx'
import { useWorkspace } from '../state/context.js'

const STEPS = [
  ['reading_schema', 'Reading schema'],
  ['writing_sql', 'Writing SQL'],
  ['checking', 'Checking'],
  ['running', 'Running'],
  ['explaining', 'Explaining'],
]

function Steps({ current }) {
  const at = STEPS.findIndex(([id]) => id === current)
  return (
    <Card className="w-fit px-5 py-4">
      <p className="font-medium" role="status">{STEPS[at]?.[1]}</p>
      <div className="mt-2 flex w-56 max-w-full gap-1.5" aria-hidden="true">
        {STEPS.map(([id], i) => (
          <span key={id} className={`h-2 flex-1 rounded-full transition-colors duration-300 ${i < at ? 'bg-coal' : i === at ? 'bg-lime' : 'bg-line'}`} />
        ))}
      </div>
    </Card>
  )
}

function Failed({ message, onChange }) {
  const { ask, busy } = useWorkspace()
  return (
    <ErrorNote error={message.error}>
      <div className="mt-4 flex gap-2">
        {message.own && <Button variant="primary" onClick={() => onChange(message.question)}>Change the SQL</Button>}
        <Button disabled={busy} onClick={() => ask(message.question)}>{message.own ? 'Run again' : 'Ask again'}</Button>
      </div>
    </ErrorNote>
  )
}

const slide = { initial: { opacity: 0, y: 14 }, animate: { opacity: 1, y: 0 }, transition: { duration: 0.3 } }

export default memo(function Message({ message, onChange }) {
  return (
    <article className="flex flex-col gap-4">
      <m.p
        {...slide}
        className={`ml-auto max-w-[85%] rounded-[26px] rounded-br-lg bg-coal px-5 py-3 leading-relaxed whitespace-pre-wrap text-white [overflow-wrap:anywhere] ${message.own ? 'font-mono text-[13px]' : ''}`}
      >
        {message.question}
      </m.p>
      <div className="flex gap-2 sm:gap-3">
        <Avatar busy={message.kind === 'pending'} />
        <m.div key={message.kind === 'pending' ? 'pending' : 'done'} {...slide} className="min-w-0 flex-1">
          {message.kind === 'pending' && <Steps current={message.step} />}
          {message.kind === 'answer' && <AnswerCard message={message} />}
          {message.kind === 'edit' && <EditCard message={message} />}
          {message.kind === 'message' && (
            <Card className="w-fit px-5 py-3.5 leading-relaxed whitespace-pre-wrap">{message.text}</Card>
          )}
          {message.kind === 'error' && <Failed message={message} onChange={onChange} />}
        </m.div>
      </div>
    </article>
  )
})
