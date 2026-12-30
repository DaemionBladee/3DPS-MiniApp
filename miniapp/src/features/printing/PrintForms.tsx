import { Minus, Plus, UploadCloud } from 'lucide-react'
import { ChoiceField } from '../../components/ui/ChoiceField'
import { useTelegramMobile } from '../../integrations/telegram/context'
import { useCopy } from '../../i18n/language'
import { useEffect, useState } from 'react'
import { Button } from '../../components/ui/Button'
import type { ItemDetail, ItemSpecification, PrintingOptions } from './types'

export function ItemEditor({
  item,
  catalog,
  disabled,
  paused,
  save,
  markDirty,
  clearError,
}: {
  item: ItemDetail
  catalog: PrintingOptions
  disabled: boolean
  paused: boolean
  save: (id: string, spec: ItemSpecification) => Promise<unknown>
  markDirty: (id: string, value: boolean) => void
  clearError: () => void
}) {
  const copy = useCopy()

  const mobile = useTelegramMobile()
  const [spec, setSpec] = useState(item.specification)
  const changed = JSON.stringify(spec) !== JSON.stringify(item.specification)
  const dimensions = [spec.dimension_x_mm, spec.dimension_y_mm, spec.dimension_z_mm]
  const dimensionsValid =
    dimensions.every((v) => v == null) ||
    dimensions.every((v) => typeof v === 'number' && Number.isFinite(v) && v > 0 && v <= 1000000)
  const valid =
    dimensionsValid &&
    Number.isInteger(spec.quantity) &&
    (spec.quantity ?? 0) >= 1 &&
    (spec.quantity ?? 0) <= 1000
  useEffect(() => {
    markDirty(item.id, changed)
    if (!changed || !valid || disabled || paused) return
    const timer = setTimeout(() => {
      void save(item.id, spec).catch(() => undefined)
    }, 600)
    return () => clearTimeout(timer)
  }, [spec, changed, valid, disabled, paused, save, markDirty, item.id])
  const change = (value: Partial<ItemSpecification>) => {
    markDirty(item.id, true)
    clearError()
    setSpec((previous) => ({ ...previous, ...value }))
  }
  const dimensionsForm = (
    <>
      <p>
        {copy(
          'Optional target dimensions in millimeters. Complete all three to check the calculated model scale.',
        )}
      </p>
      {(['x', 'y', 'z'] as const).map((axis) => (
        <div key={axis}>
          <label htmlFor={`dimension-${axis}-${item.id}`}>
            {copy('Target')} {axis.toUpperCase()} (mm)
          </label>
          <input
            id={`dimension-${axis}-${item.id}`}
            type="number"
            min={0.001}
            max={1000000}
            step="any"
            value={spec[`dimension_${axis}_mm`] ?? ''}
            onChange={(event) =>
              change({
                [`dimension_${axis}_mm`]: event.target.value === '' ? null : Number(event.target.value),
              })
            }
          />
        </div>
      ))}
      {!dimensionsValid && (
        <p role="alert">{copy('Enter three positive target dimensions, or leave all three blank.')}</p>
      )}
    </>
  )
  const quantityField = (
    <input
      id={`quantity-${item.id}`}
      type="number"
      inputMode={mobile ? 'numeric' : undefined}
      min={1}
      max={1000}
      required
      value={spec.quantity ?? 1}
      onChange={(event) => change({ quantity: Number(event.target.value) })}
    />
  )
  const material = catalog.materials.find((option) => option.key === spec.material_key)
  return (
    <fieldset disabled={disabled} className="print-form">
      <legend>{copy('Printing settings')}</legend>
      <label htmlFor={`description-${item.id}`}>{copy('Item description')}</label>
      <input
        id={`description-${item.id}`}
        maxLength={300}
        value={spec.description ?? ''}
        onChange={(event) => change({ description: event.target.value })}
      />
      <label htmlFor={`quantity-${item.id}`}>{copy('Quantity')}</label>
      {mobile ? (
        <div className="quantity-stepper">
          <button
            type="button"
            aria-label={copy('Decrease quantity')}
            disabled={spec.quantity <= 1}
            onClick={() => change({ quantity: spec.quantity - 1 })}
          >
            <Minus size={18} />
          </button>
          {quantityField}
          <button
            type="button"
            aria-label={copy('Increase quantity')}
            disabled={spec.quantity >= 1000}
            onClick={() => change({ quantity: spec.quantity + 1 })}
          >
            <Plus size={18} />
          </button>
        </div>
      ) : (
        quantityField
      )}
      {(!Number.isInteger(spec.quantity) || spec.quantity < 1 || spec.quantity > 1000) && (
        <p role="alert">{copy('Quantity must be between 1 and 1000.')}</p>
      )}
      <h3>{copy('Material and finish')}</h3>
      <ChoiceField
        id={`material-${item.id}`}
        label="Material"
        disabled={disabled}
        value={spec.material_key ?? ''}
        options={catalog.materials}
        placeholder="Choose a material"
        onChoose={(key) =>
          change({
            material_key: key ? (key as NonNullable<ItemSpecification['material_key']>) : null,
            color_key: null,
          })
        }
      />
      <ChoiceField
        id={`color-${item.id}`}
        label="Color"
        disabled={disabled || !material}
        value={spec.color_key ?? ''}
        options={catalog.colors.filter((option) => material?.color_keys.includes(option.key))}
        placeholder={material ? 'Choose a color' : 'Choose a material first'}
        onChoose={(key) =>
          change({ color_key: key ? (key as NonNullable<ItemSpecification['color_key']>) : null })
        }
      />
      <ChoiceField
        id={`quality-${item.id}`}
        label="Quality"
        disabled={disabled}
        value={spec.quality_key ?? ''}
        options={catalog.qualities}
        placeholder="Choose print quality"
        onChoose={(key) =>
          change({ quality_key: key ? (key as NonNullable<ItemSpecification['quality_key']>) : null })
        }
      />
      <h3>{copy('Size and scale')}</h3>
      <ChoiceField
        id={`units-${item.id}`}
        label="Model units"
        disabled={disabled}
        value={spec.unit_key ?? 'mm'}
        options={catalog.units}
        onChoose={(key) => change({ unit_key: key as ItemSpecification['unit_key'], unit_confirmed: false })}
      />
      <label className="print-checkbox">
        <input
          type="checkbox"
          checked={spec.unit_confirmed ?? false}
          onChange={(event) => change({ unit_confirmed: event.target.checked })}
        />
        {copy('I confirm these are the model’s intended units')}
      </label>
      {mobile ? (
        <details className="target-dimensions" open={dimensions.some((v) => v != null) || !dimensionsValid}>
          <summary>{copy('Target size (optional)')}</summary>
          {dimensionsForm}
        </details>
      ) : (
        dimensionsForm
      )}
      <h3>{copy('Timing and requirements')}</h3>
      <label htmlFor={`deadline-${item.id}`}>{copy('Required by (optional)')}</label>
      <input
        id={`deadline-${item.id}`}
        type="date"
        value={spec.required_by ?? ''}
        onChange={(event) => change({ required_by: event.target.value || null })}
      />
      {(['safety_critical', 'unusual_tolerance'] as const).map((field) => (
        <div key={field}>
          <label htmlFor={`${field}-${item.id}`}>
            {field === 'safety_critical'
              ? copy('Safety-critical use?')
              : copy('Unusual tolerance requirements?')}
          </label>
          <select
            id={`${field}-${item.id}`}
            value={spec[field] == null ? '' : String(spec[field])}
            onChange={(event) =>
              change({ [field]: event.target.value === '' ? null : event.target.value === 'true' })
            }
          >
            <option value="">{copy('Needs discussion')}</option>
            <option value="false">{copy('No')}</option>
            <option value="true">{copy('Yes — Owner review required')}</option>
          </select>
        </div>
      ))}
      <label className="print-checkbox">
        <input
          type="checkbox"
          checked={spec.requirements_confirmed ?? false}
          onChange={(event) => change({ requirements_confirmed: event.target.checked })}
        />
        {copy('I have disclosed the intended use, deadline and special requirements')}
      </label>
      <label htmlFor={`special-${item.id}`}>{copy('Special requirements')}</label>
      <textarea
        id={`special-${item.id}`}
        maxLength={2000}
        value={spec.special_requirements ?? ''}
        onChange={(event) => change({ special_requirements: event.target.value })}
      />
      <p className="request-meta" role="status">
        {!changed ? copy('Settings saved') : copy('Unsaved settings — autosave pending')}
      </p>
    </fieldset>
  )
}

