import { ArrowUp, MessageCircleQuestion, Play } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import Message from '../components/Message.jsx'
import Page from '../components/Page.jsx'
import { DriftCard } from '../components/ui.jsx'
import { looksLikeSql } from '../lib/sql.js'
import { useWorkspace } from '../state/context.js'

export default function Chat() {
  const { messages, suggestions, ask, busy, datasets, toggleDataset } = useWorkspace()
  const [draft, setDraft] = useState('')
  const list = useRef(null)
  const box = useRef(null)
  const isSql = looksLikeSql(draft)
  const last = messages.at(-1)

  // Follow the conversation: show the newest question and the start of its reply.
  useEffect(() => {
    const newest = list.current?.lastElementChild
    newest?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [last?.id, last?.kind])

  // The box grows with its text, up to about ten lines.
  useEffect(() => {
    box.current.style.height = 'auto'
    box.current.style.height = `${Math.min(box.current.scrollHeight, 240)}px`
  }, [draft, isSql])

  const send = (event) => {
    event.preventDefault()
    if (ask(draft)) setDraft('')
  }
  // Enter sends and Shift+Enter starts a new line. Enter also ends a word in
  // Japanese and similar keyboards, and must not send then.
  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) send(event)
  }
  const change = useCallback((text) => {
    setDraft(text)
    box.current?.focus()
  }, [])
  const active = datasets.filter((d) => d.active)

  const sources = (
    <div role="group" aria-label="Data used for questions" className="hidden min-w-0 gap-1.5 overflow-x-auto pr-1 md:flex">
      {datasets.map((dataset) => (
        <button
          key={dataset.id}
          type="button"
          aria-pressed={dataset.active}
          title={dataset.active ? 'Used for questions. Click to switch off.' : 'Not used. Click to switch on.'}
          onClick={() => toggleDataset(dataset)}
          className={`h-10 max-w-48 shrink-0 truncate rounded-full px-4.5 text-sm font-medium transition-colors ${dataset.active ? 'bg-white text-ink' : 'bg-muted text-white hover:bg-coal'}`}
        >
          {dataset.name}
        </button>
      ))}
    </div>
  )
  const composer = (
    <form onSubmit={send} className="shrink-0 px-4 pt-3 pb-4 sm:px-8 sm:pb-6">
      <div className="mx-auto flex max-w-[780px] items-end gap-1.5 rounded-[28px] bg-white p-1.5 focus-within:ring-2 focus-within:ring-ink">
        <textarea
          ref={box}
          rows={1}
          aria-label="Your question"
          placeholder={busy ? 'Working on your question' : 'Ask about your data, or type SQL'}
          value={draft}
          maxLength={20000}
          autoComplete="off"
          spellCheck={!isSql}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
          className={`min-w-0 flex-1 resize-none bg-transparent px-3 py-2.5 leading-6 outline-none placeholder:truncate placeholder:text-muted sm:px-4 ${isSql ? 'font-mono text-sm' : ''}`}
        />
        <button
          type="submit"
          disabled={busy || !draft.trim()}
          className="flex h-11 items-center gap-2 rounded-full bg-lime px-3.5 font-medium sm:px-5 transition-colors hover:bg-coal hover:text-lime disabled:bg-pill disabled:text-muted"
        >
          <span className="max-sm:sr-only">{isSql ? 'Run' : 'Ask'}</span> {isSql ? <Play size={16} /> : <ArrowUp size={17} />}
        </button>
      </div>
    </form>
  )

  return (
    <Page title="Chat" aside={sources} footer={composer}>
      <div ref={list} className="mx-auto flex max-w-[780px] flex-col gap-8 pt-6 pb-4 [&>*]:scroll-mt-6">
        {messages.map((message) => <Message key={message.id} message={message} onChange={change} />)}
        {!messages.length && (
          <section className="pt-[6vh]">
            <h2 className="text-4xl font-medium tracking-tight text-balance sm:text-5xl">What do you want to know?</h2>
            <p className="mt-3 max-w-prose text-muted">
              {active.length
                ? `Questions use ${active.map((d) => d.name).join(' and ')}. You can also ask for changes, such as “rename a column”, or type your own SQL.`
                : 'Switch on a dataset in the sidebar, or upload a file, to start asking.'}
            </p>
            <div className="mt-8 grid gap-3 sm:grid-cols-2">
              {suggestions.map((question) => (
                <DriftCard as="button" type="button" key={question} onClick={() => ask(question)} className="flex items-center gap-3.5 rounded-[28px] bg-card p-3 pr-5 text-left leading-snug">
                  <span className="grid size-11 shrink-0 place-items-center rounded-full bg-white">
                    <MessageCircleQuestion size={19} />
                  </span>
                  {question}
                </DriftCard>
              ))}
            </div>
          </section>
        )}
      </div>
    </Page>
  )
}
