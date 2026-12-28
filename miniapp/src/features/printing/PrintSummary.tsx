import { useCopy } from '../../i18n/language'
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
  const copy = useCopy()

  const spec = item.specification
  const labels = [...catalog.materials, ...catalog.colors, ...catalog.qualities, ...catalog.units]
  const label = (key: string | null | undefined) =>
    labels.find((option) => option.key === key)?.label ?? 'Not selected'
  return (
    <div className="print-summary">
      <dl>
        <div>
          <dt>{copy('Quantity')}</dt>
          <dd>{spec.quantity}</dd>
        </div>
        <div>
          <dt>{copy('Material')}</dt>
          <dd>{copy(label(spec.material_key))}</dd>
        </div>
        <div>
          <dt>{copy('Color')}</dt>
          <dd>{copy(label(spec.color_key))}</dd>
        </div>
        <div>
          <dt>{copy('Quality')}</dt>
          <dd>{copy(label(spec.quality_key))}</dd>
        </div>
        <div>
          <dt>{copy('Units')}</dt>
          <dd>
            {copy(label(spec.unit_key))} · {spec.unit_confirmed ? copy('Confirmed') : copy('Not confirmed')}
          </dd>
        </div>
      </dl>
      <p>
        {copy('Required by:')} {spec.required_by || copy('Not specified')} {copy('· requirements')}{' '}
        {spec.requirements_confirmed ? copy('confirmed') : copy('unconfirmed')}
      </p>
      <p>
        {copy('Safety-critical use:')}{' '}
        {spec.safety_critical == null
          ? copy('Needs discussion')
          : spec.safety_critical
            ? copy('Yes')
            : copy('No')}{' '}
        {copy('· unusual tolerance:')}{' '}
        {spec.unusual_tolerance == null
          ? copy('Needs discussion')
          : spec.unusual_tolerance
            ? copy('Yes')
            : copy('No')}
      </p>
      {spec.description && <p>{spec.description}</p>}
      {spec.special_requirements && (
        <div className="print-special">
          <Badge tone="accent">{copy('Special requirements')}</Badge>
          <p>{spec.special_requirements}</p>
        </div>
      )}
      {[spec.material_key, spec.color_key, spec.quality_key].includes('not-sure') && (
        <p>{copy('Owner review required for uncertain settings.')}</p>
      )}
      {item.model_file?.validation_status === 'validated' &&
        item.model_file.storage_state === 'ready' &&
        item.model_file.download_allowed !== false && <DownloadButton download={download} />}
    </div>
  )
}

export function SavedSummary({ data, complete }: { data: IntakeDetail; complete: boolean }) {
  const copy = useCopy()

  return (
    <Card>
      <h2>{copy('Request summary')}</h2>
      <p>{data.request.customer_notes || copy('No project notes.')}</p>
      <p>
        {copy('Handoff preference:')}{' '}
        {data.request.fulfillment_method === 'pickup' ? copy('Pickup') : copy('Delivery')}
      </p>
      <p>{data.request.fulfillment_notes}</p>
      <p className="request-meta">
        {copy('Revision')} {data.request.revision} · {data.items.length}{' '}
        {copy(data.items.length === 1 ? 'model' : 'models')} {copy('· Simulation')}
      </p>
      <p className="print-notice">
        {copy(
          'Development options do not represent commercial stock or printer capability. No quotation or payment is available.',
        )}
      </p>
      {data.items.length > 0 && !complete && (
        <p role="alert">{copy('Complete every model upload and printing setting before submitting.')}</p>
      )}
      {data.items.length === 0 && (
        <EmptyState
          title={copy('No print models yet')}
          description={copy('Add at least one model to complete this printing request.')}
        />
      )}
    </Card>
  )
}
