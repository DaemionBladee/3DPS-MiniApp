import { useEffect, useRef, type FormEvent, type ReactNode } from 'react'
import { X } from 'lucide-react'
import { Button } from './Button'
import '../../features/scheduling/schedule.css'

export function DecisionSheet({
  title,
  busy,
  close,
  submit,
  error,
  label,
  children,
}: {
  title: string
  busy: boolean
  close: () => void
  submit: (form: FormData) => void
  error: string
  label: string
  children: ReactNode
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    dialog.current?.showModal()
  }, [])
  function confirm(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    submit(new FormData(e.currentTarget))
  }
  return (
    <dialog
      className="sheet sc-sheet"
      ref={dialog}
      aria-labelledby="decision-dialog"
      onClose={close}
      onCancel={(e) => {
        if (busy) e.preventDefault()
      }}
    >
      <form onSubmit={confirm}>
        <header className="sc-flex">
          <div>
            <div className="eyebrow">Simulation</div>
            <h2 id="decision-dialog">{title}</h2>
          </div>
          <button type="button" aria-label="Close" className="icon-button" disabled={busy} onClick={close}>
            <X />
          </button>
        </header>
        <fieldset disabled={busy}>
          {children}
          <label>
            Decision note
            <input
              name="reason"
              placeholder="Why are you making this change?"
              required
              minLength={4}
              maxLength={500}
            />
          </label>
        </fieldset>
        <footer>
          {error && <p role="alert">{error}</p>}
          <div className="sc-flex">
            <Button disabled={busy} variant="secondary" onClick={close}>
              Cancel
            </Button>
            <Button type="submit" disabled={busy}>
              {busy ? 'Saving…' : label}
            </Button>
          </div>
        </footer>
      </form>
    </dialog>
  )
}
