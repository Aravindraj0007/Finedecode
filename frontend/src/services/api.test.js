// Tests for the fetch wrapper with a stubbed global fetch (no network).
import assert from 'node:assert/strict'
import { afterEach, test } from 'node:test'
import { ApiError, readDetail, request } from './api.js'

const realFetch = globalThis.fetch
afterEach(() => {
  globalThis.fetch = realFetch
})

function stubFetch(handler) {
  const calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options })
    return handler(url, options)
  }
  return calls
}

function reply(status, body, { requestId } = {}) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: (name) => (name === 'X-Request-ID' ? requestId ?? null : null) },
    json: async () => {
      if (body instanceof Error) throw body
      return body
    },
  }
}

test('returns the JSON body and sends an X-Request-ID', async () => {
  const calls = stubFetch(() => reply(200, { answer: 'ok' }))
  const data = await request('/api/chat/query', { method: 'POST', json: { query: 'hi' } })
  assert.deepEqual(data, { answer: 'ok' })
  assert.equal(calls[0].url, '/api/chat/query') // no base URL outside Vite dev = same origin
  assert.match(calls[0].options.headers['X-Request-ID'], /^[A-Za-z0-9._-]{1,64}$/)
  assert.equal(calls[0].options.body, '{"query":"hi"}')
})

test('uses {detail} from an error body and keeps the reference separate', async () => {
  stubFetch(() => reply(422, { detail: 'Query is too long.' }, { requestId: 'server-id' }))
  await assert.rejects(request('/x'), (error) => {
    assert.ok(error instanceof ApiError)
    assert.equal(error.message, 'Query is too long.')
    assert.equal(error.requestId, 'server-id')
    assert.equal(error.status, 422)
    return true
  })
})

test('an error without a readable body still gets a friendly message', async () => {
  stubFetch(() => reply(500, new SyntaxError('bad json')))
  await assert.rejects(request('/x'), /Something went wrong on our side \(error 500\)/)
})

test('a 200 with an unreadable body throws', async () => {
  stubFetch(() => reply(200, new SyntaxError('bad json')))
  await assert.rejects(request('/x'), { message: 'The server sent an unreadable reply.' })
  stubFetch(() => reply(200, 'just a string'))
  await assert.rejects(request('/x'), { message: 'The server sent an unreadable reply.' })
})

test('okStatuses lets a 503 health reply through', async () => {
  stubFetch(() => reply(503, { status: 'degraded' }))
  assert.deepEqual(await request('/api/health', { okStatuses: [503] }), { status: 'degraded' })
})

test('network failure says the server cannot be reached', async () => {
  stubFetch(() => {
    throw new TypeError('Failed to fetch')
  })
  await assert.rejects(request('/x'), /Could not reach FinDecode/)
})

// A fetch that only settles when its signal aborts, like a slow server.
function hangingFetch() {
  return stubFetch((url, options) => new Promise((resolve, reject) => {
    options.signal.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')))
  }))
}

test('timeout uses the caller-supplied message', async () => {
  hangingFetch()
  await assert.rejects(
    request('/x', { timeoutMs: 10, timeoutMessage: 'No answer after 3 minutes.' }),
    (error) => error.message === 'No answer after 3 minutes.' && error.cancelled === false,
  )
})

test('aborting the caller signal marks the error as cancelled', async () => {
  hangingFetch()
  const controller = new AbortController()
  const pending = request('/x', { signal: controller.signal })
  controller.abort()
  await assert.rejects(pending, (error) => error.cancelled === true)
})

test('readDetail handles strings, validation lists and junk', () => {
  assert.equal(readDetail({ detail: 'Nope' }), 'Nope')
  assert.equal(readDetail({ detail: [{ msg: 'a' }, { msg: 'b' }, null] }), 'a; b')
  assert.equal(readDetail(null), '')
  assert.equal(readDetail('text'), '')
})
