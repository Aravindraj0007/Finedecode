import { LANGUAGE_NAMES } from '../utils.js'

/** Shown when the backend could not tell which language a voice message was in. */
export default function LanguageChoice({ prompt, onChoose, disabled }) {
  return (
    <div className="language-choice">
      <p className="message-text">{prompt}</p>
      <div className="language-options" role="group" aria-label="Choose your language">
        {Object.entries(LANGUAGE_NAMES).map(([code, name]) => (
          <button type="button" key={code} lang={code} onClick={() => onChoose(code)} disabled={disabled}>
            {name}
          </button>
        ))}
      </div>
    </div>
  )
}
