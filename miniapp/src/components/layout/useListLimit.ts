import { useSyncExternalStore } from 'react'

function observePane(notify: () => void) {
  const pane = document.getElementById('main-content')
  if (!pane || typeof ResizeObserver === 'undefined') return () => {}
  const observer = new ResizeObserver(notify)
  observer.observe(pane)
  return () => observer.disconnect()
}

// Reserve space for filters and paging within the pane, excluding Telegram's
// safe areas and navigation. Keep the first record's offset on rotation.
const budgets = {
  orders: { narrow: [275, 146], wide: [310, 110] },
  quotes: { narrow: [310, 165], wide: [365, 115] },
  stock: { narrow: [395, 110], wide: [445, 115] },
} as const

export function useListLimit(list: keyof typeof budgets) {
  return useSyncExternalStore(observePane, () => {
    const pane = document.getElementById('main-content')
    if (!pane?.clientHeight) return 1
    const [toolbar, row] = budgets[list][pane.clientWidth <= 740 ? 'narrow' : 'wide']
    return Math.max(1, Math.min(12, Math.floor((pane.clientHeight - toolbar) / row)))
  })
}
