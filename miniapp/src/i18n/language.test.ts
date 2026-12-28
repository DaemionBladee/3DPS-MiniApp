import { describe, expect, it } from 'vitest'
import { translate } from './language'
import { labels } from '../features/quotations/shared'
import { status, history } from '../features/orders/workflow'
import { phases, labels as actions, historyLabels } from '../features/production/work'

describe('Burmese vocabulary', () => {
  it('covers both roles’ quote, payment and production states and actions', () => {
    for (const group of [labels(false), labels(true), status, history, phases, actions, historyLabels]) {
      for (const key of Object.values(group)) {
        expect(translate(key), key).toMatch(/[\u1000-\u109f]/u)
      }
    }
  })
  it('leaves unknown labels intact without inheriting object members', () => {
    for (const label of ['prototype', '__proto__', 'constructor', 'toString', '<b>new flag</b>'])
      expect(translate(label)).toBe(label)
  })
})
