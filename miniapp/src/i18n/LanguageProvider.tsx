import { useState, useLayoutEffect, useContext, type PropsWithChildren } from 'react'
import { Globe2, ChevronDown } from 'lucide-react'
import { LanguageContext, preference, type Language } from './language'

function initialLanguage(): Language {
  try {
    return localStorage.getItem(preference) === 'en' ? 'en' : 'my'
  } catch {
    return 'my'
  }
}
export function LanguageProvider({ children }: PropsWithChildren) {
  const [language, setLanguage] = useState(initialLanguage)
  useLayoutEffect(() => {
    document.documentElement.lang = language
  }, [language])
  function change(value: Language) {
    setLanguage(value)
    try {
      localStorage.setItem(preference, value)
    } catch {
      /* Restricted WebViews can still switch for this session. */
    }
  }
  return <LanguageContext.Provider value={{ language, change }}>{children}</LanguageContext.Provider>
}

export function LanguagePicker() {
  const { language, change } = useContext(LanguageContext)
  return (
    <label className="language-picker">
      <Globe2 size={17} aria-hidden />
      <span aria-hidden>{language === 'my' ? 'မြန်မာ' : 'English'}</span>
      <ChevronDown size={14} aria-hidden />
      <select
        aria-label="ဘာသာစကား / Language"
        value={language}
        onChange={(e) => change(e.target.value === 'en' ? 'en' : 'my')}
      >
        <option lang="my" value="my">
          မြန်မာ
        </option>
        <option lang="en" value="en">
          English
        </option>
      </select>
    </label>
  )
}
