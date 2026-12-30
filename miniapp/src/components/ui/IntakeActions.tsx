import type { PropsWithChildren } from 'react'
import { createPortal } from 'react-dom'
import { useOutletContext } from 'react-router-dom'

export function IntakeActions({ children }: PropsWithChildren) {
  // On phones the shell reserves space between the scrolling form and navigation.
  const slot = useOutletContext<HTMLDivElement | null>()
  const actions = <div className="print-bottom-bar">{children}</div>
  return slot ? createPortal(actions, slot) : actions
}
