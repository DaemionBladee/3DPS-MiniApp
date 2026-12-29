import { useCopy } from '../../i18n/language'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { apiRequest } from '../../lib/api/client'
import type { components } from '../../lib/api/schema'
import { useAuth } from '../auth/context'

type Configuration = components['schemas']['PricingConfiguration']
type Policy = components['schemas']['PublishPolicy']
type Command = {
  path: '/owner/pricing/policies'
  body: Policy
  key: string
}

export function OwnerPricingWorkspace({ initiallyOpen = false }: { initiallyOpen?: boolean }) {
  const copy = useCopy()

  const { session } = useAuth()
  const [open, setOpen] = useState(initiallyOpen),
    [stage, setStage] = useState<'printing' | 'design'>('printing')
  const [policy, setPolicy] = useState(''),
    [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false),
    [message, setMessage] = useState<string | null>(null)
  const [pending, setPending] = useState<Command | null>(null)
  const query = useQuery({
    queryKey: ['pricing-configuration', session?.user.id],
    enabled: open && session?.user.role === 'owner',
    queryFn: ({ signal }) => apiRequest<Configuration>('/owner/pricing/configuration', { signal }),
    staleTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  if (session?.user.role !== 'owner') return null
  const load = async () => {
    setBusy(true)
    setMessage(null)
    try {
      const template = await apiRequest<components['schemas']['PricingPolicyDefinition-Output']>(
        `/owner/pricing/hypothetical-policy?stage_kind=${stage}`,
      )
      setPolicy(JSON.stringify(template, null, 2))
    } catch {
      setMessage('Hypothetical template unavailable.')
    } finally {
      setBusy(false)
    }
  }
  const publish = async () => {
    setBusy(true)
    setMessage(null)
    try {
      let command = pending
      if (!command) {
        // Version checks must use the snapshot the owner reviewed. Fetching
        // the latest version here would silently accept changes in another tab.
        const data = query.data
        if (!data || query.isError || query.isFetching) return

        const configuration = JSON.parse(policy) as Policy['configuration']
        if (configuration.stage_kind !== stage) {
          setMessage('The policy JSON must match the selected pricing stage.')
          return
        }
        const versions = data.policies.filter((p) => p.stage_kind === stage).map((p) => p.version)
        command = {
          path: '/owner/pricing/policies',
          key: crypto.randomUUID(),
          body: {
            expected_version: Math.max(0, ...versions),
            configuration,
            reason,
          },
        }
        setPending(command)
      }
      await apiRequest(command.path, {
        method: 'POST',
        csrfToken: session.csrf_token,
        idempotencyKey: command.key,
        body: JSON.stringify(command.body),
      })
      setPending(null)
      setMessage(
        'Simulation configuration version published privately. Existing estimates must be refreshed.',
      )
      await query.refetch()
    } catch (error) {
      setMessage(
        error instanceof SyntaxError
          ? 'Check the JSON syntax before publishing.'
          : 'Publication could not be confirmed. Retry the same change or reload the configuration to check for a newer version.',
      )
    } finally {
      setBusy(false)
    }
  }
  const blocked = busy || !!pending || query.isFetching || !query.data || query.isError
  return (
    <Card>
      <h2>{copy('Simulation pricing configuration')}</h2>
      <p>{copy('Set test rates. This cannot authorize checkout or reserve stock.')}</p>
      {!open ? (
        <Button onClick={() => setOpen(true)}>{copy('Load pricing workspace')}</Button>
      ) : (
        <>
          {query.isPending && <p role="status">{copy('Loading private policies…')}</p>}
          {query.isError && (
            <p role="alert">
              {copy('Configuration unavailable.')}{' '}
              <Button
                onClick={() => {
                  void query.refetch()
                }}
              >
                {copy('Retry configuration')}
              </Button>
            </p>
          )}
          {query.data && (
            <>
              <ul>
                {query.data.policies.map((p) => (
                  <li key={p.id}>
                    {p.stage_kind} {copy('· version')} {p.version} · {p.currency_code} ·{' '}
                    {p.active ? copy('active simulation') : copy('historical')}
                  </li>
                ))}
              </ul>
              <p>{copy('Printer time comes from the print schedule.')}</p>
            </>
          )}
          <fieldset className="print-form" disabled={blocked}>
            <legend>{copy('Versioned policy')}</legend>
            <label htmlFor="pricing-stage">{copy('Pricing stage')}</label>
            <select
              id="pricing-stage"
              value={stage}
              onChange={(event) => {
                setStage(event.target.value as typeof stage)
                setPolicy('')
              }}
            >
              <option value="printing">{copy('Physical printing · MMK')}</option>
              <option value="design">{copy('Design simulation · MMK')}</option>
            </select>
            <Button
              variant="secondary"
              onClick={() => {
                void load()
              }}
            >
              {copy('Load hypothetical policy template')}
            </Button>
            <p>
              {copy(
                'Template amounts are invented test values. All decimal amounts and fractions must be JSON strings. Use null for unknown costs; a zero requires an explicit zero_cost_reasons entry. Eligibility thresholds must be deliberately configured.',
              )}
            </p>
            <label htmlFor="pricing-policy-json">{copy('Simulation policy JSON')}</label>
            <textarea
              id="pricing-policy-json"
              className="pricing-json"
              spellCheck={false}
              value={policy}
              onChange={(event) => setPolicy(event.target.value)}
            />
            <label htmlFor="pricing-reason">{copy('Configuration review reason')}</label>
            <textarea
              id="pricing-reason"
              minLength={8}
              maxLength={500}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </fieldset>
          {message && <p role="status">{copy(message)}</p>}
          {pending ? (
            <div className="print-actions">
              <Button
                disabled={busy}
                onClick={() => {
                  void publish()
                }}
              >
                {copy('Retry exact configuration command')}
              </Button>
              <Button
                disabled={busy}
                variant="secondary"
                onClick={() => {
                  setPending(null)
                  setMessage(null)
                  void query.refetch()
                }}
              >
                {copy('Discard retry and reload configuration')}
              </Button>
            </div>
          ) : (
            <div className="print-actions">
              <Button
                disabled={blocked || !policy || reason.trim().length < 8}
                onClick={() => {
                  void publish()
                }}
              >
                {copy('Publish simulation policy version')}
              </Button>
            </div>
          )}
        </>
      )}
    </Card>
  )
}
