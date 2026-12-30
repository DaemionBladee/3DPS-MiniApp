import { IntakeActions } from '../../components/ui/IntakeActions'
import { useTelegramMobile } from '../../integrations/telegram/context'
import { useCopy } from '../../i18n/language'
import { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { EmptyState, ErrorState, LoadingState } from '../../components/ui/States'
import { apiDownload } from '../../lib/api/client'
import { PricingPanel } from '../pricing/PricingPanel'
import { AnalysisPanel } from '../analysis/AnalysisPanel'
import { useAuth } from '../auth/context'
import { DownloadButton, FilePicker, ItemEditor, PreferencesEditor } from './PrintForms'
import { usePrintIntake } from './usePrintIntake'
import type { ItemDetail } from './types'
import { ItemSummary, SavedSummary } from './PrintSummary'

function completeItem({ model_file: file, specification: spec }: ItemDetail) {
  return (
    file?.validation_status === 'validated' &&
    file.storage_state === 'ready' &&
    !!spec.material_key &&
    !!spec.color_key &&
    !!spec.quality_key &&
    spec.unit_confirmed
  )
}

export function PrintRequestPage({ owner = false }: { owner?: boolean }) {
  const { requestId = '' } = useParams()
  return <PrintWorkspace key={requestId} requestId={requestId} owner={owner} />
}

function PrintWorkspace({ requestId, owner }: { requestId: string; owner: boolean }) {
  const copy = useCopy()

  const mobile = useTelegramMobile()
  const { session } = useAuth()
  const intake = usePrintIntake(requestId)
  const [step, setStep] = useState(0)
  const [dirty, setDirty] = useState<Record<string, boolean>>({})
  const [downloadError, setDownloadError] = useState<string | null>(null)
  const markDirty = useCallback(
    (key: string, value: boolean) =>
      setDirty((previous) => (previous[key] === value ? previous : { ...previous, [key]: value })),
    [],
  )
  const hasDirty = Object.values(dirty).some(Boolean)
  if (!session)
    return (
      <ErrorState
        title={copy('Sign in to manage printing requests')}
        description={copy('The isolated UI preview has no authenticated draft records.')}
      />
    )
  if (
    intake.query.isPending ||
    intake.catalog.isPending ||
    (intake.query.isFetching && !intake.query.isFetchedAfterMount)
  )
    return <LoadingState label={copy('Loading saved printing request…')} />
  if (intake.query.isError || intake.catalog.isError || !intake.query.data || !intake.catalog.data)
    return (
      <ErrorState
        title={copy('Printing request unavailable')}
        description={copy('Check your connection and resource access.')}
        onRetry={() => {
          void intake.query.refetch()
          void intake.catalog.refetch()
        }}
      />
    )
  const data = intake.query.data
  const catalog = intake.catalog.data
  const draft = data.request.status === 'draft'
  const editable = draft && !owner && data.request.customer_id === session.user.id
  const disabled = !editable || intake.busy || intake.locked
  const submitted = ['submitted', 'analyzing', 'manual_review'].includes(data.request.status)
  const complete = data.items.length > 0 && data.items.every(completeItem)
  const download = (item: ItemDetail) => {
    const file = item.model_file
    if (file)
      void apiDownload(`/files/${file.id}/download`, file.original_name).catch(() =>
        setDownloadError('The private model could not be downloaded. Check your session and try again.'),
      )
  }
  const fileLimits = (
    <p>
      {copy('STL, Core 3MF and OBJ · up to')} {Math.floor(catalog.max_file_bytes / 1024 / 1024)}{' '}
      {copy('MiB each ·')} {catalog.max_request_files} {copy('models per request.')}
    </p>
  )
  function goToStep(index: number) {
    setStep(index)
    if (mobile) document.getElementById('main-content')?.scrollTo({ top: 0 })
    else document.querySelector('.print-steps')?.scrollIntoView?.()
  }
  return (
    <div className="dashboard printing-page">
      <Link to={owner ? '/owner#projects' : '/app#projects'} className="print-back">
        ← {owner ? copy('Owner workspace') : copy('Your projects')}
      </Link>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">{copy('PRIVATE PRINTING REQUEST')}</p>
          <h1>
            {submitted
              ? copy('Printing request submitted')
              : data.request.status === 'cancelled'
                ? copy('Cancelled printing request')
                : owner
                  ? copy('Customer printing draft')
                  : copy('Your printing draft')}
          </h1>
          <p className="page-description">
            {owner
              ? `${copy('Customer')}: ${data.customer_display_name}`
              : copy('Your files and settings are saved privately to this request.')}
          </p>
        </div>
      </section>
      {submitted && (
        <AnalysisPanel
          requestId={requestId}
          version={data.request.version}
          owner={owner}
          refresh={intake.reload}
        />
      )}
      {submitted && (
        <PricingPanel key={requestId} requestId={requestId} version={data.request.version} owner={owner} />
      )}
      {editable && (
        <nav aria-label={copy('Printing intake steps')} className="print-steps">
          {['Models', 'Specifications', 'Fulfillment', 'Review'].map((name, index) => (
            <Button
              key={name}
              variant={step === index ? 'primary' : 'secondary'}
              aria-current={step === index ? 'step' : undefined}
              disabled={intake.busy || hasDirty || intake.locked}
              onClick={() => goToStep(index)}
            >
              {mobile ? (
                copy(['Files', 'Settings', 'Handoff', 'Review'][index] ?? name)
              ) : (
                <>
                  {index + 1}. {copy(name)}
                </>
              )}
            </Button>
          ))}
        </nav>
      )}
      {editable && step === 0 && (
        <Card className="print-notice">
          <details open={!mobile}>
            <summary>{copy('File requirements')}</summary>
            {!mobile && fileLimits}
            <p>
              {copy(
                'OBJ material/texture references and unsupported 3MF extensions must be removed before upload.',
              )}
            </p>
          </details>
        </Card>
      )}
      {intake.error && (
        <Card role="alert">
          <h2>
            {intake.error.status === 409
              ? copy('Draft changed or upload conflicted')
              : copy('Draft could not be saved')}
          </h2>
          <p>{copy(intake.error.message)}</p>
          <div className="print-actions">
            {intake.canRetry && (
              <Button disabled={intake.busy} onClick={intake.retry}>
                {copy('Retry saved change')}
              </Button>
            )}
            <Button
              variant="secondary"
              onClick={() => {
                void intake
                  .reload()
                  .then(() => setDirty({}))
                  .catch(() => undefined)
              }}
            >
              {copy('Reload saved draft')}
            </Button>
          </div>
        </Card>
      )}
      {downloadError && <p role="alert">{copy(downloadError)}</p>}
      {editable && step === 0 && (
        <Card>
          {!mobile && <h2>{copy('1. Model upload')}</h2>}
          {mobile ? (
            fileLimits
          ) : (
            <p>{copy('Choose one model for each print item. Uploads remain private.')}</p>
          )}
          <FilePicker
            disabled={disabled || hasDirty || data.items.length >= catalog.max_request_files}
            onFiles={(files) => {
              void intake.addFiles(files).catch(() => undefined)
            }}
          />
        </Card>
      )}
      {intake.uploadProgress && (
        <Card role="status">
          <p>
            {copy('Uploading')} {intake.uploadProgress.name}
          </p>
          <progress
            max={100}
            value={intake.uploadProgress.percent}
            aria-label={copy('Model upload progress')}
          />
          <p>
            {intake.uploadProgress.percent}
            {copy('% transferred — structural validation follows.')}
          </p>
          <Button variant="secondary" onClick={intake.cancelUpload}>
            {copy('Cancel upload')}
          </Button>
        </Card>
      )}
      {intake.failedUploads.map((upload) => (
        <Card key={upload.itemId} role="alert">
          <p>
            {upload.file.name}: {copy(upload.message)}
          </p>
          <Button disabled={intake.busy} onClick={() => intake.retryUpload(upload)}>
            {copy('Retry upload')}
          </Button>
        </Card>
      ))}
      {(!editable || step !== 2) &&
        data.items.map((item, index) => (
          <Card
            className="print-item"
            key={`${item.id}-${intake.resetEpoch}`}
            aria-label={`${copy('Print item')} ${index + 1}`}
          >
            <div className="section-heading">
              <h2>
                {item.model_file?.original_name ??
                  `${copy('Model')} ${index + 1} — ${copy('upload incomplete')}`}
              </h2>
              <Badge>
                {item.model_file?.validation_status === 'validated'
                  ? copy('Format checked')
                  : copy('Upload required')}
              </Badge>
            </div>
            {item.model_file && (
              <p className="request-meta">
                {item.model_file.format?.toUpperCase()} · {item.model_file.size_bytes.toLocaleString()}{' '}
                {copy('bytes · uploaded at revision')} {item.model_file.request_revision}
              </p>
            )}
            {typeof item.model_file?.format_details['declared_unit'] === 'string' && (
              <p className="request-meta">
                {copy('File-declared units:')} {String(item.model_file.format_details['declared_unit'])}
              </p>
            )}
            {!item.model_file && editable && (
              <FilePicker
                multiple={false}
                label={copy('Choose a model for this item')}
                disabled={disabled || hasDirty}
                onFiles={(files) => {
                  if (files[0]) void intake.uploadForItem(item.id, files[0]).catch(() => undefined)
                }}
              />
            )}
            {editable && step === 1 ? (
              <ItemEditor
                item={item}
                catalog={catalog}
                disabled={disabled}
                paused={!!intake.error}
                save={intake.saveItem}
                markDirty={markDirty}
                clearError={intake.clearValidationError}
              />
            ) : (
              (!editable || step === 3) && (
                <ItemSummary item={item} catalog={catalog} download={() => download(item)} />
              )
            )}
            {editable &&
              step === 0 &&
              item.model_file?.validation_status === 'validated' &&
              item.model_file.storage_state === 'ready' &&
              item.model_file.download_allowed !== false && (
                <DownloadButton download={() => download(item)} />
              )}
            {editable && step === 0 && (
              <Button
                variant="ghost"
                disabled={disabled || hasDirty}
                onClick={() => {
                  void intake.removeItem(item.id).catch(() => undefined)
                }}
              >
                {copy('Remove model item')}
              </Button>
            )}
          </Card>
        ))}
      {editable && step === 1 && !data.items.length && (
        <Card>
          <EmptyState
            title={copy('Add a model first')}
            description={copy('Each model has its own material, color and print settings.')}
          />
          <Button onClick={() => goToStep(0)}>{copy('Back to model upload')}</Button>
        </Card>
      )}
      {editable && step === 2 && (
        <Card>
          {!mobile && <h2>{copy('3. Fulfillment preferences')}</h2>}
          <PreferencesEditor
            key={intake.resetEpoch}
            notes={data.request.customer_notes}
            method={data.request.fulfillment_method}
            fulfillmentNotes={data.request.fulfillment_notes}
            disabled={disabled}
            paused={!!intake.error}
            save={intake.savePreferences}
            markDirty={markDirty}
            clearError={intake.clearValidationError}
          />
        </Card>
      )}
      {(!editable || step === 3) && <SavedSummary data={data} complete={complete} />}
      {editable && (
        <IntakeActions>
          <p role="status">
            {intake.error
              ? copy('Check the save error above')
              : intake.busy
                ? copy('Saving securely…')
                : hasDirty
                  ? copy('Waiting for draft autosave…')
                  : copy(mobile ? 'Draft saved' : 'All displayed changes saved')}
          </p>
          {step < 3 ? (
            <Button
              disabled={disabled || hasDirty || (step < 2 && !data.items.length)}
              onClick={() => goToStep(step + 1)}
            >
              {copy(mobile ? (['Print settings', 'Handoff', 'Review'][step] ?? 'Continue') : 'Continue')}
            </Button>
          ) : (
            <Button
              disabled={disabled || hasDirty || !complete || !!intake.error}
              onClick={() => {
                void intake.submit().catch(() => undefined)
              }}
            >
              {copy('Submit printing request')}
            </Button>
          )}
        </IntakeActions>
      )}
    </div>
  )
}
