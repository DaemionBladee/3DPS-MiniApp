import { useCopy } from '../i18n/language'
import { Link } from 'react-router-dom'
import { Box } from 'lucide-react'

export default function NotFound({ home }: { home: string }) {
  const copy = useCopy()

  return (
    <div className="standalone-state">
      <span className="brand-mark">
        <Box size={28} aria-hidden="true" />
      </span>
      <p className="eyebrow">{copy('PAGE NOT FOUND')}</p>
      <h1>{copy('This idea hasn’t taken shape.')}</h1>
      <p>{copy('The page you’re looking for is not part of this preview.')}</p>
      <Link className="button button--primary" to={home}>
        {copy('Back to workspace')}
      </Link>
    </div>
  )
}
