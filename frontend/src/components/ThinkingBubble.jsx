import { useEffect, useState } from 'react'
import { waitingText } from '../utils.js'

/** "FinDecode is working" bubble: the text changes the longer we wait; Cancel stops waiting. */
export default function ThinkingBubble({ onCancel }) {
  const [elapsedMs, setElapsedMs] = useState(0)

  useEffect(() => {
    const startedAt = Date.now()
    const timer = setInterval(() => setElapsedMs(Date.now() - startedAt), 1000)
    return () => clearInterval(timer)
  }, [])

  return (
    <article className="message assistant" aria-label="FinDecode is working">
      <div className="avatar" aria-hidden="true">F</div>
      <div className="bubble thinking">
        <span className="typing-dots" aria-hidden="true"><span /><span /><span /></span>
        <p className="thinking-text">{waitingText(elapsedMs)}</p>
        <button type="button" className="ghost-button" onClick={onCancel}>Cancel</button>
      </div>
    </article>
  )
}
