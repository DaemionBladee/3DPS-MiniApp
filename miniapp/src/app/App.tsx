import { useCopy } from '../i18n/language'
import { LanguagePicker } from '../i18n/LanguageProvider'
import { DesignPage } from '../features/design/DesignPage'
import { NewDesignRequest } from '../features/design/NewDesignRequest'
import { NewPrintRequest } from '../features/printing/NewPrintRequest'
import { PrintRequestPage } from '../features/printing/PrintRequestPage'
import { Component, lazy, Suspense, useCallback, useEffect, type PropsWithChildren } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { AppShell } from '../components/layout/AppShell'
import { useAuth } from '../features/auth/context'
import { LoadingState } from '../components/ui/States'
import NotFound from '../pages/NotFound'
import { useTelegram, useTelegramBackButton } from '../integrations/telegram/TelegramProvider'
import { PresentationGate } from './PresentationGate'
import { ServiceConnection } from './ServiceConnection'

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
  // Do not log Telegram context, customer content or arbitrary error details.
  override componentDidCatch() {
    /* M01 has no telemetry sink. */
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
    target?.scrollIntoView?.()
  }, [hash, key])
  return owner ? <OwnerDashboard /> : <CustomerDashboard />
}

function RoutePresentation() {
  const location = useLocation()
  const navigate = useNavigate()
  const { session } = useAuth()
  const { source } = useTelegram()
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
  }, [navigate, home, location.pathname])
  useTelegramBackButton(!!location.hash || location.pathname !== home, goBack)
  const copy = useCopy()
  useEffect(() => {
    document.title = copy(owner ? 'Owner workshop · 3DPS' : 'Customer studio · 3DPS')
  }, [copy, owner])
  useEffect(() => {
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
        <Route
          path={home}
          element={
            <>
              <Suspense fallback={<LoadingState />}>
                <Dashboard owner={owner} />
              </Suspense>
              {source === 'mock' && <ServiceConnection />}
            </>
          }
        />
        {session && (
          <>
            <Route
              path={home + '/notifications'}
              element={
                <Suspense fallback={<LoadingState />}>
                  <Notifications owner={owner} />
                </Suspense>
              }
            />
            <Route
              path={home + '/support/:requestId?'}
              element={
                <Suspense fallback={<LoadingState />}>
                  <Support owner={owner} />
                </Suspense>
              }
            />
            {owner && (
              <Route
                path="/owner/reports"
                element={
                  <Suspense fallback={<LoadingState />}>
                    <Reports />
                  </Suspense>
                }
              />
            )}
          </>
        )}
        <Route path={home + '/orders/new'} element={<NotFound home={home} />} />
        {[
          home + '/orders/:orderId?',
          owner ? '/owner/payments/:orderId?' : '/app/orders/:orderId/payment',
        ].map((path) => (
          <Route
            key={path}
            path={path}
            element={
              <Suspense fallback={<LoadingState />}>
                <Orders owner={owner} />
              </Suspense>
            }
          />
        ))}
        <Route
          path={home + '/quotations/:requestId?'}
          element={
            <Suspense fallback={<LoadingState />}>
              <Quotations owner={owner} />
            </Suspense>
          }
        />
        {owner ? (
          <>
            <Route
              path="owner/work/:orderId?"
              element={
                <Suspense fallback={<LoadingState />}>
                  <Production />
                </Suspense>
              }
            />
            {['owner/printers', 'owner/production', 'owner/jobs/:orderId'].map((path) => (
              <Route
                key={path}
                path={path}
                element={
                  <Suspense fallback={<LoadingState />}>
                    <Schedule />
                  </Suspense>
                }
              />
            ))}
            <Route
              path="owner/inventory/:spoolId?"
              element={
                <Suspense fallback={<LoadingState />}>
                  <Inventory />
                </Suspense>
              }
            />
            <Route path="owner/designs/:designId" element={<DesignPage owner />} />
            <Route path="owner/design-requests/:requestId" element={<DesignPage owner />} />
            <Route path="owner/requests/:requestId" element={<PrintRequestPage owner />} />
          </>
        ) : (
          <>
            <Route path="app/requests/new" element={<NewPrintRequest />} />
            <Route path="app/requests/print" element={<NewPrintRequest />} />
            <Route path="app/requests/design" element={<NewDesignRequest />} />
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
