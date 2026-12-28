import { useCopy } from '../../i18n/language'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Bell,
  ChevronRight,
  FileText,
  Package,
  MessageCircle,
  Wallet,
  CircleAlert,
  Settings2,
} from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { EmptyState, LoadingState, ErrorState } from '../../components/ui/States'
import { format } from '../../lib/datetime'
import { Header, Pager } from './shared'
import { deskPath, home, type Schema, useDecision, useDesk } from './desk'

const categories = {
  quotations: { label: 'Quotes & scope', icon: FileText },
  orders: { label: 'Payments & refunds', icon: Wallet },
  production: { label: 'Production & delivery', icon: Package },
  support: { label: 'Support messages', icon: MessageCircle },
}

function Settings({ initial, owner }: { initial: Schema['Subscription']; owner: boolean }) {
  const copy = useCopy()

  const [draft, setValues] = useState<Schema['Subscription']>()
  const values = draft?.version === initial.version ? draft : initial
  const decision = useDecision()
  const [notice, setNotice] = useState('')
  const changed = Object.keys(categories).some(
    (k) => values[k as keyof typeof categories] !== initial[k as keyof typeof categories],
  )
  return (
    <section className="desk-panel desk-pad">
      <h2>
        <Settings2 size={19} /> {copy('Telegram alerts')}
      </h2>
      <p>
        {copy('Choose which updates the bot sends to your private chat. All updates stay in your inbox.')}
      </p>
      {(Object.keys(categories) as Array<keyof typeof categories>).map((k) => (
        <label className="desk-switch" key={k}>
          {owner && k === 'production' ? copy('Production, delivery & stock') : copy(categories[k].label)}
          <input
            type="checkbox"
            role="switch"
            checked={values[k]}
            disabled={decision.busy}
            onChange={(e) => {
              setValues({ ...values, [k]: e.target.checked })
              setNotice('')
            }}
          />
        </label>
      ))}
      {decision.error && <p role="alert">{copy(decision.error)}</p>}
      {notice && <p role="status">{copy(notice)}</p>}
      <Button
        disabled={!changed || decision.busy}
        onClick={() =>
          void decision.post('/notifications/preferences', values, () => setNotice('Preferences saved.'))
        }
      >
        {copy('Save preferences')}
      </Button>
    </section>
  )
}

function DeliveryReview() {
  const copy = useCopy()

  const [offset, set] = useState(0)
  const q = useDesk<Schema['Failures']>(`/owner/notifications/failures?offset=${offset}`)
  const [review, setReview] = useState<string>()
  const [notice, setNotice] = useState('')
  const d = useDecision()
  if (q.isError) return <ErrorState onRetry={() => void q.refetch()} />
  if (!q.data) return <LoadingState />
  return (
    <section className="desk-panel desk-pad">
      <h2>
        <CircleAlert size={18} /> {copy('Delivery issues')}
      </h2>
      <p>
        {q.data.dead} {copy('stopped ·')} {q.data.retrying} {copy('retrying automatically')}
      </p>
      {d.error && <p role="alert">{copy(d.error)}</p>}
      {notice && <p role="status">{copy(notice)}</p>}
      {!q.data.items.length && <p>{copy('No failed deliveries on this page.')}</p>}
      {q.data.items.map((f) => (
        <article key={f.id} className="desk-issue">
          <small>
            {f.recipient === 'owner' ? copy('Owner') : copy('Customer')} · {format(f.created_at)}
          </small>
          <strong>{copy(f.title)}</strong>
          <span>
            {copy(f.error.replaceAll('_', ' '))} {copy('· Attempts')} {f.attempts}
          </span>
          <small>
            {copy('Trace')} {f.correlation_id}
          </small>
          {f.retry_at ? (
            <p>
              {copy('Next attempt')} {format(f.retry_at)}
            </p>
          ) : review === f.id ? (
            <>
              <p>
                {copy(
                  'Retry this Telegram alert? An earlier attempt may have reached the recipient. Order and payment records stay unchanged.',
                )}
              </p>
              <div className="desk-line">
                <Button variant="secondary" disabled={d.busy} onClick={() => setReview(undefined)}>
                  {copy('Cancel')}
                </Button>
                <Button
                  disabled={d.busy}
                  onClick={() =>
                    void d.post(`/owner/notifications/${f.id}/retry`, { version: f.attempts }, () => {
                      setReview(undefined)
                      setNotice('Queued for delivery.')
                      set(0)
                    })
                  }
                >
                  {copy('Confirm retry')}
                </Button>
              </div>
            </>
          ) : (
            <Button
              variant="secondary"
              onClick={() => {
                setReview(f.id)
                setNotice('')
              }}
            >
              {copy('Review retry')}
            </Button>
          )}
        </article>
      ))}
      <Pager offset={offset} set={set} more={q.data.more} />
    </section>
  )
}

