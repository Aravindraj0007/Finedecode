import { useEffect, useState } from 'react'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export default function ComparePanel({ onClose }) {
  const [categories, setCategories] = useState([])
  const [banks, setBanks] = useState([])
  const [category, setCategory] = useState('')
  const [primaryBank, setPrimaryBank] = useState('')
  const [compareBanks, setCompareBanks] = useState([])
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSubmitting, setIsSubmitting] = useState(false)

  useEffect(() => {
    Promise.all([
      fetch(`${API_BASE_URL}/api/compare/categories`).then((response) => response.json()),
      fetch(`${API_BASE_URL}/api/compare/banks`).then((response) => response.json()),
    ]).then(([loadedCategories, loadedBanks]) => {
      setCategories(loadedCategories)
      setBanks(loadedBanks)
    }).catch(() => setError('The comparison demo could not be loaded.')).finally(() => setIsLoading(false))
  }, [])

  function toggleBank(bankId) {
    if (bankId === primaryBank) return
    setCompareBanks((current) => current.includes(bankId) ? current.filter((bank) => bank !== bankId) : [...current, bankId])
  }

  async function submitComparison(event) {
    event.preventDefault()
    if (!category || !primaryBank || compareBanks.length === 0) return
    setIsSubmitting(true)
    setError('')
    try {
      const response = await fetch(`${API_BASE_URL}/api/compare`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ category, primary_bank: primaryBank, compare_banks: compareBanks }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Comparison failed.')
      setResult(data)
    } catch (requestError) {
      setError(requestError.message || 'Comparison failed.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return <section className="compare-panel" aria-label="Synthetic bank comparison">
    <div className="compare-heading"><div><span>Demo comparison</span><h2>Compare sample bank products</h2></div><button type="button" onClick={onClose} aria-label="Close comparison">×</button></div>
    <p className="synthetic-note">Demo comparison based on sample data. Values are synthetic—not official bank rates, offers, or financial advice.</p>
    {isLoading ? <p>Loading comparison options…</p> : <form onSubmit={submitComparison}>
      <div className="compare-fields"><label>Product category<select value={category} onChange={(event) => setCategory(event.target.value)}><option value="">Select category</option>{categories.map((item) => <option key={item} value={item}>{item.replaceAll('_', ' ')}</option>)}</select></label><label>Primary bank<select value={primaryBank} onChange={(event) => { setPrimaryBank(event.target.value); setCompareBanks((current) => current.filter((bank) => bank !== event.target.value)) }}><option value="">Select bank</option>{banks.map((bank) => <option key={bank.bank_id} value={bank.bank_id}>{bank.bank_name}</option>)}</select></label></div>
      <fieldset><legend>Compare against</legend><div className="bank-options">{banks.map((bank) => <label key={bank.bank_id} className={bank.bank_id === primaryBank ? 'bank-option disabled' : 'bank-option'}><input type="checkbox" checked={compareBanks.includes(bank.bank_id)} disabled={bank.bank_id === primaryBank} onChange={() => toggleBank(bank.bank_id)} />{bank.bank_name}</label>)}</div></fieldset>
      <button className="compare-submit" type="submit" disabled={!category || !primaryBank || compareBanks.length === 0 || isSubmitting}>{isSubmitting ? 'Comparing…' : 'Run demo comparison'}</button>
    </form>}
    {error && <p className="compare-error" role="alert">{error}</p>}
    {result && <section className="comparison-result"><h3>{result.summary}</h3><div className="comparison-table"><table><thead><tr><th>Parameter</th>{result.banks.map((bank) => <th key={bank}>{result.bank_names[bank] || bank}</th>)}</tr></thead><tbody>{result.comparison.map((row) => <tr key={row.parameter}><th>{row.parameter}</th>{result.banks.map((bank) => <td key={bank}>{row[bank]}</td>)}</tr>)}</tbody></table></div><p className="synthetic-note">{result.limitations?.[0]}</p></section>}
  </section>
}
