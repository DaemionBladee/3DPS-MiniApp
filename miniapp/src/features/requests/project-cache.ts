import type { QueryClient } from '@tanstack/react-query'
import type { DesignDetail } from '../design/types'

export const designKey = (userId: string | undefined, designId?: string, requestId?: string) =>
  ['design', userId, designId, requestId] as const

export const printKey = (userId: string | undefined, requestId: string) =>
  ['printing-intake', userId, requestId] as const

export function invalidateProjectLists(client: QueryClient, userId: string | undefined) {
  void client.invalidateQueries({ queryKey: ['requests', userId] })
  void client.invalidateQueries({ queryKey: ['design-projects', userId] })
}

// A draft can be opened by either its design ID or its request ID. Keep existing
// entries in sync without recreating private data after the session was cleared.
export function updateDesign(client: QueryClient, userId: string | undefined, data: DesignDetail) {
  for (const key of [designKey(userId, data.id), designKey(userId, undefined, data.request.id)]) {
    client.setQueriesData<DesignDetail>({ queryKey: key, exact: true }, data)
  }
  if (data.linked_print_request) {
    void client.invalidateQueries({ queryKey: printKey(userId, data.linked_print_request.id) })
  }
  invalidateProjectLists(client, userId)
}
