import { format } from '../../lib/datetime'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Download } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { apiDownload } from '../../lib/api/client'
import { phases, type Schema } from './work'
import './production.css'

export function Tracker({ p, owner, id }: { p: Schema['Progress']; owner: boolean; id: string }) {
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
    <section className="work-tracker" aria-label="Order progress" aria-live="polite">
      <small>{p.method ? 'Print progress' : 'Design handoff'} · Simulation</small>
      <h2 className="payment-caption">{phases[p.phase]}</h2>
      {p.total > 0 && (
        <>
          <progress aria-label="Quality passed" value={p.passed} max={p.total} />
          <span>
            {p.passed} of {p.total} passed quality checks
          </span>
        </>
      )}
      {p.phase === 'review_required' && (
        <p>The workshop is reviewing the remaining units. No additional payment is needed.</p>
      )}
      {p.details && (
        <>
          <small>{p.method === 'pickup' ? 'Pickup details' : 'Delivery details'}</small>
          <strong>{p.details}</strong>
        </>
      )}
      {!!p.design_version && <span>Approved design · Version {p.design_version}</span>}
      {!p.method && p.phase === 'completed' && !p.file_id && (
        <p>Manufacturing design complete. Your scope excludes downloadable files.</p>
      )}
      {p.file_id && (
        <>
          <strong>{p.file_name}</strong>
          <Button disabled={busy} onClick={() => void download()}>
            <Download size={16} />
            {busy ? 'Downloading…' : 'Download approved model'}
          </Button>
          {error && <p role="alert">Download unavailable. Refresh the order and try again.</p>}
        </>
      )}
      {!!p.milestones?.length && (
        <details className="work-timeline">
          <summary>Progress history</summary>
          {[...p.milestones].reverse().map((m) => (
            <div key={m.phase}>
              <span>{phases[m.phase]}</span>
              <time dateTime={m.recorded_at}>{format(m.recorded_at)}</time>
            </div>
          ))}
        </details>
      )}
      {owner && (
        <Link className="button button--primary" to={'/owner/work/' + id}>
          {p.method ? 'Open production' : 'Review design handoff'}
          <ArrowRight size={16} />
        </Link>
      )}
    </section>
  )
}
