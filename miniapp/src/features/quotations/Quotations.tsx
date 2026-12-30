import { useListLimit } from '../../components/layout/useListLimit'
import { useCopy } from '../../i18n/language'
import { Status } from './Status'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Box, ChevronRight, PenTool, Search, SlidersHorizontal } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { EmptyState, ErrorState, LoadingState } from '../../components/ui/States'
import { Button } from '../../components/ui/Button'
import { apiRequest } from '../../lib/api/client'
import { useAuth } from '../auth/context'
import { date, labels, numberFor, price, type Schema, type Item } from './shared'
import { ReviewPage } from './ReviewPage'
import './quotations.css'

function Row({ item, owner, base }: { item: Item; owner: boolean; base: string }) {
  const copy = useCopy()

  const Icon = item.stage === 'design' ? PenTool : Box
  return (
    <Link className="q-row" to={base + '/' + item.request_id}>
      <span className={'q-icon ' + item.stage}>
        <Icon size={20} />
      </span>
      <div className="q-grow">
        <strong>{item.title}</strong>
        <span>
          {owner ? item.customer + ' · ' : ''}#{numberFor(item.request_id)}
          {item.version ? ' / v' + item.version : ''}
        </span>
      </div>
      <div className="q-row-meta">
        <Status state={item.status} owner={owner} />
        <span>
          {item.expires_at && item.status === 'issued'
            ? copy('Until ') + date(item.expires_at)
            : date(item.submitted_at)}
        </span>
      </div>
      {item.total && item.currency_code ? (
        <b>{price(item.total, item.currency_code)}</b>
      ) : (
        <span className="q-row-pending">
          {item.status === 'rejected' ? copy('Closed') : owner ? copy('No draft') : copy('Pending')}
        </span>
      )}
      <ChevronRight size={18} />
    </Link>
  )
}

