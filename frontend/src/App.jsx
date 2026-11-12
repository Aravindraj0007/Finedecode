import { useEffect, useRef, useState } from 'react'
import ChatMessage from './components/ChatMessage.jsx'
import Composer from './components/Composer.jsx'
import HealthBadge from './components/HealthBadge.jsx'
import ThinkingBubble from './components/ThinkingBubble.jsx'
import WelcomePanel from './components/WelcomePanel.jsx'
import { t } from './i18n.js'
import { askQuestion, deleteDocument, requestSpeech, uploadDocument } from './services/api.js'
import { audioUrlFromResponse, fileToBase64 } from './services/audio.js'
import { useHealthStatus } from './useHealthStatus.js'
import { buildClarifiedQuery, LANGUAGE_NAMES, supportReference, validatePdf } from './utils.js'
import './App.css'

let messageCounter = 0
const newMessageId = () => `message-${++messageCounter}`

const asList = (value) => (Array.isArray(value) ? value : [])

export default function App() {
  const [messages, setMessages] = useState([])
  const [isSending, setIsSending] = useState(false)
  const [error, setError] = useState(null) // { message, requestId, canRetry }
  const [scopedDocument, setScopedDocument] = useState(null) // last uploaded PDF, if any
  const [uploadingName, setUploadingName] = useState('')
  const [removingPdf, setRemovingPdf] = useState(false)
  const [includeAudio, setIncludeAudio] = useState(false)
  const [clarification, setClarification] = useState(null) // { question, originalQuery }
  const health = useHealthStatus()
  const sendingRef = useRef(false) // blocks double-submit before React re-renders
  const abortRef = useRef(null) // AbortController of the question in flight
  const lastRequestRef = useRef(null) // for "Try again"
  const speechBusyRef = useRef(new Set()) // message ids whose audio is being prepared
  const audioUrlsRef = useRef([])
  const inputRef = useRef(null)
  const endRef = useRef(null)

  // Free audio object URLs and stop any request when the app unmounts.
  useEffect(() => () => {
    abortRef.current?.abort()
    audioUrlsRef.current.forEach((url) => URL.revokeObjectURL(url))
  }, [])

  // Keep the newest message in view.
  useEffect(() => {
    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    endRef.current?.scrollIntoView({ block: 'end', behavior: reduceMotion ? 'auto' : 'smooth' })
  }, [messages, isSending])

  function addMessage(message) {
    setMessages((current) => [...current, { ...message, id: message.id || newMessageId() }])
  }

  function updateMessage(id, changes) {
    setMessages((current) => current.map((item) => (item.id === id ? { ...item, ...changes } : item)))
  }

  function focusInput() {
    requestAnimationFrame(() => inputRef.current?.focus())
  }

  function showError(problem, { canRetry = false } = {}) {
    setError({ message: problem?.message || 'Something went wrong. Please try again.', requestId: problem?.requestId || '', canRetry })
  }

  function trackAudioUrl(data) {
    try {
      const url = audioUrlFromResponse(data)
      if (url) audioUrlsRef.current.push(url)
      return url
    } catch {
      return '' // broken audio should never hide the written answer
    }
  }

  /**
   * Sends a question. options:
   *   displayText  - shown as the user's bubble (omit to send without one)
   *   isVoice      - a recorded question: ask for spoken audio, show "We heard"
   *   ignoreScope  - search all documents even if a PDF is attached
   */
  function sendChat(payload, { displayText, isVoice = false, ignoreScope = false } = {}) {
    if (sendingRef.current || uploadingName) return
    const body = { ...payload, include_audio_response: Boolean(payload.include_audio_response || includeAudio || isVoice) }
    let scopedName = ''
    if (!ignoreScope && scopedDocument?.document_name) {
      body.document_name = scopedDocument.document_name
      scopedName = scopedDocument.filename || scopedDocument.document_name
    }
    let userId = ''
    if (displayText) {
      userId = newMessageId()
      addMessage({ id: userId, role: 'user', text: displayText, isVoice })
    }
    return send(body, { userId, isVoice, scopedName })
  }

  async function send(body, meta) {
    if (sendingRef.current || uploadingName) return
    sendingRef.current = true
    setIsSending(true)
    setError(null)
    lastRequestRef.current = { body, meta }
    const controller = new AbortController()
    abortRef.current = controller
    let returnFocus = true

    try {
      const data = await askQuestion(body, { signal: controller.signal })
      const understood = typeof data.understood_question === 'string' ? data.understood_question.trim() : ''
      if (meta.userId && meta.isVoice && understood) updateMessage(meta.userId, { understood })
      const originalQuery = body.query || understood || body.confirmed_english_text || ''
      addMessage({
        role: 'assistant',
        ...data,
        answer: typeof data.answer === 'string' ? data.answer : '',
        citations: asList(data.citations).filter((item) => item && typeof item === 'object'),
        agent_trace: asList(data.agent_trace),
        audioUrl: trackAudioUrl(data),
        autoPlay: meta.isVoice,
        request: body,
        scopedName: meta.scopedName,
        originalQuery,
      })
      setClarification(data.needs_clarification
        ? { question: data.clarifying_question || data.answer, originalQuery }
        : null)
      if (data.needs_language_selection) returnFocus = false // the language buttons take focus
    } catch (requestError) {
      if (requestError?.cancelled) addMessage({ role: 'note', text: 'Stopped waiting. You can ask again.' })
      else showError(requestError, { canRetry: true })
    } finally {
      abortRef.current = null
      sendingRef.current = false
      setIsSending(false)
      if (returnFocus) focusInput()
    }
  }

  function retryLast() {
    if (lastRequestRef.current) send(lastRequestRef.current.body, lastRequestRef.current.meta)
  }

  function cancelRequest() {
    abortRef.current?.abort()
  }

  function sendText(text) {
    // A reply to a clarifying question is sent together with the original question.
    const query = clarification ? buildClarifiedQuery(clarification.originalQuery, text) : text
    sendChat({ query }, { displayText: text })
  }

  function askExample(text) {
    setClarification(null)
    inputRef.current?.focus() // the clicked chip disappears with the welcome panel
    sendChat({ query: text }, { displayText: text })
  }

  async function sendAudio(file) {
    setClarification(null)
    let audio_base64
    try {
      audio_base64 = await fileToBase64(file)
    } catch {
      showError({ message: 'The voice note could not be read. Please record it again.' })
      return
    }
    sendChat({ audio_base64, audio_filename: file.name }, { displayText: 'Voice question', isVoice: true })
  }

  function chooseLanguage(message, language) {
    if (sendingRef.current || uploadingName || message.chosenLanguage) return
    let payload = null
    if (message.pending_english_text) payload = { confirmed_english_text: message.pending_english_text, language }
    else if (message.request?.query) payload = { query: message.request.query, language }
    if (!payload) {
      showError({ message: 'The recording is no longer available. Please record your question again.' })
      return
    }
    updateMessage(message.id, { chosenLanguage: language })
    payload.include_audio_response = Boolean(message.request?.include_audio_response)
    sendChat(payload, { displayText: `Language: ${LANGUAGE_NAMES[language]}` })
  }

  /** Re-asks a "not found" question without the PDF scope. */
  function searchAllDocuments(message) {
    if (sendingRef.current || uploadingName) return
    const { document_name: _ignored, ...payload } = message.request || {}
    if (!payload.query && !payload.audio_base64 && !payload.confirmed_english_text) return
    if (scopedDocument) {
      setScopedDocument(null)
      addMessage({ role: 'note', text: 'Searching all bank and RBI documents.' })
    }
    sendChat(payload, { displayText: message.originalQuery || 'Search all bank documents', ignoreScope: true })
  }

  async function playAnswer(message) {
    if (message.audioUrl) {
      document.getElementById(`audio-${message.id}`)?.play()?.catch(() => {})
      return
    }
    const text = message.answer.trim()
    if (!text || speechBusyRef.current.has(message.id)) return
    speechBusyRef.current.add(message.id)
    updateMessage(message.id, { speechLoading: true })
    try {
      const data = await requestSpeech(text, message.language || 'en-IN')
      const audioUrl = trackAudioUrl(data)
      if (!audioUrl) throw new Error('Spoken playback could not be prepared. Please try again.')
      updateMessage(message.id, { audioUrl, autoPlay: true, speechLoading: false })
    } catch (speechError) {
      showError(speechError)
      updateMessage(message.id, { speechLoading: false })
    } finally {
      speechBusyRef.current.delete(message.id)
    }
  }

  async function pickPdf(file) {
    if (uploadingName || sendingRef.current) return
    const problem = validatePdf(file)
    if (problem) {
      showError({ message: problem })
      return
    }
    setError(null)
    setUploadingName(file.name)
    try {
      const data = await uploadDocument(file)
      if (!data.document_name) throw new Error('The PDF was not saved. Please try again.')
      setScopedDocument(data)
      const name = data.filename || file.name
      const pages = data.pages_loaded ? ` (${data.pages_loaded} pages)` : ''
      addMessage({
        role: 'note',
        text: `${name}${pages} is ready. I'll answer only from this PDF until you remove it. Aadhaar, PAN, account and phone numbers are hidden before it is stored.`,
      })
    } catch (uploadError) {
      showError(uploadError)
    } finally {
      setUploadingName('')
      focusInput()
    }
  }

  async function removePdf() {
    if (!scopedDocument || removingPdf) return
    const name = scopedDocument.filename || scopedDocument.document_name
    setRemovingPdf(true)
    try {
      await deleteDocument(scopedDocument.document_name)
    } catch (deleteError) {
      if (deleteError?.status !== 404) { // 404: already gone, which is what we wanted
        showError({ message: `${name} could not be removed. ${deleteError.message}`, requestId: deleteError.requestId })
        setRemovingPdf(false)
        return
      }
    }
    setRemovingPdf(false)
    setScopedDocument(null)
    addMessage({ role: 'note', text: `${name} was removed. Searching all bank and RBI documents again.` })
    focusInput()
  }

  const isEmpty = messages.length === 0 && !isSending
  const lastLanguage = [...messages].reverse().find((item) => item.role === 'assistant')?.language

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <span className="logo" aria-hidden="true">F</span>
          <div>
            <h1>FinDecode</h1>
            <p className="tagline">Bank rules explained, with the page to prove it</p>
          </div>
        </div>
        <HealthBadge status={health} />
      </header>

      <main className="conversation">
        {isEmpty && <WelcomePanel onAsk={askExample} disabled={isSending || Boolean(uploadingName)} />}

        <div className="message-list" role="log" aria-live="polite" aria-label="Conversation">
          {messages.map((message, index) => (
            <ChatMessage
              key={message.id}
              message={message}
              isLatest={index === messages.length - 1}
              busy={isSending || Boolean(uploadingName)}
              onChooseLanguage={chooseLanguage}
              onPlay={playAnswer}
              onSearchAll={searchAllDocuments}
            />
          ))}
          {isSending && <ThinkingBubble onCancel={cancelRequest} />}
        </div>

        {error && (
          <div className="error-banner" role="alert">
            <div>
              <p>{error.message}</p>
              {error.requestId && <p className="error-reference">{supportReference(error.requestId)}</p>}
              {error.canRetry && (
                <button type="button" className="secondary-button" onClick={retryLast} disabled={isSending || Boolean(uploadingName)}>
                  {t(lastLanguage, 'tryAgain')}
                </button>
              )}
            </div>
            <button type="button" className="chip-remove" onClick={() => setError(null)} aria-label="Dismiss error">×</button>
          </div>
        )}
        <div ref={endRef} />
      </main>

      <Composer
        inputRef={inputRef}
        busy={isSending}
        offline={health === 'offline'}
        onSendText={sendText}
        onSendAudio={sendAudio}
        onPickPdf={pickPdf}
        uploadingName={uploadingName}
        scopedDocument={scopedDocument}
        removingPdf={removingPdf}
        onRemovePdf={removePdf}
        clarification={clarification}
        onCancelClarification={() => setClarification(null)}
        includeAudio={includeAudio}
        onIncludeAudioChange={setIncludeAudio}
        onError={(message) => setError(message ? { message, requestId: '', canRetry: false } : null)}
      />
    </div>
  )
}
