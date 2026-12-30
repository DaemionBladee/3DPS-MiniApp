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
  it('renders the launch prompt in WebViews without Object.hasOwn', () => {
    const original = Object.getOwnPropertyDescriptor(Object, 'hasOwn')
    let label: string
    try {
      Object.defineProperty(Object, 'hasOwn', { configurable: true, value: undefined })
      label = translate('Open in Telegram')
    } finally {
      if (original) Object.defineProperty(Object, 'hasOwn', original)
      else Reflect.deleteProperty(Object, 'hasOwn')
    }
    expect(label).toBe('Telegram မှ ဖွင့်ပါ')
  })

  it('leaves unknown labels intact without inheriting object members', () => {
    for (const label of ['prototype', '__proto__', 'constructor', 'toString', '<b>new flag</b>'])
      expect(translate(label)).toBe(label)
  })
})
