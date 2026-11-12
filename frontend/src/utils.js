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

/** Second line under an error so users can quote it when asking for help. */
export function supportReference(requestId) {
  return requestId ? `Reference for support: ${requestId}` : ''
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

/** Text shown while waiting for an answer, by how long we have waited. */
export function waitingText(elapsedMs) {
  if (elapsedMs >= 60_000) return 'Still working — checking the answer against the source. Please keep this page open.'
  if (elapsedMs >= 15_000) return 'Reading the matching pages… this usually takes 1–2 minutes.'
  return 'Searching official documents…'
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "2024-04-01" (or a full ISO timestamp) -> "1 Apr 2024"; '' when missing or invalid. */
export function formatEffectiveDate(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(value || ''))
  if (!match) return ''
  const [, year, month, day] = match.map(Number)
  if (month < 1 || month > 12 || day < 1 || day > 31) return ''
  return `${day} ${MONTHS[month - 1]} ${year}`
}

/** File extension for a MediaRecorder recording, from its MIME type. */
export function recordingExtension(mimeType) {
  const type = String(mimeType || '').toLowerCase()
  if (type.includes('ogg')) return 'ogg'
  if (type.includes('mp4') || type.includes('m4a') || type.includes('aac')) return 'm4a'
  return 'webm'
}

/** The agent trace is a developer tool: shown in `npm run dev` or with ?debug=1. */
export function isDebugMode(isDev, search) {
  return Boolean(isDev) || new URLSearchParams(search || '').get('debug') === '1'
}

/**
 * Which callout an answer needs: 'notFound', 'noConfirmed' (the documents matched
 * but the answer could not be verified), 'needsChecking' (a warning) or ''.
 */
export function answerCallout(message) {
  if (message?.no_results) return /verif/i.test(message.answer || '') ? 'noConfirmed' : 'notFound'
  if (message?.warning) return 'needsChecking'
  return ''
}
