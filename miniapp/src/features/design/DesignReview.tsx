import { useCopy } from '../../i18n/language'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { DesignFilePicker, PublishForm, ScopeEditor } from './DesignForms'
import { ProofViewer } from './ProofViewer'
import type { DesignDetail } from './types'

type ReviewProps = {
  data: DesignDetail
  disabled: boolean
  run: (action: string, body: object, ownerAction?: boolean) => void
  transfer: (file: File, purpose: 'design_proof' | 'design_manufacturing') => Promise<void>
}

function OwnerDesignTools({ data, disabled, run, transfer }: ReviewProps) {
  const copy = useCopy()

  const agreed = data.scopes.find((scope) => scope.id === data.approved_scope_id)
  const published = data.versions.filter((version) => version.scope_id === data.approved_scope_id).length
  const files = [
    ...data.working_files,
    ...data.versions.flatMap((version) =>
      version.manufacturing_file ? [version.preview, version.manufacturing_file] : [version.preview],
    ),
  ]
  const fileChoices = Array.from(new Map(files.map((file) => [file.id, file])).values())
  return (
    <>
      {data.request.status === 'submitted' && !data.order_exists && !data.linked_print_request && (
        <Card>
          <ScopeEditor
            combined={data.request.service_type === 'design_and_print'}
            disabled={disabled}
            propose={(scope, reason) => run('scopes', { scope, reason }, true)}
          />
        </Card>
      )}
      {data.work_released &&
        !data.handoff_completed &&
        !data.linked_print_request &&
        ['designing', 'customer_review', 'approved'].includes(data.state) && (
          <Card>
            <h2>{copy('Simulation proof workspace')}</h2>
            <p>
              {copy(
                'Include the final model for handoff. Downloads require digital rights and a separate owner release.',
              )}
            </p>
            <DesignFilePicker
              disabled={disabled}
              purpose="design_proof"
              onFile={(file) => {
                void transfer(file, 'design_proof')
              }}
            />
            <DesignFilePicker
              disabled={disabled}
              purpose="design_manufacturing"
              onFile={(file) => {
                void transfer(file, 'design_manufacturing')
              }}
            />
            <PublishForm
              finalProof={!agreed || published >= agreed.scope.permitted_revisions}
              files={fileChoices}
              disabled={disabled}
              publish={(preview, model, notes) =>
                run(
                  'versions',
                  {
                    preview_file_id: preview,
                    manufacturing_file_id: model,
                    manufacturing_ready: !!model,
                    release_notes: notes,
                  },
                  true,
                )
              }
            />
          </Card>
        )}
    </>
  )
}

