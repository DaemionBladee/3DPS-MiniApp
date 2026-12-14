/** Raw launch proof only. This function never parses a user or grants a role. */
export function getRawTelegramInitData(): string | null {
  const raw = window.Telegram?.WebApp?.initData
  return typeof raw === 'string' && raw.length > 0 ? raw : null
}

/**
 * Match the backend's canonical single-use proof digest without reading the
 * user or sending the raw launch on reload. Only the server verifies HMAC.
 * An invalid digest must never restore a previous account's workspace.
 */
export async function launchFingerprint(raw: string): Promise<string> {
  const fields = new URLSearchParams(raw)
  const hash = fields.get('hash')
  if (!hash || !/^[0-9a-f]{64}$/i.test(hash) || fields.getAll('hash').length !== 1) return 'invalid'
  fields.delete('hash')
  fields.sort()
  const pairs: string[] = []
  for (const [key, value] of fields) {
    if (!/^[a-zA-Z0-9_]{1,64}$/.test(key) || /[\r\n]/.test(value) || fields.getAll(key).length !== 1)
      return 'invalid'
    pairs.push(key + '=' + value)
  }
  const data = new TextEncoder().encode(pairs.join('\n'))
  const bytes = new Uint8Array(data.length + 32)
  bytes.set(data)
  for (let i = 0; i < 32; i++) bytes[data.length + i] = parseInt(hash.slice(2 * i, 2 * i + 2), 16)
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')
}
