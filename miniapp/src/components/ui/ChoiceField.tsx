import { Check, ChevronDown, CircleHelp, Layers, X } from 'lucide-react'
import { useId, useRef } from 'react'
import { createPortal } from 'react-dom'
import { useCopy } from '../../i18n/language'
import { useTelegramMobile } from '../../integrations/telegram/context'

type Choice = { key: string; label: string }
type Props = {
  id: string
  label: string
  value: string
  options: Choice[]
  placeholder?: string
  disabled?: boolean
  onChoose: (value: string) => void
}

function Sample({ code }: { code: string }) {
  if (code === 'dev-white' || code === 'dev-black')
    return <span aria-hidden="true" className={'filament-swatch ' + code} />
  if (code === 'dev-pla' || code === 'dev-petg')
    return (
      <svg className="filament-reel" viewBox="0 0 44 44" aria-hidden="true">
        <circle cx="22" cy="22" r="20" fill="var(--spool-rim)" />
        <circle cx="22" cy="22" r="16" fill="var(--spool-light)" />
        <g fill="none" stroke="var(--spool-rim)" strokeOpacity=".36">
          <circle cx="22" cy="22" r="14" />
          <circle cx="22" cy="22" r="12" />
          <circle cx="22" cy="22" r="10" />
        </g>
        <circle cx="22" cy="22" r="7" fill="var(--app-panel)" stroke="var(--spool-rim)" strokeWidth="3" />
      </svg>
    )
  if (code === 'not-sure') return <CircleHelp size={22} aria-hidden />
  if (code === 'dev-standard' || code === 'dev-fine') return <Layers size={22} aria-hidden />
  if (code === 'custom_design' || code === 'design_and_print')
    return <img src={code === 'custom_design' ? '/studio/design.webp' : '/studio/layers.webp'} alt="" />
  return null
}

export function ChoiceField({ id, label, value, options, placeholder, disabled, onChoose }: Props) {
  const mobile = useTelegramMobile()
  const copy = useCopy()
  const sheet = useRef<HTMLDialogElement>(null)
  const title = useId()
  const selected = options.find((option) => option.key === value)
  if (!mobile)
    return (
      <>
        <label htmlFor={id}>{copy(label)}</label>
        <select id={id} value={value} disabled={disabled} onChange={(event) => onChoose(event.target.value)}>
          {placeholder && <option value="">{copy(placeholder)}</option>}
          {options.map((option) => (
            <option key={option.key} value={option.key}>
              {copy(option.label)}
            </option>
          ))}
        </select>
      </>
    )

  function choose(key: string) {
    sheet.current?.close()
    if (!disabled && key !== value) onChoose(key)
  }

  return (
    <>
      <button
        type="button"
        id={id}
        className="choice-trigger"
        aria-haspopup="dialog"
        disabled={disabled}
        onClick={() => {
          const dialog = sheet.current
          if (!dialog) return
          dialog.showModal()
          const current =
            dialog.querySelector<HTMLButtonElement>('[aria-pressed="true"]') ??
            dialog.querySelector<HTMLButtonElement>('.choice-list button')
          current?.focus({ preventScroll: true })
          current?.scrollIntoView({ block: 'nearest' })
        }}
      >
        <span>{copy(label)}</span>
        <strong>
          <Sample code={selected?.key ?? ''} />
          {copy(selected?.label ?? placeholder ?? '')}
        </strong>
        <ChevronDown size={18} aria-hidden />
      </button>
      {createPortal(
        <dialog
          ref={sheet}
          className="sheet choice-sheet"
          aria-labelledby={title}
          onClick={(event) => {
            if (
              event.target === event.currentTarget &&
              event.clientY < event.currentTarget.getBoundingClientRect().top
            )
              sheet.current?.close()
          }}
        >
          <header>
            <h2 id={title}>{copy(label)}</h2>
            <button
              type="button"
              className="icon-button"
              aria-label={copy('Close')}
              onClick={() => sheet.current?.close()}
            >
              <X />
            </button>
          </header>
          <div className="choice-list">
            {options.map((option) => (
              <button
                type="button"
                key={option.key}
                aria-pressed={value === option.key}
                disabled={disabled}
                onClick={() => choose(option.key)}
              >
                <Sample code={option.key} />
                <span>{copy(option.label)}</span>
                {value === option.key && <Check size={20} aria-hidden />}
              </button>
            ))}
          </div>
          {placeholder && value && (
            <button
              className="button button--ghost"
              type="button"
              disabled={disabled}
              onClick={() => choose('')}
            >
              {copy('Clear selection')}
            </button>
          )}
        </dialog>,
        document.body,
      )}
    </>
  )
}
