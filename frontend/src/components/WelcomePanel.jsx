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

/** First-run empty state: what FinDecode does and doesn't do, example questions, how it works. */
export default function WelcomePanel({ onAsk, disabled }) {
  return (
    <section className="welcome" aria-labelledby="welcome-title">
      <h2 id="welcome-title">Clear answers about your bank's rules</h2>
      <p className="welcome-lead">
        Ask about bank charges, minimum balance, ATM limits, loans, cards and RBI rules. I answer only from
        official bank and RBI documents, and show the page so you can check.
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

      <div className="welcome-limits">
        <p>
          <strong>What I can't do:</strong> I can't see your account, I don't give financial advice, and charges
          change often — always confirm with your bank before acting.
        </p>
        <p>
          <strong>Documents from:</strong> SBI, HDFC, ICICI, Axis, Kotak, Union Bank, Indian Bank, Canara Bank,
          Bank of Baroda and RBI. Coverage within each bank is partial.
        </p>
      </div>

      <p className="welcome-footnote">
        Works in English, <span lang="hi">हिन्दी</span> and <span lang="ta">தமிழ்</span> — type or use the microphone.
        You can also attach a PDF from your bank (for example your loan agreement) and ask about it.
      </p>
    </section>
  )
}
