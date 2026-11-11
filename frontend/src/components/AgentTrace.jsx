import { formatDuration } from '../utils.js'

/** Collapsible "How this answer was found": agent steps and per-stage timings. */
export default function AgentTrace({ trace, timings }) {
  const steps = Array.isArray(trace) ? trace : []
  const stages = timings ? Object.entries(timings) : []
  if (!steps.length && !stages.length) return null

  return (
    <details className="agent-trace">
      <summary>How this answer was found</summary>
      {steps.length > 0 && (
        <ol className="trace-steps">
          {steps.map((step, index) => (
            <li key={`${step.node}-${index}`}>
              <span className="trace-node">{step.node}</span>
              {step.decision && <span className="trace-decision">{step.decision}</span>}
              {step.duration_ms != null && <span className="trace-time">{formatDuration(step.duration_ms)}</span>}
            </li>
          ))}
        </ol>
      )}
      {stages.length > 0 && (
        <dl className="trace-timings">
          {stages.map(([stage, ms]) => (
            <div key={stage}>
              <dt>{stage}</dt>
              <dd>{formatDuration(ms)}</dd>
            </div>
          ))}
        </dl>
      )}
    </details>
  )
}
