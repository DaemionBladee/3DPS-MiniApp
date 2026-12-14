import { designKey, updateDesign } from '../requests/project-cache'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiRequest, apiUpload } from '../../lib/api/client'
import { useAuth } from '../auth/context'
import type { DesignDetail } from './types'
import type { components } from '../../lib/api/schema'

type Command = {
  path: `/design-projects/${string}` | `/owner/design-projects/${string}` | `/requests/${string}`
  method: 'POST' | 'PATCH' | 'DELETE'
  body: object
  key: string
}
export function useDesign(identity?: string, requestId?: string) {
  const { session } = useAuth()
  const client = useQueryClient()
  const userId = session?.user.id
  const queryKey = designKey(userId, identity, requestId)
  const path = identity
    ? (`/design-projects/${identity}` as const)
    : (`/requests/${requestId}/design` as const)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [epoch, setEpoch] = useState(0)
  const failed = useRef<Command | null>(null)
  const [uploadFailure, setUploadFailure] = useState<{ file: File; purpose: string; key: string } | null>(
    null,
  )
  const [progress, setProgress] = useState<number | null>(null)
  const abort = useRef<AbortController | null>(null)
  const query = useQuery({
    queryKey,
    enabled: !!session && !!(identity || requestId),
    queryFn: ({ signal }) => apiRequest<DesignDetail>(path, { signal }),
  })
  const apply = useCallback((data: DesignDetail) => updateDesign(client, userId, data), [client, userId])
  const reload = useCallback(async () => {
    const result = await apiRequest<DesignDetail>(path)
    apply(result)
    setError(null)
    failed.current = null
    setUploadFailure(null)
    setEpoch((value) => value + 1)
  }, [path, apply])
  const send = useCallback(
    async (command: Command) => {
      if (!session) throw new ApiError('Sign in first.', 401, 'authentication_required')
      setBusy(true)
      try {
        const result = await apiRequest<DesignDetail>(command.path, {
          method: command.method,
          body: JSON.stringify(command.body),
          idempotencyKey: command.key,
          csrfToken: session.csrf_token,
        })
        apply(result)
        setError(null)
        failed.current = null
        return result
      } catch (failure) {
        const problem =
          failure instanceof ApiError
            ? failure
            : new ApiError('Cannot save this design. Retry or reload saved data.', 0, 'network_error')
        failed.current = command
        setError(problem)
        throw problem
      } finally {
        setBusy(false)
      }
    },
    [session, apply],
  )
  const mutate = useCallback(
    (action: string, body: object = {}, owner = false, method: Command['method'] = 'POST') => {
      const data = query.data
      if (!data) return Promise.reject(new Error('Load the design first'))
      return send({
        path: `/${owner ? 'owner/' : ''}design-projects/${data.id}/${action}`,
        body: { expected_version: data.request.version, ...body },
        method,
        key: crypto.randomUUID(),
      })
    },
    [send, query.data],
  )
  const transfer = useCallback(
    async (file: File, purpose: string, key: string = crypto.randomUUID()) => {
      const data = query.data
      if (!session || !data) return
      const controller = new AbortController()
      abort.current = controller
      setBusy(true)
      setProgress(0)
      try {
        const result = await apiUpload<DesignDetail>(
          `/requests/${data.request.id}/design/files?purpose=${purpose}&expected_version=${data.request.version}`,
          file,
          {
            csrfToken: session.csrf_token,
            idempotencyKey: key,
            maxBytes: 25 * 1024 * 1024,
            signal: controller.signal,
            onProgress: setProgress,
          },
        )
        apply(await apiRequest<DesignDetail>(`/design-projects/${result.id}`))
        setUploadFailure(null)
        setError(null)
      } catch (failure) {
        setUploadFailure({ file, purpose, key })
        setError(
          failure instanceof ApiError
            ? failure
            : new ApiError(
                'Upload interrupted. Retry or reload; committed data is preserved.',
                0,
                'upload_interrupted',
              ),
        )
      } finally {
        setBusy(false)
        setProgress(null)
        abort.current = null
      }
    },
    [session, apply, query.data],
  )
  const initialize = async () => {
    if (!session || !requestId || busy) return
    setBusy(true)
    try {
      const request = await apiRequest<components['schemas']['RequestResponse']>(`/requests/${requestId}`)
      const command: Command = {
        path: `/requests/${requestId}/design`,
        method: 'POST',
        body: { expected_version: request.version },
        key: crypto.randomUUID(),
      }
      await send(failed.current ?? command)
    } catch (failure) {
      setError(
        failure instanceof ApiError
          ? failure
          : new ApiError('Unable to initialize this draft. Try again.', 0, 'network_error'),
      )
    } finally {
      setBusy(false)
    }
  }
  useEffect(() => () => abort.current?.abort(), [])
  return {
    query,
    busy,
    error,
    epoch,
    progress,
    mutate,
    transfer,
    reload,
    initialize,
    cancel: () => abort.current?.abort(),
    retry: () => {
      if (uploadFailure) void transfer(uploadFailure.file, uploadFailure.purpose, uploadFailure.key)
      else if (failed.current) void send(failed.current).catch(() => undefined)
    },
  }
}
