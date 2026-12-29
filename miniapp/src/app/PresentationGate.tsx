import { useCopy } from '../i18n/language'
import { LanguagePicker } from '../i18n/LanguageProvider'
import type { PropsWithChildren } from 'react'
import { LockKeyhole } from 'lucide-react'
import { useTelegram } from '../integrations/telegram/TelegramProvider'
import { useAuth } from '../features/auth/context'
import { LoadingState } from '../components/ui/States'
import { Button } from '../components/ui/Button'

/** UI navigation guard; every backend resource independently authorizes access. */
export function PresentationGate({ children }: PropsWithChildren) {
  const copy = useCopy()

  const { source, isInitializing } = useTelegram()
  const auth = useAuth()
  const needsLaunch = source === 'telegram' && auth.status === 'unauthenticated'
  const canClose = needsLaunch && typeof window.Telegram?.WebApp?.close === 'function'
  if (isInitializing || (auth.status === 'loading' && source !== 'mock')) {
    return (
      <main className="entry-gate">
        <LoadingState label={copy('Checking your session…')} />
      </main>
    )
  }
  if (import.meta.env.DEV && !import.meta.env.PROD && source === 'mock') return children
  if (auth.status === 'authenticated' && auth.session) return children

  return (
    <main className="entry-gate">
      <div className="entry-card">
        <div className="entry-brand">
          <img src="/studio/mark.svg" width="32" alt="" />
          <span>3DPS</span>
          <LanguagePicker />
        </div>
        <img src="/studio/studio.webp" alt="" className="entry-art" />
        <h1>
          {auth.status === 'error'
            ? copy('Unable to sign in')
            : source === 'telegram'
              ? copy('Sign-in required')
              : copy('Open in Telegram')}
        </h1>
        <p>
          {needsLaunch
            ? copy(
                auth.error ??
                  'Your session ended. Close this Mini App, send /start to the bot and tap the button in its reply.',
              )
            : auth.error
              ? copy(auth.error)
              : copy(
                  '3DPS brings your printing and design projects together inside Telegram. Open this Mini App from the official bot to sign in securely.',
                )}
        </p>
        {auth.status === 'error' && (
          <Button variant="secondary" onClick={auth.refreshSession}>
            {copy('Check connection again')}
          </Button>
        )}
        {canClose && (
          <Button onClick={() => window.Telegram?.WebApp?.close?.()}>{copy('Close Mini App')}</Button>
        )}
        {needsLaunch && (
          <Button variant={canClose ? 'ghost' : 'secondary'} onClick={auth.refreshSession}>
            {copy('Check sign-in again')}
          </Button>
        )}
        <div className="entry-note">
          <LockKeyhole aria-hidden="true" size={18} />
          <span>{copy('No orders or payments are available in this preview.')}</span>
        </div>
        {import.meta.env.DEV && !import.meta.env.PROD && (
          <p className="entry-dev-hint">
            Developing locally? Explicitly set VITE_TELEGRAM_MOCK=true and restart Vite to preview the two
            workspaces.
          </p>
        )}
      </div>
    </main>
  )
}
