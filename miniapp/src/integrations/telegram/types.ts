export type ColorScheme = 'light' | 'dark'

interface SafeAreaInset {
  top?: number
  bottom?: number
  left?: number
  right?: number
}

export type TelegramEvent = 'themeChanged' | 'viewportChanged' | 'safeAreaChanged' | 'contentSafeAreaChanged'

/** Unverified WebView data for presentation. */
export interface TelegramWebApp {
  initData: string
  platform?: string
  HapticFeedback?: { selectionChanged(): void }
  colorScheme: ColorScheme
  themeParams?: Record<string, string | undefined>
  safeAreaInset?: SafeAreaInset
  contentSafeAreaInset?: SafeAreaInset
  viewportStableHeight?: number
  ready(): void
  close?(): void
  expand(): void
  onEvent(event: TelegramEvent, listener: () => void): void
  offEvent(event: TelegramEvent, listener: () => void): void
  BackButton?: {
    show(): void
    hide(): void
    onClick(listener: () => void): void
    offClick(listener: () => void): void
  }
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp }
    TelegramWebviewProxy?: { postEvent(event: 'web_app_ready', data: '{}'): void }
  }
}
