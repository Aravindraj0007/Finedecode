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

/** Small status pill; the polling lives in useHealthStatus(). */
export default function HealthBadge({ status }) {
  return (
    <span className={`health-badge health-${status}`} role="status" title={DETAILS[status]}>
      <span className="health-dot" aria-hidden="true" />
      {LABELS[status] || LABELS.checking}
    </span>
  )
}
