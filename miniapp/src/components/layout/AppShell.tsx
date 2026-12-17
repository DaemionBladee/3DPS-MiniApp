import {
  Bell,
  Boxes,
  ClipboardList,
  CircleHelp,
  FileText,
  FolderClosed,
  House,
  LogOut,
  Moon,
  Sun,
  X,
} from 'lucide-react'
import { useRef } from 'react'
import { Link, Outlet, useLocation } from 'react-router-dom'
import { useTelegram } from '../../integrations/telegram/TelegramProvider'
import { useAuth } from '../../features/auth/context'

export function AppShell({ owner }: { owner: boolean }) {
  const telegram = useTelegram()
  const auth = useAuth()
  const location = useLocation()
  const home = owner ? '/owner' : '/app'
  const guide = useRef<HTMLDialogElement>(null)
  const projects = location.hash === '#projects'
  return (
    <div className="app-frame">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <header className="masthead">
        <div className="wrap top-row">
          <Link className="brand" to={home} aria-label="3DPS home">
            <img src="/studio/mark.svg" width="35" height="36" alt="" />
            3DPS
          </Link>
          <nav className="primary-nav" aria-label="Main navigation">
            <Link to={home} aria-current={!projects && location.pathname === home ? 'page' : undefined}>
              <House />
              {owner ? 'Workshop' : 'Home'}
            </Link>
            <Link to={home + '#projects'} aria-current={projects ? 'location' : undefined}>
              <FolderClosed />
              {owner ? 'Queues' : 'My projects'}
            </Link>
            <Link
              to={home + '/quotations'}
              aria-current={location.pathname.startsWith(home + '/quotations') ? 'page' : undefined}
            >
              <FileText /> Quotes
            </Link>
            <Link
              to={home + '/orders'}
              aria-current={
                location.pathname.startsWith(home + '/orders') ||
                location.pathname.startsWith('/owner/payments')
                  ? 'page'
                  : undefined
              }
            >
              <ClipboardList /> Orders
            </Link>
            {owner && (
              <Link
                to="/owner/inventory"
                aria-current={location.pathname.startsWith('/owner/inventory') ? 'page' : undefined}
              >
                <Boxes />
                Stock
              </Link>
            )}
            <button
              className={owner ? 'owner-guide' : undefined}
              aria-label="How it works"
              onClick={() => guide.current?.showModal()}
            >
              <CircleHelp />
              <span className="guide-label">How it works</span>
            </button>
          </nav>
          {owner && (
            <button
              className="icon-button compact-guide"
              aria-label="How it works"
              onClick={() => guide.current?.showModal()}
            >
              <CircleHelp />
            </button>
          )}
          {telegram.source === 'mock' && (
            <div className="preview-controls">
              <button
                className="icon-button"
                onClick={telegram.toggleMockTheme}
                aria-label={`Switch to ${telegram.colorScheme === 'light' ? 'dark' : 'light'} theme`}
              >
                {telegram.colorScheme === 'light' ? <Moon /> : <Sun />}
              </button>
            </div>
          )}
          {auth.session && (
            <div className="account">
              <Link
                to={home + '/notifications'}
                className="icon-button"
                aria-label="Notifications"
                title="Notifications"
              >
                <Bell />
              </Link>
              <span className="account-name">{auth.session.user.display_name}</span>
              <button
                className="icon-button"
                aria-label="Sign out"
                title="Sign out"
                disabled={auth.isLoggingOut}
                onClick={() => {
                  void auth.logout()
                }}
              >
                <LogOut />
              </button>
            </div>
          )}
        </div>
      </header>
      {auth.status === 'authenticated' && auth.error && (
        <p className="wrap" role="alert">
          {auth.error}
        </p>
      )}
      <main id="main-content" className="wrap" tabIndex={-1}>
        <Outlet />
      </main>
      <dialog className="sheet" ref={guide} aria-labelledby="guide-title">
        <div className="section-heading">
          <h2 id="guide-title">How it works</h2>
          <button className="icon-button" aria-label="Close guide" onClick={() => guide.current?.close()}>
            <X />
          </button>
        </div>
        {auth.session && (
          <Link
            className="button button--secondary"
            to={home + '/support'}
            onClick={() => guide.current?.close()}
          >
            Open support
          </Link>
        )}
        <ol className="guide">
          {(owner
            ? [
                [
                  'Review requests',
                  'Open a queue to check submitted files or discuss the scope of a design.',
                ],
                [
                  'Verify test payments',
                  'Open Orders to check evidence, release a paid stage or record a refund.',
                ],
                ['Check analysis', 'Review model checks and resolve failed tasks before estimating.'],
                [
                  'Review estimates',
                  'Use simulation policies to check costs. Estimates cannot be accepted or paid.',
                ],
              ]
            : [
                [
                  'Choose a service',
                  'Start with a 3D file for printing, or describe what you need in a design brief.',
                ],
                [
                  'Prepare your project',
                  'Add private files and preferences. For design and print, approve the design before choosing print settings.',
                ],
                [
                  'Review and submit',
                  'Check the details, then submit for review. Review offers in Quotes and track test payments in Orders.',
                ],
              ]
          ).map(([title, body]) => (
            <li key={title}>
              <h3>{title}</h3>
              <p>{body}</p>
            </li>
          ))}
        </ol>
        <p className="info">
          {auth.session
            ? 'Simulation only. No live orders, payments or production.'
            : 'Preview only. Open in Telegram to save a simulation project.'}
        </p>
      </dialog>
    </div>
  )
}
