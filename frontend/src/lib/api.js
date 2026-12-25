// Every request to the backend goes through this file.

const BASE = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')
const SESSION_KEY = 'querious-session'
const ACCOUNT_KEY = 'querious-account'
export const PENDING_KEY = 'querious-pending'

export class ApiError extends Error {
  constructor({ code, message, next_step: nextStep }) {
    super(message)
    this.code = code
    this.nextStep = nextStep
  }
}

export const unreachable = () =>
  new ApiError({
    code: 'unreachable',
    message: 'The Querious server cannot be reached.',
    next_step: 'Check that the backend is running and that you are online, then try again.',
  })

export const readStored = (key) => {
  try {
    return JSON.parse(localStorage.getItem(key))
  } catch {
    return null
  }
}

export const store = (key, value) => {
  try {
    if (value === null) localStorage.removeItem(key)
    else localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // Private browsing: this visit still works, it just is not remembered.
  }
}

let sessionId = readStored(SESSION_KEY)
let starting = null
let getToken = null
let account // undefined until the login service has answered

/** Send a login token with every request from now on. */
export const setLogin = (source) => {
  getToken = source
}

/** Forget what belongs to the last account when somebody else logs in, or nobody. */
export function switchAccount(id) {
  // What this tab knew counts, because another tab may have changed the stored value.
  const last = account === undefined ? readStored(ACCOUNT_KEY) : account
  account = id
  store(ACCOUNT_KEY, id)
  if (last === id) return
  starting = null
  // Work from before there was an account is kept: it moves into the new account.
  if (!last) return
  sessionId = null
  store(SESSION_KEY, null)
  store(PENDING_KEY, null)
}

async function send(path, options = {}, freshToken = false) {
  const headers = { ...options.headers }
  const token = await getToken?.(freshToken)
  if (token) headers.Authorization = `Bearer ${token}`
  if (sessionId) headers['X-Session-Id'] = sessionId
  let body = options.body
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(body)
  }
  let response
  try {
    response = await fetch(BASE + path, { ...options, headers, body })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw unreachable()
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    // The token may be out of date, for example after the laptop was asleep.
    if (['signed_out', 'email_not_verified'].includes(data?.error?.code) && token && !freshToken)
      return send(path, options, true)
    throw new ApiError(
      data?.error ?? {
        code: 'server_error',
        message: `The server replied with an error (${response.status}).`,
        next_step: 'Try again in a moment.',
      },
    )
  }
  return response
}

const json = async (path, options) => (await send(path, options)).json()

/** Reuse this browser's session, or start one. Runs once however often it is called. */
export function openSession() {
  starting ??= (async () => {
    const before = sessionId
    let expired = false
    if (sessionId && !getToken) {
      try {
        const [data, { pins }] = await Promise.all([json('/datasets'), json('/pins')])
        return { ...data, pins, sessionId, warnings: [], expired }
      } catch (error) {
        if (!['session_not_found', 'session_missing'].includes(error.code)) throw error
        expired = true
      }
    }
    // With an account the server knows which session is ours.
    if (!getToken) sessionId = null
    const created = await json('/sessions', { method: 'POST' })
    sessionId = created.session_id
    store(SESSION_KEY, sessionId)
    if (getToken) expired = Boolean(before && created.created && before !== sessionId)
    return { ...created, sessionId, expired }
  })()
  starting.catch(() => (starting = null))
  return starting
}

/** Look the session up again next time, for example after it expired. */
export const recheckSession = () => {
  starting = null
}

export const getDatasets = () => json('/datasets')
export const uploadDataset = async (file) => {
  // A quick check first: the server refuses a large upload to an expired session
  // before reading it, and browsers report that as a lost connection.
  await json('/datasets')
  const body = new FormData()
  body.append('file', file)
  return json('/datasets', { method: 'POST', body })
}
export const setDatasetActive = (id, active) =>
  json(`/datasets/${id}`, { method: 'PATCH', body: { active } })
export const removeDataset = (id) => json(`/datasets/${id}`, { method: 'DELETE' })
export const getSchema = (all = false) => json(`/schema${all ? '?include_inactive=true' : ''}`)
export const getConfig = () => json('/config')
export const savePins = (pins) => json('/pins', { method: 'PUT', body: { pins } })
export const deleteAccountData = () => json('/account', { method: 'DELETE' })
export const getHealth = () => json('/health')
export const getHistory = async () => (await json('/history')).history
export const getMessages = async () => (await json('/history?answers=true')).messages
export const runSql = (sql, messageId) =>
  json('/sql/run', { method: 'POST', body: { sql, message_id: messageId ?? null } })
// Pinned charts all load at once. Two at a time leaves room for other requests.
const queue = []
let running = 0
export const runPinnedSql = (sql) =>
  new Promise((resolve, reject) => {
    const next = () => {
      if (running >= 2 || !queue.length) return
      running++
      queue.shift()().finally(() => {
        running--
        next()
      })
    }
    queue.push(() => runSql(sql).then(resolve, reject))
    next()
  })
export const applyEdit = (editId) =>
  json('/edits/apply', { method: 'POST', body: { edit_id: editId } })
export const undoEdit = () => json('/edits/undo', { method: 'POST' })

export async function exportTable(table, format) {
  const response = await send(`/export?table=${encodeURIComponent(table)}&format=${format}`)
  saveFile(await response.blob(), `${table}.${format}`)
}

export function saveFile(blob, name) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

export const openChatStream = (question, requestId, signal) =>
  send('/chat', { method: 'POST', body: { question, request_id: requestId }, signal })
