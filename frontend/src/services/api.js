// Small fetch wrapper for the FinDecode FastAPI backend.
//
// Every call:
//   - uses the base URL from VITE_API_BASE_URL (falls back to localhost:8000),
//   - sends its own X-Request-ID so the backend logs can be matched to it,
//   - gives up after a timeout (AbortController),
//   - turns {detail} error bodies into a readable message that ends with
//     "Reference: <request id>" so users can report the problem.

import { formatErrorMessage, makeRequestId } from '../utils.js'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/+$/, '')

const DEFAULT_TIMEOUT_MS = 30_000
const CHAT_TIMEOUT_MS = 190_000 // retrieval + LLM + translation can be slow
const UPLOAD_TIMEOUT_MS = 180_000 // indexing a 20 MB PDF takes a while
const HEALTH_TIMEOUT_MS = 10_000

export class ApiError extends Error {
  constructor(message, { status = 0, requestId = '', data = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.requestId = requestId
    this.data = data
  }
}

/** FastAPI sends {detail: string}, or {detail: [{msg}]} for validation errors. */
function readDetail(data) {
  if (!data) return ''
  if (typeof data.detail === 'string') return data.detail
  if (Array.isArray(data.detail)) return data.detail.map((item) => item.msg).filter(Boolean).join('; ')
  return ''
}

async function request(path, { method = 'GET', json, formData, timeoutMs = DEFAULT_TIMEOUT_MS, okStatuses = [] } = {}) {
  const requestId = makeRequestId()
  const headers = { 'X-Request-ID': requestId }
  let body
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(json)
  } else if (formData) {
    body = formData // the browser sets the multipart boundary itself
  }

  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  let response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, { method, headers, body, signal: controller.signal })
  } catch (error) {
    const message = error.name === 'AbortError'
      ? 'The request took too long and was stopped. Please try again.'
      : 'Could not reach the FinDecode server. Check your connection and try again.'
    throw new ApiError(formatErrorMessage(message, requestId), { requestId })
  } finally {
    clearTimeout(timer)
  }

  // The server echoes our ID; prefer its value if the header is readable.
  const serverRequestId = response.headers.get('X-Request-ID') || requestId
  const data = await response.json().catch(() => null)
  if (!response.ok && !okStatuses.includes(response.status)) {
    const message = readDetail(data) || `The request failed (HTTP ${response.status}).`
    throw new ApiError(formatErrorMessage(message, serverRequestId), { status: response.status, requestId: serverRequestId, data })
  }
  return data
}

export function askQuestion(payload) {
  return request('/api/chat/query', { method: 'POST', json: payload, timeoutMs: CHAT_TIMEOUT_MS })
}

export function uploadDocument(file) {
  const formData = new FormData()
  formData.append('file', file)
  return request('/api/upload/document', { method: 'POST', formData, timeoutMs: UPLOAD_TIMEOUT_MS })
}

/** Returns {status: "healthy" | "degraded", components}. 503 still carries a body. */
export function getHealth() {
  return request('/api/health', { timeoutMs: HEALTH_TIMEOUT_MS, okStatuses: [503] })
}

// --- Synthetic demo comparison (not official bank data) ---
export function getCompareCategories() {
  return request('/api/compare/categories')
}

export function getCompareBanks() {
  return request('/api/compare/banks')
}

export function runComparison({ category, primaryBank, compareBanks }) {
  return request('/api/compare', {
    method: 'POST',
    json: { category, primary_bank: primaryBank, compare_banks: compareBanks },
  })
}
