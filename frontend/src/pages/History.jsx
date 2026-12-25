import { RotateCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Page from '../components/Page.jsx'
import { Button, Card, Empty, ErrorNote, SearchBox } from '../components/ui.jsx'
import { getHistory } from '../lib/api.js'
import { formatWhen } from '../lib/format.js'
import { useWorkspace } from '../state/context.js'

const KINDS = { answer: 'Answered', edit: 'Data change', message: 'Conversation', error: 'Failed' }

export default function History() {
  const { ask, busy, messages } = useWorkspace()
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')
  const navigate = useNavigate()

  useEffect(() => {
    let current = true
    getHistory().then((list) => current && setItems(list), (problem) => current && setError(problem))
    return () => { current = false }
  }, [messages])

  const words = search.toLowerCase().trim()
  const found = (items ?? []).filter((item) => `${item.question} ${item.sql ?? ''}`.toLowerCase().includes(words))
  const askAgain = (question) => ask(question) && navigate('/app')

  return (
    <Page
      title="History"
      aside={<SearchBox label="Search questions and SQL" value={search} onChange={(e) => setSearch(e.target.value)} />}
    >
      <p className="pt-5 pb-6 text-muted">The questions asked in this session.</p>
      {error && <ErrorNote error={error} />}
      {items && !found.length && (
        <Empty title={items.length ? 'Nothing matches that search' : 'No questions yet'}>
          {items.length ? 'Try another word from the question.' : 'Ask something in Chat and it will be listed here.'}
        </Empty>
      )}
      <ul className="flex flex-col gap-3 pb-8">
        {found.map((item) => (
          <li key={item.id}>
            <Card className="p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 flex-1 basis-60">
                  <p className="text-lg font-medium [overflow-wrap:anywhere]">{item.question}</p>
                  <p className="mt-0.5 text-sm text-muted">
                    <span className={item.succeeded ? '' : 'font-semibold text-danger'}>{KINDS[item.kind]}</span> at {formatWhen(item.created_at)}
                  </p>
                </div>
                <Button disabled={busy} onClick={() => askAgain(item.question)}><RotateCw size={15} /> Run again</Button>
              </div>
              {item.sql && (
                <details className="mt-3 text-sm">
                  <summary className="w-fit font-medium">Show SQL</summary>
                  <pre className="mt-2 overflow-x-auto rounded-2xl bg-coal px-4.5 py-4 font-mono text-[13px] whitespace-pre-wrap text-cream">{item.sql}</pre>
                </details>
              )}
            </Card>
          </li>
        ))}
      </ul>
    </Page>
  )
}
