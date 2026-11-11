import { useEffect, useState } from 'react'
import { getCompareBanks, getCompareCategories, runComparison } from '../services/api.js'

const label = (value) => value.replaceAll('_', ' ')

/** "@compare" form. Uses a synthetic demo dataset, never official bank data. */
export default function ComparePanel({ onComplete, onClose }) {
  const [categories, setCategories] = useState([])
  const [banks, setBanks] = useState([])
  const [category, setCategory] = useState('')
  const [primaryBank, setPrimaryBank] = useState('')
  const [compareBanks, setCompareBanks] = useState([])
  const [error, setError] = useState('')
  const [isLoading, setIsLoading] = useState(false)

  useEffect(() => {
    Promise.all([getCompareCategories(), getCompareBanks()])
      .then(([loadedCategories, loadedBanks]) => {
        setCategories(loadedCategories)
        setBanks(loadedBanks)
      })
      .catch((loadError) => setError(loadError.message || 'Comparison options could not be loaded.'))
  }, [])

  function toggleBank(id) {
    if (id === primaryBank) return
    setCompareBanks((current) => (current.includes(id) ? current.filter((bank) => bank !== id) : [...current, id]))
  }

  function choosePrimary(id) {
    setPrimaryBank(id)
    setCompareBanks((current) => current.filter((bank) => bank !== id))
  }

  async function submit(event) {
    event.preventDefault()
    setError('')
    setIsLoading(true)
    try {
      const result = await runComparison({ category, primaryBank, compareBanks })
      onComplete(result, `@compare ${label(category)}: ${primaryBank} vs ${compareBanks.join(', ')}`)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <section className="compare-panel" aria-labelledby="compare-title">
      <div className="compare-head">
        <div>
          <h2 id="compare-title">Compare banks</h2>
          <p className="synthetic-label">Synthetic demo data — not official bank offers</p>
        </div>
        <button type="button" className="ghost-button" onClick={onClose}>Close</button>
      </div>
      <form onSubmit={submit}>
        <div className="compare-fields">
          <label>
            Product
            <select value={category} onChange={(event) => setCategory(event.target.value)}>
              <option value="">Choose a product</option>
              {categories.map((item) => <option key={item} value={item}>{label(item)}</option>)}
            </select>
          </label>
          <label>
            Your bank
            <select value={primaryBank} onChange={(event) => choosePrimary(event.target.value)}>
              <option value="">Choose a bank</option>
              {banks.map((bank) => <option key={bank.bank_id} value={bank.bank_id}>{bank.bank_name}</option>)}
            </select>
          </label>
        </div>
        <fieldset className="compare-checks">
          <legend>Compare with</legend>
          {banks.map((bank) => (
            <label key={bank.bank_id}>
              <input
                type="checkbox"
                checked={compareBanks.includes(bank.bank_id)}
                disabled={bank.bank_id === primaryBank}
                onChange={() => toggleBank(bank.bank_id)}
              />
              {bank.bank_name}
            </label>
          ))}
        </fieldset>
        <button className="primary-button" disabled={isLoading || !category || !primaryBank || !compareBanks.length}>
          {isLoading ? 'Comparing…' : 'Compare'}
        </button>
      </form>
      {error && <p className="error-banner" role="alert">{error}</p>}
    </section>
  )
}
