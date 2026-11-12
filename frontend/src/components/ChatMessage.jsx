import { useEffect, useRef, useState } from 'react'
import AgentTrace from './AgentTrace.jsx'
import Citations from './Citations.jsx'
import LanguageChoice from './LanguageChoice.jsx'
import { t } from '../i18n.js'
import { answerCallout, isDebugMode, LANGUAGE_NAMES } from '../utils.js'

// Model text is always rendered as plain text (never as HTML).
// Line breaks are kept by `white-space: pre-wrap` on .message-text.

// "How this answer was found" is for developers: `npm run dev` or ?debug=1.
const SHOW_TRACE = isDebugMode(import.meta.env?.DEV, globalThis.location?.search)

function AssistantBody({ message, isLatest, busy, onChooseLanguage, onSearchAll }) {
  const lang = message.language

  if (message.needs_language_selection) {
    return (
      <LanguageChoice
        prompt={message.answer}
        chosen={message.chosenLanguage}
        onChoose={(code) => onChooseLanguage(message, code)}
        disabled={busy}
        autoFocus={isLatest && !message.chosenLanguage}
      />
    )
  }

  if (message.needs_clarification) {
    return (
      <div className="clarification">
        <p className="eyebrow">A quick question first</p>
        <p className="message-text">{message.clarifying_question || message.answer}</p>
        <p className="hint">Type your reply in the box below, or press Esc to ask something else.</p>
      </div>
    )
  }

  const callout = answerCallout(message)
  return (
    <>
      {message.warning && (
        <div className="callout callout-warning">
          <p className="callout-title">{t(lang, 'needsChecking')}</p>
          <p>{message.warning}</p>
        </div>
      )}
      {message.no_results ? (
        <div className="callout callout-neutral">
          <p className="callout-title">{t(lang, callout)}</p>
          <p className="message-text">{message.answer}</p>
          {message.scopedName && (
            <div className="scope-hint">
              <p>{t(lang, 'onlySearched', { name: message.scopedName })}</p>
              <button type="button" className="secondary-button" onClick={() => onSearchAll(message)} disabled={busy}>
                {t(lang, 'searchAll')}
              </button>
            </div>
          )}
        </div>
      ) : (
        <p className="message-text">{message.answer}</p>
      )}
      <Citations citations={message.citations} language={lang} />
      {SHOW_TRACE && <AgentTrace trace={message.agent_trace} timings={message.timings_ms} />}
      {message.disclaimer && (
        <p className="disclaimer"><strong>{t(lang, 'disclaimer')}:</strong> {message.disclaimer}</p>
      )}
    </>
  )
}

function CopyButton({ text, language }) {
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (!copied) return undefined
    const timer = setTimeout(() => setCopied(false), 2000)
    return () => clearTimeout(timer)
  }, [copied])

  if (!navigator.clipboard?.writeText) return null
  return (
    <button
      type="button"
      className="ghost-button"
      onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true), () => {})}
    >
      {copied ? t(language, 'copied') : t(language, 'copy')}
    </button>
  )
}

function AnswerAudio({ message }) {
  const audioRef = useRef(null)
  // Play once when audio arrives for a voice question or after "Listen".
  // Browsers may block autoplay; the player controls are still there.
  useEffect(() => {
    if (message.autoPlay) audioRef.current?.play()?.catch(() => {})
  }, [message.audioUrl, message.autoPlay])

  return (
    <audio ref={audioRef} id={`audio-${message.id}`} controls src={message.audioUrl}>
      Audio playback is not supported in this browser.
    </audio>
  )
}

export default function ChatMessage({ message, isLatest, busy, onChooseLanguage, onPlay, onSearchAll }) {
  if (message.role === 'note') {
    return <p className="chat-note">{message.text}</p>
  }

  if (message.role === 'user') {
    return (
      <article className="message user" aria-label="You said">
        <div className="bubble">
          <p className="message-text">{message.text}</p>
          {message.understood && <p className="understood">We heard: “{message.understood}”</p>}
        </div>
      </article>
    )
  }

  const lang = message.language
  const isAnswer = !message.needs_language_selection && !message.needs_clarification && Boolean(message.answer)
  return (
    <article className="message assistant" aria-label="FinDecode replied">
      <div className="avatar" aria-hidden="true">F</div>
      <div className="bubble" lang={lang || undefined}>
        <div className="message-tools">
          {lang && <span className="language-tag">{LANGUAGE_NAMES[lang] || lang}</span>}
          {isAnswer && <CopyButton text={message.answer} language={lang} />}
          {isAnswer && (
            <button type="button" className="ghost-button" onClick={() => onPlay(message)} disabled={message.speechLoading}>
              {message.speechLoading ? t(lang, 'preparingAudio') : t(lang, 'listen')}
            </button>
          )}
        </div>
        <AssistantBody message={message} isLatest={isLatest} busy={busy} onChooseLanguage={onChooseLanguage} onSearchAll={onSearchAll} />
        {message.audioUrl && <AnswerAudio message={message} />}
      </div>
    </article>
  )
}
