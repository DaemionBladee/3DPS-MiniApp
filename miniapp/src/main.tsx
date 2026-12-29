import { LanguageProvider } from './i18n/LanguageProvider'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter } from 'react-router-dom'
import { App } from './app/App'
import { createQueryClient } from './app/query-client'
import { TelegramProvider } from './integrations/telegram/TelegramProvider'
import { AuthProvider } from './features/auth/AuthProvider'
import './styles.css'
import './studio.css'
import './tabs.css'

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
function showConnectionError() {
  document.getElementById('startup-progress')?.remove()
  document.getElementById('startup-help')?.remove()
  document.getElementById('telegram-unavailable')?.removeAttribute('hidden')
}
const deadline = window.setTimeout(showConnectionError, 10000)
document.getElementById('startup-reload')?.addEventListener('click', () => window.location.reload())
sdk.onerror = () => {
  window.clearTimeout(deadline)
  showConnectionError()
}
sdk.onload = () => {
  window.clearTimeout(deadline)
  mount(root)
}
document.head.appendChild(sdk)
