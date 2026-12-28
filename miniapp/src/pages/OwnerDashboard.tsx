import { useCopy } from '../i18n/language'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { base, type Schema } from '../features/inventory/stock'
import { apiRequest } from '../lib/api/client'
import {
  ChartColumn,
  MessagesSquare,
  CalendarDays,
  AlertTriangle,
  ChevronRight,
  ClipboardList,
  FilePenLine,
  Layers3,
  ScanLine,
  Settings2,
} from 'lucide-react'
import { OwnerPricingWorkspace } from '../features/pricing/OwnerPricingWorkspace'
import { ProcessingQueue } from '../features/analysis/ProcessingQueue'
import { DesignQueue } from '../features/design/DesignQueue'
import { OwnerPrintingQueue } from '../features/printing/OwnerPrintingQueue'
import { useAuth } from '../features/auth/context'
import { RequestWorkspace } from '../features/requests/RequestWorkspace'
import { Card } from '../components/ui/Card'

function CustomerDrafts() {
  const copy = useCopy()
  return (
    <Card>
      <h2>{copy('Customer drafts')}</h2>
      <RequestWorkspace owner />
    </Card>
  )
}

const tools = [
  {
    title: 'Submitted printing requests',
    Icon: Layers3,
    copy: 'Inspect specifications, files and special requirements.',
    view: <OwnerPrintingQueue />,
  },
  {
    title: 'Design review workspace',
    Icon: FilePenLine,
    copy: 'Agree on scope, share proofs and review feedback.',
    view: <DesignQueue owner />,
  },
  {
    title: 'Simulation processing queue',
    Icon: ScanLine,
    copy: 'Check model analysis and resolve failed tasks.',
    view: <ProcessingQueue />,
  },
  {
    title: 'Customer drafts',
    Icon: ClipboardList,
    copy: 'Review saved requests and manage cancellations.',
    view: <CustomerDrafts />,
  },
  {
    title: 'Simulation pricing configuration',
    Icon: Settings2,
    copy: 'Set cost policies, materials and capacity for test estimates.',
    view: <OwnerPricingWorkspace />,
  },
]

export default function OwnerDashboard() {
  const copy = useCopy()

  const { session } = useAuth()
  const stock = useQuery({
    queryKey: ['stock', session?.user.id, 'alerts'],
    enabled: session?.user.role === 'owner',
    queryFn: ({ signal }) => apiRequest<Schema['StockPage']>(`${base}?limit=1&low=true`, { signal }),
    staleTime: 15000,
    refetchInterval: 60000,
  })
  const low = stock.data?.low_variants ?? 0
  return (
    <div className="dashboard owner">
      <section className="owner-intro" aria-labelledby="owner-title">
        <div>
          <p className="mode">
            <span />
            {session ? copy('Simulation mode') : copy('Owner preview')}
          </p>
          <h1 id="owner-title">{copy('Your workshop, at a glance.')}</h1>
          <p>
            {session
              ? copy('Select a queue to review requests. Live operations are disabled.')
              : copy('Sign in as an owner in Telegram to access private records.')}
          </p>
        </div>
        <img src="/studio/layers.webp" alt="" />
      </section>
      {session && (
        <section>
          <div className="section-heading">
            <h2>{copy('Operations')}</h2>
          </div>
          <div className="desk-shortcuts">
            <Link className="schedule-shortcut" to="/owner/production">
              <span className="tile">
                <CalendarDays />
              </span>
              <span>
                <strong>{copy('Print schedule')}</strong>
                <small>{copy('Review paid orders, assign printers and manage shifts.')}</small>
              </span>
              <ChevronRight size={20} />
            </Link>

            <Link className="schedule-shortcut" to="/owner/work">
              <span className="tile">
                <Layers3 />
              </span>
              <span>
                <strong>{copy('Production & delivery')}</strong>
                <small>{copy('Run print jobs, check quality and release orders.')}</small>
              </span>
              <ChevronRight size={20} />
            </Link>

            <Link className="schedule-shortcut" to="/owner/support">
              <span className="tile">
                <MessagesSquare />
              </span>
              <span>
                <strong>{copy('Support')}</strong>
                <small>{copy('Reply to customer questions.')}</small>
              </span>
              <ChevronRight size={20} />
            </Link>
            <Link className="schedule-shortcut" to="/owner/reports">
              <span className="tile">
                <ChartColumn />
              </span>
              <span>
                <strong>{copy('Reports')}</strong>
                <small>{copy('Review receipts, refunds and material costs.')}</small>
              </span>
              <ChevronRight size={20} />
            </Link>
          </div>
        </section>
      )}
      {low > 0 && (
        <Link className="stock-warning" to={base + '?low=true'}>
          <AlertTriangle size={19} />
          <span>
            {low} {copy('filament')} {low === 1 ? copy('variant is') : copy('variants are')}{' '}
            {copy('low on stock')}
          </span>
          <ChevronRight size={18} />
        </Link>
      )}
      <section id="projects" tabIndex={-1} aria-label={copy('Workshop tools')}>
        <div className="section-heading">
          <h2>{copy('Work queues')}</h2>
        </div>
        <div className="queue-grid">
          {tools.map(({ title, Icon, copy: description, view }) => (
            <div className="queue" key={title}>
              <span className="tile">
                <Icon />
              </span>
              {session ? (
                view
              ) : (
                <Card>
                  <h2>{copy(title)}</h2>
                  <p>{copy(description)}</p>
                </Card>
              )}
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
