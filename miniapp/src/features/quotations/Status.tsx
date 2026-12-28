import { useCopy } from '../../i18n/language'
import { labels, type State } from './shared'
export function Status({ state, owner }: { state: State; owner: boolean }) {
  const copy = useCopy()

  return <span className={'q-status q-' + state}>{copy(labels(owner)[state])}</span>
}
