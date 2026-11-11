import { useEffect, useRef, useState } from 'react'
import UploadStatus from './UploadStatus.jsx'

function PaperclipIcon() {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">
      <path d="M21 11.5 12.6 19.9a5.5 5.5 0 0 1-7.8-7.8l8.5-8.5a3.7 3.7 0 0 1 5.2 5.2l-8.5 8.5a1.8 1.8 0 0 1-2.6-2.6l7.8-7.8" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function MicIcon() {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" focusable="false">
      <rect x="9" y="3" width="6" height="11" rx="3" fill="none" stroke="currentColor" strokeWidth="1.8" />
      <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  )
}

function SendIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">
      <path d="M4 12h14M12 5l7 7-7 7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

/**
 * The message box: text, voice recording, PDF attach and the "@compare" shortcut.
 * Enter sends, Shift+Enter adds a new line.
 */
export default function Composer({
  busy,
  onSendText,
  onSendAudio,
  onPickPdf,
  uploadingName,
  scopedDocument,
  onClearScope,
  clarification,
  onCancelClarification,
  includeAudio,
  onIncludeAudioChange,
  onOpenCompare,
  onError,
}) {
  const [draft, setDraft] = useState('')
  const [audioFile, setAudioFile] = useState(null)
  const [isRecording, setIsRecording] = useState(false)
  const recorderRef = useRef(null)
  const chunksRef = useRef([])
  const fileInputRef = useRef(null)
  const textareaRef = useRef(null)

  // When FinDecode asks a clarifying question, put the cursor in the box.
  useEffect(() => {
    if (clarification) textareaRef.current?.focus()
  }, [clarification])

  const showMention = draft.startsWith('@')
  const canSend = !busy && !isRecording && (draft.trim().length > 0 || Boolean(audioFile))

  function submit(event) {
    event?.preventDefault()
    if (!canSend) return
    if (audioFile) {
      onSendAudio(audioFile)
      setAudioFile(null)
    } else {
      onSendText(draft.trim())
      setDraft('')
    }
  }

  function handleKeyDown(event) {
    // isComposing: do not send while an IME (Hindi/Tamil keyboards) is mid-word.
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) submit(event)
  }

  async function toggleRecording() {
    if (isRecording) {
      recorderRef.current?.stop()
      return
    }
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      onError('Voice recording is not supported by this browser.')
      return
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const recorder = new MediaRecorder(stream)
      chunksRef.current = []
      recorder.ondataavailable = (event) => chunksRef.current.push(event.data)
      recorder.onstop = () => {
        const type = recorder.mimeType || 'audio/webm'
        setAudioFile(new File([new Blob(chunksRef.current, { type })], 'recording.webm', { type }))
        setDraft('')
        stream.getTracks().forEach((track) => track.stop())
        setIsRecording(false)
      }
      recorderRef.current = recorder
      recorder.start()
      setIsRecording(true)
      onError('')
    } catch {
      onError('Microphone access was denied or is unavailable.')
    }
  }

  function pickFile(event) {
    const file = event.target.files?.[0]
    event.target.value = '' // allow choosing the same file again
    if (file) onPickPdf(file)
  }

  function openCompare() {
    setDraft('')
    onOpenCompare()
  }

  let placeholder = 'Ask about charges, limits, interest or rules…'
  if (clarification) placeholder = 'Type your answer…'
  if (audioFile) placeholder = 'Voice note ready — press Send'
  if (isRecording) placeholder = 'Recording… press Stop when done'

  return (
    <section className="composer" aria-label="Ask a question">
      {clarification && (
        <div className="reply-banner">
          <span><strong>Replying to:</strong> {clarification.question}</span>
          <button type="button" className="chip-remove" onClick={onCancelClarification} aria-label="Cancel reply">×</button>
        </div>
      )}
      {showMention && (
        <button className="mention-option" type="button" onClick={openCompare}>
          <strong>@compare</strong>
          <span>Compare banks side by side (synthetic demo data)</span>
        </button>
      )}
      <form className="composer-box" onSubmit={submit}>
        <input ref={fileInputRef} type="file" accept="application/pdf,.pdf" hidden onChange={pickFile} />
        <button
          type="button"
          className="tool-button"
          onClick={() => fileInputRef.current?.click()}
          disabled={Boolean(uploadingName)}
          title="Attach a bank PDF (max 20 MB) to ask questions about it"
          aria-label="Attach a PDF document"
        >
          <PaperclipIcon />
        </button>
        <button
          type="button"
          className={`tool-button ${isRecording ? 'is-recording' : ''}`}
          onClick={toggleRecording}
          disabled={busy}
          title={isRecording ? 'Stop recording' : 'Ask by voice (English, Hindi or Tamil)'}
          aria-label={isRecording ? 'Stop recording' : 'Record a voice question'}
          aria-pressed={isRecording}
        >
          {isRecording ? <span className="stop-square" aria-hidden="true" /> : <MicIcon />}
        </button>
        <label htmlFor="question-input" className="visually-hidden">Your question</label>
        <textarea
          id="question-input"
          ref={textareaRef}
          value={draft}
          onChange={(event) => {
            setDraft(event.target.value)
            if (event.target.value && audioFile) setAudioFile(null)
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          rows={1}
          disabled={isRecording || Boolean(audioFile)}
          aria-describedby="composer-hint"
        />
        <button className="send-button" type="submit" disabled={!canSend} aria-label={busy ? 'Waiting for answer' : 'Send question'}>
          {busy ? <span className="spinner" aria-hidden="true" /> : <SendIcon />}
        </button>
      </form>
      <div className="composer-footer">
        <UploadStatus
          uploadingName={uploadingName}
          scopedDocument={scopedDocument}
          onClearScope={onClearScope}
          audioFile={audioFile}
          onClearAudio={() => setAudioFile(null)}
        />
        <p id="composer-hint" className="composer-hint">Enter to send · Shift+Enter for a new line · type @ to compare banks</p>
        <label className="speak-toggle">
          <input type="checkbox" checked={includeAudio} onChange={(event) => onIncludeAudioChange(event.target.checked)} />
          Read answers aloud
        </label>
      </div>
    </section>
  )
}