function Inbox({ owner, userId }: { owner: boolean; userId: string }) {
  const copy = useCopy()

  const [status, filter] = useState('')
  const activeStatus = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    const button = activeStatus.current
    const strip = button?.parentElement
    if (!button || !strip || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => {
      if (strip.scrollWidth > strip.clientWidth) {
        button.scrollIntoView({ block: 'nearest', inline: 'nearest' })
      }
    })
    observer.observe(strip)
    observer.observe(button)
    return () => observer.disconnect()
  }, [status, copy])
  const [search, setSearch] = useState('')
  const [term, setTerm] = useState('')
  const [stage, setStage] = useState('')
  const [sort, setSort] = useState('priority')
  const limit = useListLimit('quotes')
  const [offset, setOffset] = useState(0)
  const base = owner ? '/owner/quotations' : '/app/quotations'
  useEffect(() => {
    const timer = setTimeout(() => {
      setTerm(search)
      setOffset(0)
    }, 300)
    return () => clearTimeout(timer)
  }, [search])
  const params = new URLSearchParams({
    status,
    stage,
    sort,
    limit: String(limit),
    offset: String(offset),
    search: term,
  }).toString()
  const query = useQuery({
    queryKey: ['quotations', userId, base, params],
    queryFn: ({ signal }) =>
      apiRequest<Schema['Queue']>(`/${owner ? 'owner/' : ''}quotations?${params}`, { signal }),
    refetchInterval: 30000,
    staleTime: 0,
  })
  const data = query.data
  const counts = data?.counts ?? {}
  const names = labels(owner)
  const tabs = owner
    ? ([
        'pending_review',
        'changes_requested',
        'clarification_requested',
        'draft',
        'issued',
        'soon',
        'expired',
        'accepted',
        'rejected',
      ] as const)
    : ([
        'issued',
        'clarification_requested',
        'pending_review',
        'changes_requested',
        'accepted',
        'rejected',
        'expired',
      ] as const)
  const total = Object.entries(counts).reduce((sum, [key, n]) => (key === 'soon' ? sum : sum + n), 0)
  function select(value: string) {
    filter(value)
    setOffset(0)
  }
  return (
    <section className="tab-list quotes q-stack">
      <header>
        <h1>{owner ? copy('Quotation desk') : copy('My quotations')}</h1>
        <p>
          {owner
            ? copy('Review submitted work, prepare offers and track replies.')
            : copy('Review offers and ask the workshop about your project.')}
        </p>
      </header>
      <div className="q-panel">
        <div className="q-filters">
          <div className="q-search">
            <Search size={18} />
            <input
              type="search"
              aria-label={copy('Search quotations')}
              placeholder={copy('Search')}
              title={owner ? copy('Customer, project or ID') : copy('Search project or number')}
              maxLength={80}
              value={search}
              onChange={(e) => setSearch(e.target.value.replace(/[\\/]/g, ' '))}
            />
          </div>
          <select
            aria-label={copy('Service stage')}
            value={stage}
            onChange={(e) => {
              setStage(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">{copy('All services')}</option>
            <option value="printing">{copy('3D printing')}</option>
            <option value="design">{copy('Design')}</option>
          </select>
          <select
            aria-label={copy('Sort quotations')}
            value={sort}
            onChange={(e) => {
              setSort(e.target.value)
              setOffset(0)
            }}
          >
            <option value="priority">{copy('Priority first')}</option>
            <option value="recent">{copy('Newest first')}</option>
            <option value="expiry">{copy('Expiring first')}</option>
          </select>
          <select
            className="q-status-filter"
            aria-label={copy('Quotation status')}
            value={status}
            onChange={(e) => select(e.target.value)}
          >
            <option value="">
              {copy('All')} ({data ? total : '–'})
            </option>
            {tabs.map((k) => (
              <option key={k} value={k}>
                {copy(names[k])} ({data ? (counts[k] ?? 0) : '–'})
              </option>
            ))}
          </select>
        </div>
        <div className="q-tabs" role="group" aria-label={copy('Quotation status')}>
          <button ref={!status ? activeStatus : undefined} aria-pressed={!status} onClick={() => select('')}>
            {copy('All')} <b>{data ? total : '–'}</b>
          </button>
          {tabs.map((k) => (
            <button
              key={k}
              ref={k === status ? activeStatus : undefined}
              aria-pressed={k === status}
              className={counts[k] || status === k ? '' : 'q-quiet'}
              onClick={() => select(k)}
            >
              {copy(names[k])} <b>{data ? (counts[k] ?? 0) : '–'}</b>
            </button>
          ))}
        </div>
        {query.isPending ? (
          <LoadingState label={copy('Loading quotations…')} />
        ) : query.isError ? (
          <ErrorState title={copy('Couldn’t load quotations')} onRetry={() => void query.refetch()} />
        ) : !data?.items.length ? (
          <div className="q-empty">
            {status || term || stage || offset ? (
              <>
                <EmptyState
                  title={copy('No matching quotations')}
                  description={copy('Try a different status or search.')}
                  icon={SlidersHorizontal}
                />
                <Button
                  variant="secondary"
                  onClick={() => {
                    setSearch('')
                    setStage('')
                    select('')
                  }}
                >
                  {copy('Clear filters')}
                </Button>
              </>
            ) : (
              <EmptyState
                title={owner ? copy('Your desk is clear') : copy('No quotations yet')}
                description={
                  owner
                    ? copy('Submitted requests will appear here for review.')
                    : copy('Submit a project to follow its review and receive an offer here.')
                }
              />
            )}
          </div>
        ) : (
          <div>
            {data.items.map((item) => (
              <Row key={item.request_id} item={item} owner={owner} base={base} />
            ))}
          </div>
        )}
        {(offset > 0 || data?.more) && (
          <footer className="q-between">
            <Button
              variant="secondary"
              disabled={!offset}
              onClick={() => setOffset(Math.max(0, offset - limit))}
            >
              <ArrowLeft size={17} /> {copy('Previous')}
            </Button>
            <Button variant="secondary" disabled={!data?.more} onClick={() => setOffset(offset + limit)}>
              {copy('Next')} <ArrowRight size={17} />
            </Button>
          </footer>
        )}
      </div>
    </section>
  )
}

export default function Quotations({ owner }: { owner: boolean }) {
  const copy = useCopy()

  const { session } = useAuth()
  const { requestId } = useParams()
  if (!session)
    return (
      <EmptyState
        title={copy('Quotations are private')}
        description={copy('Open 3DPS in Telegram to see your authenticated workspace.')}
      />
    )
  return requestId ? (
    <ReviewPage key={requestId} owner={owner} session={session} id={requestId} />
  ) : (
    <Inbox owner={owner} userId={session.user.id} />
  )
}
