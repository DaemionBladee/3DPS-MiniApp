import { LanguageProvider } from './i18n/LanguageProvider'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter } from 'react-router-dom'
import { App } from './app/App'
import { createQueryClient } from './app/query-client'
import { getRawTelegramInitData } from './integrations/telegram/init-data'
import { TelegramProvider } from './integrations/telegram/TelegramProvider'
import { AuthProvider } from './features/auth/AuthProvider'
import './styles.css'
import './studio.css'
import './tabs.css'
import './mobile.css'

const root = document.getElementById('root')
if (!root) throw new Error('Missing application root')

function mount(container: HTMLElement) {
  createRoot(container).render(
    <StrictMode>
      <QueryClientProvider client={createQueryClient()}>
        <TelegramProvider>
          <AuthProvider>
            <BrowserRouter>
              <LanguageProvider>
                <App />
              </LanguageProvider>
            </BrowserRouter>
          </AuthProvider>
        </TelegramProvider>
      </QueryClientProvider>
    </StrictMode>,
  )
}

// Paint local HTML first, but never restore a cookie while the SDK might
// still supply a different Telegram account's launch data.
const sdk = document.createElement('script')
sdk.src = 'https://telegram.org/js/telegram-web-app.js?62'
// Android can cover the local loading screen until the SDK calls ready().
// Reveal only the already-rendered HTML while waiting. This event carries
// no launch data and never starts React or restores a server session.
function revealStartup() {
  if (!document.getElementById('startup-progress')) return
  try {
    window.TelegramWebviewProxy?.postEvent('web_app_ready', '{}')
  } catch {
    // A WebView can detach the native bridge when it is being closed.
  }
}
const revealTimer = window.setTimeout(revealStartup, 2500)
function showStartupError(reason: 'telegram-unavailable' | 'launch-unavailable') {
  window.clearTimeout(revealTimer)
  revealStartup()
  document.getElementById('startup-progress')?.remove()
  document.getElementById('startup-help')?.remove()
  for (const id of ['telegram-unavailable', 'launch-unavailable']) {
    document.getElementById(id)?.toggleAttribute('hidden', id !== reason)
  }
  document.getElementById('startup-actions')?.removeAttribute('hidden')
}
const deadline = window.setTimeout(() => showStartupError('telegram-unavailable'), 10000)
document.getElementById('startup-reload')?.addEventListener('click', () => window.location.reload())
sdk.onerror = () => {
  window.clearTimeout(deadline)
  showStartupError('telegram-unavailable')
}
sdk.onload = () => {
  window.clearTimeout(revealTimer)
  window.clearTimeout(deadline)
  // A native WebView can finish loading the script before the launch is
  // available. Never mount as a plain browser and restore a different
  // account's cookie while waiting for Telegram to identify this launch.
  if (window.TelegramWebviewProxy && !getRawTelegramInitData()) {
    revealStartup()
    const expires = performance.now() + 5000
    const waitForLaunch = () => {
      if (getRawTelegramInitData()) mount(root)
      else if (performance.now() >= expires) showStartupError('launch-unavailable')
      else window.setTimeout(waitForLaunch, 100)
    }
    waitForLaunch()
    return
  }
  mount(root)
}
document.head.appendChild(sdk)
