import { useCopy } from '../i18n/language'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { base, type Schema } from '../features/inventory/stock'
import { apiRequest } from '../lib/api/client'
import {
  ChartColumn,
  Boxes,
  FileText,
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
import { WorkspaceTile } from '../components/ui/WorkspaceTile'
import { Card } from '../components/ui/Card'

function CustomerDrafts() {
  const copy = useCopy()
  return (
    <Card>
      <h2>{copy('Customer drafts')}</h2>
      <RequestWorkspace initiallyOpen owner />
    </Card>
  )
}

const operations = [
  {
    title: 'Print schedule',
    Icon: CalendarDays,
    to: '/owner/production',
    description: 'Review paid orders, assign printers and manage shifts.',
  },
  {
    title: 'Production & delivery',
    Icon: Layers3,
    to: '/owner/work',
    description: 'Run print jobs, check quality and release orders.',
  },
  {
    title: 'Support',
    Icon: MessagesSquare,
    to: '/owner/support',
    description: 'Reply to customer questions.',
  },
  {
    title: 'Reports',
    Icon: ChartColumn,
    to: '/owner/reports',
    description: 'Review receipts, refunds and material costs.',
  },
]
const preview = [
  { title: 'Work queues', Icon: ClipboardList, to: '/owner#projects', description: '' },
  { title: 'Quotes', Icon: FileText, to: '/owner/quotations', description: '' },
  { title: 'Orders', Icon: Layers3, to: '/owner/orders', description: '' },
  { title: 'Stock', Icon: Boxes, to: '/owner/inventory', description: '' },
]

const tools = [
  {
    title: 'Submitted printing requests',
    Icon: Layers3,
    copy: 'Inspect specifications, files and special requirements.',
    view: <OwnerPrintingQueue initiallyOpen />,
  },
  {
    title: 'Design review workspace',
    Icon: FilePenLine,
    copy: 'Agree on scope, share proofs and review feedback.',
    view: <DesignQueue initiallyOpen owner />,
  },
  {
    title: 'Simulation processing queue',
    Icon: ScanLine,
    copy: 'Check model analysis and resolve failed tasks.',
    view: <ProcessingQueue initiallyOpen />,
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
    view: <OwnerPricingWorkspace initiallyOpen />,
  },
]

export default function OwnerDashboard({ queues }: { queues: boolean }) {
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
      <section hidden={queues} className="owner-intro" aria-labelledby="owner-title">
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
      {!queues && (
        <section>
          <div className="section-heading">
            <h2>{copy('Operations')}</h2>
          </div>
          <div className="desk-shortcuts">
            {(session ? operations : preview).map(({ title, Icon, to, description }) => (
              <Link className="schedule-shortcut" key={to} to={to}>
                <span className="tile">
                  <Icon />
                </span>
                <span>
                  <strong>{copy(title)}</strong>
                  {description && <small>{copy(description)}</small>}
                </span>
                <ChevronRight size={20} />
              </Link>
            ))}
          </div>
        </section>
      )}
      {!queues && low > 0 && (
        <Link className="stock-warning" to={base + '?low=true'}>
          <AlertTriangle size={19} />
          <span>
            {low} {copy('filament')} {low === 1 ? copy('variant is') : copy('variants are')}{' '}
            {copy('low on stock')}
          </span>
          <ChevronRight size={18} />
        </Link>
      )}
      <section hidden={!queues} id="projects" tabIndex={-1} aria-label={copy('Workshop tools')}>
        <div className="section-heading">
          <h1>{copy('Work queues')}</h1>
        </div>
        <div className="queue-grid">
          {tools.map(({ title, Icon, copy: description, view }) => (
            <WorkspaceTile key={title} icon={Icon} title={title} description={description}>
              {session ? (
                view
              ) : (
                <Card>
                  <h2>{copy(title)}</h2>
                  <p>{copy(description)}</p>
                  <p className="info">{copy('Sign in as an owner in Telegram to access private records.')}</p>
                </Card>
              )}
            </WorkspaceTile>
          ))}
        </div>
      </section>
    </div>
  )
}
