import { bankTone } from '../utils.js'

/** Supporting clauses: bank badge, document name, page number and the quoted clause. */
export default function Citations({ citations }) {
  if (!citations?.length) return null
  return (
    <section className="citations" aria-label="Sources">
      <h3 className="section-label">Sources ({citations.length})</h3>
      <ul className="citation-list">
        {citations.map((citation, index) => (
          <li className="citation-card" key={`${citation.document_name}-${citation.page}-${index}`}>
            <div className="citation-meta">
              <span className={`bank-badge tone-${bankTone(citation.bank || citation.institution)}`}>
                {citation.bank || citation.institution || 'Source'}
              </span>
              <span className="citation-doc">{citation.document_name}</span>
              {citation.page != null && <span className="citation-page">Page {citation.page}</span>}
            </div>
            {citation.clause_text && <blockquote className="citation-quote">{citation.clause_text}</blockquote>}
          </li>
        ))}
      </ul>
    </section>
  )
}
