import { useEffect, useRef } from 'react'
import { LANGUAGE_NAMES } from '../utils.js'

/**
 * Shown when the backend could not tell which language a question was in.
 * After a choice the buttons stay visible (the chosen one marked) but are disabled.
 */
export default function LanguageChoice({ prompt, onChoose, chosen, disabled, autoFocus }) {
  const firstButtonRef = useRef(null)

  useEffect(() => {
    if (autoFocus) firstButtonRef.current?.focus()
  }, [autoFocus])

  return (
    <div className="language-choice">
      <p className="message-text">{prompt}</p>
      <div className="language-options" role="group" aria-label="Choose your language">
        {Object.entries(LANGUAGE_NAMES).map(([code, name], index) => (
          <button
            type="button"
            key={code}
            ref={index === 0 ? firstButtonRef : undefined}
            lang={code}
            className={chosen === code ? 'is-chosen' : ''}
            aria-pressed={chosen === code}
            onClick={() => onChoose(code)}
            disabled={disabled || Boolean(chosen)}
          >
            {name}
          </button>
        ))}
      </div>
    </div>
  )
}
