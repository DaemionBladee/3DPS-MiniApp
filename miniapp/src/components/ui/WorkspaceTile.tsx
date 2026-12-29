import { ChevronRight, X, type LucideIcon } from 'lucide-react'
import { Activity, useRef, useState, type ReactNode } from 'react'
import { useCopy } from '../../i18n/language'

type Props = { title: string; description: string; icon: LucideIcon; children: ReactNode }

// Keep in-progress edits on close, but don't mount a private queue before the first tap.
export function WorkspaceTile({ title, description, icon: Icon, children }: Props) {
  const copy = useCopy()
  const sheet = useRef<HTMLDialogElement>(null)
  const [state, setState] = useState<'new' | 'open' | 'closed'>('new')
  return (
    <div className="workspace-tile">
      <h2 aria-label={copy(title)}>
        <button
          type="button"
          aria-label={copy(title)}
          aria-description={copy(description)}
          aria-haspopup="dialog"
          onClick={() => {
            setState('open')
            sheet.current?.showModal()
          }}
        >
          <span className="tile">
            <Icon />
          </span>
          <span>
            {copy(title)}
            <small>{copy(description)}</small>
          </span>
          <ChevronRight size={18} />
        </button>
      </h2>
      <dialog
        className="sheet workspace-sheet"
        aria-label={copy(title)}
        ref={sheet}
        onClose={() => setState('closed')}
      >
        <div className="workspace-bar">
          <Icon />
          <button className="icon-button" aria-label={copy('Close')} onClick={() => sheet.current?.close()}>
            <X />
          </button>
        </div>
        {state !== 'new' && <Activity mode={state === 'open' ? 'visible' : 'hidden'}>{children}</Activity>}
      </dialog>
    </div>
  )
}
