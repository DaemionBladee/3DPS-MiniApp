import { useCopy } from '../../i18n/language'
import { format } from '../../lib/datetime'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Download } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { apiDownload } from '../../lib/api/client'
import { phases, type Schema } from './work'
import './production.css'

export function Tracker({ p, owner, id }: { p: Schema['Progress']; owner: boolean; id: string }) {
  const copy = useCopy()

  const [error, setError] = useState(false)
  const [busy, setBusy] = useState(false)
  async function download() {
    if (!p.file_id || !p.file_name) return
    setError(false)
    setBusy(true)
    try {
      await apiDownload(`/files/${p.file_id}/download`, p.file_name)
    } catch {
      setError(true)
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="work-tracker" aria-label={copy('Order progress')} aria-live="polite">
      <small>
        {p.method ? copy('Print progress') : copy('Design handoff')} {copy('· Simulation')}
      </small>
      <h2 className="payment-caption">{copy(phases[p.phase])}</h2>
      {p.total > 0 && (
        <>
          <progress aria-label={copy('Quality passed')} value={p.passed} max={p.total} />
          <span>
            {p.passed} {copy('of')} {p.total} {copy('passed quality checks')}
          </span>
        </>
      )}
      {p.phase === 'review_required' && (
        <p>{copy('The workshop is reviewing the remaining units. No additional payment is needed.')}</p>
      )}
      {p.details && (
        <>
          <small>{p.method === 'pickup' ? copy('Pickup details') : copy('Delivery details')}</small>
          <strong>{p.details}</strong>
        </>
      )}
      {!!p.design_version && (
        <span>
          {copy('Approved design · Version')} {p.design_version}
        </span>
      )}
      {!p.method && p.phase === 'completed' && !p.file_id && (
        <p>{copy('Manufacturing design complete. Your scope excludes downloadable files.')}</p>
      )}
      {p.file_id && (
        <>
          <strong>{p.file_name}</strong>
          <Button disabled={busy} onClick={() => void download()}>
            <Download size={16} />
            {busy ? copy('Downloading…') : copy('Download approved model')}
          </Button>
          {error && <p role="alert">{copy('Download unavailable. Refresh the order and try again.')}</p>}
        </>
      )}
      {!!p.milestones?.length && (
        <details className="work-timeline">
          <summary>{copy('Progress history')}</summary>
          {[...p.milestones].reverse().map((m) => (
            <div key={m.phase}>
              <span>{copy(phases[m.phase])}</span>
              <time dateTime={m.recorded_at}>{format(m.recorded_at)}</time>
            </div>
          ))}
        </details>
      )}
      {owner && (
        <Link className="button button--primary" to={'/owner/work/' + id}>
          {p.method ? copy('Open production') : copy('Review design handoff')}
          <ArrowRight size={16} />
        </Link>
      )}
    </section>
  )
}