export function DesignReview({ owner, ...props }: ReviewProps & { owner: boolean }) {
  const copy = useCopy()

  const { data, disabled, run } = props
  const [feedback, setFeedback] = useState('')
  const latest = data.versions.find((version) => version.id === data.latest_version_id)
  return (
    <>
      <Card id="scope">
        <h2>{copy('Scope proposals and agreements')}</h2>
        {data.scopes.length === 0 && <p>{copy('Owner scoping has not started.')}</p>}
        {data.scopes.map((scope) => (
          <article key={scope.id} className="request-row">
            <h3>
              {copy('Scope')} {scope.number} ·{' '}
              {scope.agreed ? copy('Simulation agreement recorded') : copy('Unapproved proposal')}
            </h3>
            <p className="design-copy">{scope.scope.deliverables}</p>
            <p>
              {scope.scope.permitted_revisions} {copy('permitted revision(s) after the first proof.')}
            </p>
            <p>
              {copy('Exclusions:')} {scope.scope.exclusions || copy('None stated')}
            </p>
            <p>
              {scope.scope.includes_digital_delivery
                ? copy('Includes a model download after approval and owner release.')
                : copy('Manufacturing-only scope; no downloadable source-file rights.')}
            </p>
            {!owner && data.state === 'scoping' && scope.id === data.scopes.at(-1)?.id && (
              <Button disabled={disabled} onClick={() => run('scope-agreements', { scope_id: scope.id })}>
                {copy('Agree to simulation scope')} {scope.number}
              </Button>
            )}
          </article>
        ))}
      </Card>
      {data.order_exists && !data.work_released && (
        <Card>
          <h2>{copy('Design order')}</h2>
          <p>{copy('Proof work is locked. Open the order to review payment status and next steps.')}</p>
          <Link className="print-back" to={(owner ? '/owner' : '/app') + '/orders/' + data.request.id}>
            {copy('View design order')}
          </Link>
        </Card>
      )}
      {!data.order_exists && data.state === 'awaiting_payment' && (
        <Card>
          <h2>{copy('Design payment')}</h2>
          <p>
            {copy(
              'Accept the quotation, then upload a simulated bank transfer screenshot. Work opens after the owner verifies the stage.',
            )}
          </p>
          <Link className="print-back" to={(owner ? '/owner' : '/app') + '/quotations/' + data.request.id}>
            {copy('Review quotation')}
          </Link>
        </Card>
      )}
      {owner && <OwnerDesignTools key={data.approved_scope_id} {...props} />}
      <Card id="proofs">
        <h2>{copy('Published proof versions')}</h2>
        {data.versions.length === 0 && (
          <p>{copy('No proof has been published. Scoping requires no STL or printer.')}</p>
        )}
        {data.versions.map((version) => (
          <article key={version.id} className="request-row">
            <h3>
              {copy('Proof version')} {version.number}
              {version.id === data.approved_version_id
                ? copy(' · approved')
                : version.id === data.latest_version_id
                  ? copy(' · current')
                  : copy(' · historical')}
            </h3>
            <p>{version.release_notes}</p>
            <p>
              {version.manufacturing_ready
                ? copy('Owner marked a manufacturing model ready for review.')
                : copy('No manufacturing-ready model is linked.')}
            </p>
            <ProofViewer file={version.preview} />
            {version.review && (
              <p>
                {copy('Customer review:')} {copy(version.review.decision.replaceAll('_', ' '))} ·{' '}
                {version.review.feedback}
              </p>
            )}
          </article>
        ))}
      </Card>
      {!owner && data.work_released && data.state === 'customer_review' && latest && (
        <Card>
          <h2>
            {copy('Review exact proof version')} {latest.number}
          </h2>
          <label htmlFor="design-feedback">{copy('Customer feedback')}</label>
          <textarea
            id="design-feedback"
            className="design-feedback"
            maxLength={2000}
            disabled={disabled}
            value={feedback}
            onChange={(event) => setFeedback(event.target.value)}
          />
          <div className="print-actions">
            <Button
              disabled={disabled}
              onClick={() => run('reviews', { design_version_id: latest.id, decision: 'approved', feedback })}
            >
              {copy('Approve proof version')} {latest.number}
            </Button>
            <Button
              variant="secondary"
              disabled={disabled || feedback.trim().length < 3}
              onClick={() =>
                run('reviews', { design_version_id: latest.id, decision: 'changes_requested', feedback })
              }
            >
              {copy('Request revision of version')} {latest.number}
            </Button>
          </div>
          <p>
            {copy(
              'This approves only this published version, without live work, payment or digital release.',
            )}
          </p>
        </Card>
      )}
      {data.state === 'approved' && data.order_exists && (
        <Link
          className="button button--primary"
          to={owner ? '/owner/work/' + data.request.id : '/app/orders/' + data.request.id}
        >
          {owner
            ? copy('Review design handoff')
            : data.digital_release_available
              ? copy('Open delivered file')
              : copy('Track design order')}
        </Link>
      )}
      {data.request.service_type === 'design_and_print' && (
        <Card id="printing">
          <h2>{copy('Combined service progress')}</h2>
          <p>
            {copy('Design stage:')} {copy(data.state.replaceAll('_', ' '))}.{' '}
            {data.linked_print_request
              ? `Printing stage: ${data.linked_print_request.status}, independently tracked.`
              : copy('Printing stage has not been created.')}
          </p>
          {data.linked_print_request && (
            <Link
              className="button button--secondary"
              to={
                owner
                  ? `/owner/requests/${data.linked_print_request.id}`
                  : `/app/requests/${data.linked_print_request.id}`
              }
            >
              {copy('Open linked printing request')}
            </Link>
          )}
          {owner &&
            data.work_released &&
            data.state === 'approved' &&
            latest?.manufacturing_ready &&
            !data.linked_print_request && (
              <Button
                disabled={disabled}
                onClick={() => run('create-print-request', { design_version_id: latest.id }, true)}
              >
                {copy('Create linked printing draft')}
              </Button>
            )}
          {owner && data.linked_print_request?.status === 'draft' && (
            <Button
              disabled={disabled}
              onClick={() =>
                run('attach-print-model', { expected_version: data.linked_print_request?.version }, true)
              }
            >
              {copy('Attach approved manufacturing model')}
            </Button>
          )}
          <p>
            {copy(
              'Printing still needs a cleared manufacturing model, complete print specifications and its own future quotation/payment. No design-stage payment transfers.',
            )}
          </p>
        </Card>
      )}
    </>
  )
}
