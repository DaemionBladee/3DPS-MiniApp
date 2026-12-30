import { useEffect, useSyncExternalStore } from 'react'
import type { TelegramWebApp } from './types'

const mobileWidth = '(max-width: 880px)'

function observeWidth(update: () => void) {
  const media = window.matchMedia?.(mobileWidth)
  media?.addEventListener?.('change', update)
  return () => media?.removeEventListener?.('change', update)
}

function isNarrow() {
  return window.matchMedia?.(mobileWidth).matches ?? false
}

// Keep the focused control above the keyboard even when Telegram's stable
// viewport height doesn't change until the keyboard animation finishes.
function followKeyboard(root: HTMLElement) {
  const viewport = window.visualViewport
  let frame = 0
  function update() {
    cancelAnimationFrame(frame)
    frame = requestAnimationFrame(() => {
      const field = document.activeElement
      const editing =
        field instanceof HTMLElement &&
        field.matches('textarea, input:not([type="checkbox"], [type="radio"], [type="file"])')
      const height = viewport?.height ?? window.innerHeight
      const stable = window.Telegram?.WebApp?.viewportStableHeight ?? window.innerHeight
      const open =
        !!editing && (viewport?.scale ?? 1) === 1 && Math.max(stable, window.innerHeight) - height > 96
      root.toggleAttribute('data-keyboard', open)
      if (open) {
        root.style.setProperty('--keyboard-height', Math.floor(height) + 'px')
        field.scrollIntoView({ block: 'nearest', inline: 'nearest' })
      } else root.style.removeProperty('--keyboard-height')
    })
  }
  viewport?.addEventListener('resize', update)
  window.addEventListener('resize', update)
  document.addEventListener('focusin', update)
  document.addEventListener('focusout', update)
  return () => {
    cancelAnimationFrame(frame)
    viewport?.removeEventListener('resize', update)
    window.removeEventListener('resize', update)
    document.removeEventListener('focusin', update)
    document.removeEventListener('focusout', update)
    root.removeAttribute('data-keyboard')
    root.style.removeProperty('--keyboard-height')
  }
}

export function useMobilePresentation(app?: TelegramWebApp) {
  const narrow = useSyncExternalStore(observeWidth, isNarrow)
  const mobile = narrow && ['android', 'android_x', 'ios'].includes(app?.platform ?? '')
  useEffect(() => {
    if (!mobile || !app) return
    const root = document.documentElement
    root.setAttribute('data-telegram-mobile', '')
    const stop = followKeyboard(root)
    function feedback(event: MouseEvent) {
      if (!(event.target instanceof Element)) return
      const selection = event.target.closest(
        '.primary-nav a:not([aria-current]), .print-steps button:enabled:not([aria-current]), .choice-list button:enabled[aria-pressed="false"], .quantity-stepper button:enabled, .q-tabs button[aria-pressed="false"]',
      )
      if (!selection || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
      try {
        app?.HapticFeedback?.selectionChanged()
      } catch {
        // Some older Telegram bridges expose the method without supporting it.
      }
    }
    document.addEventListener('click', feedback, true)
    return () => {
      document.removeEventListener('click', feedback, true)
      stop()
      root.removeAttribute('data-telegram-mobile')
    }
  }, [app, mobile])
  return mobile
}
