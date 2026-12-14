import { labels, type State } from './shared'
export function Status({ state, owner }: { state: State; owner: boolean }) {
  return <span className={'q-status q-' + state}>{labels(owner)[state]}</span>
}
