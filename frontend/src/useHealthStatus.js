import { useEffect, useState } from 'react'
import { getHealth } from './services/api.js'

const POLL_INTERVAL_MS = 60_000

/**
 * Polls GET /api/health every 60 s and returns 'checking' | 'healthy' | 'degraded' | 'offline'.
 * Skips polling while the tab is hidden and checks again as soon as it is visible.
 */
export function useHealthStatus() {
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    let active = true
    async function check() {
      if (document.hidden) return
      try {
        const data = await getHealth()
        if (active) setStatus(data?.status === 'healthy' ? 'healthy' : 'degraded')
      } catch {
        if (active) setStatus('offline')
      }
    }
    function onVisibilityChange() {
      if (!document.hidden) check()
    }
    check()
    const timer = setInterval(check, POLL_INTERVAL_MS)
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      active = false
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [])

  return status
}
