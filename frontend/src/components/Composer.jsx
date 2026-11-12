import { useEffect, useRef, useState } from 'react'
import UploadStatus from './UploadStatus.jsx'
import { recordingExtension } from '../utils.js'

const MAX_RECORDING_MS = 60_000 // long recordings are slow to transcribe

const ATTACH_HELP = "Attach a bank PDF (up to 20 MB). Scanned copies and photos can't be read yet."
const PLACEHOLDER = "Ask a full question, e.g. 'SBI ATM charges after free limit' — I don't remember earlier messages"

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
 * The message box: text, voice recording and PDF attach.
 * Enter sends, Shift+Enter adds a new line, Esc cancels a pending clarification.
 */
export default function Composer({
  inputRef,
  busy,
  offline,
  onSendText,
  onSendAudio,
  onPickPdf,
  uploadingName,
  scopedDocument,
  removingPdf,
  onRemovePdf,
  clarification,
  onCancelClarification,
  includeAudio,
  onIncludeAudioChange,
  onError,
}) {
  const [draft, setDraft] = useState('')
  const [audioFile, setAudioFile] = useState(null)
  const [isRecording, setIsRecording] = useState(false)
  const recorderRef = useRef(null)
  const streamRef = useRef(null)
  const chunksRef = useRef([])
  const startingRef = useRef(false) // blocks a second start while the permission prompt is open
  const stopTimerRef = useRef(null)
  const mountedRef = useRef(false)
  const fileInputRef = useRef(null)

  function stopStream() {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
  }

  // Release the microphone if the composer goes away mid-recording.
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      clearTimeout(stopTimerRef.current)
      if (recorderRef.current?.state === 'recording') recorderRef.current.stop()
      recorderRef.current = null
      stopStream()
    }
  }, [])

  // When FinDecode asks a clarifying question, put the cursor in the box.
  useEffect(() => {
    if (clarification) inputRef.current?.focus()
  }, [clarification, inputRef])

  const uploading = Boolean(uploadingName)
  const canSend = !busy && !uploading && !isRecording && (draft.trim().length > 0 || Boolean(audioFile))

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

  function cancelClarification() {
    onCancelClarification()
    inputRef.current?.focus()
  }

  function handleSectionKeyDown(event) {
    if (event.key === 'Escape' && clarification) {
      event.preventDefault()
      cancelClarification()
    }
  }

  async function startRecording() {
    if (startingRef.current || recorderRef.current) return
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      onError('Voice recording is not supported by this browser.')
      return
    }
    startingRef.current = true
    let stream = null
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!mountedRef.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      const recorder = new MediaRecorder(stream)
      streamRef.current = stream
      chunksRef.current = []
      recorder.ondataavailable = (event) => {
        if (event.data?.size) chunksRef.current.push(event.data)
      }
      recorder.onerror = () => {
        onError('Recording stopped because of a microphone problem. Please try again.')
        if (recorder.state === 'recording') recorder.stop()
        else stopStream()
      }
      recorder.onstop = () => {
        clearTimeout(stopTimerRef.current)
        stopStream()
        recorderRef.current = null
        if (!mountedRef.current) return
        setIsRecording(false)
        if (!chunksRef.current.length) {
          onError('Nothing was recorded. Please try again.')
          return
        }
        const type = recorder.mimeType || 'audio/webm'
        const name = `recording.${recordingExtension(type)}`
        setAudioFile(new File([new Blob(chunksRef.current, { type })], name, { type }))
        setDraft('')
      }
      recorderRef.current = recorder
      recorder.start()
      stopTimerRef.current = setTimeout(() => {
        if (recorder.state === 'recording') recorder.stop()
      }, MAX_RECORDING_MS)
      setIsRecording(true)
      onError('')
    } catch {
      stream?.getTracks().forEach((track) => track.stop())
      streamRef.current = null
      recorderRef.current = null
      onError('Microphone access was denied or is unavailable.')
    } finally {
      startingRef.current = false
    }
  }

  function toggleRecording() {
    if (isRecording) {
      if (recorderRef.current?.state === 'recording') recorderRef.current.stop()
      return
    }
    startRecording()
  }

  function pickFile(event) {
    const file = event.target.files?.[0]
    event.target.value = '' // allow choosing the same file again
    if (file) onPickPdf(file)
  }

  let placeholder = PLACEHOLDER
  if (clarification) placeholder = 'Type your answer…'
  if (audioFile) placeholder = 'Voice note ready — press Send'
  if (isRecording) placeholder = 'Recording… press Stop when done (up to 60 seconds)'

  return (
    <section className="composer" aria-label="Ask a question" onKeyDown={handleSectionKeyDown}>
      {offline && (
        <p className="offline-banner" role="alert">
          FinDecode is not reachable. Your questions won&apos;t be answered until it is back.
        </p>
      )}
      {clarification && (
        <div className="reply-banner">
          <span><strong>Replying to:</strong> {clarification.question}</span>
          <button type="button" className="text-button" onClick={cancelClarification}>
            Ask something else instead
          </button>
        </div>
      )}
      <form className="composer-box" onSubmit={submit}>
        <input ref={fileInputRef} type="file" accept="application/pdf,.pdf" hidden onChange={pickFile} />
        <button
          type="button"
          className="tool-button"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading || busy}
          title={ATTACH_HELP}
          aria-label={ATTACH_HELP}
        >
          <PaperclipIcon />
        </button>
        <button
          type="button"
          className={`tool-button ${isRecording ? 'is-recording' : ''}`}
          onClick={toggleRecording}
          disabled={busy}
          title={isRecording ? 'Stop recording' : 'Ask by voice in English, Hindi or Tamil (up to 60 seconds)'}
          aria-label={isRecording ? 'Stop recording' : 'Record a voice question'}
          aria-pressed={isRecording}
        >
          {isRecording ? <span className="stop-square" aria-hidden="true" /> : <MicIcon />}
        </button>
        <label htmlFor="question-input" className="visually-hidden">Your question</label>
        <textarea
          id="question-input"
          ref={inputRef}
          value={draft}
          onChange={(event) => {
            setDraft(event.target.value)
            if (event.target.value && audioFile) setAudioFile(null)
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          rows={1}
          enterKeyHint="send"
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
          removingPdf={removingPdf}
          onRemovePdf={onRemovePdf}
          audioFile={audioFile}
          onClearAudio={() => setAudioFile(null)}
        />
        <p id="composer-hint" className="composer-hint">Enter to send · Shift+Enter for a new line</p>
        <label className="speak-toggle">
          <input type="checkbox" checked={includeAudio} onChange={(event) => onIncludeAudioChange(event.target.checked)} />
          Read answers aloud
        </label>
      </div>
    </section>
  )
}
