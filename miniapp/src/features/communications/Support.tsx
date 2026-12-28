import { useCopy } from '../../i18n/language'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ChevronRight, MessagesSquare, CheckCircle2, Send, Plus, ArrowUpRight } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { LoadingState, ErrorState, EmptyState } from '../../components/ui/States'
import { format } from '../../lib/datetime'
import { Header, Pager } from './shared'
import { deskPath, home, resourceId, useDecision, useDesk, type Schema } from './desk'

type Topic = Schema['Topic']
function title(t: Topic, copy: (key: string) => string) {
  return copy(t.stage === 'design' ? 'Design' : 'Printing') + ' #' + t.id.slice(0, 8)
}
function state(t: Topic, owner: boolean) {
  if (t.state === 'new') return 'Start conversation'
  if (t.state === 'resolved') return 'Resolved'
  if ((t.state === 'owner') === owner) return 'Your turn'
  return owner ? 'Waiting for customer' : 'Waiting for workshop'
}
const views = { open: 'Open', waiting: 'Your turn', resolved: 'Resolved', new: 'New' }
function List({ owner }: { owner: boolean }) {
  const copy = useCopy()

  const [view, set] = useState('open')
  const [offset, page] = useState(0)
  const q = useDesk<Schema['Topics']>(`/support?view=${view}&offset=${offset}`)
  return (
    <>
      <Header
        title={copy('Support')}
        back={home(owner)}
        caption={owner ? copy('Workshop') : copy('Home')}
        refresh={() => void q.refetch()}
      />
      <p>
        {owner
          ? copy('Reply to customers about a specific request.')
          : copy('Message the workshop privately about a submitted request.')}
      </p>
      <div className="desk-tabs">
        {Object.entries(views).map(([key, value]) => (
          <button
            key={key}
            aria-pressed={view === key}
            onClick={() => {
              set(key)
              page(0)
            }}
          >
            {copy(value)}
          </button>
        ))}
      </div>
      {q.isError ? (
        <ErrorState onRetry={() => void q.refetch()} />
      ) : !q.data ? (
        <LoadingState />
      ) : (
        <>
          <section className="desk-panel">
            {!q.data.items.length && (
              <EmptyState
                icon={MessagesSquare}
                title={view === 'new' ? copy('No other requests') : copy('No conversations here')}
                description={
                  view === 'new'
                    ? copy('Each submitted request has one conversation.')
                    : copy('Choose New to start a conversation about a request.')
                }
              />
            )}
            {q.data.items.map((t) => (
              <Link key={t.id} className="desk-row" to={home(owner) + '/support/' + t.id}>
                <span className="desk-symbol">{view === 'new' ? <Plus /> : <MessagesSquare />}</span>
                <div className="desk-copy">
                  <small>{format(t.updated_at)}</small>
                  <strong>
                    {t.customer && (
                      <>
                        <bdi>{t.customer}</bdi> ·
                      </>
                    )}
                    {title(t, copy)}
                  </strong>
                  <span className="desk-status">{copy(state(t, owner))}</span>
                </div>
                <ChevronRight size={18} />
              </Link>
            ))}
          </section>
          <Pager offset={offset} set={page} more={q.data.more} />
        </>
      )}
      <Link className="desk-link" to={home(owner) + '/notifications'}>
        {copy('View notifications')} <ChevronRight size={16} />
      </Link>
    </>
  )
}

