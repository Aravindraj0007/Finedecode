const EXAMPLES = [
  { text: 'SBI ATM charges after the free limit', lang: 'en' },
  { text: 'HDFC minimum balance for a savings account in a metro city', lang: 'en' },
  { text: 'RBI rule: customer liability for unauthorised transactions', lang: 'en' },
  { text: 'SBI में न्यूनतम बैलेंस न रखने पर कितना शुल्क लगता है?', lang: 'hi' },
  { text: 'HDFC வங்கியில் ATM பணம் எடுக்க கட்டணம் எவ்வளவு?', lang: 'ta' },
]

const STEPS = [
  { title: 'Ask', text: 'Type or speak your question.' },
  { title: 'We search', text: 'Official bank and RBI documents are searched.' },
  { title: 'You verify', text: 'Get an answer with the exact page cited.' },
]

/** First-run empty state: what FinDecode does, example questions, how it works. */
export default function WelcomePanel({ onAsk, onOpenCompare, disabled }) {
  return (
    <section className="welcome" aria-labelledby="welcome-title">
      <h2 id="welcome-title">Clear answers about your bank's rules</h2>
      <p className="welcome-lead">
        FinDecode answers questions about charges, limits and rules using official bank and RBI documents,
        and shows the exact page each answer comes from.
      </p>

      <h3 className="section-label">Try asking</h3>
      <ul className="example-chips">
        {EXAMPLES.map((example) => (
          <li key={example.text}>
            <button type="button" className="example-chip" lang={example.lang} onClick={() => onAsk(example.text)} disabled={disabled}>
              {example.text}
            </button>
          </li>
        ))}
      </ul>

      <h3 className="section-label">How it works</h3>
      <ol className="how-steps">
        {STEPS.map((step, index) => (
          <li key={step.title}>
            <span className="step-number" aria-hidden="true">{index + 1}</span>
            <span><strong>{step.title}</strong> {step.text}</span>
          </li>
        ))}
      </ol>

      <p className="welcome-footnote">
        Works in English, <span lang="hi">हिन्दी</span> and <span lang="ta">தமிழ்</span> — type or use the microphone.
        Attach your own bank PDF to ask about it, or{' '}
        <button type="button" className="link-button" onClick={onOpenCompare}>compare banks (demo data)</button>.
      </p>
    </section>
  )
}
