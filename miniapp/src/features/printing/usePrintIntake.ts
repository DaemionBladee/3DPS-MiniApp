import { printKey } from '../requests/project-cache'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiRequest, apiUpload } from '../../lib/api/client'
import { useAuth } from '../auth/context'
import type { IntakeDetail, ItemSpecification, PrintingOptions } from './types'

type Command = { path: `/requests${string}`; method: 'POST' | 'PATCH' | 'DELETE'; body: object; key: string }
type FailedUpload = { itemId: string; file: File; key: string; message: string }

function blocksChanges(problem: ApiError) {
  return (
    problem.status === 0 ||
    problem.status === 409 ||
    problem.status >= 500 ||
    problem.code === 'invalid_response'
  )
}

export function usePrintIntake(requestId: string) {
  const { session } = useAuth()
  const queryClient = useQueryClient()
  const queryKey = printKey(session?.user.id, requestId)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const [pending, setPending] = useState<Command | null>(null)
  const blocked = useRef<ApiError | null>(null)
  const [resetEpoch, setResetEpoch] = useState(0)
  const [uploadProgress, setUploadProgress] = useState<{ name: string; percent: number } | null>(null)
  const [failedUploads, setFailedUploads] = useState<FailedUpload[]>([])
  const active = useRef(true)
  const uploadAbort = useRef<AbortController | null>(null)
  const queue = useRef<Promise<unknown>>(Promise.resolve())
  const query = useQuery({
    queryKey,
    enabled: !!session && !!requestId,
    queryFn: ({ signal }) => apiRequest<IntakeDetail>(`/requests/${requestId}/intake`, { signal }),
  })
  const catalog = useQuery({
    queryKey: ['printing-options', session?.user.id],
    enabled: !!session,
    queryFn: ({ signal }) => apiRequest<PrintingOptions>('/catalog/printing-options', { signal }),
  })
  const saved = useCallback(() => {
    const value = queryClient.getQueryData<IntakeDetail>(printKey(session?.user.id, requestId))
    if (!value) throw new ApiError('Load the saved draft first.', 409, 'draft_not_loaded')
    return value
  }, [queryClient, session?.user.id, requestId])
  const apply = useCallback(
    (value: IntakeDetail) => {
      queryClient.setQueriesData<IntakeDetail>(
        { queryKey: printKey(session?.user.id, requestId), exact: true },
        value,
      )
      void queryClient.invalidateQueries({ queryKey: ['requests', session?.user.id] })
      if (value.request.service_type === 'design_and_print') {
        void queryClient.invalidateQueries({ queryKey: ['design', session?.user.id] })
        void queryClient.invalidateQueries({ queryKey: ['design-projects', session?.user.id] })
      }
    },
    [queryClient, session?.user.id, requestId],
  )
  const send = useCallback(
    async (command: Command) => {
      if (!session) throw new ApiError('Sign in before changing a draft.', 401, 'authentication_required')
      setBusy(true)
      try {
        const value = await apiRequest<IntakeDetail>(command.path, {
          method: command.method,
          body: JSON.stringify(command.body),
          csrfToken: session.csrf_token,
          idempotencyKey: command.key,
        })
        apply(value)
        setError(null)
        setPending(null)
        blocked.current = null
        return value
      } catch (failure) {
        const problem =
          failure instanceof ApiError
            ? failure
            : new ApiError('Cannot save this draft. Try again.', 0, 'network_error')
        setPending(command)
        setError(problem)
        if (blocksChanges(problem)) blocked.current = problem
        throw problem
      } finally {
        setBusy(false)
      }
    },
    [session, apply],
  )
  const mutate = useCallback(
    (path: Command['path'], method: Command['method'], body: object) => {
      // Only an exact retry reuses a command key, including its original version.
      return send({ path, method, body, key: crypto.randomUUID() })
    },
    [send],
  )
  const enqueue = useCallback(<T>(work: () => Promise<T>, retry = false): Promise<T> => {
    const run = () => {
      if (!active.current) throw new DOMException('Draft closed', 'AbortError')
      if (blocked.current && !retry) return Promise.reject<T>(blocked.current)
      return work()
    }
    const next = queue.current.then(run, run)
    queue.current = next.catch(() => undefined)
    return next
  }, [])
  const saveItem = useCallback(
    (itemId: string, specification: ItemSpecification) =>
      enqueue(() =>
        mutate(`/requests/${requestId}/items/${itemId}`, 'PATCH', {
          expected_version: saved().request.version,
          specification,
        }),
      ),
    [enqueue, mutate, requestId, saved],
  )
  const savePreferences = useCallback(
    (notes: string, method: 'pickup' | 'delivery', fulfillmentNotes: string) =>
      enqueue(() =>
        mutate(`/requests/${requestId}/intake`, 'PATCH', {
          expected_version: saved().request.version,
          customer_notes: notes,
          fulfillment_method: method,
          fulfillment_notes: fulfillmentNotes,
        }),
      ),
    [enqueue, mutate, requestId, saved],
  )
  const removeItem = useCallback(
    (itemId: string) =>
      enqueue(async () => {
        const value = await mutate(`/requests/${requestId}/items/${itemId}`, 'DELETE', {
          expected_version: saved().request.version,
        })
        setFailedUploads((previous) => previous.filter((upload) => upload.itemId !== itemId))
        return value
      }),
    [enqueue, mutate, requestId, saved],
  )
  const submit = useCallback(
    () =>
      enqueue(() =>
        mutate(`/requests/${requestId}/submit`, 'POST', { expected_version: saved().request.version }),
      ),
    [enqueue, mutate, requestId, saved],
  )
  const reload = useCallback(async () => {
    const value = await apiRequest<IntakeDetail>(`/requests/${requestId}/intake`)
    apply(value)
    setPending(null)
    blocked.current = null
    setError(null)
    setFailedUploads([])
    setResetEpoch((value) => value + 1)
  }, [requestId, apply])
  const retry = useCallback(() => {
    if (pending) void enqueue(() => send(pending), true).catch(() => undefined)
  }, [enqueue, send, pending])
  const validateFiles = useCallback(
    (files: File[], remaining: number) => {
      if (!catalog.data) return false
      const maxBytes = catalog.data.max_file_bytes
      let problem: ApiError | null = null
      if (files.length > remaining) {
        problem = new ApiError(
          `Choose up to ${remaining} more models for this request.`,
          429,
          'request_item_limit',
        )
      } else if (files.some((file) => file.size < 1 || file.size > maxBytes)) {
        problem = new ApiError('Choose non-empty models within the file size limit.', 413, 'file_too_large')
      }
      setPending(null)
      setError(problem)
      return !problem
    },
    [catalog.data],
  )
  const transfer = useCallback(
    async (file: File, itemId: string, key: string) => {
      if (!active.current || !session || !catalog.data) return
      const controller = new AbortController()
      uploadAbort.current = controller
      setUploadProgress({ name: file.name, percent: 0 })
      setBusy(true)
      try {
        await apiUpload<IntakeDetail>(
          `/requests/${requestId}/files?item_id=${itemId}&expected_version=${saved().request.version}`,
          file,
          {
            csrfToken: session.csrf_token,
            idempotencyKey: key,
            maxBytes: catalog.data.max_file_bytes,
            signal: controller.signal,
            onProgress: (percent) => setUploadProgress({ name: file.name, percent }),
          },
        )
        apply(await apiRequest<IntakeDetail>(`/requests/${requestId}/intake`, { signal: controller.signal }))
        setFailedUploads((previous) => previous.filter((upload) => upload.itemId !== itemId))
      } catch (failure) {
        if (!active.current) return
        const message =
          failure instanceof DOMException && failure.name === 'AbortError'
            ? 'Upload cancelled. Select or retry the model when ready.'
            : failure instanceof ApiError
              ? failure.message
              : 'Upload failed. Try again.'
        setFailedUploads((previous) => [
          ...previous.filter((upload) => upload.itemId !== itemId),
          { itemId, file, key, message },
        ])
        if (!controller.signal.aborted)
          apply(
            await apiRequest<IntakeDetail>(`/requests/${requestId}/intake`, { signal: controller.signal }),
          )
        throw failure
      } finally {
        uploadAbort.current = null
        setUploadProgress(null)
        setBusy(false)
      }
    },
    [session, requestId, saved, apply, catalog.data],
  )
  const addFiles = useCallback(
    (files: File[]) =>
      enqueue(async () => {
        if (!catalog.data || !validateFiles(files, catalog.data.max_request_files - saved().items.length))
          return
        for (const file of files) {
          if (!active.current) return
          const oldIds = new Set(saved().items.map((item) => item.id))
          const value = await mutate(`/requests/${requestId}/items`, 'POST', {
            expected_version: saved().request.version,
          })
          const newItem = value.items.find((item) => !oldIds.has(item.id))
          if (!newItem) throw new Error('New item was not returned')
          await transfer(file, newItem.id, crypto.randomUUID())
        }
      }),
    [enqueue, catalog.data, mutate, requestId, saved, transfer, validateFiles],
  )
  const uploadForItem = useCallback(
    (itemId: string, file: File) =>
      enqueue(async () => {
        if (validateFiles([file], 1)) await transfer(file, itemId, crypto.randomUUID())
      }),
    [enqueue, transfer, validateFiles],
  )
  const retryUpload = useCallback(
    (upload: FailedUpload) => {
      void enqueue(() => transfer(upload.file, upload.itemId, upload.key)).catch(() => undefined)
    },
    [enqueue, transfer],
  )
  useEffect(() => {
    active.current = true
    return () => {
      active.current = false
      uploadAbort.current?.abort()
    }
  }, [])
  const locked = !!error && blocksChanges(error)
  return {
    query,
    catalog,
    busy,
    error,
    locked,
    canRetry: !!pending,
    resetEpoch,
    uploadProgress,
    failedUploads,
    saveItem,
    savePreferences,
    removeItem,
    submit,
    addFiles,
    uploadForItem,
    retryUpload,
    reload,
    retry,
    clearValidationError: () => {
      if (error && !locked) {
        setError(null)
        setPending(null)
      }
    },
    cancelUpload: () => uploadAbort.current?.abort(),
  }
}
