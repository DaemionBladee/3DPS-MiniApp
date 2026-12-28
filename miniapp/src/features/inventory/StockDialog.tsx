import { useCopy } from '../../i18n/language'
import { useQueryClient } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Button } from '../../components/ui/Button'
import { ApiError, apiRequest } from '../../lib/api/client'
import { base, events, free, weight, type Edit, type Schema } from './stock'
import { price } from '../quotations/shared'

type Props = { edit: Edit; csrf: string; close: () => void; saved: (id: string) => void }
type Body = Schema['ReceiveSpool' | 'Adjustment' | 'RecordUse' | 'ReorderPoint']
const titles = {
  spools: 'Receive spool',
  usage: 'Record usage',
  adjustments: 'Adjust stock',
  minimum: 'Edit minimum',
}
function Grams({
  label,
  name = 'grams',
  initial,
  optional = false,
}: {
  label: string
  name?: string
  initial?: string
  optional?: boolean
}) {
  const copy = useCopy()

  return (
    <label>
      {copy(label)}
      <input
        name={name}
        inputMode="decimal"
        placeholder="0"
        pattern="(0|[1-9][0-9]{0,7})([.][0-9]{1,3})?"
        title={copy('Enter grams with up to three decimal places')}
        required={!optional}
        defaultValue={initial}
      />
    </label>
  )
}
function Receipt() {
  const copy = useCopy()

  const [pla, setPla] = useState(true)
  return (
    <>
      <label>
        {copy('Receipt type')}{' '}
        <select name="kind">
          <option value="purchase">{copy('New purchase')}</option>
          <option value="opening_stock">{copy('Opening stock')}</option>
        </select>
      </label>
      <div className="stock-pair">
        <label>
          {copy('Spool label')}{' '}
          <input
            name="label"
            required
            maxLength={48}
            placeholder="PLA-001"
            pattern="[a-zA-Z0-9][a-zA-Z0-9._\-]*"
            title={copy('Use letters, digits, dots, underscores or hyphens')}
          />
        </label>
        <label>
          {copy('Location')} <input name="location" required maxLength={80} placeholder={copy('Shelf A')} />
        </label>
        <label>
          {copy('Material')}{' '}
          <select name="material_key" onChange={(e) => setPla(e.target.value === 'dev-pla')}>
            <option value="dev-pla">PLA</option>
            <option value="dev-petg">PETG</option>
          </select>
        </label>
        <label>
          {copy('Color')}{' '}
          <select name="color_key">
            {pla && <option value="dev-white">{copy('White')}</option>}
            <option value="dev-black">{copy('Black')}</option>
          </select>
        </label>
        <label>
          {copy('Brand')} <input name="brand" required maxLength={80} placeholder={copy('Filament brand')} />
        </label>
        <label>
          {copy('Diameter (mm)')}{' '}
          <select name="diameter_mm">
            <option>1.75</option>
            <option>2.85</option>
          </select>
        </label>
        <Grams label={copy('Net filament (g)')} />
        <Grams label={copy('Tare (g, optional)')} name="tare_grams" optional />
      </div>
      <p>{copy('Exclude the empty reel from net weight. Current print profiles use 1.75 mm filament.')}</p>
      <div className="stock-pair">
        <label>
          {copy('Total cost (MMK)')}{' '}
          <input
            name="cost_total"
            required
            pattern="0|[1-9][0-9]{0,14}"
            inputMode="numeric"
            placeholder="0"
          />
        </label>
        <Grams name="minimum_g" label={copy('Minimum (g)')} initial="200" />
      </div>
      <p>{copy('The minimum applies to a new variant. Matching spools share their existing threshold.')}</p>
      <details>
        <summary>{copy('Supplier details (optional)')}</summary>
        <div className="stock-pair">
          <label>
            {copy('Supplier')} <input name="supplier" maxLength={80} />
          </label>
          <label>
            {copy('Contact')} <input name="contact" maxLength={80} />
          </label>
        </div>
      </details>
    </>
  )
}
function Fields({ edit }: { edit: Edit }) {
  const copy = useCopy()

  const [kind, setKind] = useState('count')
  if (edit.action === 'spools') return <Receipt />
  const r = edit.spool
  return (
    <>
      <div className="stock-info">
        <strong>
          {r.label} · {r.material}
        </strong>
        <small>
          {weight(r.on_hand)} {copy('on hand ·')} {weight(r.reserved)} {copy('reserved')}
        </small>
      </div>
      {edit.action === 'minimum' ? (
        <>
          <p>
            {copy(
              'Alert when available filament across this brand, material, color and diameter reaches the minimum.',
            )}
          </p>
          <Grams name="minimum_g" label={copy('Minimum available (g)')} initial={r.minimum_g} />
        </>
      ) : edit.action === 'usage' ? (
        <>
          <p>
            {copy('Order #')}
            {edit.allocation.order_id.slice(0, 8)} {copy('· Item')}{' '}
            {edit.allocation.order_item_id.slice(0, 8)}
            {copy('. Up to')} {weight(edit.allocation.remaining_grams)} {copy('reserved here.')}
          </p>
          <div className="stock-pair">
            <Grams label={copy('Part weight (g)')} />
            <Grams label={copy('Waste (g)')} name="wasted_grams" initial="0" />
          </div>
          <p>
            {copy(
              'Enter part weight and waste separately. Both reduce the reservation and on-hand weight once.',
            )}
          </p>
        </>
      ) : (
        <>
          <label>
            {copy('Operation')}{' '}
            <select name="kind" value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="count">{copy('Stocktake · set measured weight')}</option>
              <option value="waste">{copy('Discard waste')}</option>
              <option value="return">{copy('Return to stock')}</option>
              <option value="add">{copy('Correction · add')}</option>
              <option value="remove">{copy('Correction · subtract')}</option>
            </select>
          </label>
          <Grams
            key={kind}
            label={kind === 'count' ? copy('Measured net weight (g)') : copy('Quantity (g)')}
          />
          <p>
            {kind === 'count'
              ? copy('Include reserved filament. Exclude the empty reel') +
                (r.tare_grams ? ' (' + weight(r.tare_grams) + ')' : '') +
                '.'
              : kind === 'waste'
                ? copy('For unreserved waste only. Record print waste with the reservation.')
                : copy('Only available stock can be removed.')}
          </p>
        </>
      )}
    </>
  )
}

