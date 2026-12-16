import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { AlertTriangle, CalendarCheck, X } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { localTime, period, useSave, type Fleet, type Machine, type Plan, type Schema } from './shared'

type Controls = { close: () => void; done: (message: string) => void }
function Sheet({
  title,
  busy,
  close,
  submit,
  error,
  label,
  children,
}: {
  title: string
  busy: boolean
  close: () => void
  submit: (form: FormData) => void
  error: string
  label: string
  children: ReactNode
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  function confirm(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    submit(new FormData(e.currentTarget))
  }
  return (
    <dialog
      className="sheet sc-sheet"
      ref={dialog}
      aria-labelledby="calendar-dialog"
      onClose={close}
      onCancel={(e) => {
        if (busy) e.preventDefault()
      }}
    >
      <form onSubmit={confirm}>
        <header className="sc-flex">
          <div>
            <div className="eyebrow">Simulation</div>
            <h2 id="calendar-dialog">{title}</h2>
          </div>
          <button type="button" aria-label="Close" className="icon-button" disabled={busy} onClick={close}>
            <X />
          </button>
        </header>
        <fieldset disabled={busy}>
          {children}
          <label>
            Decision note
            <input
              name="reason"
              placeholder="Why are you making this change?"
              required
              minLength={4}
              maxLength={500}
            />
          </label>
        </fieldset>
        <footer>
          {error && <p role="alert">{error}</p>}
          <div className="sc-flex">
            <Button disabled={busy} variant="secondary" onClick={close}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? 'Saving…' : label}
            </Button>
          </div>
        </footer>
      </form>
    </dialog>
  )
}
export type ShiftEdit = { printer?: Machine; maintenance?: boolean }
export function ShiftDialog({ fleet, edit, close, done }: Controls & { fleet: Fleet; edit: ShiftEdit }) {
  const { printer, maintenance } = edit
  const { busy, error, setError, save } = useSave()
  const [modelId, setModelId] = useState(fleet.models[0]?.id ?? '')
  const model = fleet.models.find((m) => m.id === modelId)
  const current = printer && Date.parse(printer.end) > Date.parse(fleet.server_time) ? printer : null
  const [start, setStart] = useState(() =>
    localTime(new Date(current?.start ?? Math.ceil((Date.now() + 60000) / 900000) * 900000)),
  )
  const [end, setEnd] = useState(() =>
    localTime(new Date(current?.end ?? new Date(start).getTime() + 8 * 3600000)),
  )
  const title = maintenance ? 'Pause printer' : printer ? 'Set available shift' : 'Add virtual printer'
  function submit(data: FormData) {
    const reason = String(data.get('reason')).trim()
    if (reason.length < 4) return setError('Enter a decision note of at least four characters.')
    if (printer && maintenance) {
      void save(
        '/owner/printers/shifts',
        { printer_id: printer.id, version: printer.version, status: 'maintenance', reason },
        () => done(printer.name + ' moved to maintenance.'),
      )
      return
    }
    if (new Date(end) <= new Date(start) || new Date(end) <= new Date())
      return setError('Choose an end time after the start and in the future.')
    const shift = {
      window_start: new Date(start).toISOString(),
      window_end: new Date(end).toISOString(),
      reason,
    }
    if (printer) {
      void save(
        '/owner/printers/shifts',
        { ...shift, status: 'ready', printer_id: printer.id, version: printer.version },
        () => done('Available shift saved.'),
      )
    } else {
      void save(
        '/owner/printers',
        {
          ...shift,
          model_id: modelId,
          display_name: String(data.get('name')).trim(),
          material: data.get('material') as Schema['NewPrinter']['material'],
        },
        () => done('Virtual printer added.'),
      )
    }
  }
  return (
    <Sheet
      title={title}
      label={maintenance ? 'Pause printer' : printer ? 'Save shift' : 'Add printer'}
      close={close}
      busy={busy}
      error={error}
      submit={submit}
    >
      {printer ? (
        <strong>{printer.name}</strong>
      ) : (
        <>
          <label>
            Printer name
            <input name="name" placeholder="Studio 01" required minLength={2} maxLength={48} />
          </label>
          <label>
            Model class
            <select value={modelId} onChange={(e) => setModelId(e.target.value)} required>
              {fleet.models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          </label>
          {model && (
            <p>
              {model.build.join(' × ')} mm build area · {model.nozzle} mm nozzle
            </p>
          )}
          <label>
            Compatible filament
            <select name="material" key={modelId}>
              {model && model.materials.length > 1 && <option value="both">PLA and PETG</option>}
              {model?.materials.map((m) => (
                <option value={m} key={m}>
                  {m.slice(4).toUpperCase()} only
                </option>
              ))}
            </select>
          </label>
        </>
      )}
      {maintenance ? (
        <div className="sc-warning">
          <AlertTriangle size={17} />
          <p>
            {printer?.affected_orders || 0} {printer?.affected_orders === 1 ? 'order' : 'orders'} affected at
            last refresh. Pausing releases reservations for unpaid orders. Paid orders move to owner hold and
            keep their filament. Existing assignments will need new approval.
          </p>
        </div>
      ) : (
        <>
          <label>
            Shift starts
            <input type="datetime-local" required value={start} onChange={(e) => setStart(e.target.value)} />
          </label>
          <label>
            Shift ends
            <input type="datetime-local" required value={end} onChange={(e) => setEnd(e.target.value)} />
          </label>
          <div className="sc-presets">
            {[4, 8, 12, 24].map((hours) => (
              <button
                type="button"
                key={hours}
                disabled={!start}
                onClick={() => setEnd(localTime(new Date(new Date(start).getTime() + hours * 3600000)))}
              >
                {hours} h
              </button>
            ))}
          </div>
          <p>Local time · Up to 7 days per shift. Allow 15 minutes for checkout before the first print.</p>
        </>
      )}
    </Sheet>
  )
}
export function ApprovalDialog({
  plan,
  printer,
  start,
  done,
  close,
}: Controls & { plan: Plan; printer: string; start: string }) {
  const { error, busy, save, setError } = useSave()
  const queued = plan.state === 'queued'
  function submit(data: FormData) {
    const reason = String(data.get('reason')).trim()
    if (reason.length < 4) return setError('Enter a decision note of at least four characters.')
    if (!plan.token) return
    void save(
      `/owner/jobs/${plan.order_id}/assignments`,
      {
        token: plan.token,
        order_version: plan.order_version,
        revision: plan.revision,
        printer_id: printer || null,
        start_at: start || null,
        reason,
      },
      () =>
        done(
          queued
            ? 'Assignment updated. Previous windows are in history.'
            : 'Schedule approved. Added to the simulation queue.',
        ),
    )
  }
  return (
    <Sheet
      title={queued ? 'Review reassignment' : 'Review assignment'}
      submit={submit}
      label={queued ? 'Confirm change' : 'Confirm schedule'}
      error={error}
      busy={busy}
      close={close}
    >
      <div className="sc-callout">
        <CalendarCheck size={19} />
        <div>
          <strong>
            {plan.customer} · #{plan.order_id.slice(0, 8)}
          </strong>
          <p>{plan.title}</p>
        </div>
      </div>
      {plan.proposed.map((w) => (
        <div key={w.printer_id + w.start}>
          <strong>
            {w.printer} · {w.quantity} {w.quantity === 1 ? 'copy' : 'copies'}
          </strong>
          <p>{period(w.start, w.end)}</p>
        </div>
      ))}
      <p>
        {queued ? 'This will replace the current assignment and keep its history. ' : ''}Approval queues a
        test order. No physical printer will start.
      </p>
    </Sheet>
  )
}
