// Run with `npm test` (Node's built-in test runner, no extra dependencies).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  answerCallout,
  bankTone,
  buildClarifiedQuery,
  formatDuration,
  formatEffectiveDate,
  isDebugMode,
  MAX_PDF_BYTES,
  recordingExtension,
  supportReference,
  validatePdf,
  waitingText,
} from './utils.js'
import { isTranslated, t } from './i18n.js'

const pdf = (name, size, type = 'application/pdf') => ({ name, size, type })

test('validatePdf accepts a normal PDF', () => {
  assert.equal(validatePdf(pdf('Charges.PDF', 1000)), '')
  assert.equal(validatePdf(pdf('charges.pdf', 1000, '')), '')
})

test('validatePdf rejects wrong type, empty and oversized files', () => {
  assert.match(validatePdf(pdf('notes.docx', 1000, 'application/msword')), /Only PDF/)
  assert.match(validatePdf(pdf('fake.pdf', 1000, 'image/png')), /Only PDF/)
  assert.match(validatePdf(pdf('empty.pdf', 0)), /empty/)
  assert.match(validatePdf(pdf('big.pdf', MAX_PDF_BYTES + 1)), /20 MB/)
  assert.match(validatePdf(null), /choose/)
})

test('supportReference formats the request id for the error banner', () => {
  assert.equal(supportReference('abc123'), 'Reference for support: abc123')
  assert.equal(supportReference(''), '')
})

test('buildClarifiedQuery keeps the original question as context', () => {
  assert.equal(buildClarifiedQuery('ATM charges?', ' SBI '), 'ATM charges? — SBI')
  assert.equal(buildClarifiedQuery('', 'SBI'), 'SBI')
})

test('formatDuration and bankTone', () => {
  assert.equal(formatDuration(250.4), '250 ms')
  assert.equal(formatDuration(1530), '1.5 s')
  assert.equal(formatDuration(undefined), '')
  assert.equal(bankTone('State Bank of India (SBI)'), bankTone('SBI'))
  assert.ok(bankTone('Some Unknown Bank') >= 1 && bankTone('Some Unknown Bank') <= 6)
})

test('waitingText changes with elapsed time', () => {
  assert.equal(waitingText(0), 'Searching official documents…')
  assert.equal(waitingText(14_999), 'Searching official documents…')
  assert.match(waitingText(15_000), /^Reading the matching pages/)
  assert.match(waitingText(59_999), /1–2 minutes/)
  assert.match(waitingText(60_000), /^Still working/)
  assert.match(waitingText(500_000), /keep this page open/)
})

test('formatEffectiveDate shows d Mon yyyy without timezone shifts', () => {
  assert.equal(formatEffectiveDate('2024-04-01'), '1 Apr 2024')
  assert.equal(formatEffectiveDate('2023-12-31T23:30:00+05:30'), '31 Dec 2023')
  assert.equal(formatEffectiveDate(null), '')
  assert.equal(formatEffectiveDate('April 2024'), '')
  assert.equal(formatEffectiveDate('2024-13-01'), '')
})

test('recordingExtension follows the recorder MIME type', () => {
  assert.equal(recordingExtension('audio/webm;codecs=opus'), 'webm')
  assert.equal(recordingExtension('audio/ogg; codecs=opus'), 'ogg')
  assert.equal(recordingExtension('audio/mp4'), 'm4a')
  assert.equal(recordingExtension(''), 'webm')
})

test('isDebugMode is on in development or with ?debug=1', () => {
  assert.equal(isDebugMode(true, ''), true)
  assert.equal(isDebugMode(false, '?debug=1'), true)
  assert.equal(isDebugMode(false, '?debug=0'), false)
  assert.equal(isDebugMode(undefined, ''), false)
})

test('answerCallout picks the right callout', () => {
  assert.equal(answerCallout({ no_results: true, answer: "I couldn't find relevant information" }), 'notFound')
  assert.equal(answerCallout({ no_results: true, answer: "I couldn't verify an answer" }), 'noConfirmed')
  assert.equal(answerCallout({ no_results: false, warning: 'Check this' }), 'needsChecking')
  assert.equal(answerCallout({ no_results: false }), '')
  assert.equal(answerCallout(null), '')
})

test('t translates labels and fills placeholders', () => {
  assert.equal(t('en-IN', 'page', { n: 4 }), 'Page 4 of the PDF')
  assert.equal(t('hi-IN', 'listen'), 'सुनें')
  assert.equal(t('fr-FR', 'tryAgain'), 'Try again')
  assert.equal(t(undefined, 'onlySearched', { name: 'loan.pdf' }), 'I only searched loan.pdf.')
  assert.equal(isTranslated('ta-IN'), true)
  assert.equal(isTranslated('en-IN'), false)
})
