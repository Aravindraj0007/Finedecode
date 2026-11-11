// Run with `npm test` (Node's built-in test runner, no extra dependencies).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { bankTone, buildClarifiedQuery, formatDuration, formatErrorMessage, MAX_PDF_BYTES, validatePdf } from './utils.js'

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

test('formatErrorMessage adds the request reference', () => {
  assert.equal(formatErrorMessage('Failed.', 'abc123'), 'Failed. Reference: abc123')
  assert.equal(formatErrorMessage('Failed.', ''), 'Failed.')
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
