import type { components } from '../../lib/api/schema'

export type Schema = components['schemas']
export type Spool = Schema['SpoolDetail']
export type Row = Schema['SpoolRow']
export type Edit =
  | { action: 'spools' }
  | { action: 'adjustments' | 'minimum'; spool: Spool }
  | { action: 'usage'; spool: Spool; allocation: Schema['Allocation'] }
export const base = '/owner/inventory'
export const weight = (g: string | number) =>
  Number(g).toLocaleString('en-US', { maximumFractionDigits: 3 }) + ' g'
export const free = (row: Pick<Row, 'on_hand' | 'reserved'>) => Number(row.on_hand) - Number(row.reserved)
export const isLow = (r: Row) => Number(r.variant_free) <= Number(r.minimum_g)
export const color = (r: Row) => (r.color_key === 'dev-white' ? 'White' : 'Black')
export const events: Record<string, string> = {
  purchase: 'Purchase',
  opening_stock: 'Opening stock',
  count: 'Stocktake',
  add: 'Correction in',
  remove: 'Correction out',
  return: 'Returned to stock',
  waste: 'Waste',
  minimum: 'Variant minimum',
  held: 'Checkout hold',
  firm: 'Reservation confirmed',
  released: 'Reservation released',
  expired: 'Hold expired',
  partial_use: 'Partial usage',
  consumed: 'Reservation used',
}
