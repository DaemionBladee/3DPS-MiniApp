import { useCopy } from '../../i18n/language'
import { useQuery } from '@tanstack/react-query'
import { Maximize2, X, ZoomIn, ZoomOut } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Button } from '../../components/ui/Button'
import { ApiError, apiPrivateBlob } from '../../lib/api/client'
import { useAuth } from '../auth/context'
import type { Order } from './workflow'

function Viewer({ url, close, beforeSubmit }: { url: string; close: () => void; beforeSubmit: boolean }) {
  const copy = useCopy()

  const modal = useRef<HTMLDialogElement>(null)
  const [zoomed, zoom] = useState(false)
  useEffect(() => {
    modal.current?.showModal()
  }, [])
  return createPortal(
    <dialog
      className="proof-viewer"
      aria-label={copy('Payment screenshot')}
      ref={modal}
      onCancel={(event) => event.stopPropagation()}
      onClose={(event) => {
        event.stopPropagation()
        close()
      }}
    >
      <header>
        <strong>{copy('Payment screenshot')}</strong>
        <button
          type="button"
          className="icon-button"
          aria-label={zoomed ? copy('Fit screenshot') : copy('Zoom in')}
          onClick={() => zoom(!zoomed)}
        >
          {zoomed ? <ZoomOut /> : <ZoomIn />}
        </button>
        <button
          type="button"
          className="icon-button"
          aria-label={copy('Close screenshot')}
          onClick={() => modal.current?.close()}
        >
          <X />
        </button>
      </header>
      <div className={zoomed ? 'proof-canvas zoomed' : 'proof-canvas'} tabIndex={0}>
        <img src={url} alt={copy('Full payment screenshot')} />
      </div>
      {beforeSubmit && (
        <footer>
          <span>{copy('Not sent yet')}</span>
          <Button onClick={() => modal.current?.close()}>{copy('Back to form')}</Button>
        </footer>
      )}
    </dialog>,
    document.body,
  )
}

export function ReceiptPreview({ order, onReady }: { order: Order; onReady?: (ready: boolean) => void }) {
  const copy = useCopy()

  const { session } = useAuth()
  const owner = session?.user.role === 'owner'
  const { order_id: id, version } = order
  const receipt = useQuery({
    queryKey: ['order-receipt', session?.user.id, owner, id, version],
    queryFn: () =>
      apiPrivateBlob(
        owner ? `/owner/orders/${id}/receipt?version=${version}` : `/orders/${id}/receipt?version=${version}`,
      ),
    staleTime: Infinity,
    gcTime: 0,
  })
  if (receipt.error instanceof ApiError && receipt.error.status === 409)
    return <p role="alert">{copy('The order changed. Refresh it to see the current screenshot.')}</p>
  const retry = () => void receipt.refetch()
  if (receipt.isError) return <PreviewError retry={retry} />
  if (!receipt.data || receipt.isFetching) return <small role="status">{copy('Loading screenshot…')}</small>
  return <Screenshot file={receipt.data} retry={retry} onReady={onReady} />
}

type PreviewOptions = {
  beforeSubmit?: boolean
  retry?: (() => void) | undefined
  onReady?: ((ready: boolean) => void) | undefined
}

function PreviewError({ retry }: Pick<PreviewOptions, 'retry'>) {
  const copy = useCopy()

  if (!retry) return <p role="alert">{copy('This image could not be opened. Choose another screenshot.')}</p>
  return (
    <div role="alert">
      {copy('Could not load the screenshot.')}{' '}
      <button type="button" className="q-link" onClick={retry}>
        {copy('Retry preview')}
      </button>
    </div>
  )
}

export function Screenshot({ file, ...options }: PreviewOptions & { file: Blob }) {
  const copy = useCopy()

  const [source, setSource] = useState<{ file: Blob; url: string }>()
  useEffect(() => {
    const url = URL.createObjectURL(file)
    setSource({ file, url })
    return () => URL.revokeObjectURL(url)
  }, [file])
  if (source?.file !== file) return <small role="status">{copy('Loading screenshot…')}</small>
  return <PreviewCard key={source.url} url={source.url} {...options} />
}

function PreviewCard({ url, retry, onReady, beforeSubmit = false }: PreviewOptions & { url: string }) {
  const copy = useCopy()

  const [open, expand] = useState(beforeSubmit)
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading')
  if (status === 'failed') return <PreviewError retry={retry} />
  return (
    <>
      <button
        type="button"
        className={onReady ? 'proof-card expanded' : 'proof-card'}
        disabled={status !== 'ready'}
        aria-label={copy('View payment screenshot')}
        onClick={() => expand(true)}
      >
        <img
          src={url}
          alt={copy('Transfer screenshot')}
          onLoad={() => {
            setStatus('ready')
            onReady?.(true)
          }}
          onError={() => {
            setStatus('failed')
            onReady?.(false)
          }}
        />
        <span>
          <strong>{copy('Payment screenshot')}</strong>
          <small>{copy('View full size')}</small>
        </span>
        <Maximize2 size={18} />
      </button>
      {open && status === 'ready' && (
        <Viewer url={url} beforeSubmit={beforeSubmit} close={() => expand(false)} />
      )}
    </>
  )
}
