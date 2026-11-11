import { useEffect, useRef, useState } from 'react'
import ChatMessage from './components/ChatMessage.jsx'
import ComparePanel from './components/ComparePanel.jsx'
import Composer from './components/Composer.jsx'
import HealthBadge from './components/HealthBadge.jsx'
import WelcomePanel from './components/WelcomePanel.jsx'
import { askQuestion, uploadDocument } from './services/api.js'
import { audioUrlFromResponse, fileToBase64 } from './services/audio.js'
import { buildClarifiedQuery, LANGUAGE_NAMES, validatePdf } from './utils.js'
import './App.css'

let messageCounter = 0
const newMessageId = () => `message-${++messageCounter}`

export default function App() {
  const [messages, setMessages] = useState([])
  const [isSending, setIsSending] = useState(false)
  const [error, setError] = useState('')
  const [scopedDocument, setScopedDocument] = useState(null) // last uploaded PDF, if any
  const [uploadingName, setUploadingName] = useState('')
  const [includeAudio, setIncludeAudio] = useState(false)
  const [compareOpen, setCompareOpen] = useState(false)
  const [clarification, setClarification] = useState(null) // { question, originalQuery }
  const sendingRef = useRef(false) // blocks double-submit before React re-renders
  const audioUrlsRef = useRef([])
  const endRef = useRef(null)

  // Free audio object URLs when the app unmounts.
  useEffect(() => () => audioUrlsRef.current.forEach((url) => URL.revokeObjectURL(url)), [])

  // Keep the newest message in view.
  useEffect(() => {
    const reduceMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    endRef.current?.scrollIntoView({ block: 'end', behavior: reduceMotion ? 'auto' : 'smooth' })
  }, [messages, isSending, compareOpen])

  function addMessage(message) {
    setMessages((current) => [...current, { id: newMessageId(), ...message }])
  }

  function updateMessage(id, changes) {
    setMessages((current) => current.map((item) => (item.id === id ? { ...item, ...changes } : item)))
  }

  function trackAudioUrl(data) {
    const url = audioUrlFromResponse(data)
    if (url) audioUrlsRef.current.push(url)
    return url
  }

  async function sendChat(payload, displayText) {
    if (sendingRef.current) return
    sendingRef.current = true
    setIsSending(true)
    setError('')
    if (displayText) addMessage({ role: 'user', text: displayText })

    const body = { ...payload, include_audio_response: includeAudio }
    if (scopedDocument?.document_name) body.document_name = scopedDocument.document_name
    try {
      const data = await askQuestion(body)
      addMessage({ role: 'assistant', ...data, audioUrl: trackAudioUrl(data), request: body })
      setClarification(data.needs_clarification
        ? { question: data.clarifying_question || data.answer, originalQuery: body.query || '' }
        : null)
    } catch (requestError) {
      setError(requestError.message || 'Something went wrong. Please try again.')
    } finally {
      sendingRef.current = false
      setIsSending(false)
    }
  }

  function sendText(text) {
    // A reply to a clarifying question is sent together with the original question.
    const query = clarification ? buildClarifiedQuery(clarification.originalQuery, text) : text
    sendChat({ query }, text)
  }

  function askExample(text) {
    setClarification(null)
    sendChat({ query: text }, text)
  }

  async function sendAudio(file) {
    try {
      const audio_base64 = await fileToBase64(file)
      await sendChat({ audio_base64, audio_filename: file.name }, 'Voice question')
    } catch {
      setError('The voice note could not be read. Please record it again.')
    }
  }

  function chooseLanguage(message, language) {
    if (!message.pending_english_text) {
      setError('The recording is no longer available. Please record your question again.')
      return
    }
    sendChat({ confirmed_english_text: message.pending_english_text, language }, `Language: ${LANGUAGE_NAMES[language]}`)
  }

  async function playAnswer(message) {
    if (message.audioUrl) {
      document.getElementById(`audio-${message.id}`)?.play()
      return
    }
    if (!message.request?.query) {
      setError('Listening is available for typed questions. For voice questions, turn on "Read answers aloud" before sending.')
      return
    }
    updateMessage(message.id, { speechLoading: true })
    try {
      const data = await askQuestion({ ...message.request, include_audio_response: true })
      updateMessage(message.id, { audioUrl: trackAudioUrl(data), speechLoading: false })
    } catch (speechError) {
      setError(speechError.message || 'Spoken playback could not be generated.')
      updateMessage(message.id, { speechLoading: false })
    }
  }

  async function pickPdf(file) {
    const problem = validatePdf(file)
    if (problem) {
      setError(problem)
      return
    }
    setError('')
    setUploadingName(file.name)
    try {
      const data = await uploadDocument(file)
      setScopedDocument(data)
      const pages = data.pages_loaded ? ` (${data.pages_loaded} pages)` : ''
      addMessage({ role: 'note', text: `${data.filename}${pages} is ready. Your questions will now be answered from this PDF only.` })
    } catch (uploadError) {
      setError(uploadError.message || 'Your document could not be uploaded.')
    } finally {
      setUploadingName('')
    }
  }

  function clearScope() {
    setScopedDocument(null)
    addMessage({ role: 'note', text: 'Searching all bank and RBI documents again.' })
  }

  function completeCompare(result, requestText) {
    addMessage({ role: 'user', text: requestText })
    addMessage({ role: 'assistant', answer: result.summary, comparison: result })
    setCompareOpen(false)
  }

  const isEmpty = messages.length === 0 && !isSending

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
        <HealthBadge />
      </header>

      <main className="conversation">
        {isEmpty && !compareOpen && (
          <WelcomePanel onAsk={askExample} onOpenCompare={() => setCompareOpen(true)} disabled={isSending} />
        )}

        <div className="message-list" role="log" aria-live="polite" aria-label="Conversation">
          {messages.map((message) => (
            <ChatMessage key={message.id} message={message} onChooseLanguage={chooseLanguage} onPlay={playAnswer} busy={isSending} />
          ))}
          {isSending && (
            <article className="message assistant" aria-label="FinDecode is working">
              <div className="avatar" aria-hidden="true">F</div>
              <div className="bubble thinking">
                <span className="typing-dots" aria-hidden="true"><span /><span /><span /></span>
                Searching official documents…
              </div>
            </article>
          )}
        </div>

        {compareOpen && <ComparePanel onComplete={completeCompare} onClose={() => setCompareOpen(false)} />}

        {error && (
          <div className="error-banner" role="alert">
            <p>{error}</p>
            <button type="button" className="chip-remove" onClick={() => setError('')} aria-label="Dismiss error">×</button>
          </div>
        )}
        <div ref={endRef} />
      </main>

      <Composer
        busy={isSending}
        onSendText={sendText}
        onSendAudio={sendAudio}
        onPickPdf={pickPdf}
        uploadingName={uploadingName}
        scopedDocument={scopedDocument}
        onClearScope={clearScope}
        clarification={clarification}
        onCancelClarification={() => setClarification(null)}
        includeAudio={includeAudio}
        onIncludeAudioChange={setIncludeAudio}
        onOpenCompare={() => setCompareOpen(true)}
        onError={setError}
      />
    </div>
  )
}
