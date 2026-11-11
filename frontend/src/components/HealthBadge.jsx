import { useEffect, useState } from 'react'
import { getHealth } from '../services/api.js'

const POLL_INTERVAL_MS = 60_000

const LABELS = {
  checking: 'Checking service…',
  healthy: 'Service online',
  degraded: 'Limited service',
  offline: 'Service offline',
}

const DETAILS = {
  checking: 'Checking whether the FinDecode service is available.',
  healthy: 'All components are working.',
  degraded: 'Some components are unavailable, so answers may fail or be slower.',
  offline: 'The FinDecode server cannot be reached right now.',
}

/** Polls GET /api/health every 60 seconds and shows a small status pill. */
export default function HealthBadge() {
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    let active = true
    async function check() {
      try {
        const data = await getHealth()
        if (active) setStatus(data?.status === 'healthy' ? 'healthy' : 'degraded')
      } catch {
        if (active) setStatus('offline')
      }
    }
    check()
    const timer = setInterval(check, POLL_INTERVAL_MS)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [])

  return (
    <span className={`health-badge health-${status}`} role="status" title={DETAILS[status]}>
      <span className="health-dot" aria-hidden="true" />
      {LABELS[status]}
    </span>
  )
}
