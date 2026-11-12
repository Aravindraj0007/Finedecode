// Small fetch wrapper for the FinDecode FastAPI backend.
//
// Every call:
//   - uses the base URL from VITE_API_BASE_URL. Without it, development talks to
//     http://localhost:8000 and a production build uses the same origin ('');
//   - sends its own X-Request-ID so the backend logs can be matched to it;
//   - gives up after a timeout, and can also be cancelled with an AbortSignal;
//   - throws ApiError with a friendly `message` and a separate `requestId`
//     (the UI shows "Reference for support: <id>" under the message).

import { makeRequestId } from '../utils.js'

const env = import.meta.env ?? {} // undefined when the tests run under plain Node
const API_BASE_URL = (env.VITE_API_BASE_URL ?? (env.DEV ? 'http://localhost:8000' : '')).replace(/\/+$/, '')

const DEFAULT_TIMEOUT_MS = 30_000
export const CHAT_TIMEOUT_MS = 180_000 // retrieval + LLM + translation can be slow
const UPLOAD_TIMEOUT_MS = 200_000 // indexing a 20 MB PDF takes a while
const HEALTH_TIMEOUT_MS = 10_000
const SPEECH_TIMEOUT_MS = 60_000

const UNREACHABLE = 'Could not reach FinDecode. Check your internet connection and try again.'
const UNREADABLE = 'The server sent an unreadable reply.'
const TIMED_OUT = 'The server took too long to reply. Please try again.'

export class ApiError extends Error {
  constructor(message, { status = 0, requestId = '', data = null, cancelled = false } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.requestId = requestId
    this.data = data
    this.cancelled = cancelled // true when the user pressed Cancel; not an error to show
  }
}

/** FastAPI sends {detail: string}, or {detail: [{msg}]} for validation errors. */
export function readDetail(data) {
  if (!data || typeof data !== 'object') return ''
  if (typeof data.detail === 'string') return data.detail
  if (Array.isArray(data.detail)) return data.detail.map((item) => item?.msg).filter(Boolean).join('; ')
  return ''
}

export async function request(path, {
  method = 'GET',
  json,
  formData,
  timeoutMs = DEFAULT_TIMEOUT_MS,
  timeoutMessage = TIMED_OUT,
  okStatuses = [],
  signal,
} = {}) {
  const requestId = makeRequestId()
  const headers = { 'X-Request-ID': requestId }
  let body
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(json)
  } else if (formData) {
    body = formData // the browser sets the multipart boundary itself
  }

  // One controller for both the timeout and the caller's Cancel button.
  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, timeoutMs)
  const cancel = () => controller.abort()
  if (signal?.aborted) controller.abort()
  signal?.addEventListener('abort', cancel)

  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { method, headers, body, signal: controller.signal })
  } catch (error) {
    if (error?.name === 'AbortError' || controller.signal.aborted) {
      if (timedOut) throw new ApiError(timeoutMessage, { requestId })
      throw new ApiError('Cancelled.', { requestId, cancelled: true })
    }
    throw new ApiError(UNREACHABLE, { requestId })
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', cancel)
  }

  // The server echoes our ID; prefer its value if the header is readable.
  const serverRequestId = response.headers?.get?.('X-Request-ID') || requestId
  let data = null
  let readable = true
  try {
    data = await response.json()
  } catch {
    readable = false
  }

  if (!response.ok && !okStatuses.includes(response.status)) {
    const message = readDetail(data) || `Something went wrong on our side (error ${response.status}). Please try again.`
    throw new ApiError(message, { status: response.status, requestId: serverRequestId, data })
  }
  if (!readable || data === null || typeof data !== 'object') {
    throw new ApiError(UNREADABLE, { status: response.status, requestId: serverRequestId })
  }
  return data
}

export function askQuestion(payload, { signal } = {}) {
  return request('/api/chat/query', {
    method: 'POST',
    json: payload,
    timeoutMs: CHAT_TIMEOUT_MS,
    timeoutMessage: 'No answer after 3 minutes, so I stopped waiting. Please try again.',
    signal,
  })
}

/** Spoken version of an answer that is already on screen: {audio_base64, audio_content_type}. */
export function requestSpeech(text, language) {
  return request('/api/chat/speech', { method: 'POST', json: { text, language }, timeoutMs: SPEECH_TIMEOUT_MS })
}

export function uploadDocument(file) {
  const formData = new FormData()
  formData.append('file', file)
  return request('/api/upload/document', {
    method: 'POST',
    formData,
    timeoutMs: UPLOAD_TIMEOUT_MS,
    timeoutMessage: 'Reading the PDF took too long, so I stopped waiting. Please try again or use a smaller PDF.',
  })
}

/** Deletes an uploaded PDF (and its stored text) from the server. */
export function deleteDocument(documentName) {
  return request(`/api/upload/document/${encodeURIComponent(documentName)}`, { method: 'DELETE' })
}

/** Returns {status: "healthy" | "degraded", components}. 503 still carries a body. */
export function getHealth() {
  return request('/api/health', { timeoutMs: HEALTH_TIMEOUT_MS, okStatuses: [503] })
}
