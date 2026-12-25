import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import * as api from '../lib/api.js'
import { askQuestion } from '../lib/stream.js'
import { WorkspaceContext } from './context.js'

const { PENDING_KEY } = api
// Pins used to be kept in the browser only. They are moved to the server once.
const oldPinsKey = (sessionId) => `querious-pins-${sessionId}`
const asError = (error) => ({
  code: error.code ?? 'unexpected',
  message: error.code ? error.message : 'Something went wrong in the page.',
  next_step: error.nextStep ?? 'Reload the page and try again.',
})

export default function WorkspaceProvider({ children }) {
  const [status, setStatus] = useState('opening') // opening, ready or failed
  const [failure, setFailure] = useState(null)
  const [sessionId, setSessionId] = useState(null)
  const [datasets, setDatasets] = useState([])
  const [changes, setChanges] = useState([])
  const [suggestions, setSuggestions] = useState([])
  const [messages, setMessages] = useState([])
  const [pins, setPins] = useState([])
  const [notice, setNotice] = useState(null)
  const [health, setHealth] = useState(null)
  const opened = useRef(false)
  const reopen = useRef(null)

  const showError = useCallback((error) => setNotice({ tone: 'error', ...asError(error) }), [])
  const showNote = useCallback((message) => setNotice({ tone: 'note', message }), [])

  const suggest = useCallback(async () => {
    setSuggestions((await api.getSchema()).suggested_questions)
  }, [])

  const refresh = useCallback(async () => {
    const [data] = await Promise.all([api.getDatasets(), suggest()])
    setDatasets(data.datasets)
    setChanges(data.changes)
  }, [suggest])

  const patchMessage = useCallback((id, patch) => {
    setMessages((all) => all.map((m) => (m.id === id ? { ...m, ...patch } : m)))
  }, [])

  const run = useCallback(
    async (id, question) => {
      api.store(PENDING_KEY, { id, question })
      setMessages((all) => [
        ...all.filter((m) => m.id !== id),
        { id, question, kind: 'pending', step: 'reading_schema' },
      ])
      try {
        const reply = await askQuestion(question, id, ({ step }) => patchMessage(id, { step }))
        patchMessage(id, reply)
      } catch (error) {
        patchMessage(id, { kind: 'error', error: asError(error) })
        if (error.code === 'session_not_found') reopen.current()
      } finally {
        api.store(PENDING_KEY, null)
      }
    },
    [patchMessage],
  )

  const open = useCallback(async () => {
    try {
      const session = await api.openSession()
      setSessionId(session.sessionId)
      setDatasets(session.datasets)
      setChanges(session.changes)
      const oldPins = api.readStored(oldPinsKey(session.sessionId))
      setPins(session.pins ?? oldPins ?? [])
      if (oldPins) {
        if (!session.pins) await api.savePins(oldPins)
        api.store(oldPinsKey(session.sessionId), null)
      }
      setStatus('ready')
      if (session.warnings.length) showNote(session.warnings.join(' '))
      else if (session.expired)
        showNote('Your last session expired, so this is a new one. Upload your files again.')
      const [stored] = await Promise.all([api.getMessages(), suggest()])
      setMessages(stored)
      // A question was still running when the page was reloaded: join it again.
      const pending = api.readStored(PENDING_KEY)
      if (pending && !stored.some((m) => m.id === pending.id) && !session.expired) {
        run(pending.id, pending.question)
      } else {
        api.store(PENDING_KEY, null)
      }
    } catch (error) {
      setFailure(asError(error))
      setStatus('failed')
    }
  }, [suggest, run, showNote])

  useEffect(() => {
    // The session expired while the page was open: start a new one.
    reopen.current = () => {
      api.recheckSession()
      open()
    }
  }, [open])

  useEffect(() => {
    if (opened.current) return
    opened.current = true
    open()
  }, [open])

  useEffect(() => {
    const check = () =>
      api.getHealth().then(setHealth, () => setHealth({ status: 'unreachable' }))
    check()
    const timer = setInterval(check, 60_000)
    return () => clearInterval(timer)
  }, [])

  const busy = messages.some((m) => m.kind === 'pending')

  const value = useMemo(() => {
    const attempt = async (action) => {
      try {
        return await action()
      } catch (error) {
        showError(error)
        if (error.code === 'session_not_found') reopen.current()
        return null
      }
    }
    // An applied or undone change has to look that way in the conversation too.
    const markEdit = (edit) =>
      setMessages((all) =>
        all.map((m) => (m.kind === 'edit' && m.edit.edit_id === edit.edit_id ? { ...m, edit } : m)),
      )
    const savePins = (next) => {
      setPins(next)
      api.savePins(next).catch(showError)
    }
    return {
      status, failure, sessionId, datasets, changes, suggestions, messages, pins, notice, health, busy,
      showError,
      dismissNotice: () => setNotice(null),
      retryOpen: () => {
        setStatus('opening')
        open()
      },
      ask: (question) => {
        const text = question.trim()
        if (!text || busy) return false
        run(crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`, text)
        return true
      },
      runEditedSql: async (id, sql) => {
        const answer = await api.runSql(sql, id)
        patchMessage(id, answer)
      },
      dismissEdit: (id) => patchMessage(id, { dismissed: true }),
      upload: (file) =>
        attempt(async () => {
          const dataset = await api.uploadDataset(file)
          await refresh()
          const loaded = `${dataset.name} is loaded and switched on.`
          showNote([loaded, ...dataset.warnings].join(' '))
          return dataset
        }),
      toggleDataset: (dataset) =>
        attempt(async () => {
          await api.setDatasetActive(dataset.id, !dataset.active)
          await refresh()
        }),
      removeDataset: (dataset) =>
        attempt(async () => {
          await api.removeDataset(dataset.id)
          await refresh()
          showNote(`${dataset.name} was removed.`)
        }),
      applyEdit: (editId) =>
        attempt(async () => {
          const result = await api.applyEdit(editId)
          markEdit(result.edit)
          await refresh()
          return result
        }),
      undo: () =>
        attempt(async () => {
          const result = await api.undoEdit()
          markEdit(result.edit)
          await refresh()
          showNote(`Undone: ${result.edit.summary}`)
        }),
      exportTable: (table, format) => attempt(() => api.exportTable(table, format)),
      isPinned: (sql) => pins.some((p) => p.sql === sql),
      pin: (pinned) => savePins([{ id: String(Date.now()), ...pinned }, ...pins]),
      updatePin: (id, patch) => savePins(pins.map((p) => (p.id === id ? { ...p, ...patch } : p))),
      unpin: (test) => savePins(pins.filter((p) => !test(p))),
    }
  }, [status, failure, sessionId, datasets, changes, suggestions, messages, pins, notice, health,
    busy, open, patchMessage, refresh, run, showError, showNote])

  return <WorkspaceContext value={value}>{children}</WorkspaceContext>
}
