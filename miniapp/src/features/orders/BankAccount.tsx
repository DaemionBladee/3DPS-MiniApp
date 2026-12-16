import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Copy, Landmark } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { ApiError, apiRequest } from '../../lib/api/client'
import type { components } from '../../lib/api/schema'

type Account = components['schemas']['AccountDetails']
const endpoint = '/owner/payment-account'

export function Recipient({ account }: { account: Account }) {
  return (
    <section className="recipient-line" aria-label="Receiving account">
      <Landmark size={19} />
      <div>
        <small>
          {account.bank_name} · {account.account_name}
        </small>
        <strong>{account.account_number}</strong>
      </div>
    </section>
  )
}

export function BankDetails({ account }: { account: Account }) {
  const [copy, setCopy] = useState<'idle' | 'ok' | 'manual'>('idle')
  async function copyNumber() {
    try {
      await navigator.clipboard.writeText(account.account_number)
      setCopy('ok')
    } catch {
      setCopy('manual')
    }
  }
  return (
    <section className="bank-details" aria-label="Bank transfer details">
      <div className="bank-title">
        <span>
          <Landmark size={20} />
        </span>
        <div>
          <small>Receiving bank</small>
          {account.bank_name}
        </div>
      </div>
      <div>
        <small>Account holder</small>
        <strong>{account.account_name}</strong>
      </div>
      <div>
        <small>Account number</small>
        <div className="q-between">
          <strong className="bank-number">{account.account_number}</strong>
          <button
            type="button"
            className="bank-copy"
            onClick={() => void copyNumber()}
            aria-label="Copy account number"
          >
            {copy === 'ok' ? <Check size={15} /> : <Copy size={15} />}
            {copy === 'ok' ? 'Copied' : 'Copy'}
          </button>
        </div>
        <small className={copy === 'ok' ? 'sr-only' : ''} role="status">
          {copy === 'ok'
            ? 'Account number copied'
            : copy === 'manual'
              ? 'Press and hold the number to copy it.'
              : ''}
        </small>
      </div>
    </section>
  )
}

export function AccountSettings({ csrf, user }: { csrf: string; user: string }) {
  const cache = useQueryClient()
  const [opened, setOpened] = useState(false)
  const [saved, setSaved] = useState(false)
  const query = useQuery({
    queryKey: ['bank-account', user],
    queryFn: ({ signal }) => apiRequest<Account | null>(endpoint, { signal }),
    enabled: opened,
    staleTime: 0,
  })
  return (
    <section className="q-stack">
      <div className="q-between">
        <Button
          variant="secondary"
          onClick={() => {
            setSaved(false)
            setOpened(true)
          }}
        >
          <Landmark size={18} /> Bank details
        </Button>
        {saved && <small role="status">Bank details saved</small>}
      </div>
      {opened && query.isFetching && <p role="status">Loading bank details…</p>}
      {opened && query.isError && !query.isFetching && (
        <Button onClick={() => void query.refetch()}>Retry loading bank details</Button>
      )}
      {opened && query.isSuccess && !query.isFetching && (
        <AccountEditor
          csrf={csrf}
          account={query.data}
          close={(ok) => {
            setOpened(false)
            setSaved(ok)
            if (ok) void cache.invalidateQueries({ queryKey: ['orders', user] })
          }}
        />
      )}
    </section>
  )
}

function AccountEditor({
  account,
  csrf,
  close,
}: {
  account: Account | null
  csrf: string
  close: (ok: boolean) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const pending = useRef<{ body: string; key: string } | null>(null)
  const [error, fail] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  async function save(form: FormData) {
    if (busy) return
    setBusy(true)
    fail('')
    const body = JSON.stringify({
      version: account?.version ?? 0,
      bank_name: form.get('bank'),
      account_name: form.get('name'),
      account_number: form.get('number'),
    })
    try {
      if (pending.current?.body !== body) pending.current = { body, key: crypto.randomUUID() }
      await apiRequest(endpoint, {
        method: 'POST',
        body,
        csrfToken: csrf,
        idempotencyKey: pending.current.key,
      })
      close(true)
    } catch (e) {
      fail(
        e instanceof ApiError && e.status === 409
          ? 'Another owner session changed this account. Close and reopen to review it.'
          : 'Could not save bank details. Check the fields and try again.',
      )
    } finally {
      setBusy(false)
    }
  }
  return (
    <dialog
      ref={dialog}
      className="sheet quotes bank-settings"
      aria-labelledby="bank-heading"
      onCancel={(event) => {
        if (busy) event.preventDefault()
        else close(false)
      }}
    >
      <form
        className="q-stack"
        onSubmit={(event) => {
          event.preventDefault()
          void save(new FormData(event.currentTarget))
        }}
      >
        <div>
          <div className="eyebrow">Simulation only</div>
          <h2 id="bank-heading">Receiving bank account</h2>
        </div>
        <p>
          Use fictional details only. Customers see this account when they start checkout. Open checkouts keep
          their original details.
        </p>
        <label>
          Bank name
          <input
            name="bank"
            required
            minLength={2}
            maxLength={80}
            autoComplete="off"
            defaultValue={account?.bank_name}
          />
        </label>
        <label>
          Account holder
          <input
            name="name"
            required
            minLength={2}
            maxLength={100}
            autoComplete="off"
            defaultValue={account?.account_name}
          />
        </label>
        <label>
          Account number
          <input
            name="number"
            inputMode="numeric"
            required
            autoComplete="off"
            pattern="[0-9]{6,34}"
            maxLength={34}
            defaultValue={account?.account_number}
            placeholder="6–34 digits"
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="q-actions">
          <Button type="submit" disabled={busy}>
            {busy ? 'Saving…' : 'Save bank details'}
          </Button>
          <Button variant="ghost" disabled={busy} onClick={() => close(false)}>
            Cancel
          </Button>
        </div>
      </form>
    </dialog>
  )
}
