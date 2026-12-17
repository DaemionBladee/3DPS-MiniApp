import { Link } from 'react-router-dom'
import { ArrowLeft, RefreshCw } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import './communications.css'
export function Header({
  back,
  caption,
  title,
  refresh,
}: {
  back: string
  caption: string
  title: string
  refresh: () => void
}) {
  return (
    <header className="desk-heading">
      <div className="desk-line">
        <Link to={back}>
          <ArrowLeft size={17} />
          {caption}
        </Link>
        <button className="icon-button" aria-label={'Refresh ' + title} onClick={refresh}>
          <RefreshCw />
        </button>
      </div>
      <h1>{title}</h1>
    </header>
  )
}

export function Pager({ offset, more, set }: { offset: number; more: boolean; set: (v: number) => void }) {
  if (!more && !offset) return null
  return (
    <div className="desk-line">
      <Button disabled={!offset} variant="secondary" onClick={() => set(offset - 20)}>
        Previous
      </Button>
      <small>Page {offset / 20 + 1}</small>
      <Button disabled={!more} variant="secondary" onClick={() => set(offset + 20)}>
        Next
      </Button>
    </div>
  )
}
