export const format = (iso: string) =>
  new Date(iso).toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
const time = (iso: string) =>
  new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
export function period(a: string, b: string) {
  const same = new Date(a).toDateString() === new Date(b).toDateString()
  return format(a) + ' – ' + (same ? time(b) : format(b))
}
