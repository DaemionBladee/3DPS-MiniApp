import { useCopy } from '../../i18n/language'
import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Button } from '../../components/ui/Button'
import { price, type Schema, type Submit } from './shared'

export function Editor({
  doc,
  review,
  submit,
  busy,
  stale,
  onCancel,
}: {
  doc: Schema['PrivateDocument']
  review: Schema['OwnerReview']
  submit: Submit
  busy: boolean
  stale: boolean
  onCancel: () => void
}) {
  const copy = useCopy()

  const [lines, setLines] = useState(() =>
    doc.lines.map(({ quantity, unit_price, description }, id) => ({
      id,
      quantity: String(quantity),
      unit_price: unit_price.replace(/\.0+$/, ''),
      description,
    })),
  )
  const [notes, setNotes] = useState(doc.notes)
  const [privateText, setPrivate] = useState(doc.internal_notes)
  const [minutes, setMinutes] = useState(String(doc.validity_minutes))
  const [error, setError] = useState('')
  const estimate = review.estimate
  function edit(id: number, patch: Partial<(typeof lines)[number]>) {
    setLines(lines.map((l) => (l.id === id ? { ...l, ...patch } : l)))
  }
  return (
    <form
      className="q-panel q-pad q-stack"
      onSubmit={(e) => {
        e.preventDefault()
        if (!estimate) return
        if (lines.some((l) => !l.description.trim() || !/[1-9]/.test(l.unit_price)))
          return setError('Enter a description and positive price for each line.')
        setError('')
        void submit({
          action: 'save',
          version: doc.version,
          sequence: review.sequence,
          estimate_id: estimate.id,
          validity_minutes: Number(minutes),
          lines: lines.map((l) => ({
            description: l.description,
            quantity: Number(l.quantity),
            unit_price: l.unit_price,
          })),
          notes,
          internal_notes: privateText,
        })
      }}
    >
      <div>
        <h2>
          {copy('Edit draft · v')}
          {doc.version}
        </h2>
        <p>
          {copy('Saved total ·')} {price(doc.total, doc.currency_code)}
          {copy('. Save to recalculate.')}
        </p>
      </div>
      {lines.map((l, index) => (
        <fieldset key={l.id} disabled={busy} className="q-fields">
          <legend>
            {copy('Line')} {index + 1}
          </legend>
          <label>
            {copy('Service or fee')}{' '}
            <input
              value={l.description}
              required
              maxLength={180}
              onChange={(e) => edit(l.id, { description: e.target.value })}
            />
          </label>
          <label>
            {copy('Quantity')}{' '}
            <input
              type="number"
              inputMode="numeric"
              min="1"
              max="99999"
              value={l.quantity}
              required
              onChange={(e) => edit(l.id, { quantity: e.target.value })}
            />
          </label>
          <label>
            {copy('Unit price ·')} {doc.currency_code}
            <input
              inputMode={doc.currency_code === 'XTR' ? 'numeric' : 'decimal'}
              pattern={doc.currency_code === 'XTR' ? '[0-9]+' : '[0-9]+([.][0-9]{1,8})?'}
              value={l.unit_price}
              required
              maxLength={25}
              onChange={(e) => edit(l.id, { unit_price: e.target.value })}
            />
          </label>
          <button
            type="button"
            className="icon-button"
            aria-label={copy('Remove line ') + (index + 1)}
            disabled={lines.length === 1}
            onClick={() => setLines(lines.filter((a) => a.id !== l.id))}
          >
            <Trash2 size={18} />
          </button>
        </fieldset>
      ))}
      <Button
        variant="secondary"
        disabled={busy || lines.length >= 30}
        onClick={() =>
          setLines([
            ...lines,
            { id: Math.max(...lines.map((l) => l.id)) + 1, description: '', quantity: '1', unit_price: '' },
          ])
        }
      >
        <Plus size={18} />
        {copy('Add service or fee')}
      </Button>
      <label>
        {copy('Validity in minutes')}{' '}
        <input
          type="number"
          min="1"
          max="1440"
          required
          inputMode="numeric"
          value={minutes}
          onChange={(e) => setMinutes(e.target.value)}
        />
      </label>
      <small>
        {copy('Limited by estimate expiry and midnight UTC.')}{' '}
        {doc.currency_code === 'XTR'
          ? copy('Historical currency.')
          : copy('Total must follow the policy rounding step.')}
      </small>
      <label>
        {copy('Customer notes')}{' '}
        <textarea
          rows={3}
          maxLength={1500}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder={copy('Scope, inclusions or timing')}
        />
      </label>
      <label>
        {copy('Internal notes · Owner only')}{' '}
        <textarea
          rows={3}
          maxLength={1500}
          value={privateText}
          onChange={(e) => setPrivate(e.target.value)}
          placeholder={copy('Explain any change to the estimated total')}
        />
      </label>
      {estimate?.id !== doc.estimate_id && (
        <p className="q-notice">
          {copy('Saving will apply your prices against the latest estimate. Check the new costs first.')}
        </p>
      )}
      {error && <p role="alert">{copy(error)}</p>}
      <div className="q-actions">
        <Button type="submit" disabled={busy || stale || !review.can_prepare}>
          {busy ? copy('Saving…') : copy('Save draft')}
        </Button>
        <Button variant="ghost" disabled={busy} onClick={onCancel}>
          {stale ? copy('Discard edits and close') : copy('Cancel')}
        </Button>
      </div>
    </form>
  )
}
