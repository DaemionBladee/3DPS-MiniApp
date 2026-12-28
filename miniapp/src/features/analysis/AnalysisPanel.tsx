import { useCopy } from '../../i18n/language'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { EmptyState, ErrorState, LoadingState } from '../../components/ui/States'
import { apiRequest } from '../../lib/api/client'
import type { components } from '../../lib/api/schema'
import { useAuth } from '../auth/context'
import { TaskRetry } from './TaskRetry'

type Status = components['schemas']['AnalysisStatus']
type Results = components['schemas']['AnalysisResults']
const labels: Record<Status['state'], string> = {
  not_submitted: 'Not submitted',
  pending: 'Pending analysis',
  processing: 'Processing',
  completed: 'Analysis completed',
  manual_review: 'Manual review required',
  needs_clarification: 'Needs clarification',
  failed: 'Analysis failed',
  superseded: 'Analysis superseded',
}

export function AnalysisPanel({
  requestId,
  version,
  owner = false,
  refresh,
}: {
  requestId: string
  version: number
  owner?: boolean
  refresh: () => Promise<unknown>
}) {
  const copy = useCopy()

  const { session } = useAuth()
  const [refreshFailed, setRefreshFailed] = useState(false)
  // Keep a single cache entry per revision. A poll must not leave a new query
  // behind or display an earlier result alongside a different task state.
  const analysis = useQuery({
    queryKey: ['analysis', session?.user.id, requestId, version],
    enabled: !!session,
    queryFn: async ({ signal }) => {
      const status = await apiRequest<Status>(`/requests/${requestId}/analysis`, { signal })
      const results = await apiRequest<Results>(`/requests/${requestId}/analysis/results`, { signal })
      return { status, results }
    },
    refetchInterval: (query) =>
      ['pending', 'processing'].includes(query.state.data?.status.state ?? '') ? 4000 : false,
  })
  const reload = async () => {
    try {
      await Promise.all([analysis.refetch(), refresh()])
      setRefreshFailed(false)
    } catch {
      setRefreshFailed(true)
    }
  }
  if (analysis.isPending) return <LoadingState label={copy('Loading private analysis status…')} />
  if (analysis.isError || refreshFailed)
    return (
      <ErrorState
        title={copy('Analysis unavailable')}
        description={copy('Check your session and try again.')}
        onRetry={() => {
          void reload()
        }}
      />
    )
  const {
    status: { state, tasks },
    results,
  } = analysis.data
  return (
    <Card className="analysis-panel">
      <h2>{copy(labels[state])}</h2>
      <p className="print-notice">{copy('Simulation estimate — not a final quotation.')}</p>
      {state === 'pending' && (
        <p>
          {copy(
            'Your submitted revision is saved. Analysis is not running yet; no slicing result or quotation is available.',
          )}
        </p>
      )}
      {state === 'processing' && (
        <p>{copy('A private model is being processed in an isolated virtual slicer.')}</p>
      )}
      {state === 'needs_clarification' && (
        <p>
          {copy(
            'Confirm the model’s intended scale and dimensions with the Owner. The submitted specification remains frozen.',
          )}
        </p>
      )}
      {['manual_review', 'failed'].includes(state) && (
        <p>{copy('The Owner must review this request. No quote or production is authorized.')}</p>
      )}
      {tasks.map((task) => (
        <div key={task.id} className="print-summary">
          <p>
            {copy('Model analysis:')} {copy(task.state)} {copy('· attempt')} {task.attempts ?? 0}
          </p>
          {task.error_code && (
            <p role="status">
              {copy('Reason:')} {copy(task.error_code.replaceAll('_', ' '))}
            </p>
          )}
          {owner && session?.user.role === 'owner' && ['failed', 'succeeded'].includes(task.state) && (
            <TaskRetry taskId={task.id} requestId={requestId} refresh={reload} />
          )}
        </div>
      ))}
      {results.items.map((item) => (
        <section key={item.id} aria-label={copy('Model simulation result')} className="print-summary">
          <h3>
            {item.outcome === 'estimated' ? copy('Virtual slicing estimate') : copy('Model requires review')}
          </h3>
          <dl>
            <div>
              <dt>{copy('Calculated dimensions (mm)')}</dt>
              <dd>
                {['x', 'y', 'z']
                  .map((axis) => item.geometry.dimensions_mm[axis as 'x' | 'y' | 'z'].toFixed(2))
                  .join(' × ')}
              </dd>
            </div>
            <div>
              <dt>{copy('Customer scale')}</dt>
              <dd>
                {item.submitted_specification.unit_key} ·{' '}
                {item.submitted_specification.dimension_x_mm != null
                  ? `${item.submitted_specification.dimension_x_mm} × ${item.submitted_specification.dimension_y_mm} × ${item.submitted_specification.dimension_z_mm} mm`
                  : copy('Confirmed units; no target dimensions supplied')}
              </dd>
            </div>
            <div>
              <dt>{copy('Mesh volume')}</dt>
              <dd>
                {item.geometry.volume_mm3 == null
                  ? copy('Uncertain')
                  : `${item.geometry.volume_mm3.toFixed(2)} mm³`}
              </dd>
            </div>
            <div>
              <dt>{copy('Topology')}</dt>
              <dd>
                {item.geometry.watertight ? copy('Watertight') : copy('Review required')} ·{' '}
                {item.geometry.component_count} {copy('component(s)')}
              </dd>
            </div>
            <div>
              <dt>{copy('Build volume')}</dt>
              <dd>
                {item.geometry.build_volume_compatible ? copy('Fits virtual profile') : copy('Incompatible')}
              </dd>
            </div>
            <div>
              <dt>{copy('Profile')}</dt>
              <dd>
                {item.profile.key} · v{item.profile.version} · PrusaSlicer {item.engine_version}
              </dd>
            </div>
          </dl>
          {item.estimate && (
            <>
              <p>
                {copy('Per model:')} {item.estimate.filament_g.toFixed(2)} g ·{' '}
                {Math.ceil(item.estimate.print_seconds / 60)} {copy('min (')}
                {item.estimate.print_seconds} {copy('seconds).')}
              </p>
              <p>
                {copy('Requested quantity:')} {item.quantity}
                {copy('. Batch packing and total production time have not been estimated.')}
              </p>
              <p>{copy('Support material estimate unavailable. This profile has supports disabled.')}</p>
            </>
          )}
          {item.special_requirements && (
            <p className="print-special">{copy('Special requirements need Owner review.')}</p>
          )}
          {item.geometry.review_reasons.length > 0 && (
            <p>
              {copy('Review:')}{' '}
              {item.geometry.review_reasons.map((value) => value.replaceAll('_', ' ')).join('; ')}.
            </p>
          )}
          <p>
            {copy('Warnings:')} {item.geometry.warnings.map((value) => value.replaceAll('_', ' ')).join('; ')}
            .
          </p>
          <details>
            <summary>{copy('Revision and profile provenance')}</summary>
            <p>
              {copy('Request revision')} {item.request_revision} {copy('· result')} {item.id}
            </p>
            <p className="analysis-checksum">
              {copy('Input SHA-256:')} {item.input_sha256}
            </p>
            <p className="analysis-checksum">
              {copy('Profile SHA-256:')} {item.profile.config_sha256}
            </p>
          </details>
        </section>
      ))}
      {results.items.length === 0 && ['completed', 'superseded'].includes(state) && (
        <EmptyState
          title={copy('No current result')}
          description={copy('Only results matching the current revision are displayed.')}
        />
      )}
      <Button
        variant="secondary"
        onClick={() => {
          void reload()
        }}
      >
        {copy('Refresh analysis')}
      </Button>
      <span className="sr-only">
        {copy('Request version')} {version}
      </span>
    </Card>
  )
}
