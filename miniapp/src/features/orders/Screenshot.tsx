import { useEffect, useState } from 'react'
import { apiPrivateBlob } from '../../lib/api/client'

export function Screenshot({ file, orderId }: { file?: File; orderId?: string }) {
  const [url, show] = useState('')
  const [failed, fail] = useState(false)
  useEffect(() => {
    let active = true
    let local = ''
    show('')
    fail(false)
    function display(blob: Blob) {
      if (!active) return
      local = URL.createObjectURL(blob)
      show(local)
    }
    if (file) display(file)
    else if (orderId)
      void apiPrivateBlob(`/owner/orders/${orderId}/receipt`)
        .then(display)
        .catch(() => {
          if (active) fail(true)
        })
    return () => {
      active = false
      if (local) URL.revokeObjectURL(local)
    }
  }, [file, orderId])
  if (failed)
    return (
      <p role="alert">
        Could not preview the screenshot. Close this form and retry or download the screenshot.
      </p>
    )
  if (!url) return <small role="status">Loading screenshot…</small>
  return <img className="transfer-image" src={url} alt="Transfer screenshot" />
}
