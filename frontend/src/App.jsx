import { useEffect, useMemo, useRef, useState } from 'react'
import ComparePanel from './components/ComparePanel'
import './App.css'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
const CHAT_URL = `${API_BASE_URL}/api/chat/query`
const UPLOAD_URL = `${API_BASE_URL}/api/upload/document`
// Keep the browser deadline slightly above the backend pipeline deadline.
const REQUEST_TIMEOUT_MS = 190_000

function toBase64(file) {
  return file.arrayBuffer().then((buffer) => {
    const bytes = new Uint8Array(buffer)
    const chunkSize = 0x8000
    let binary = ''
    for (let index = 0; index < bytes.length; index += chunkSize) binary += String.fromCharCode(...bytes.subarray(index, index + chunkSize))
    return btoa(binary)
  })
}

async function readJson(response) {
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(data.detail || 'The request could not be completed.')
  return data
}

function App() {
  const [query, setQuery] = useState('')
  const [audioFile, setAudioFile] = useState(null)
  const [documentFile, setDocumentFile] = useState(null)
  const [uploadedDocument, setUploadedDocument] = useState(null)
  const [includeAudio, setIncludeAudio] = useState(false)
  const [isRecording, setIsRecording] = useState(false)
  const [isSending, setIsSending] = useState(false)
  const [isUploading, setIsUploading] = useState(false)
  const [response, setResponse] = useState(null)
  const [error, setError] = useState('')
  const [audioUrl, setAudioUrl] = useState('')
  const [lastPayload, setLastPayload] = useState(null)
  const [showCompare, setShowCompare] = useState(false)
  const recorderRef = useRef(null)
  const chunksRef = useRef([])

  const citationsByBank = useMemo(() => (response?.citations || []).reduce((groups, citation) => {
    const bank = citation.bank || citation.institution || 'Source document'
    groups[bank] = groups[bank] || []
    groups[bank].push(citation)
    return groups
  }, {}), [response])

  // Create a consistent color index mapping for banks
  const bankColorMapping = useMemo(() => {
    const mapping = {}
    Object.keys(citationsByBank).forEach((bank, index) => {
      mapping[bank] = index % 4 // Rotate through 0, 1, 2, 3
    })
    return mapping
  }, [citationsByBank])

  useEffect(() => () => { if (audioUrl) URL.revokeObjectURL(audioUrl) }, [audioUrl])

  function selectAudio(file) {
    setAudioFile(file || null)
    if (file) setQuery('')
    setError('')
  }

  async function toggleRecording() {
    if (isRecording) return recorderRef.current?.stop()
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setError('Recording is not supported by this browser. You can upload an audio file instead.')
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)
      chunksRef.current = []
      recorder.ondataavailable = (event) => chunksRef.current.push(event.data)
      recorder.onstop = () => {
        const audio = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' })
        selectAudio(new File([audio], 'recording.webm', { type: audio.type }))
        stream.getTracks().forEach((track) => track.stop())
        setIsRecording(false)
      }
      recorderRef.current = recorder
      recorder.start()
      setIsRecording(true)
      setError('')
    } catch {
      setError('Microphone access was denied or is unavailable.')
    }
  }

  async function uploadDocument(event) {
    event.preventDefault()
    if (!documentFile) return
    setError('')
    setIsUploading(true)
    try {
      const formData = new FormData()
      formData.append('file', documentFile)
      const data = await readJson(await fetch(UPLOAD_URL, { method: 'POST', body: formData }))
      setUploadedDocument(data)
      setDocumentFile(null)
    } catch (uploadError) {
      setError(uploadError.message || 'Your document could not be uploaded.')
    } finally {
      setIsUploading(false)
    }
  }

  async function runQuery(payload) {
    setIsSending(true)
    setError('')
    setResponse(null)
    setLastPayload(payload)
    if (audioUrl) { URL.revokeObjectURL(audioUrl); setAudioUrl('') }
    const controller = new AbortController()
    const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS)
    try {
      const data = await readJson(await fetch(CHAT_URL, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal: controller.signal,
      }))
      setResponse(data)
      if (data.audio_base64) {
        const binary = atob(data.audio_base64)
        const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0))
        setAudioUrl(URL.createObjectURL(new Blob([bytes], { type: data.audio_content_type || 'audio/wav' })))
      }
    } catch (requestError) {
      setError(requestError.name === 'AbortError' ? 'The request timed out. Please retry.' : requestError.message || 'Could not reach the FinDecode API.')
    } finally {
      clearTimeout(timeout)
      setIsSending(false)
    }
  }

  async function sendQuery(event) {
    event.preventDefault()
    if (!query.trim() && !audioFile) return setError('Enter a question or add an audio recording.')
    const payload = audioFile
      ? { audio_base64: await toBase64(audioFile), audio_filename: audioFile.name, include_audio_response: includeAudio }
      : { query: query.trim(), include_audio_response: includeAudio }
    if (uploadedDocument?.document_name) payload.document_name = uploadedDocument.document_name
    await runQuery(payload)
  }

  async function chooseLanguage(language) {
    if (!lastPayload || !response?.pending_english_text) {
      setError('The recording transcript is no longer available. Please record your question again.')
      return
    }
    const { audio_base64, audio_filename, ...retryPayload } = lastPayload
    await runQuery({ ...retryPayload, language, confirmed_english_text: response.pending_english_text })
  }

  return (
    <main className="app-shell">
      <section className="intro">
        <span className="eyebrow">FinDecode · cited banking answers</span>
        <h1>Ask. Verify. Decide.</h1>
        <p>Ask in English, Hindi, or Tamil by text or voice. We auto-detect the language and show the exact clauses used for each answer.</p>
        <button className="compare-entry" type="button" onClick={() => setShowCompare((open) => !open)}>
          {showCompare ? 'Close sample comparison' : 'Compare sample bank products'}
        </button>
      </section>

      {showCompare && <ComparePanel onClose={() => setShowCompare(false)} />}

      <section className="chat-card" aria-label="FinDecode chat">
        <form onSubmit={sendQuery}>
          <label htmlFor="question">Your question</label>
          <textarea id="question" value={query} onChange={(event) => { setQuery(event.target.value); if (event.target.value) setAudioFile(null) }} disabled={Boolean(audioFile) || isSending} placeholder="e.g. What is the minimum balance for a savings account?" rows="5" />

          <div className="or"><span>or use voice</span></div>
          <div className="audio-actions">
            <label className="file-button"><input type="file" accept="audio/*" onChange={(event) => selectAudio(event.target.files?.[0])} disabled={isSending} />Upload audio</label>
            <button className={isRecording ? 'recording' : 'secondary'} type="button" onClick={toggleRecording} disabled={isSending}><span className={isRecording ? 'record-dot' : ''} aria-hidden="true" />{isRecording ? 'Stop recording' : 'Record voice'}</button>
            {audioFile && <span className="file-name">{audioFile.name} <button type="button" onClick={() => selectAudio(null)} aria-label="Remove audio">×</button></span>}
          </div>

          <label className="toggle"><input type="checkbox" checked={includeAudio} onChange={(event) => setIncludeAudio(event.target.checked)} disabled={isSending} /><span>Include a spoken response</span></label>
          <button className="submit" type="submit" disabled={isSending || (!query.trim() && !audioFile)}>{isSending ? 'Finding cited clauses…' : 'Ask FinDecode'}</button>
        </form>
      </section>

      <section className="upload-card" aria-label="Document question and answer">
        <div><strong>Ask about your own PDF</strong><p>Upload a PDF, then your next question is searched only within that document.</p></div>
        <form onSubmit={uploadDocument} className="upload-form">
          <input type="file" accept="application/pdf,.pdf" onChange={(event) => setDocumentFile(event.target.files?.[0] || null)} disabled={isUploading} />
          <button className="secondary" type="submit" disabled={!documentFile || isUploading}>{isUploading ? 'Indexing PDF…' : 'Upload PDF'}</button>
        </form>
        {uploadedDocument && <p className="upload-success">Using {uploadedDocument.filename} ({uploadedDocument.chunks_indexed} clauses indexed). <button type="button" onClick={() => setUploadedDocument(null)}>Use general banking answers instead</button></p>}
      </section>

      {error && <section className="notice error" role="alert"><span>{error}</span>{lastPayload && <button className="retry" type="button" onClick={() => runQuery(lastPayload)} disabled={isSending}>Retry</button>}</section>}
      {isSending && <section className="thinking" aria-live="polite"><span className="spinner" />Translating, retrieving, reranking, and checking sources…</section>}

      {response && <section className="answer-card" aria-live="polite">
        <div className="answer-header">
          <span>{response.no_results ? 'No matching evidence' : 'Answer'}</span>
          {response.language && <span className="language">{response.language}</span>}
        </div>
        
        {(response.needs_language_selection || response.answer.includes('Which language would you like to continue in')) ? <section className="language-choice">
          <p>We could not confidently detect the language. Choose the language you spoke and FinDecode will continue with the transcript already captured from this recording.</p>
          <div className="language-options">
            <button type="button" onClick={() => chooseLanguage('en-IN')} disabled={isSending}>English</button>
            <button type="button" onClick={() => chooseLanguage('ta-IN')} disabled={isSending}>Tamil</button>
            <button type="button" onClick={() => chooseLanguage('hi-IN')} disabled={isSending}>Hindi</button>
          </div>
        </section> : <>
        <p>{response.answer}</p>
        {response.warning && <p className="service-warning" role="status">{response.warning}</p>}
        <aside className="disclaimer">
          <strong>Review note</strong>
          {response.disclaimer}
        </aside>
        {Object.keys(citationsByBank).length > 0 && (
          <section className="citations">
            <h2>Supporting clauses</h2>
            {Object.entries(citationsByBank).map(([bank, citations]) => (
              <div className="bank-group" key={bank}>
                <h3>{bank}</h3>
                {citations.map((citation, index) => (
                  <details className={`citation-card border-${bankColorMapping[bank]}`} key={`${citation.document_name}-${citation.page}-${index}`}>
                    <summary>
                      {citation.document_name} <span>page {citation.page}</span>
                    </summary>
                    <p>{citation.clause_text}</p>
                  </details>
                ))}
              </div>
            ))}
          </section>
        )}
        
        {audioUrl && (
          <section className="audio-player">
            <strong>Spoken response</strong>
            <audio controls src={audioUrl}>Your browser cannot play this response.</audio>
          </section>
        )}
        </>}
      </section>}
    </main>
  )
}

export default App