function Thread({ id, owner }: { id: string; owner: boolean }) {
  const copy = useCopy()

  const [pages, setPages] = useState<number[]>([])
  const before = pages.at(-1)
  const path = `/support/${id}` as const
  const q = useDesk<Schema['Conversation']>(before ? `${path}?before=${before}` : path)
  const [draft, setDraft] = useState('')
  const [confirm, setConfirm] = useState<number>()
  const d = useDecision()
  const data = q.data
  const t = data?.topic
  const target = t && deskPath(t.path, owner)
  function submit(action: 'reply' | 'resolve', version: number) {
    void d.post(path, { action, version, message: action === 'reply' ? draft.trim() : '' }, () => {
      setDraft('')
      setConfirm(undefined)
    })
  }
  return (
    <>
      <Header
        title={t ? title(t, copy) : copy('Conversation')}
        back={home(owner) + '/support'}
        caption={copy('Support')}
        refresh={() => void q.refetch()}
      />
      {q.isError ? (
        <ErrorState
          title={copy('Conversation unavailable')}
          description={copy('Check the request and try again.')}
          onRetry={() => void q.refetch()}
        />
      ) : !data || !t ? (
        <LoadingState />
      ) : (
        <section className="desk-panel desk-pad">
          <div className="desk-line">
            <strong>
              <bdi>{t.customer ?? copy('Workshop support')}</bdi>
            </strong>
            {target && (
              <Link to={target}>
                {copy('View')} {copy(target.includes('/orders/') ? 'order' : 'request')}{' '}
                <ArrowUpRight size={16} />
              </Link>
            )}
          </div>
          <small>
            {copy(state(t, owner))} {copy('· Simulation')}
          </small>
          {data.older && (
            <Button variant="ghost" onClick={() => setPages([...pages, data.messages[0]!.sequence])}>
              {copy('Older messages')}
            </Button>
          )}
          <div className="desk-chat" aria-live="polite">
            {data.messages.length === 0 && (
              <p>
                {copy(
                  'Start a private conversation about this request. Only the customer and workshop can read it.',
                )}
              </p>
            )}
            {data.messages.map((entry) => {
              const mine = (entry.author_role === 'owner') === owner
              return (
                <article
                  key={entry.sequence}
                  data-mine={mine}
                  className={entry.resolved ? 'desk-resolved' : 'desk-bubble'}
                >
                  <small>
                    {mine ? copy('You') : owner ? copy('Customer') : copy('Workshop')} ·{' '}
                    {format(entry.created_at)}
                  </small>
                  {entry.resolved ? (
                    <strong>{copy('Conversation resolved')}</strong>
                  ) : (
                    <p dir="auto">{entry.body}</p>
                  )}
                </article>
              )
            })}
          </div>
          {before ? (
            <Button variant="secondary" onClick={() => setPages(pages.slice(0, -1))}>
              {copy('Newer messages')}
            </Button>
          ) : (
            <form
              className="desk-compose"
              onSubmit={(e) => {
                e.preventDefault()
                if (draft.trim()) submit('reply', t.version)
              }}
            >
              <label htmlFor="support-text">
                {t.state === 'resolved' ? copy('Send a message to reopen') : copy('Message')}
              </label>
              <textarea
                id="support-text"
                value={draft}
                disabled={d.busy}
                maxLength={1500}
                required
                rows={3}
                placeholder={copy('Write a message…')}
                onChange={(e) => {
                  setDraft(e.target.value)
                  setConfirm(undefined)
                }}
              />
              <small>{copy('Keep passwords, bank details and payment proofs out of chat.')}</small>
              {d.error && <p role="alert">{copy(d.error)}</p>}
              {confirm !== undefined && confirm === t.version ? (
                <>
                  <strong>{copy('Resolve this conversation?')}</strong>
                  <p>{copy('Both sides can reopen it by replying.')}</p>
                  <div className="desk-line">
                    <Button variant="secondary" disabled={d.busy} onClick={() => setConfirm(undefined)}>
                      {copy('Cancel')}
                    </Button>
                    <Button disabled={d.busy} onClick={() => submit('resolve', confirm)}>
                      {copy('Confirm resolution')}
                    </Button>
                  </div>
                </>
              ) : (
                <div className="desk-line">
                  {t.state !== 'resolved' && t.version > 0 ? (
                    <Button
                      variant="ghost"
                      disabled={!!draft || d.busy}
                      onClick={() => setConfirm(t.version)}
                    >
                      <CheckCircle2 size={16} />
                      {copy('Resolve')}
                    </Button>
                  ) : (
                    <span />
                  )}
                  <Button disabled={d.busy || !draft.trim()} type="submit">
                    <Send size={16} /> {copy('Send message')}
                  </Button>
                </div>
              )}
            </form>
          )}
        </section>
      )}
    </>
  )
}
export default function Support({ owner }: { owner: boolean }) {
  const copy = useCopy()

  const { requestId } = useParams()
  if (requestId && !resourceId.test(requestId))
    return <Link to={home(owner) + '/support'}>{copy('Return to support')}</Link>
  return (
    <div className="desk">
      {requestId ? <Thread key={requestId} owner={owner} id={requestId} /> : <List owner={owner} />}
    </div>
  )
}
