import { useEffect, useRef, useState } from 'react'
import ComparePanel from './components/ComparePanel'
import './App.css'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
const CHAT_URL = `${API_BASE_URL}/api/chat/query`
const UPLOAD_URL = `${API_BASE_URL}/api/upload/document`
const REQUEST_TIMEOUT_MS = 190_000

function toBase64(file) {
  return file.arrayBuffer().then((buffer) => {
    const bytes = new Uint8Array(buffer)
    let binary = ''
    for (let index = 0; index < bytes.length; index += 0x8000) binary += String.fromCharCode(...bytes.subarray(index, index + 0x8000))
    return btoa(binary)
  })
}

async function readJson(response) {
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.detail || 'The request could not be completed.')
  return data
}

function audioUrlFromResponse(data) {
  if (!data.audio_base64) return ''
  const bytes = Uint8Array.from(atob(data.audio_base64), (character) => character.charCodeAt(0))
  return URL.createObjectURL(new Blob([bytes], { type: data.audio_content_type || 'audio/wav' }))
}

function App() {
  const [draft, setDraft] = useState('')
  const [audioFile, setAudioFile] = useState(null)
  const [documentFile, setDocumentFile] = useState(null)
  const [uploadedDocument, setUploadedDocument] = useState(null)
  const [includeAudio, setIncludeAudio] = useState(false)
  const [isRecording, setIsRecording] = useState(false)
  const [isSending, setIsSending] = useState(false)
  const [isUploading, setIsUploading] = useState(false)
  const [compareOpen, setCompareOpen] = useState(false)
  const [showMention, setShowMention] = useState(false)
  const [error, setError] = useState('')
  const [messages, setMessages] = useState([{ id: 'welcome', role: 'assistant', answer: 'Hello! Ask a banking question, record your voice, attach a PDF, or type @ to compare products.', language: 'en-IN', citations: [], disclaimer: '' }])
  const recorderRef = useRef(null)
  const chunksRef = useRef([])
  const uploadRef = useRef(null)

  useEffect(() => () => messages.forEach((message) => { if (message.audioUrl) URL.revokeObjectURL(message.audioUrl) }), [messages])

  function appendMessage(message) { setMessages((current) => [...current, { id: `${Date.now()}-${Math.random()}`, ...message }]) }

  function setAudio(file) { setAudioFile(file || null); if (file) setDraft(''); setError('') }

  async function toggleRecording() {
    if (isRecording) return recorderRef.current?.stop()
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) return setError('Recording is not supported by this browser.')
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)
      chunksRef.current = []
      recorder.ondataavailable = (event) => chunksRef.current.push(event.data)
      recorder.onstop = () => {
        setAudio(new File([new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' })], 'recording.webm', { type: recorder.mimeType || 'audio/webm' }))
        stream.getTracks().forEach((track) => track.stop()); setIsRecording(false)
      }
      recorderRef.current = recorder; recorder.start(); setIsRecording(true); setError('')
    } catch { setError('Microphone access was denied or is unavailable.') }
  }

  async function uploadDocument(file) {
    if (!file) return
    setDocumentFile(file); setIsUploading(true); setError('')
    try {
      const form = new FormData(); form.append('file', file)
      const data = await readJson(await fetch(UPLOAD_URL, { method: 'POST', body: form }))
      setUploadedDocument(data); setDocumentFile(null)
      appendMessage({ role: 'assistant', answer: `${data.filename} is ready. Your next question will be searched only in that PDF.`, language: 'en-IN', citations: [], disclaimer: '' })
    } catch (uploadError) { setError(uploadError.message || 'Your document could not be uploaded.') } finally { setIsUploading(false) }
  }

  async function requestChat(payload, displayText) {
    setIsSending(true); setError('')
    if (displayText) appendMessage({ role: 'user', answer: displayText, language: '' })
    const controller = new AbortController(); const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
    try {
      const data = await readJson(await fetch(CHAT_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal: controller.signal }))
      appendMessage({ role: 'assistant', ...data, audioUrl: audioUrlFromResponse(data), request: payload })
    } catch (requestError) { setError(requestError.name === 'AbortError' ? 'The request timed out. Please retry.' : requestError.message || 'Could not reach the FinDecode API.') } finally { clearTimeout(timeout); setIsSending(false) }
  }

  async function sendQuery(event) {
    event.preventDefault()
    if (!draft.trim() && !audioFile) return
    const payload = audioFile ? { audio_base64: await toBase64(audioFile), audio_filename: audioFile.name, include_audio_response: includeAudio } : { query: draft.trim(), include_audio_response: includeAudio }
    if (uploadedDocument?.document_name) payload.document_name = uploadedDocument.document_name
    const display = audioFile ? `Voice message: ${audioFile.name}` : draft.trim()
    setDraft(''); setAudioFile(null); setShowMention(false)
    await requestChat(payload, display)
  }

  async function chooseLanguage(message, language) {
    if (!message.pending_english_text) return setError('The recording transcript is no longer available. Please record your question again.')
    await requestChat({ confirmed_english_text: message.pending_english_text, language, include_audio_response: includeAudio }, `Language selected: ${language}`)
  }

  async function requestSpeech(message) {
    if (message.audioUrl) return document.getElementById(`audio-${message.id}`)?.play()
    if (!message.request?.query) return setError('Spoken playback is available for text responses. Use the pre-send spoken-response option for voice messages.')
    setMessages((current) => current.map((item) => item.id === message.id ? { ...item, speechLoading: true } : item))
    try {
      const data = await readJson(await fetch(CHAT_URL, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...message.request, include_audio_response: true }) }))
      const audioUrl = audioUrlFromResponse(data)
      setMessages((current) => current.map((item) => item.id === message.id ? { ...item, audioUrl, speechLoading: false } : item))
    } catch (speechError) { setError(speechError.message || 'Spoken playback could not be generated.'); setMessages((current) => current.map((item) => item.id === message.id ? { ...item, speechLoading: false } : item)) }
  }

  function selectCompare() { setDraft('@compare '); setShowMention(false); setCompareOpen(true) }
  function completeCompare(result, requestText) { appendMessage({ role: 'user', answer: requestText, language: '' }); appendMessage({ role: 'assistant', answer: result.summary, comparison: result, language: 'en-IN', citations: [], disclaimer: '' }); setCompareOpen(false); setDraft('') }

  return <main className="chat-shell">
    <header className="chat-header"><div className="bot-avatar">F</div><div><strong>FinDecode</strong><span>Banking answers with cited clauses</span></div><span className="active-language">English / Tamil / Hindi</span></header>
    <section className="message-list" aria-live="polite">
      {messages.map((message) => <article className={`message ${message.role}`} key={message.id}>
        {message.role === 'assistant' && <div className="bot-avatar small">F</div>}
        <div className="message-bubble">
          {message.role === 'assistant' && <div className="message-tools"><span className="language">{message.language || 'en-IN'}</span><button type="button" className="speaker-button" onClick={() => requestSpeech(message)} disabled={message.speechLoading} aria-label="Play spoken response">{message.speechLoading ? '...' : 'Play'}</button></div>}
          {message.needs_language_selection ? <div className="language-choice"><p>{message.answer}</p><div className="language-options"><button onClick={() => chooseLanguage(message, 'en-IN')}>English</button><button onClick={() => chooseLanguage(message, 'ta-IN')}>Tamil</button><button onClick={() => chooseLanguage(message, 'hi-IN')}>Hindi</button></div></div> : <><p>{message.answer}</p>{message.warning && <p className="service-warning">{message.warning}</p>}{message.disclaimer && <aside className="disclaimer"><strong>Review note</strong>{message.disclaimer}</aside>}{message.citations?.length > 0 && <details className="citation-card"><summary>Supporting clauses ({message.citations.length})</summary>{message.citations.map((citation, index) => <p key={`${citation.document_name}-${index}`}><strong>{citation.bank}</strong> · {citation.document_name}, page {citation.page}<br />{citation.clause_text}</p>)}</details>}{message.comparison && <div className="comparison-table"><table><thead><tr><th>Parameter</th>{message.comparison.banks.map((bank) => <th key={bank}>{message.comparison.bank_names[bank]}</th>)}</tr></thead><tbody>{message.comparison.comparison.map((row) => <tr key={row.parameter}><th>{row.parameter}</th>{message.comparison.banks.map((bank) => <td key={bank}>{row[bank]}</td>)}</tr>)}</tbody></table></div>}{message.audioUrl && <audio id={`audio-${message.id}`} controls src={message.audioUrl}>Audio playback is unavailable.</audio>}</>}
        </div>
      </article>)}
      {isSending && <article className="message assistant"><div className="bot-avatar small">F</div><div className="message-bubble thinking">Finding cited clauses...</div></article>}
    </section>
    {error && <p className="chat-error" role="alert">{error}</p>}
    {compareOpen && <ComparePanel onComplete={completeCompare} onClose={() => setCompareOpen(false)} />}
    <section className="composer-wrap">
      {showMention && <button className="mention-option" type="button" onClick={selectCompare}><strong>@compare</strong><span>Compare banks for a product category</span></button>}
      <form className="chat-composer" onSubmit={sendQuery}>
        <input ref={uploadRef} type="file" accept="application/pdf,.pdf" hidden onChange={(event) => uploadDocument(event.target.files?.[0])} />
        <button type="button" className="icon-button" onClick={() => uploadRef.current?.click()} disabled={isUploading} title="Attach a PDF">Attach</button>
        <button type="button" className={`icon-button ${isRecording ? 'recording' : ''}`} onClick={toggleRecording} disabled={isSending} title="Record voice">{isRecording ? 'Stop' : 'Mic'}</button>
        <textarea value={draft} onChange={(event) => { setDraft(event.target.value); setShowMention(event.target.value.startsWith('@')); if (event.target.value && audioFile) setAudioFile(null) }} placeholder="Ask FinDecode, or type @ for tools" rows="1" disabled={isSending || Boolean(audioFile)} />
        <button className="send-button" type="submit" disabled={isSending || (!draft.trim() && !audioFile)}>Send</button>
      </form>
      <div className="composer-status">{audioFile && <span>Voice ready: {audioFile.name}</span>}{documentFile && <span>Uploading {documentFile.name}...</span>}{uploadedDocument && <span>PDF scope active: {uploadedDocument.filename}</span>}<label><input type="checkbox" checked={includeAudio} onChange={(event) => setIncludeAudio(event.target.checked)} /> Speak new answers</label></div>
    </section>
  </main>
}

export default App
