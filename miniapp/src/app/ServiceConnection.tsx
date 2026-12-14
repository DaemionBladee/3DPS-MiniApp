import { useAuth } from '../features/auth/context'
import { useQuery } from '@tanstack/react-query'
import { apiRequest } from '../lib/api/client'
import { Button } from '../components/ui/Button'
import { Wifi } from 'lucide-react'
import { ErrorState, LoadingState } from '../components/ui/States'

/** Optional local transport check; never a mock server or an identity probe. */
export function ServiceConnection() {
  const { session } = useAuth()
  const connection = useQuery({
    queryKey: ['service-health'],
    queryFn: ({ signal }) => apiRequest('/health', { signal }),
    enabled: false,
  })
  return (
    <footer className="connection-card">
      <span>{session ? 'Simulation only' : 'Development preview'} · No live orders or payments</span>
      {connection.isFetching ? (
        <LoadingState label="Checking service connection…" />
      ) : connection.isError ? (
        <ErrorState
          title="Service not connected"
          description={connection.error.message}
          onRetry={() => {
            void connection.refetch()
          }}
        />
      ) : connection.isSuccess ? (
        <p role="status">Service reachable. This does not sign you in or enable ordering.</p>
      ) : (
        <Button
          variant="ghost"
          onClick={() => {
            void connection.refetch()
          }}
        >
          <Wifi size={16} />
          Check connection
        </Button>
      )}
    </footer>
  )
}