function prepare(edit: Edit, data: FormData): { body: Body; review: string[][] } {
  const read = (field: string) => String(data.get(field) ?? '').trim()
  const reason = read('reason')
  if (reason.length < 4) throw new Error('Enter a reason with at least four characters.')
  const grams = read('grams')
  if (edit.action === 'spools') {
    const b: Schema['ReceiveSpool'] = {
      kind: read('kind') as Schema['ReceiveSpool']['kind'],
      label: read('label'),
      location: read('location'),
      brand: read('brand'),
      material_key: read('material_key') as Schema['ReceiveSpool']['material_key'],
      color_key: read('color_key') as Schema['ReceiveSpool']['color_key'],
      diameter_mm: read('diameter_mm') as Schema['ReceiveSpool']['diameter_mm'],
      grams,
      minimum_g: read('minimum_g'),
      cost_total: read('cost_total'),
      tare_grams: read('tare_grams') || null,
      supplier: read('supplier') || null,
      contact: read('contact') || null,
      reason,
    }
    if (!Number(grams) || !b.brand || !b.location)
      throw new Error('Enter a brand, location and positive net weight.')
    if (b.contact && !b.supplier) throw new Error('Include the supplier name with the contact.')
    return {
      body: b,
      review: [
        ['Spool', b.label.toUpperCase() + ' · ' + b.location],
        [
          'Variant',
          b.brand +
            ' · ' +
            b.material_key.slice(4).toUpperCase() +
            ' · ' +
            b.color_key.slice(4) +
            ' · ' +
            b.diameter_mm +
            ' mm',
        ],
        [events[b.kind] ?? 'Receipt', '+' + weight(grams)],
        ['Cost', price(b.cost_total, 'MMK')],
        ['Supplier', b.supplier || 'Unspecified'],
        ['New variant minimum', weight(b.minimum_g)],
      ],
    }
  }
  const r = edit.spool
  const common = { spool_id: r.id, version: r.version, reason }
  if (edit.action === 'minimum')
    return {
      body: { ...common, version: r.variant_version, minimum_g: read('minimum_g') },
      review: [
        ['Current minimum', weight(r.minimum_g)],
        ['New minimum', weight(read('minimum_g'))],
      ],
    }
  let delta: number
  let body: Body
  const review = [
    ['Spool', r.label],
    ['On hand', weight(r.on_hand)],
  ]
  if (edit.action === 'usage') {
    const wasted_grams = read('wasted_grams')
    delta = -Number((Number(grams) + Number(wasted_grams)).toFixed(3))
    if (!delta || -delta > Number(edit.allocation.remaining_grams))
      throw new Error('Total usage must be positive and within the reservation.')
    body = { ...common, grams, wasted_grams, reservation_id: edit.allocation.id }
    review.push(
      ['Part weight', weight(grams)],
      ['Waste', weight(wasted_grams)],
      ['Remaining reservation', weight(Number(edit.allocation.remaining_grams) + delta)],
    )
  } else {
    const kind = read('kind') as Schema['Adjustment']['kind']
    delta =
      kind === 'count'
        ? Number(grams) - Number(r.on_hand)
        : Number(grams) * (['waste', 'remove'].includes(kind) ? -1 : 1)
    if (!delta && kind !== 'count') throw new Error('Enter a positive quantity.')
    if (Number((free(r) + delta).toFixed(3)) < 0)
      throw new Error('This would remove reserved or unavailable filament.')
    body = { ...common, grams, kind }
    review.push(['Operation', events[kind] ?? kind])
  }
  return {
    body,
    review: [
      ...review,
      ['Change', (delta > 0 ? '+' : '') + weight(delta)],
      ['New on hand', weight(Number(r.on_hand) + delta)],
    ],
  }
}

