import { createContext, useContext } from 'react'
import { burmese } from './my'

export type Language = 'my' | 'en'
export const preference = '3dps.language'
export const LanguageContext = createContext<{ language: Language; change: (value: Language) => void }>({
  language: 'en',
  change: () => {},
})

export function translate(label: string) {
  return Object.prototype.hasOwnProperty.call(burmese, label) ? (burmese[label] ?? label) : label
}

const english = (label: string) => label
export function useCopy() {
  return useContext(LanguageContext).language === 'my' ? translate : english
}
