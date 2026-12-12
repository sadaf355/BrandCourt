import { useEffect } from 'react'

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  const tag = target.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable
}

/**
 * J and K move focus between list rows, R refreshes. Ignored while typing and with modifier keys.
 * Rows are found with a selector so existing tables need no changes.
 */
export function useListHotkeys(rowSelector: string, onRefresh?: () => void): void {
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey || isTypingTarget(event.target)) return
      const key = event.key.toLowerCase()
      if (key === 'r' && onRefresh) {
        event.preventDefault()
        onRefresh()
        return
      }
      if (key !== 'j' && key !== 'k') return
      const rows = Array.from(document.querySelectorAll<HTMLElement>(rowSelector))
      if (rows.length === 0) return
      event.preventDefault()
      const current = rows.findIndex((row) => row === document.activeElement || row.contains(document.activeElement))
      const next = key === 'j' ? Math.min(rows.length - 1, current + 1) : Math.max(0, current <= 0 ? 0 : current - 1)
      rows[next].focus()
      rows[next].scrollIntoView({ block: 'nearest' })
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [rowSelector, onRefresh])
}
