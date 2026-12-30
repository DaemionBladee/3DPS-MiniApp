import { createContext, useContext } from 'react'
import type { ColorScheme } from './types'

export interface TelegramContextValue {
  mobile: boolean
  source: 'browser' | 'telegram' | 'mock'
  colorScheme: ColorScheme
  isInitializing: boolean
  toggleMockTheme: () => void
}

export const TelegramContext = createContext<TelegramContextValue | null>(null)

export function useTelegramMobile() {
  return useContext(TelegramContext)?.mobile ?? false
}
