import { Check, ChevronRight, Copy, Play } from 'lucide-react'
import { AnimatePresence } from 'motion/react'
import * as m from 'motion/react-m'
import { useState } from 'react'
import { Button, ErrorNote } from './ui.jsx'

/** The SQL behind an answer. It can be changed and run through the same checks. */
export default function SqlEditor({ sql, onRun, initiallyOpen = false }) {
  const [open, setOpen] = useState(initiallyOpen)
  const [draft, setDraft] = useState(sql)
  const [running, setRunning] = useState(false)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState(null)

  const run = async () => {
    setRunning(true)
    setError(null)
    try {
      await onRun(draft)
    } catch (problem) {
      setError(problem)
    }
    setRunning(false)
  }
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(draft)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      setError({ message: 'The browser did not allow copying.', nextStep: 'Select the SQL and copy it by hand.' })
    }
  }

  return (
    <div data-still className="rounded-3xl bg-pill">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex w-full items-center gap-2 rounded-3xl px-4.5 py-3 text-left text-sm font-medium"
      >
        <ChevronRight size={16} className={`transition-transform ${open ? 'rotate-90' : ''}`} />
        SQL behind this answer
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <m.div initial={{ height: 0 }} animate={{ height: 'auto' }} exit={{ height: 0 }} className="overflow-hidden">
            <div className="flex flex-col gap-3 px-3 pb-3">
              <textarea
                aria-label="SQL"
                spellCheck={false}
                value={draft}
                rows={Math.min(14, Math.max(3, draft.split('\n').length + 1, Math.ceil(draft.length / 70)))}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !running) run()
                }}
                className="w-full resize-y rounded-2xl bg-coal px-4.5 py-4 font-mono text-[13px] leading-relaxed text-cream"
              />
              {error && <ErrorNote error={error} />}
              <div className="flex gap-2">
                <Button variant="primary" onClick={run} disabled={running || !draft.trim()}>
                  <Play size={15} /> {running ? 'Running' : 'Run'}
                </Button>
                <Button onClick={copy}>
                  {copied ? <Check size={15} /> : <Copy size={15} />} {copied ? 'Copied' : 'Copy'}
                </Button>
              </div>
            </div>
          </m.div>
        )}
      </AnimatePresence>
    </div>
  )
}
