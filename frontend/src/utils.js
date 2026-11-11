// Pure helpers with no React or browser-only code, so they can be unit
// tested with Node's built-in test runner (see utils.test.js).

export const MAX_PDF_BYTES = 20 * 1024 * 1024 // matches the backend limit

export const LANGUAGE_NAMES = { 'en-IN': 'English', 'hi-IN': 'हिन्दी', 'ta-IN': 'தமிழ்' }

/** Returns an error message for an unacceptable PDF, or '' when it looks fine. */
export function validatePdf(file) {
  if (!file) return 'Please choose a PDF file.'
  if (!file.name.toLowerCase().endsWith('.pdf')) return 'Only PDF files can be uploaded.'
  if (file.type && file.type !== 'application/pdf') return 'Only PDF files can be uploaded.'
  if (file.size === 0) return 'That PDF is empty.'
  if (file.size > MAX_PDF_BYTES) return `That PDF is ${formatMegabytes(file.size)}. The limit is 20 MB.`
  return ''
}

export function formatMegabytes(bytes) {
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

/** Appends the request reference so users can quote it when reporting a problem. */
export function formatErrorMessage(message, requestId) {
  return requestId ? `${message} Reference: ${requestId}` : message
}

/** A follow-up answer to a clarifying question keeps the original question as context. */
export function buildClarifiedQuery(originalQuestion, reply) {
  const answer = reply.trim()
  return originalQuestion ? `${originalQuestion.trim()} — ${answer}` : answer
}

export function formatDuration(ms) {
  if (typeof ms !== 'number' || Number.isNaN(ms)) return ''
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`
}

/** Short ID matching the backend's accepted pattern [A-Za-z0-9._-]{1,64}. */
export function makeRequestId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID().replaceAll('-', '')
  return `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`
}

// Each known bank gets a fixed badge colour; others get a stable colour from their name.
const BANK_TONES = { SBI: 1, 'STATE BANK': 1, HDFC: 2, ICICI: 3, AXIS: 4, RBI: 5, 'RESERVE BANK': 5, KOTAK: 6, PNB: 3, 'BANK OF BARODA': 6, CANARA: 4 }
const TONE_COUNT = 6

export function bankTone(bank) {
  const name = String(bank || '').toUpperCase()
  const known = Object.keys(BANK_TONES).find((key) => name.includes(key))
  if (known) return BANK_TONES[known]
  let hash = 0
  for (const character of name) hash = (hash * 31 + character.charCodeAt(0)) % 997
  return (hash % TONE_COUNT) + 1
}
