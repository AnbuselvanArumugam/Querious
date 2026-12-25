import { ApiError, openChatStream, unreachable } from './api.js'
import { createEventParser } from './events.js'

const SILENCE_MS = 30_000 // the server sends something at least every 10 seconds
const MAX_RECONNECTS = 6
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/**
 * Ask a question and return the reply. If the connection drops, reconnect with
 * the same id: the server carries on with the same work and never runs it twice.
 */
export async function askQuestion(question, requestId, onStep) {
  for (let drops = 0; ; drops++) {
    const abort = new AbortController()
    let timer
    const listen = () => {
      clearTimeout(timer)
      timer = setTimeout(() => abort.abort(), SILENCE_MS)
    }
    try {
      listen()
      const response = await openChatStream(question, requestId, abort.signal)
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      const parse = createEventParser()
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        listen()
        for (const { event, data } of parse(decoder.decode(value, { stream: true }))) {
          if (event === 'step') onStep(data)
          if (event === 'result') return data
        }
      }
    } catch (error) {
      // A clear answer from the server, such as an expired session, is final.
      if (error instanceof ApiError && error.code !== 'unreachable') throw error
    } finally {
      clearTimeout(timer)
    }
    if (drops >= MAX_RECONNECTS) throw unreachable()
    await wait(Math.min(500 * 2 ** drops, 8000))
  }
}
