import { IntakeGuide } from '../../components/ui/IntakeGuide'
import { useCopy } from '../../i18n/language'
import { invalidateProjectLists } from '../requests/project-cache'
import { useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Card } from '../../components/ui/Card'
import { Button } from '../../components/ui/Button'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { apiRequest } from '../../lib/api/client'
import { useAuth } from '../auth/context'
import type { components } from '../../lib/api/schema'
import type { DesignDetail } from './types'

export function NewDesignRequest() {
  const copy = useCopy()

  const { session } = useAuth(),
    navigate = useNavigate()
  const cache = useQueryClient()
  const [search] = useSearchParams()
  const [kind, setKind] = useState<'custom_design' | 'design_and_print'>(
    search.get('service') === 'combined' ? 'design_and_print' : 'custom_design',
  )
  const key = useRef<string | null>(null)
  const create = useMutation({
    mutationFn: async () => {
      if (!session) throw new Error('Sign in first')
      key.current ??= crypto.randomUUID()
      const result = await apiRequest<components['schemas']['ProjectRequestResponse']>('/requests', {
        method: 'POST',
        csrfToken: session.csrf_token,
        idempotencyKey: key.current,
        body: JSON.stringify({ service_type: kind }),
      })
      invalidateProjectLists(cache, session.user.id)
      return apiRequest<DesignDetail>(`/requests/${result.request.id}/design`)
    },
    onSuccess: (data) => {
      void navigate(`/app/design-projects/${data.id}`)
    },
  })
  return (
    <div className="dashboard printing-page start-page">
      <Link className="print-back" to="/app">
        <ArrowLeft />
        {copy('Back to studio')}
      </Link>
      <Card>
        <figure>
          <img
            src={kind === 'custom_design' ? '/studio/design.webp' : '/studio/layers.webp'}
            alt=""
            width={420}
            height={420}
          />
          <figcaption>
            {kind === 'custom_design' ? copy('Custom design') : copy('Design and Print')}
          </figcaption>
        </figure>
        <h1>{copy('Start a design request')}</h1>
        <p>
          {copy(
            'Start with a short brief. You can add sketches and reference photos after saving your draft.',
          )}
        </p>
        <IntakeGuide design />
        <form
          className="print-form"
          onSubmit={(event) => {
            event.preventDefault()
            if (session) create.mutate()
          }}
        >
          <label htmlFor="design-service">{copy('Design service')}</label>
          <select
            id="design-service"
            value={kind}
            disabled={create.isPending || create.isError}
            onChange={(event) => setKind(event.target.value as typeof kind)}
          >
            <option value="custom_design">{copy('Custom design — digital files')}</option>
            <option value="design_and_print">{copy('Design + printing — separate stages')}</option>
          </select>
          <p>
            {kind === 'custom_design'
              ? copy('Review a digital model without a printing stage.')
              : copy('Approve the design first, then review a separate printing request.')}
          </p>
          {!session && <p className="info">{copy('Sign in through Telegram to save your draft.')}</p>}
          <Button type="submit" disabled={!session || create.isPending}>
            {create.isPending
              ? copy('Creating…')
              : create.isError
                ? copy('Retry design draft creation')
                : copy('Create design draft')}
            <ArrowRight size={18} />
          </Button>
        </form>
        {create.isError && (
          <p role="alert">
            {copy('We couldn’t confirm the draft. Retry or check My projects before starting again.')}
          </p>
        )}
      </Card>
    </div>
  )
}
