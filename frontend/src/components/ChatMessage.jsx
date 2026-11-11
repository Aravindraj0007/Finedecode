import AgentTrace from './AgentTrace.jsx'
import Citations from './Citations.jsx'
import LanguageChoice from './LanguageChoice.jsx'
import { LANGUAGE_NAMES } from '../utils.js'

// Model text is always rendered as plain text (never as HTML).
// Line breaks are kept by `white-space: pre-wrap` on .message-text.

function AssistantBody({ message, onChooseLanguage, busy }) {
  if (message.needs_language_selection) {
    return <LanguageChoice prompt={message.answer} onChoose={(code) => onChooseLanguage(message, code)} disabled={busy} />
  }

  if (message.needs_clarification) {
    return (
      <div className="clarification">
        <p className="eyebrow">A quick question first</p>
        <p className="message-text">{message.clarifying_question || message.answer}</p>
        <p className="hint">Type your reply in the box below.</p>
      </div>
    )
  }

  return (
    <>
      {message.warning && (
        <div className="callout callout-warning">
          <p className="callout-title">Please double-check this answer</p>
          <p>{message.warning}</p>
        </div>
      )}
      {message.no_results ? (
        <div className="callout callout-neutral">
          <p className="callout-title">Not found in the documents</p>
          <p className="message-text">{message.answer}</p>
        </div>
      ) : (
        <p className="message-text">{message.answer}</p>
      )}
      <Citations citations={message.citations} />
      <AgentTrace trace={message.agent_trace} timings={message.timings_ms} />
      {message.disclaimer && <p className="disclaimer">{message.disclaimer}</p>}
    </>
  )
}

export default function ChatMessage({ message, onChooseLanguage, onPlay, busy }) {
  if (message.role === 'note') {
    return <p className="chat-note">{message.text}</p>
  }

  if (message.role === 'user') {
    return (
      <article className="message user" aria-label="You said">
        <div className="bubble"><p className="message-text">{message.text}</p></div>
      </article>
    )
  }

  const canPlay = !message.needs_language_selection && !message.needs_clarification
  return (
    <article className="message assistant" aria-label="FinDecode replied">
      <div className="avatar" aria-hidden="true">F</div>
      <div className="bubble">
        <div className="message-tools">
          {message.language && <span className="language-tag">{LANGUAGE_NAMES[message.language] || message.language}</span>}
          {canPlay && (
            <button type="button" className="ghost-button" onClick={() => onPlay(message)} disabled={message.speechLoading}>
              {message.speechLoading ? 'Preparing audio…' : 'Listen'}
            </button>
          )}
        </div>
        <AssistantBody message={message} onChooseLanguage={onChooseLanguage} busy={busy} />
        {message.audioUrl && (
          <audio id={`audio-${message.id}`} controls src={message.audioUrl}>Audio playback is not supported in this browser.</audio>
        )}
      </div>
    </article>
  )
}
