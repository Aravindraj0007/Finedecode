import { useEffect, useRef, useState } from 'react'
import './App.css'

const API_URL = `${import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'}/api/chat/query`

function toBase64(file) {
  return file.arrayBuffer().then((buffer) => {
    const bytes = new Uint8Array(buffer)
    const chunkSize = 0x8000
    let binary = ''
    for (let index = 0; index < bytes.length; index += chunkSize) {
      binary += String.fromCharCode(...bytes.subarray(index, index + chunkSize))
    }
    return btoa(binary)
  })
}

function App() {
  const [query, setQuery] = useState('')
  const [audioFile, setAudioFile] = useState(null)
  const [includeAudio, setIncludeAudio] = useState(false)
  const [isRecording, setIsRecording] = useState(false)
  const [isSending, setIsSending] = useState(false)
  const [response, setResponse] = useState(null)
  const [error, setError] = useState('')
  const [audioUrl, setAudioUrl] = useState('')
  const recorderRef = useRef(null)
  const chunksRef = useRef([])

  useEffect(() => () => {
    if (audioUrl) URL.revokeObjectURL(audioUrl)
  }, [audioUrl])

  function selectAudio(file) {
    setAudioFile(file || null)
    if (file) setQuery('')
    setError('')
  }

  async function toggleRecording() {
    if (isRecording) {
      recorderRef.current?.stop()
      return
    }

    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setError('Recording is not supported by this browser. Upload an audio file instead.')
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

  async function sendQuery(event) {
    event.preventDefault()
    if (!query.trim() && !audioFile) {
      setError('Enter a question or add an audio recording.')
      return
    }

    setIsSending(true)
    setError('')
    setResponse(null)
    if (audioUrl) {
      URL.revokeObjectURL(audioUrl)
      setAudioUrl('')
    }

    try {
      const payload = audioFile
        ? {
            audio_base64: await toBase64(audioFile),
            audio_filename: audioFile.name,
            include_audio_response: includeAudio,
          }
        : { query: query.trim(), include_audio_response: includeAudio }
      const apiResponse = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      const data = await apiResponse.json()
      if (!apiResponse.ok) throw new Error(data.detail || 'The request could not be completed.')

      setResponse(data)
      if (data.audio_base64) {
        const binary = atob(data.audio_base64)
        const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0))
        setAudioUrl(URL.createObjectURL(new Blob([bytes], { type: data.audio_content_type || 'audio/wav' })))
      }
    } catch (requestError) {
      setError(requestError.message || 'Could not reach the FinDecode API.')
    } finally {
      setIsSending(false)
    }
  }

  return (
    <main className="app-shell">
      <section className="intro">
        <span className="eyebrow">FinDecode · API test console</span>
        <h1>Ask banking questions in your language.</h1>
        <p>Try English, Hindi, or Tamil as text or voice. Answers are grounded in the local banking knowledge base.</p>
      </section>

      <section className="chat-card" aria-label="FinDecode query form">
        <form onSubmit={sendQuery}>
          <label htmlFor="question">Your question</label>
          <textarea
            id="question"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value)
              if (event.target.value) setAudioFile(null)
            }}
            disabled={Boolean(audioFile) || isSending}
            placeholder="e.g. SBI savings account minimum balance kya hai?"
            rows="5"
          />

          <div className="or"><span>or use voice</span></div>
          <div className="audio-actions">
            <label className="file-button">
              <input type="file" accept="audio/*" onChange={(event) => selectAudio(event.target.files?.[0])} disabled={isSending} />
              Upload audio
            </label>
            <button className={isRecording ? 'recording' : 'secondary'} type="button" onClick={toggleRecording} disabled={isSending}>
              <span className="record-dot" aria-hidden="true" />
              {isRecording ? 'Stop recording' : 'Record voice'}
            </button>
            {audioFile && <span className="file-name">{audioFile.name} <button type="button" onClick={() => selectAudio(null)} aria-label="Remove audio">×</button></span>}
          </div>

          <label className="toggle">
            <input type="checkbox" checked={includeAudio} onChange={(event) => setIncludeAudio(event.target.checked)} disabled={isSending} />
            <span>Also return a spoken response</span>
          </label>

          <button className="submit" type="submit" disabled={isSending || (!query.trim() && !audioFile)}>
            {isSending ? 'Finding an answer…' : 'Ask FinDecode'}
          </button>
        </form>
      </section>

      {error && <p className="notice error" role="alert">{error}</p>}
      {response && (
        <section className="answer-card" aria-live="polite">
          <div className="answer-header"><span>Answer</span>{response.language && <span className="language">{response.language}</span>}</div>
          <p>{response.answer}</p>
          {response.needs_language_selection && <p className="hint">Please send the question again in one of those languages.</p>}
          {response.citations?.length > 0 && <div className="citations"><strong>Sources</strong>{response.citations.map((source, index) => <span key={`${source.document_name}-${index}`}>{source.institution} · {source.document_name} · page {source.page}</span>)}</div>}
          {audioUrl && <audio controls src={audioUrl}>Your browser cannot play this response.</audio>}
        </section>
      )}
    </main>
  )
}

export default App