const conflicts: Record<string, string> = {
  duplicate_label: 'This label is already in use. Give each spool its own label.',
  supplier_exists:
    'This supplier has different contact details. Leave the contact blank to use the saved supplier.',
  invalid_usage: 'The reservation changed. Close this form and check the remaining weight.',
  protected_stock: 'Some filament is now reserved. Check the available weight and try again.',
  stock_changed: 'Stock changed. Close this form and refresh the spool.',
  variant_changed: 'The minimum changed. Close this form and refresh the spool.',
}
export default function StockDialog({ edit, csrf, close, saved }: Props) {
  const copy = useCopy()

  const client = useQueryClient()
  const dialog = useRef<HTMLDialogElement>(null)
  const [pending, setPending] = useState<ReturnType<typeof prepare> | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const key = useRef({ payload: '', id: '' })
  useEffect(() => {
    const el = dialog.current
    el?.showModal()
  }, [])
  useEffect(() => {
    if (error) dialog.current?.querySelector('[role=alert]')?.scrollIntoView({ block: 'center' })
  }, [error])
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (busy) return
    setError('')
    try {
      if (!pending) {
        setPending(prepare(edit, new FormData(e.currentTarget)))
        dialog.current?.scrollTo(0, 0)
        return
      }
      const payload = JSON.stringify(pending.body)
      if (key.current.payload !== payload) key.current = { payload, id: crypto.randomUUID() }
      setBusy(true)
      const result = await apiRequest<Schema['StockResult']>(`${base}/${edit.action}`, {
        method: 'POST',
        body: payload,
        idempotencyKey: key.current.id,
        csrfToken: csrf,
      })
      await client.invalidateQueries({ queryKey: ['stock'] })
      saved(result.spool_id)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? (conflicts[err.code] ??
              (err.status === 422 ? 'Check the entered values and reason.' : err.message))
          : err instanceof Error
            ? err.message
            : 'Unable to save. Please try again.',
      )
    } finally {
      setBusy(false)
    }
  }
  return (
    <dialog
      ref={dialog}
      className="sheet stock-dialog"
      aria-labelledby="stock-edit"
      onClose={close}
      onCancel={(e) => {
        if (busy) e.preventDefault()
      }}
    >
      <form onSubmit={(e) => void submit(e)}>
        <header className="stock-flex">
          <div>
            <div className="eyebrow">
              {copy('Simulation ·')} {pending ? copy('Review') : copy('Inventory')}
            </div>
            <h2 id="stock-edit">{copy(titles[edit.action])}</h2>
          </div>
          <button
            type="button"
            aria-label={copy('Close')}
            className="icon-button"
            disabled={busy}
            onClick={close}
          >
            <X />
          </button>
        </header>
        <fieldset hidden={!!pending} disabled={!!pending}>
          <Fields edit={edit} />
          <label>
            {copy('Reason')}{' '}
            <input
              name="reason"
              required
              minLength={4}
              maxLength={500}
              placeholder={copy('Reference or reason for the entry')}
            />
          </label>
        </fieldset>
        {pending && (
          <div className="stock-review">
            <dl>
              {[...pending.review, ['Reason', pending.body.reason]].map(([k, v]) => (
                <div className="stock-flex" key={k}>
                  <dt>{copy(k ?? '')}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            <p>{copy('Saved entries stay in stock history. Corrections require a new entry.')}</p>
          </div>
        )}
        {error && <p role="alert">{copy(error)}</p>}
        <footer>
          {pending && (
            <Button
              variant="secondary"
              disabled={busy}
              onClick={() => {
                setPending(null)
                setError('')
              }}
            >
              {copy('Edit')}
            </Button>
          )}
          <Button type="submit" disabled={busy}>
            {busy ? copy('Saving…') : pending ? copy('Confirm entry') : copy('Review entry')}
          </Button>
        </footer>
      </form>
    </dialog>
  )
}
