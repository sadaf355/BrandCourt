import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useListHotkeys } from '../hotkeys'

function HotkeyHarness({ onRefresh }: { onRefresh?: () => void }) {
  useListHotkeys('[data-testid="queue-row"]', onRefresh)
  return (
    <div>
      <input aria-label="Filter items" />
      <textarea aria-label="Reviewer notes" />
      <select aria-label="Status filter">
        <option value="all">All</option>
      </select>
      <table>
        <tbody>
          <tr data-testid="queue-row" tabIndex={0}>
            <td>First row</td>
          </tr>
          <tr data-testid="queue-row" tabIndex={0}>
            <td>Second row</td>
          </tr>
          <tr data-testid="queue-row" tabIndex={0}>
            <td>Third row</td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}

describe('useListHotkeys', () => {
  const originalScrollIntoView = Element.prototype.scrollIntoView

  beforeEach(() => {
    Element.prototype.scrollIntoView = vi.fn()
  })

  afterEach(() => {
    Element.prototype.scrollIntoView = originalScrollIntoView
  })

  it('moves focus forward with J and backward with K across rows', () => {
    render(<HotkeyHarness />)
    const rows = screen.getAllByTestId('queue-row')

    fireEvent.keyDown(window, { key: 'j' })
    expect(document.activeElement).toBe(rows[0])

    fireEvent.keyDown(window, { key: 'j' })
    expect(document.activeElement).toBe(rows[1])

    fireEvent.keyDown(window, { key: 'j' })
    expect(document.activeElement).toBe(rows[2])

    // Does not advance past the last row
    fireEvent.keyDown(window, { key: 'j' })
    expect(document.activeElement).toBe(rows[2])

    fireEvent.keyDown(window, { key: 'k' })
    expect(document.activeElement).toBe(rows[1])

    fireEvent.keyDown(window, { key: 'k' })
    expect(document.activeElement).toBe(rows[0])

    // Does not move before the first row
    fireEvent.keyDown(window, { key: 'k' })
    expect(document.activeElement).toBe(rows[0])
  })

  it('ignores J, K, and R when typing inside input, textarea, or select elements', () => {
    const onRefresh = vi.fn()
    render(<HotkeyHarness onRefresh={onRefresh} />)

    const input = screen.getByLabelText('Filter items')
    const textarea = screen.getByLabelText('Reviewer notes')
    const select = screen.getByLabelText('Status filter')

    input.focus()
    fireEvent.keyDown(input, { key: 'j' })
    fireEvent.keyDown(input, { key: 'r' })
    expect(document.activeElement).toBe(input)

    textarea.focus()
    fireEvent.keyDown(textarea, { key: 'k' })
    expect(document.activeElement).toBe(textarea)

    select.focus()
    fireEvent.keyDown(select, { key: 'j' })
    expect(document.activeElement).toBe(select)

    expect(onRefresh).not.toHaveBeenCalled()
  })
})