export default function Notifications({ owner }: { owner: boolean }) {
  const copy = useCopy()

  const [tab, setTab] = useState('All')
  const [offset, setOffset] = useState(0)
  const q = useDesk<Schema['Inbox']>(`/notifications?offset=${offset}&unread=${tab === 'Unread'}`)
  const navigate = useNavigate()
  const cache = useQueryClient()
  const d = useDecision()
  const data = q.data
  function open(n: Schema['Notice'], target: string) {
    const go = () => {
      void navigate(target)
    }
    if (n.unread) void d.post(`/notifications/${n.id}/read`, {}, go)
    else go()
  }
  return (
    <div className="desk">
      <Header
        title={copy('Notifications')}
        back={home(owner)}
        caption={owner ? copy('Workshop') : copy('Home')}
        refresh={() => void cache.invalidateQueries({ queryKey: ['communications'] })}
      />
      <div className="desk-tabs">
        {['All', 'Unread', ...(owner ? ['Delivery issues'] : []), 'Settings'].map((t) => (
          <button
            aria-pressed={tab === t}
            key={t}
            onClick={() => {
              setTab(t)
              setOffset(0)
            }}
          >
            {copy(t)}
          </button>
        ))}
      </div>
      {tab === 'Delivery issues' ? (
        <DeliveryReview />
      ) : q.isError ? (
        <ErrorState title={copy('Could not load notifications')} onRetry={() => void q.refetch()} />
      ) : !data ? (
        <LoadingState />
      ) : tab === 'Settings' ? (
        <Settings owner={owner} initial={data.preferences} />
      ) : (
        <>
          <div className="desk-line">
            <strong>{data.unread ? data.unread + copy(' unread') : copy('All caught up')}</strong>
            <small>{copy('Simulation')}</small>
          </div>
          {d.error && <p role="alert">{copy(d.error)}</p>}
          <section className="desk-panel">
            {!data.items.length && (
              <EmptyState
                title={tab === 'Unread' ? copy('No unread updates') : copy('No updates yet')}
                description={copy('New milestones and replies will appear here.')}
                icon={Bell}
              />
            )}
            {data.items.map((n) => {
              const Icon = categories[n.category].icon
              const target = deskPath(n.path, owner)
              const reference = target?.match(/\/([a-f0-9]{8})-[a-f0-9-]{27}$/i)?.[1]
              return (
                <button
                  className="desk-row"
                  key={n.id}
                  disabled={d.busy || !target}
                  onClick={() => target && open(n, target)}
                  data-unread={n.unread}
                >
                  <span className="desk-symbol">
                    <Icon />
                  </span>
                  <span className="desk-copy">
                    <small>
                      {n.priority && <b>{copy('Priority ·')} </b>}
                      {format(n.created_at)}
                    </small>
                    <strong>{copy(n.title)}</strong>
                    <small>
                      {!target
                        ? copy('Link unavailable')
                        : reference
                          ? copy(categories[n.category].label) + ' · #' + reference
                          : copy('Inventory · Low stock')}
                    </small>
                  </span>
                  {n.unread ? (
                    <span className="desk-dot" aria-label={copy('Unread')} />
                  ) : (
                    <ChevronRight size={16} />
                  )}
                </button>
              )
            })}
          </section>
          <Pager offset={offset} more={data.more} set={setOffset} />
        </>
      )}
      <Link className="desk-link" to={home(owner) + '/support'}>
        <MessageCircle size={18} />
        {copy('Support conversations')} <ChevronRight size={17} />
      </Link>
    </div>
  )
}