export function PreferencesEditor({
  notes,
  method,
  fulfillmentNotes,
  disabled,
  paused,
  save,
  markDirty,
  clearError,
}: {
  notes: string
  method: 'pickup' | 'delivery'
  fulfillmentNotes: string
  disabled: boolean
  paused: boolean
  save: (notes: string, method: 'pickup' | 'delivery', fulfillmentNotes: string) => Promise<unknown>
  markDirty: (id: string, value: boolean) => void
  clearError: () => void
}) {
  const copy = useCopy()

  const [values, setValues] = useState({ notes, method, fulfillmentNotes })
  const changed =
    values.notes !== notes || values.method !== method || values.fulfillmentNotes !== fulfillmentNotes
  useEffect(() => {
    markDirty('preferences', changed)
    if (!changed || disabled || paused) return
    const timer = setTimeout(() => {
      void save(values.notes, values.method, values.fulfillmentNotes).catch(() => undefined)
    }, 600)
    return () => clearTimeout(timer)
  }, [values, changed, disabled, paused, save, markDirty])
  const change = (fields: Partial<typeof values>) => {
    markDirty('preferences', true)
    clearError()
    setValues((previous) => ({ ...previous, ...fields }))
  }
  return (
    <fieldset disabled={disabled} className="print-form">
      <legend>{copy('Project and fulfillment preferences')}</legend>
      <label htmlFor="print-project-notes">{copy('Project notes')}</label>
      <textarea
        id="print-project-notes"
        maxLength={2000}
        value={values.notes}
        onChange={(event) => change({ notes: event.target.value })}
      />
      <ChoiceField
        id="print-fulfillment"
        label="Preferred handoff"
        disabled={disabled}
        value={values.method}
        options={[
          { key: 'pickup', label: 'Pickup preference' },
          { key: 'delivery', label: 'Delivery preference' },
        ]}
        onChoose={(key) => change({ method: key as typeof method })}
      />
      <label htmlFor="print-fulfillment-notes">{copy('Fulfillment notes (optional)')}</label>
      <textarea
        id="print-fulfillment-notes"
        maxLength={1000}
        value={values.fulfillmentNotes}
        onChange={(event) => change({ fulfillmentNotes: event.target.value })}
      />
      <p className="request-meta" role="status">
        {!changed ? copy('Preferences saved') : copy('Saving preferences…')}
      </p>
    </fieldset>
  )
}

export function FilePicker({
  onFiles,
  disabled,
  multiple = true,
  label = 'Choose model files',
}: {
  onFiles: (files: File[]) => void
  disabled: boolean
  multiple?: boolean
  label?: string
}) {
  const copy = useCopy()

  const mobile = useTelegramMobile()
  return (
    <label className="print-file-picker">
      {mobile && <UploadCloud size={22} aria-hidden />}
      {copy(label)}
      <input
        type="file"
        accept=".stl,.3mf,.obj"
        multiple={multiple}
        disabled={disabled}
        onChange={(event) => {
          onFiles(Array.from(event.target.files ?? []))
          event.target.value = ''
        }}
      />
    </label>
  )
}

export function DownloadButton({ download, disabled = false }: { download: () => void; disabled?: boolean }) {
  const copy = useCopy()

  return (
    <Button variant="secondary" disabled={disabled} onClick={download}>
      {copy('Download private model')}
    </Button>
  )
}
