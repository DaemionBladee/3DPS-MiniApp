import { useCopy } from '../../i18n/language'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Card } from '../../components/ui/Card'
import { Button } from '../../components/ui/Button'
import { EmptyState, ErrorState, LoadingState } from '../../components/ui/States'
import { apiRequest } from '../../lib/api/client'
import type { components } from '../../lib/api/schema'
import { useAuth } from '../auth/context'

export function OwnerPrintingQueue({ initiallyOpen = false }: { initiallyOpen?: boolean }) {
  const copy = useCopy()

  const { session } = useAuth()
  const [opened, setOpened] = useState(initiallyOpen)
  const [offset, setOffset] = useState(0)
  const query = useQuery({
    queryKey: ['submitted-printing', session?.user.id, offset],
    enabled: opened && session?.user.role === 'owner',
    queryFn: ({ signal }) =>
      apiRequest<components['schemas']['RequestPage']>(
        `/owner/requests?stage_kind=printing&limit=20&offset=${offset}`,
        { signal },
      ),
  })
  if (!session || session.user.role !== 'owner') return null
  return (
    <Card className="submitted-printing-queue">
      <h2>{copy('Submitted printing requests')}</h2>
      <p>{copy('Inspect specifications, files and special requirements.')}</p>
      {!opened ? (
        <Button variant="secondary" onClick={() => setOpened(true)}>
          {copy('Load submitted printing requests')}
        </Button>
      ) : query.isPending ? (
        <LoadingState label={copy('Loading submitted requests…')} />
      ) : query.isError ? (
        <ErrorState
          onRetry={() => {
            void query.refetch()
          }}
        />
      ) : (
        <>
          {!query.data.items.some((row) => !['draft', 'cancelled'].includes(row.status)) ? (
            <EmptyState
              title={copy('No submitted print requests')}
              description={copy('This page has no submissions. Drafts and cancelled requests are hidden.')}
            />
          ) : (
            <ul className="request-list">
              {query.data.items
                .filter((row) => !['draft', 'cancelled'].includes(row.status))
                .map((row) => (
                  <li className="request-row" key={row.id}>
                    <p>
                      {copy('Printing request · revision')} {row.revision} ·{' '}
                      {copy(row.status.replaceAll('_', ' '))}
                    </p>
                    <p>{row.customer_notes}</p>
                    <Link className="button button--secondary" to={`/owner/requests/${row.id}`}>
                      {copy('Inspect printing request')} {row.id.slice(0, 8)}
                    </Link>
                  </li>
                ))}
            </ul>
          )}
          <div className="request-pagination">
            <Button
              variant="ghost"
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - 20))}
            >
              {copy('Previous submissions')}
            </Button>
            <Button
              variant="ghost"
              disabled={query.data.next_offset === null}
              onClick={() => setOffset(query.data.next_offset ?? offset)}
            >
              {copy('Next submissions')}
            </Button>
          </div>
        </>
      )}
    </Card>
  )
}
