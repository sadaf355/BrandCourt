import { useEffect, useState } from 'react'
import { Loader2, Info } from 'lucide-react'
import { getApiBase } from '../../lib/api'

const FIRST_NOTICE_AFTER_MS = 3500
const RETRY_EVERY_MS = 4000
const GIVE_UP_AFTER_MS = 150000

/**
 * Free hosting puts the API to sleep when idle and the first request can take about a minute.
 * This pings /health and, if the server is slow to answer, tells people why they are waiting.
 */
export function BackendWakeNotice() {
  const [waking, setWaking] = useState(false)

  useEffect(() => {
    let alive = true
    const started = Date.now()
    const noticeTimer = window.setTimeout(() => {
      if (alive) setWaking(true)
    }, FIRST_NOTICE_AFTER_MS)

    async function ping() {
      const controller = new AbortController()
      const abortTimer = window.setTimeout(() => controller.abort(), 8000)
      try {
        const response = await fetch(`${getApiBase()}/health`, { signal: controller.signal, cache: 'no-store' })
        if (response.ok) return true
      } catch {
        // Still waking up or offline
      } finally {
        window.clearTimeout(abortTimer)
      }
      return false
    }

    async function loop() {
      while (alive && Date.now() - started < GIVE_UP_AFTER_MS) {
        if (await ping()) {
          window.clearTimeout(noticeTimer)
          if (alive) setWaking(false)
          return
        }
        await new Promise((resolve) => window.setTimeout(resolve, RETRY_EVERY_MS))
      }
    }
    void loop()

    return () => {
      alive = false
      window.clearTimeout(noticeTimer)
    }
  }, [])

  if (!waking) return null
  return (
    <div className="status-pill status-pill--top" role="status" aria-live="polite">
      <Loader2 size={16} className="status-pill__spin" aria-hidden="true" />
      <span>The demo server is waking up (free hosting). This can take up to a minute.</span>
    </div>
  )
}

/** Visitors to the shared demo sign in as an admin, so say what that means. */
export function DemoBanner({ email }: { email: string }) {
  if (!email.toLowerCase().endsWith('@glowserum.com')) return null
  return (
    <div className="status-pill status-pill--bottom" role="note">
      <Info size={16} aria-hidden="true" />
      <span>Shared demo workspace. It resets automatically. Please do not enter real data.</span>
    </div>
  )
}
