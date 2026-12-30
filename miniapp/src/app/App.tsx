import { useCopy } from '../i18n/language'
import { LanguagePicker } from '../i18n/LanguageProvider'
import { DesignPage } from '../features/design/DesignPage'
import { NewRequest } from '../features/requests/NewRequest'
import { PrintRequestPage } from '../features/printing/PrintRequestPage'
import { Component, lazy, useCallback, useEffect, type PropsWithChildren } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { AppShell } from '../components/layout/AppShell'
import { useAuth } from '../features/auth/context'
import NotFound from '../pages/NotFound'
import { useTelegram, useTelegramBackButton } from '../integrations/telegram/TelegramProvider'
import { PresentationGate } from './PresentationGate'

const CustomerDashboard = lazy(() => import('../pages/CustomerDashboard'))
const Notifications = lazy(() => import('../features/communications/Notifications'))
const Reports = lazy(() => import('../features/communications/Reports'))
const Support = lazy(() => import('../features/communications/Support'))
const Production = lazy(() => import('../features/production/Production'))
const Schedule = lazy(() => import('../features/scheduling/Schedule'))
const Inventory = lazy(() => import('../features/inventory/Inventory'))
const Orders = lazy(() => import('../features/orders/Orders'))
const Quotations = lazy(() => import('../features/quotations/Quotations'))
const OwnerDashboard = lazy(() => import('../pages/OwnerDashboard'))

function AppFailure() {
  const copy = useCopy()
  return (
    <main className="entry-gate">
      <div className="entry-card" role="alert">
        <LanguagePicker />
        <h1>{copy('Something went wrong.')}</h1>
        <p>{copy('Reload the app to try again.')}</p>
        <button className="button button--primary" onClick={() => window.location.reload()}>
          {copy('Reload app')}
        </button>
      </div>
    </main>
  )
}
class AppErrorBoundary extends Component<PropsWithChildren, { failed: boolean }> {
  override state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  override render() {
    if (this.state.failed) return <AppFailure />
    return this.props.children
  }
}

// Run after the selected dashboard has loaded, including direct links to a queue.
function Dashboard({ owner }: { owner: boolean }) {
  const { hash, key } = useLocation()
  useEffect(() => {
    if (hash !== '#projects') return
    const target = document.getElementById('projects')
    target?.focus({ preventScroll: true })
  }, [hash, key])
  return owner ? (
    <OwnerDashboard queues={hash === '#projects'} />
  ) : (
    <CustomerDashboard projects={hash === '#projects'} />
  )
}

function RoutePresentation() {
  const location = useLocation()
  const navigate = useNavigate()
  const { session } = useAuth()
  const { source, mobile } = useTelegram()
  // Only the disconnected development preview chooses a layout by path.
  const previewOwner =
    import.meta.env.DEV &&
    !import.meta.env.PROD &&
    source === 'mock' &&
    /^\/owner(?:\/|$)/i.test(location.pathname)
  const owner = session ? session.user.role === 'owner' : previewOwner
  const home = owner ? '/owner' : '/app'
  const goBack = useCallback(() => {
    const sheet = document.querySelector<HTMLDialogElement>('dialog[open]')
    if (sheet) return sheet.close()
    if (mobile) {
      const step = document.querySelector<HTMLButtonElement>('.print-steps [aria-current="step"]')
      if (step?.disabled) return
      const previous = step?.previousElementSibling
      if (previous instanceof HTMLButtonElement) return previous.click()
    }
    if (location.pathname.startsWith('/owner/work/')) return void navigate('/owner/work')
    if (location.pathname.startsWith('/owner/jobs/')) return void navigate('/owner/production')
    const section = location.pathname.split('/')[2]
    void navigate(
      section &&
        ['quotations', 'orders', 'payments', 'inventory', 'support'].includes(section) &&
        location.pathname.startsWith(home + '/' + section + '/')
        ? home + '/' + section
        : home,
    )
  }, [navigate, home, location.pathname, mobile])
  useTelegramBackButton(!!location.hash || location.pathname !== home, goBack)
  const copy = useCopy()
  useEffect(() => {
    document.title = copy(owner ? 'Owner workshop · 3DPS' : 'Customer studio · 3DPS')
  }, [copy, owner])
  useEffect(() => {
    const main = document.getElementById('main-content')
    if (main) main.scrollTop = 0
    if (location.hash === '#projects') return
    const anchor = ['#scope', '#proofs', '#printing'].includes(location.hash)
    const target = document.getElementById(anchor ? location.hash.slice(1) : 'main-content')
    target?.focus({ preventScroll: true })
    if (anchor) target?.scrollIntoView?.()
    else document.documentElement.scrollTop = 0
  }, [location.pathname, location.key, location.hash, owner])

  return (
    <Routes>
      <Route index element={<Navigate to={home} replace />} />
      <Route path={owner ? 'app/*' : 'owner/*'} element={<Navigate to={home} replace />} />
      <Route element={<AppShell key={home} owner={owner} />}>
        <Route path={home} element={<Dashboard owner={owner} />} />
        {session && (
          <>
            <Route path={home + '/notifications'} element={<Notifications owner={owner} />} />
            <Route path={home + '/support/:requestId?'} element={<Support owner={owner} />} />
            {owner && <Route path="/owner/reports" element={<Reports />} />}
          </>
        )}
        <Route path={home + '/orders/new'} element={<NotFound home={home} />} />
        {[
          home + '/orders/:orderId?',
          owner ? '/owner/payments/:orderId?' : '/app/orders/:orderId/payment',
        ].map((path) => (
          <Route key={path} path={path} element={<Orders owner={owner} />} />
        ))}
        <Route path={home + '/quotations/:requestId?'} element={<Quotations owner={owner} />} />
        {owner ? (
          <>
            <Route path="owner/work/:orderId?" element={<Production />} />
            {['owner/printers', 'owner/production', 'owner/jobs/:orderId'].map((path) => (
              <Route key={path} path={path} element={<Schedule />} />
            ))}
            <Route path="owner/inventory/:spoolId?" element={<Inventory />} />
            <Route path="owner/designs/:designId" element={<DesignPage owner />} />
            <Route path="owner/design-requests/:requestId" element={<DesignPage owner />} />
            <Route path="owner/requests/:requestId" element={<PrintRequestPage owner />} />
          </>
        ) : (
          <>
            <Route path="app/requests/new" element={<NewRequest />} />
            <Route path="app/requests/print" element={<NewRequest />} />
            <Route path="app/requests/design" element={<NewRequest key="design" design />} />
            <Route path="app/design-projects/:designId" element={<DesignPage />} />
            <Route path="app/design-requests/:requestId" element={<DesignPage />} />
            <Route path="app/requests/:requestId" element={<PrintRequestPage />} />
          </>
        )}
        <Route path="*" element={<NotFound home={home} />} />
      </Route>
    </Routes>
  )
}

export function App() {
  return (
    <AppErrorBoundary>
      <PresentationGate>
        <RoutePresentation />
      </PresentationGate>
    </AppErrorBoundary>
  )
}
