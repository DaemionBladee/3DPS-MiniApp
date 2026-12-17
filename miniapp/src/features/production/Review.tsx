import { useState, useRef } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { DecisionSheet } from '../../components/ui/DecisionSheet'
import { apiRequest, ApiError } from '../../lib/api/client'
import { period } from '../../lib/datetime'
import { useAuth } from '../auth/context'
import { decision, label, type Selection, type Schema } from './work'

function Inspection({ total }: { total: number }) {
  const [counts, setCounts] = useState({ passed: '', rework: '0', rejected: '0' })
  const remaining = total - Number(counts.passed) - Number(counts.rework) - Number(counts.rejected)
  return (
    <>
      <p>
        {total === 1 ? 'Inspect the finished unit.' : 'Inspect all ' + total + ' finished units.'} Only passed
        units count toward fulfillment. The decision is permanent.
      </p>
      <div className="work-numbers">
        {(['passed', 'rework', 'rejected'] as const).map((k) => (
          <label key={k}>
            {k === 'passed' ? 'Passed' : k === 'rework' ? 'Rework' : 'Rejected'}
            <input
              name={k}
              value={counts[k]}
              required
              type="number"
              min={0}
              max={total}
              step={1}
              inputMode="numeric"
              onChange={(e) => setCounts({ ...counts, [k]: e.target.value })}
            />
          </label>
        ))}
      </div>
      <p className="work-count" role="status">
        {remaining === 0
          ? 'All units accounted for'
          : remaining > 0
            ? remaining + ' left to inspect'
            : -remaining + (remaining === -1 ? ' extra unit' : ' extra units')}
      </p>
    </>
  )
}

function ReviewFields({ action, work, job }: Selection) {
  const pickup = work.progress.method === 'pickup'
  switch (action) {
    case 'start':
      return (
        <p>Log a manual simulation start against this approved window. No physical printer will start.</p>
      )
    case 'pause':
      return (
        <p>
          Keep the reservation while paused. Resume before the approved window ends or cancel this attempt.
        </p>
      )
    case 'resume':
      return <p>Resume this simulation using the existing reservation.</p>
    case 'reprint':
      return (
        job?.retry && (
          <>
            <div className="sc-slot">
              <strong>
                {job.retry.quantity} replacement {job.retry.quantity === 1 ? 'unit' : 'units'} ·{' '}
                {job.retry.grams} g
              </strong>
              {job.retry.printer}
              <br />
              {period(job.retry.start, job.retry.end)}
            </div>
            <p>
              Approve the new time and filament reservation. Previous results and costs remain recorded. Start
              the replacement separately.
            </p>
          </>
        )
      )
    case 'inspect':
      return job && <Inspection total={job.completed} />
    case 'finish':
    case 'fail':
    case 'cancel':
      return (
        job && (
          <>
            {action === 'fail' ? (
              <>
                <label>
                  Finished units before failure
                  <input
                    name="completed"
                    type="number"
                    inputMode="numeric"
                    min="0"
                    max={job.quantity - 1}
                    step="1"
                    required
                  />
                </label>
                <label>
                  Downtime (minutes)
                  <input
                    name="downtime"
                    min={0}
                    max={10080}
                    step={1}
                    inputMode="numeric"
                    type="number"
                    placeholder="Optional"
                  />
                </label>
              </>
            ) : (
              <p>
                {action === 'finish'
                  ? (job.quantity === 1
                      ? 'Send the finished unit to quality control.'
                      : 'Send all ' + job.quantity + ' units to quality control.') +
                    ' Report a failure if any work is unfinished.'
                  : 'Cancel this attempt and release its time. Reprints need separate approval.'}
              </p>
            )}
            {job.status !== 'queued' && (
              <>
                <p>
                  {job.available} g reserved for this item. Enter only additional usage. Already recorded{' '}
                  {job.grams} g of parts and {job.waste} g of waste.
                </p>
                <div className="work-numbers">
                  {['grams', 'waste'].map((k) => (
                    <label key={k}>
                      {k === 'grams' ? 'Part weight (g)' : 'Waste (g)'}
                      <input
                        name={k}
                        required
                        inputMode="decimal"
                        pattern="[0-9]+([.][0-9]{1,3})?"
                        placeholder="0.000"
                        maxLength={12}
                      />
                    </label>
                  ))}
                </div>
                <p>
                  Measured usage posts to stock immediately. Unused material is released when this item’s
                  attempts end.
                </p>
              </>
            )}
          </>
        )
      )
    case 'prepare':
      return <p>All units passed inspection. Prepare the order for {pickup ? 'pickup' : 'delivery'}.</p>
    case 'dispatch':
      return (
        <label>
          {pickup ? 'Pickup location and hours' : 'Carrier and tracking reference'}
          <input
            name="details"
            required
            minLength={4}
            maxLength={500}
            placeholder={pickup ? 'Collection point and time' : 'Carrier · tracking ID'}
          />
          <small>Visible to the customer</small>
        </label>
      )
    case 'handover':
      return (
        <p>
          Confirm only after the customer has received the order. Record the recipient or delivery
          confirmation in the private note.
        </p>
      )
    case 'close':
      return <p>Handover has been recorded. This closes the order and moves it to Completed.</p>
    case 'release_design':
      return (
        <>
          <strong>Approved version {work.progress.design_version}</strong>
          <p>{work.scope}</p>
          <p>
            {work.digital
              ? 'Grant this customer access to ' + work.release_name + ' and close the design stage.'
              : 'The agreement covers manufacturing only. Complete this design without granting file access.'}
          </p>
        </>
      )
  }
}

export function Review({
  selection,
  close,
  done,
}: {
  selection: Selection
  close: () => void
  done: (message: string) => void
}) {
  const { session } = useAuth()
  const cache = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const retry = useRef({ body: '', key: '' })
  const { work, job, action } = selection
  const title = label(action, work)
  async function save(form: FormData) {
    if (!session || busy) return
    let body: string
    try {
      body = JSON.stringify(decision(selection, form))
    } catch (err) {
      return setError(err instanceof Error ? err.message : 'Check the form.')
    }
    setBusy(true)
    if (body !== retry.current.body) retry.current = { body, key: crypto.randomUUID() }
    try {
      await apiRequest<Schema['WorkResult']>(`/owner/production/${work.order_id}`, {
        method: 'POST',
        body,
        idempotencyKey: retry.current.key,
        csrfToken: session.csrf_token,
      })
      await Promise.all(
        ['work', 'schedule', 'orders', 'stock', 'design', 'design-projects'].map((key) =>
          cache.invalidateQueries({ queryKey: [key] }),
        ),
      )
      done(
        action === 'reprint'
          ? 'Reprint approved. The new attempt is queued.'
          : action === 'fail'
            ? 'Failure recorded. No reprint was started.'
            : 'Decision saved.',
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save. Check your connection and try again.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <DecisionSheet
      title={title}
      label="Confirm decision"
      close={close}
      busy={busy}
      error={error}
      submit={(f) => void save(f)}
    >
      <div className="sc-slot">
        <strong>
          {work.customer} · #{work.order_id.slice(0, 8)}
        </strong>
        {job && (
          <span>
            {job.item} · Attempt {job.attempt}
          </span>
        )}
      </div>
      <ReviewFields {...selection} />
    </DecisionSheet>
  )
}
