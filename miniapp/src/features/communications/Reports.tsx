import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Wallet, Spool, BadgeInfo } from 'lucide-react'
import { LoadingState, ErrorState } from '../../components/ui/States'
import { format } from '../../lib/datetime'
import { Header } from './shared'
import { useDesk, type Schema } from './desk'

// PostgreSQL decimals arrive as strings. Preserve exact digits beyond Number.MAX_SAFE_INTEGER.
const decimal = new Intl.NumberFormat('en-US', { maximumFractionDigits: 12 })
function amount(raw: string) {
  return decimal.format(raw as `${number}`)
}

function Cash({ row }: { row: Schema['MoneyRow'] }) {
  return (
    <section className="desk-panel">
      <header className="desk-balance">
        <span>Net receipts · {row.currency}</span>
        <strong>{amount(row.net)}</strong>
        <small>
          {row.payments} payment {row.payments === 1 ? 'attempt' : 'attempts'}
        </small>
      </header>
      <dl className="desk-pad">
        <div>
          <dt>Verified credits ({row.credits})</dt>
          <dd>{amount(row.received)}</dd>
        </div>
        <div>
          <dt>Refunds ({row.refunds})</dt>
          <dd>{amount(row.returned)}</dd>
        </div>
        <div>
          <dt>Awaiting review now</dt>
          <dd>{row.awaiting_review}</dd>
        </div>
      </dl>
    </section>
  )
}

function Material({ report: r }: { report: Schema['Summary'] }) {
  return (
    <section className="desk-panel desk-pad">
      <h2>
        <Spool size={19} />
        Material usage
      </h2>
      <dl>
        <div>
          <dt>Total consumed</dt>
          <dd>{amount(r.total_grams)} g</dd>
        </div>
        <div>
          <dt>Included waste</dt>
          <dd>{amount(r.waste_grams)} g</dd>
        </div>
        <div>
          <dt>Material cost</dt>
          <dd>{amount(r.total_cost_mmk)} MMK</dd>
        </div>
      </dl>
      {r.usage.map((u) => {
        const waste = Number(u.waste_g)
        const parts = Number(u.parts_g)
        return (
          <div key={u.material} className="desk-material">
            <div className="desk-line">
              <strong>{u.material.replace('dev-', '').toUpperCase()}</strong>
              <strong>{amount(u.cost_mmk)} MMK</strong>
            </div>
            <div className="desk-bar" aria-hidden="true">
              <div style={{ width: (100 * parts) / (parts + waste) + '%' }} />
            </div>
            <div className="desk-line">
              <small>Parts · {amount(u.parts_g)} g</small>
              <small>Waste · {amount(u.waste_g)} g</small>
            </div>
          </div>
        )
      })}
      <p>Costs include parts and waste at the recorded spool price.</p>
      {r.mode === 'simulation' && (
        <Link className="desk-link" to="/owner/inventory">
          Open inventory <ArrowRight size={16} />
        </Link>
      )}
    </section>
  )
}
export default function Reports() {
  const [mode, setMode] = useState('live')
  const [days, setDays] = useState('30')
  const q = useDesk<Schema['Summary']>(`/owner/reports/summary?mode=${mode}&days=${days}`)
  const r = q.data
  return (
    <div className="desk desk-wide">
      <Header title="Reports" caption="Workshop" back="/owner" refresh={() => void q.refetch()} />
      <div className="desk-line">
        <div className="desk-tabs">
          {['live', 'simulation'].map((m) => (
            <button key={m} aria-pressed={mode === m} onClick={() => setMode(m)}>
              {m === 'live' ? 'Live' : 'Simulation'}
            </button>
          ))}
        </div>
        <select aria-label="Report period" value={days} onChange={(e) => setDays(e.target.value)}>
          {[7, 30, 90, 0].map((n) => (
            <option key={n} value={n}>
              {n ? 'Last ' + n + ' days' : 'All time'}
            </option>
          ))}
        </select>
      </div>
      {q.isError ? (
        <ErrorState title="Reports unavailable" onRetry={() => void q.refetch()} />
      ) : !r ? (
        <LoadingState />
      ) : (
        <>
          <div className="desk-banner">
            <BadgeInfo size={19} />
            <div>
              <strong>{mode === 'live' ? 'Live revenue only' : 'Simulation · No real funds'}</strong>
              <p>
                {mode === 'live'
                  ? 'Live operations are disabled. Test transactions are excluded.'
                  : 'Figures include only test payments and simulated production.'}
              </p>
            </div>
          </div>
          <small>
            {r.since ? format(r.since) : 'Beginning of records'} – {format(r.until)} · Local time
          </small>
          <div className="desk-grid">
            <div className="desk-stack">
              {r.balances.length ? (
                r.balances.map((row) => <Cash key={row.currency} row={row} />)
              ) : (
                <section className="desk-panel desk-pad">
                  <h2>
                    <Wallet size={19} />
                    No payment activity
                  </h2>
                  <p>No receipts or refunds to report for this selection.</p>
                </section>
              )}
              <p>
                Net receipts are verified credits less refunds processed in this period. Each currency is
                reported separately.
              </p>
            </div>
            <Material report={r} />
          </div>
        </>
      )}
    </div>
  )
}
