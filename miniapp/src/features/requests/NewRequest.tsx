import { ChoiceField } from '../../components/ui/ChoiceField'
import { useTelegramMobile } from '../../integrations/telegram/context'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { IntakeGuide } from '../../components/ui/IntakeGuide'
import { useCopy } from '../../i18n/language'
import { apiRequest } from '../../lib/api/client'
import type { components } from '../../lib/api/schema'
import { useAuth } from '../auth/context'
import type { DesignDetail } from '../design/types'
import { invalidateProjectLists } from './project-cache'

type Draft = components['schemas']['ProjectRequestResponse']

export function NewRequest({ design = false }: { design?: boolean }) {
  const copy = useCopy()
  const mobile = useTelegramMobile()
  const { session } = useAuth()
  const navigate = useNavigate()
  const cache = useQueryClient()
  const [search] = useSearchParams()
  const [combined, setCombined] = useState(search.get('service') === 'combined')
  const [notes, setNotes] = useState('')
  const key = useRef<string | null>(null)
  const kind = combined ? 'design_and_print' : 'custom_design'
  const create = useMutation({
    mutationFn: async () => {
      if (!session) throw new Error('Authentication required')
      key.current ??= crypto.randomUUID()
      const { request } = await apiRequest<Draft>('/requests', {
        method: 'POST',
        csrfToken: session.csrf_token,
        idempotencyKey: key.current,
        body: JSON.stringify(
          design ? { service_type: kind } : { service_type: 'printing', customer_notes: notes },
        ),
      })
      if (!design) {
        void cache.invalidateQueries({ queryKey: ['requests', session.user.id] })
        return `/app/requests/${request.id}`
      }
      invalidateProjectLists(cache, session.user.id)
      const project = await apiRequest<DesignDetail>(`/requests/${request.id}/design`)
      return `/app/design-projects/${project.id}`
    },
    onSuccess: (path) => void navigate(path),
  })

  // A retry must send the original payload with the same idempotency key.
  const locked = create.isPending || create.isError
  const submitLabels = design
    ? { ready: 'Create design draft', pending: 'Creating…', retry: 'Retry design draft creation' }
    : { ready: 'Create printing draft', pending: 'Creating draft…', retry: 'Retry creating draft' }
  const submitLabel = create.isPending
    ? submitLabels.pending
    : create.isError
      ? submitLabels.retry
      : submitLabels.ready
  const image = !design ? 'gear' : combined ? 'layers' : 'design'
  const label = !design ? '3D printing' : combined ? 'Design and Print' : 'Custom design'

  return (
    <div className="dashboard printing-page start-page">
      <Link className="print-back" to="/app">
        <ArrowLeft />
        {copy('Back to studio')}
      </Link>
      <Card>
        <figure>
          <img src={`/studio/${image}.webp`} alt="" width={420} height={420} />
          <figcaption>{copy(label)}</figcaption>
        </figure>
        <h1>
          {copy(
            mobile
              ? design
                ? 'Design request'
                : 'Print request'
              : design
                ? 'Start a design request'
                : 'Start a printing request',
          )}
        </h1>
        {mobile ? (
          <p>
            {copy(
              design
                ? 'Save a draft to add your brief and reference images.'
                : 'Save a draft, then upload STL, 3MF or OBJ files.',
            )}
          </p>
        ) : (
          <p>
            {copy(
              design
                ? 'Start with a short brief. You can add sketches and reference photos after saving your draft.'
                : 'Save a private draft first. Next, upload your STL, 3MF or OBJ files and choose print settings.',
            )}
          </p>
        )}
        <IntakeGuide design={design} />
        <form
          className="print-form"
          onSubmit={(event) => {
            event.preventDefault()
            if (session) create.mutate()
          }}
        >
          {design ? (
            <>
              <ChoiceField
                id="design-service"
                label="Design service"
                value={kind}
                disabled={locked}
                options={[
                  { key: 'custom_design', label: mobile ? 'Custom design' : 'Custom design — digital files' },
                  {
                    key: 'design_and_print',
                    label: mobile ? 'Design and Print' : 'Design + printing — separate stages',
                  },
                ]}
                onChoose={(key) => setCombined(key === 'design_and_print')}
              />
              <p>
                {combined
                  ? copy('Approve the design first, then review a separate printing request.')
                  : copy('Review a digital model without a printing stage.')}
              </p>
            </>
          ) : (
            <>
              <label htmlFor="print-start-notes">
                {copy(mobile ? 'Notes (optional)' : 'Project notes (optional)')}
              </label>
              <textarea
                id="print-start-notes"
                placeholder={copy(
                  mobile
                    ? 'What would you like to print?'
                    : 'What are you making? Include any special requirements.',
                )}
                maxLength={2000}
                value={notes}
                disabled={locked}
                onChange={(event) => setNotes(event.target.value)}
              />
            </>
          )}
          {!session && <p className="info">{copy('Sign in through Telegram to save your draft.')}</p>}
          <Button type="submit" disabled={!session || create.isPending}>
            {copy(
              mobile && !locked
                ? design
                  ? 'Save draft and add details'
                  : 'Save draft and add files'
                : submitLabel,
            )}{' '}
            <ArrowRight size={18} />
          </Button>
        </form>
        {create.isError && (
          <p role="alert">
            {copy('We couldn’t confirm the draft. Retry or check My projects before starting again.')}
          </p>
        )}
      </Card>
      {!design && (
        <Link className="print-back" to="/app/requests/design">
          {copy('Need a 3D model? Start a design brief')} <ArrowRight />
        </Link>
      )}
    </div>
  )
}
