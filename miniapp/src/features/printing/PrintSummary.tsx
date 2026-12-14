import { Badge } from '../../components/ui/Badge'
import { Card } from '../../components/ui/Card'
import { EmptyState } from '../../components/ui/States'
import { DownloadButton } from './PrintForms'
import type { IntakeDetail, ItemDetail, PrintingOptions } from './types'

export function ItemSummary({
  item,
  catalog,
  download,
}: {
  item: ItemDetail
  catalog: PrintingOptions
  download: () => void
}) {
  const spec = item.specification
  const labels = [...catalog.materials, ...catalog.colors, ...catalog.qualities, ...catalog.units]
  const label = (key: string | null | undefined) =>
    labels.find((option) => option.key === key)?.label ?? 'Not selected'
  return (
    <div className="print-summary">
      <dl>
        <div>
          <dt>Quantity</dt>
          <dd>{spec.quantity}</dd>
        </div>
        <div>
          <dt>Material</dt>
          <dd>{label(spec.material_key)}</dd>
        </div>
        <div>
          <dt>Color</dt>
          <dd>{label(spec.color_key)}</dd>
        </div>
        <div>
          <dt>Quality</dt>
          <dd>{label(spec.quality_key)}</dd>
        </div>
        <div>
          <dt>Units</dt>
          <dd>
            {label(spec.unit_key)} · {spec.unit_confirmed ? 'Confirmed' : 'Not confirmed'}
          </dd>
        </div>
      </dl>
      <p>
        Required by: {spec.required_by || 'Not specified'} · requirements{' '}
        {spec.requirements_confirmed ? 'confirmed' : 'unconfirmed'}
      </p>
      <p>
        Safety-critical use:{' '}
        {spec.safety_critical == null ? 'Needs discussion' : spec.safety_critical ? 'Yes' : 'No'} · unusual
        tolerance:{' '}
        {spec.unusual_tolerance == null ? 'Needs discussion' : spec.unusual_tolerance ? 'Yes' : 'No'}
      </p>
      {spec.description && <p>{spec.description}</p>}
      {spec.special_requirements && (
        <div className="print-special">
          <Badge tone="accent">Special requirements</Badge>
          <p>{spec.special_requirements}</p>
        </div>
      )}
      {[spec.material_key, spec.color_key, spec.quality_key].includes('not-sure') && (
        <p>Owner review required for uncertain settings.</p>
      )}
      {item.model_file?.validation_status === 'validated' &&
        item.model_file.storage_state === 'ready' &&
        item.model_file.download_allowed !== false && <DownloadButton download={download} />}
    </div>
  )
}

export function SavedSummary({ data, complete }: { data: IntakeDetail; complete: boolean }) {
  return (
    <Card>
      <h2>Request summary</h2>
      <p>{data.request.customer_notes || 'No project notes.'}</p>
      <p>Handoff preference: {data.request.fulfillment_method === 'pickup' ? 'Pickup' : 'Delivery'}</p>
      <p>{data.request.fulfillment_notes}</p>
      <p className="request-meta">
        Revision {data.request.revision} · {data.items.length} model{data.items.length === 1 ? '' : 's'} ·
        Simulation
      </p>
      <p className="print-notice">
        Development options do not represent commercial stock or printer capability. No quotation or payment
        is available.
      </p>
      {data.items.length > 0 && !complete && (
        <p role="alert">Complete every model upload and printing setting before submitting.</p>
      )}
      {data.items.length === 0 && (
        <EmptyState
          title="No print models yet"
          description="Add at least one model to complete this printing request."
        />
      )}
    </Card>
  )
}
