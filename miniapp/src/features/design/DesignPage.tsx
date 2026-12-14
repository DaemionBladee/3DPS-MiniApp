import { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { ErrorState, LoadingState } from '../../components/ui/States'
import { ApiError, apiDownload } from '../../lib/api/client'
import { useAuth } from '../auth/context'
import { BriefEditor, DesignFilePicker } from './DesignForms'
import { PricingPanel } from '../pricing/PricingPanel'
import { DesignReview } from './DesignReview'
import type { DesignBrief, DesignFile } from './types'
import { useDesign } from './useDesign'

export function DesignPage({ owner = false }: { owner?: boolean }) {
  const { designId, requestId } = useParams()
  return <DesignWorkspace key={designId ?? requestId} owner={owner} />
}

function DesignWorkspace({ owner }: { owner: boolean }) {
  const { designId, requestId } = useParams()
  const { session } = useAuth()
  const design = useDesign(designId, requestId)
  const [step, setStep] = useState(0),
    [dirty, setDirty] = useState(false),
    [downloadError, setDownloadError] = useState<string | null>(null)
  const { mutate } = design
  const markDirty = useCallback((value: boolean) => setDirty(value), [])
  const saveBrief = useCallback((brief: DesignBrief) => mutate('brief', { brief }, false, 'PATCH'), [mutate])
  if (!session)
    return (
      <ErrorState
        title="Sign in to view designs"
        description="Design projects require an authenticated session."
      />
    )
  if (design.query.isPending || (design.query.isFetching && !design.query.isFetchedAfterMount))
    return <LoadingState label="Loading private design project…" />
  if (design.query.isError || !design.query.data) {
    const canInitialize =
      !owner &&
      requestId &&
      design.query.error instanceof ApiError &&
      design.query.error.code === 'design_initialization_required'
    return (
      <div className="dashboard printing-page">
        <ErrorState
          title="Design unavailable"
          description={
            canInitialize
              ? 'Initialize this earlier draft to start editing.'
              : 'Check your connection and access.'
          }
          onRetry={() => {
            void design.query.refetch()
          }}
        />
        {canInitialize && (
          <Button
            disabled={design.busy}
            onClick={() => {
              void design.initialize()
            }}
          >
            Initialize earlier design draft
          </Button>
        )}
        {design.error && <p role="alert">{design.error.message}</p>}
      </div>
    )
  }
  const data = design.query.data
  const editable = !owner && data.request.status === 'draft' && data.request.customer_id === session.user.id
  const disabled = design.busy || !!design.error
  const run = (action: string, body: object = {}, ownerAction = false) => {
    void design.mutate(action, body, ownerAction).catch(() => undefined)
  }
  const download = (file: DesignFile) => {
    void apiDownload(`/files/${file.id}/download`, file.original_name).catch(() =>
      setDownloadError('The private file could not be downloaded. Check your session.'),
    )
  }
  const missing = (
    [
      ['project description', data.brief.description],
      ['intended use', data.brief.intended_use],
      ['dimensions', data.brief.dimensions],
      ['tolerances', data.brief.tolerances],
    ] as const
  )
    .filter(([, value]) => value.trim().length < 3)
    .map(([name]) => name)

  function goToStep(index: number) {
    setStep(index)
    document.querySelector('.print-steps')?.scrollIntoView?.()
  }
  return (
    <div className="dashboard printing-page design-page">
      <Link className="print-back" to={owner ? '/owner#projects' : '/app#projects'}>
        ← {owner ? 'Owner workspace' : 'Your projects'}
      </Link>
      <section className="welcome-row">
        <div>
          <p className="eyebrow">PRIVATE DESIGN PROJECT</p>
          <h1>{editable ? 'Your design draft' : 'Design request details'}</h1>
          <p>
            {owner
              ? `Customer: ${data.customer_display_name}`
              : 'Brief, scope and exact-version proof review.'}
          </p>
        </div>
        <Badge tone="accent">Simulation only</Badge>
      </section>
      <Card className="print-notice">
        <strong>
          {data.state.replaceAll('_', ' ')} · Revision {data.request.revision}
        </strong>
        <p>{data.notice}</p>
        {!editable && (
          <nav className="jump-links" aria-label="Design sections">
            <a href="#scope">Scope</a>
            <a href="#proofs">Proofs</a>
            {data.request.service_type === 'design_and_print' && <a href="#printing">Printing</a>}
          </nav>
        )}
      </Card>
      {design.error && (
        <Card role="alert">
          <h2>Design change needs attention</h2>
          <p>{design.error.message}</p>
          <div className="print-actions">
            <Button disabled={design.busy} onClick={design.retry}>
              Retry exact change
            </Button>
            <Button
              disabled={design.busy}
              variant="secondary"
              onClick={() => {
                void design
                  .reload()
                  .then(() => setDirty(false))
                  .catch(() => undefined)
              }}
            >
              Reload saved design
            </Button>
          </div>
        </Card>
      )}
      {data.request.status === 'submitted' && (
        <PricingPanel
          key={data.request.id}
          requestId={data.request.id}
          version={data.request.version}
          owner={owner}
          design
          scopeId={data.scopes.at(-1)?.id}
        />
      )}
      {downloadError && <p role="alert">{downloadError}</p>}
      {editable && (
        <nav className="print-steps" aria-label="Design intake steps">
          {['Brief', 'References', 'Review'].map((label, index) => (
            <Button
              key={label}
              disabled={disabled || dirty}
              variant={step === index ? 'primary' : 'secondary'}
              aria-current={step === index ? 'step' : undefined}
              onClick={() => goToStep(index)}
            >
              {index + 1}. {label}
            </Button>
          ))}
        </nav>
      )}
      {editable && step === 0 ? (
        <Card>
          <BriefEditor
            key={design.epoch}
            brief={data.brief}
            combined={data.request.service_type === 'design_and_print'}
            disabled={disabled}
            paused={!!design.error}
            save={saveBrief}
            dirty={markDirty}
          />
        </Card>
      ) : (
        (!editable || step === 2) && (
          <Card>
            <h2>Design brief</h2>
            <p className="design-copy">{data.brief.description}</p>
            <dl className="design-details">
              <div>
                <dt>Intended use</dt>
                <dd>{data.brief.intended_use}</dd>
              </div>
              <div>
                <dt>Dimensions</dt>
                <dd>
                  {data.brief.dimensions} · {data.brief.units}
                </dd>
              </div>
              <div>
                <dt>Tolerances</dt>
                <dd>{data.brief.tolerances}</dd>
              </div>
              <div>
                <dt>Manufacturing preferences</dt>
                <dd>{data.brief.manufacturing_preferences || 'None specified'}</dd>
              </div>
              <div>
                <dt>Desired completion</dt>
                <dd>{data.brief.desired_completion_date || 'To discuss'}</dd>
              </div>
              <div>
                <dt>Requested deliverables</dt>
                <dd>{data.brief.delivery_kind}</dd>
              </div>
            </dl>
            {data.brief.special_requirements && (
              <div className="print-special">
                <Badge>Special requirements</Badge>
                <p>{data.brief.special_requirements}</p>
              </div>
            )}
          </Card>
        )
      )}
      {(!editable || step > 0) && (
        <Card>
          <h2>Private references</h2>
          {data.references.length ? (
            <ul className="request-list">
              {data.references.map((file) => (
                <li key={file.id} className="request-row">
                  <p>
                    {file.original_name} · {file.size_bytes.toLocaleString()} bytes · format checked
                  </p>
                  <Button variant="secondary" onClick={() => download(file)}>
                    Download reference {file.original_name}
                  </Button>
                  {editable && (
                    <Button
                      variant="ghost"
                      disabled={disabled || dirty}
                      onClick={() => run('remove-reference', { file_id: file.id })}
                    >
                      Remove reference {file.original_name}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p>No reference attachments. A complete design brief can be submitted without model files.</p>
          )}
          {editable && step === 1 && (
            <DesignFilePicker
              disabled={disabled || dirty}
              purpose="design_reference"
              onFile={(file) => {
                void design.transfer(file, 'design_reference')
              }}
            />
          )}
        </Card>
      )}
      {design.progress !== null && (
        <Card role="status">
          <p>Uploading private file…</p>
          <progress max={100} value={design.progress} aria-label="Design file upload progress" />
          <p>{design.progress}% transferred; structural validation follows.</p>
          <Button variant="secondary" onClick={design.cancel}>
            Cancel design upload
          </Button>
        </Card>
      )}
      {editable && step === 2 && missing.length > 0 && (
        <div role="alert">
          <p>
            Complete these fields with at least three characters each: {missing.join(', ')}. Enter “Not sure”
            if you need advice.
          </p>
          <Button variant="ghost" onClick={() => goToStep(0)}>
            Edit brief
          </Button>
        </div>
      )}
      {editable && (
        <div className="print-bottom-bar">
          <p role="status">
            {design.busy
              ? 'Saving securely…'
              : dirty
                ? 'Draft autosave pending…'
                : 'All design changes saved'}
          </p>
          {step < 2 ? (
            <Button disabled={disabled || dirty} onClick={() => goToStep(step + 1)}>
              Continue design intake
            </Button>
          ) : (
            <Button disabled={disabled || dirty || missing.length > 0} onClick={() => run('submit')}>
              Submit design brief
            </Button>
          )}
        </div>
      )}
      {!editable && (
        <DesignReview
          key={data.latest_version_id}
          owner={owner}
          data={data}
          disabled={disabled}
          run={run}
          transfer={design.transfer}
        />
      )}
    </div>
  )
}
