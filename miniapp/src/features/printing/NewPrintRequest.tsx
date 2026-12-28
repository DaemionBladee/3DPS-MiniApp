import { IntakeGuide } from '../../components/ui/IntakeGuide'
import { useCopy } from '../../i18n/language'
import { useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { apiRequest } from '../../lib/api/client'
import type { components } from '../../lib/api/schema'
import { useAuth } from '../auth/context'

export function NewPrintRequest() {
  const copy = useCopy()

  const { session } = useAuth()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [notes, setNotes] = useState('')
  const key = useRef<string | null>(null)
  const create = useMutation({
    mutationFn: () => {
      if (!session) throw new Error('Authentication required')
      key.current ??= crypto.randomUUID()
      return apiRequest<components['schemas']['ProjectRequestResponse']>('/requests', {
        method: 'POST',
        csrfToken: session.csrf_token,
        idempotencyKey: key.current,
        body: JSON.stringify({ service_type: 'printing', customer_notes: notes }),
      })
    },
    onSuccess: (data) => {
      void queryClient.invalidateQueries({ queryKey: ['requests', session?.user.id] })
      void navigate(`/app/requests/${data.request.id}`)
    },
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (session) create.mutate()
  }
  return (
    <div className="dashboard printing-page start-page">
      <Link className="print-back" to="/app">
        <ArrowLeft />
        {copy('Back to studio')}
      </Link>
      <Card>
        <img src="/studio/gear.webp" alt="" />
        <p className="eyebrow">{copy('3D printing')}</p>
        <h1>{copy('Start a printing request')}</h1>
        <p>
          {copy(
            'Save a private draft first. Next, upload your STL, 3MF or OBJ files and choose print settings.',
          )}
        </p>
        <IntakeGuide />
        <form className="print-form" onSubmit={submit}>
          <label htmlFor="print-start-notes">{copy('Project notes (optional)')}</label>
          <textarea
            id="print-start-notes"
            placeholder={copy('What are you making? Include any special requirements.')}
            maxLength={2000}
            value={notes}
            disabled={create.isPending || create.isError}
            onChange={(event) => setNotes(event.target.value)}
          />
          <p className="info">
            {session
              ? copy('Simulation only. No live orders or payments.')
              : copy('Preview only. Sign in through Telegram to save your draft.')}
          </p>
          <Button type="submit" disabled={!session || create.isPending}>
            {create.isPending
              ? copy('Creating draft…')
              : create.isError
                ? copy('Retry creating draft')
                : copy('Create printing draft')}
            <ArrowRight size={18} />
          </Button>
        </form>
        {create.isError && (
          <p role="alert">
            {copy('We couldn’t confirm the draft. Retry or check My projects before starting again.')}
          </p>
        )}
      </Card>
      <Link className="print-back" to="/app/requests/design">
        {copy('Need a 3D model? Start a design brief')} <ArrowRight />
      </Link>
    </div>
  )
}
