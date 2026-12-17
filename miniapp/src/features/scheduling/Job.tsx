import { useState } from 'react'
import { Link } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ArrowLeft, CheckCircle2, ChevronRight, History, Printer } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { ErrorState, LoadingState } from '../../components/ui/States'
import { apiRequest } from '../../lib/api/client'
import { duration, format, period, type Plan } from './shared'
import { ApprovalDialog } from './Dialogs'

export function Job({ id, user }: { id: string; user: string }) {
  const [printer, setPrinter] = useState('')
  const [start, setStart] = useState('')
  const [offset, setOffset] = useState(0)
  const [review, setReview] = useState<Plan | null>(null)
  const [notice, setNotice] = useState('')
  const stamp = start ? new Date(start).toISOString() : ''
  const params = new URLSearchParams({ offset: String(offset) })
  if (printer) params.set('printer_id', printer)
  if (stamp) params.set('start_at', stamp)
  const query = useQuery({
    queryKey: ['schedule', user, 'job', id, printer, stamp, offset],
    queryFn: ({ signal }) =>
      apiRequest<Plan>(`/owner/jobs/${encodeURIComponent(id)}?${params.toString()}`, { signal }),
    placeholderData: keepPreviousData,
    staleTime: 0,
    refetchInterval: 30000,
  })
  const plan = query.data
  const queued = plan?.state === 'queued'
  const held = plan?.state === 'on_hold'
  const quantity = plan?.proposed.reduce((n, w) => n + w.quantity, 0)
  const finish = plan?.proposed
    .map((w) => w.end)
    .sort()
    .at(-1)
  const reset = () => {
    setPrinter('')
    setStart('')
    setOffset(0)
  }
  return (
    <>
      <div className="sc-flex">
        <Link to="/owner/production" className="sc-link">
          <ArrowLeft size={17} />
          Print schedule
        </Link>
        <Link className="sc-link" to={'/owner/orders/' + id}>
          Order #{id.slice(0, 8)}
          <ChevronRight size={15} />
        </Link>
      </div>
      {notice && (
        <div className="sc-callout" role="status">
          <CheckCircle2 size={18} />
          {notice}
        </div>
      )}
      {query.isError ? (
        <ErrorState
          title="Schedule unavailable"
          description="Open the order to check payment and reservation status."
          onRetry={() => void query.refetch()}
        />
      ) : !plan ? (
        <LoadingState label="Checking availability…" />
      ) : (
        <>
          <header className="sc-flex">
            <div>
              <div className="eyebrow">Simulation · {plan.customer}</div>
              <h1>{plan.title}</h1>
            </div>
            <span className="sc-tag" data-state={plan.state}>
              {held ? 'On hold' : queued ? 'Queued' : 'Needs approval'}
            </span>
          </header>
          {queued && (
            <Link className="button button--primary" to={'/owner/work/' + id}>
              Open production <ChevronRight size={16} />
            </Link>
          )}
          {held ? (
            <section className="sc-panel">
              <h2>Resolve the hold</h2>
              <p>{plan.message}</p>
              <Link to={'/owner/orders/' + id} className="button button--primary">
                Review payment and holds
              </Link>
            </section>
          ) : (
            <div className="sc-columns">
              <section className="sc-panel sc-fields">
                <h2>Assignment options</h2>
                <label>
                  Virtual printer
                  <select
                    value={printer}
                    onChange={(e) => {
                      setPrinter(e.target.value)
                      setNotice('')
                    }}
                  >
                    <option value="">
                      {start
                        ? 'Best available combination'
                        : queued
                          ? 'Current assignment'
                          : 'Recommended plan'}
                    </option>
                    {plan.options.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} · {duration(p.reserved_seconds)} reserved
                      </option>
                    ))}
                    {printer && !plan.options.some((p) => p.id === printer) && (
                      <option value={printer}>Unavailable</option>
                    )}
                  </select>
                </label>
                <label>
                  Start no earlier than
                  <input
                    type="datetime-local"
                    value={start}
                    onChange={(e) => {
                      setStart(e.target.value)
                      setNotice('')
                    }}
                  />
                </label>
                <p>
                  Times use your local time zone. A single printer must fit the whole order. Automatic
                  planning can split copies across compatible printers.
                </p>
                {(start || printer) && (
                  <Button variant="secondary" onClick={reset}>
                    Reset options
                  </Button>
                )}
              </section>
              <section className="sc-panel">
                <div className="sc-flex">
                  <h2 aria-live="polite">
                    {query.isPlaceholderData
                      ? 'Checking availability…'
                      : queued && !plan.token && !printer && !start
                        ? 'Approved windows'
                        : 'Proposed windows'}
                  </h2>
                  {!!quantity && (
                    <span className="sc-tag">
                      {quantity} {quantity === 1 ? 'copy' : 'copies'}
                    </span>
                  )}
                </div>
                {plan.proposed.map((w) => (
                  <div className="sc-slot" key={w.printer_id + w.start}>
                    <div className="sc-flex">
                      <b>
                        <Printer size={16} />
                        {w.printer}
                      </b>
                      <strong>× {w.quantity}</strong>
                    </div>
                    <strong>{period(w.start, w.end)}</strong>
                    <small>
                      {w.profile.replace('virtual-dev-', '').replace('-dev-', ' · ').toUpperCase()} · Item{' '}
                      {w.item_id.slice(0, 8)}
                    </small>
                  </div>
                ))}
                {finish && (
                  <div className="sc-flex">
                    <span>Estimated finish</span>
                    <strong>{format(finish)}</strong>
                  </div>
                )}
                <p>{plan.message}</p>
                {plan.token && (
                  <Button
                    disabled={query.isFetching || query.isPlaceholderData}
                    onClick={() => setReview(plan)}
                  >
                    {queued ? 'Review reassignment' : 'Approve schedule'}
                    <ChevronRight size={16} />
                  </Button>
                )}
              </section>
            </div>
          )}
          {!!plan.history.length && (
            <section className="sc-panel">
              <h2>
                <History size={18} />
                Assignment history
              </h2>
              {plan.history.map((h) => (
                <article className="sc-log" key={h.revision + h.start + h.printer_id}>
                  <div className="sc-flex">
                    <strong>
                      v{h.revision} · {h.printer} × {h.quantity}
                    </strong>
                    <span className="sc-tag">{h.status}</span>
                  </div>
                  <p>{period(h.start, h.end)}</p>
                  <p>{h.reason}</p>
                  <small>
                    {h.owner} · {format(h.approved_at)}
                  </small>
                </article>
              ))}
              {(offset > 0 || plan.more_history) && (
                <div className="sc-flex">
                  <Button variant="secondary" disabled={!offset} onClick={() => setOffset(offset - 20)}>
                    Newer
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={!plan.more_history}
                    onClick={() => setOffset(offset + 20)}
                  >
                    Older
                  </Button>
                </div>
              )}
            </section>
          )}
        </>
      )}
      {review && (
        <ApprovalDialog
          plan={review}
          start={stamp}
          printer={printer}
          close={() => setReview(null)}
          done={(msg) => {
            setReview(null)
            reset()
            setNotice(msg)
          }}
        />
      )}
    </>
  )
}
