import { useTelegramMobile } from '../../integrations/telegram/context'
import { useCopy } from '../../i18n/language'
import { AlertCircle, Inbox, LoaderCircle, type LucideIcon } from 'lucide-react'
import { Button } from './Button'

type EmptyStateProps = {
  title: string
  description: string
  icon?: LucideIcon
}

export function EmptyState({ title, description, icon: Icon = Inbox }: EmptyStateProps) {
  const copy = useCopy()

  return (
    <div className="empty-state">
      <span className="empty-state__icon">
        <Icon size={25} aria-hidden="true" />
      </span>
      <h3>{copy(title)}</h3>
      <p>{copy(description)}</p>
    </div>
  )
}

export function LoadingState({ label = 'Loading your workspace…' }: { label?: string }) {
  const copy = useCopy()

  const mobile = useTelegramMobile()
  if (mobile)
    return (
      <div className="mobile-loading" role="status">
        <span className="sr-only">{copy(label)}</span>
        <span aria-hidden="true" />
        <span aria-hidden="true" />
      </div>
    )
  return (
    <div className="feedback-state" role="status">
      <LoaderCircle className="loading-spinner" aria-hidden="true" size={24} />
      <p>{copy(label)}</p>
    </div>
  )
}

export function ErrorState({
  title = 'Something went wrong',
  description = 'Please try again in a moment.',
  onRetry,
}: {
  title?: string
  description?: string
  onRetry?: () => void
}) {
  const copy = useCopy()

  return (
    <div className="feedback-state feedback-state--error" role="alert">
      <AlertCircle size={24} aria-hidden="true" />
      <h2>{copy(title)}</h2>
      <p>{copy(description)}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          {copy('Try again')}
        </Button>
      )}
    </div>
  )
}
