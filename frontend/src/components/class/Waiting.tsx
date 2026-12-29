import { useEffect, useState } from 'react'
import { Glass } from '../Glass'

/** The waiting page for AI work. It shows time spent, because the finish can't be predicted. */
export function Waiting({ label, since }: { label: string; since?: number }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(t)
  }, [])
  const s = since ? Math.max(0, Math.floor((now - since) / 1000)) : null
  return (
    <div className="waiting" data-ground="red">
      <Glass seed={3.4} dim={0.75} />
      <div>
        <p className="waiting-l" role="status">{label}</p>
        <p>
          Usually 15 to 100 seconds. {s !== null && <span className="num" aria-hidden="true">{Math.floor(s / 60)}:{String(s % 60).padStart(2, '0')} so far.</span>}
        </p>
      </div>
      <i className="waiting-bar" aria-hidden="true" />
    </div>
  )
}
