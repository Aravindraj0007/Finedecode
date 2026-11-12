import { isTranslated, t } from '../i18n.js'
import { bankTone, formatEffectiveDate } from '../utils.js'

/** Supporting clauses: who published it, document title, page, date and the exact quoted text. */
export default function Citations({ citations, language }) {
  const list = Array.isArray(citations) ? citations.filter((item) => item && typeof item === 'object') : []
  if (!list.length) return null
  const quoteLabel = isTranslated(language) ? `${t(language, 'exactText')} ${t(language, 'inEnglish')}` : t(language, 'exactText')

  return (
    <section className="citations" aria-label={t(language, 'sources')}>
      <h3 className="section-label">{t(language, 'sources')} ({list.length})</h3>
      <ul className="citation-list">
        {list.map((citation, index) => {
          const publisher = citation.bank || citation.institution || 'Source'
          const updated = formatEffectiveDate(citation.effective_date)
          const page = Number(citation.page)
          return (
            <li className="citation-card" key={`${citation.document_name}-${citation.page}-${index}`}>
              <div className="citation-meta">
                {citation.is_upload ? (
                  <span className="bank-badge badge-upload">{t(language, 'yourPdf')}</span>
                ) : (
                  <span className={`bank-badge tone-${bankTone(publisher)}`}>{publisher}</span>
                )}
                <span className="citation-doc">{citation.display_title || citation.document_name || 'Document'}</span>
              </div>
              {(page > 0 || updated) && (
                <p className="citation-facts">
                  {page > 0 && <span className="citation-page">{t(language, 'page', { n: page })}</span>}
                  {updated && <span className="citation-date">{t(language, 'updated', { date: updated })}</span>}
                </p>
              )}
              {citation.clause_text && (
                <>
                  <p className="quote-label">{quoteLabel}</p>
                  <blockquote className="citation-quote" lang="en">{citation.clause_text}</blockquote>
                </>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
