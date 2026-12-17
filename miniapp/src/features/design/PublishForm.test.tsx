import { render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { PublishForm } from './DesignForms'

it('allows an interim preview and reserves the last proof for the final model', () => {
  const props = { files: [], disabled: false, publish: vi.fn() }
  const { rerender } = render(<PublishForm {...props} finalProof={false} />)
  const model = screen.getByLabelText('Final model (required for handoff)')
  expect(model).not.toBeRequired()
  expect(screen.getByText(/preview alone uses a proof version/)).toBeVisible()
  rerender(<PublishForm {...props} finalProof />)
  expect(model).toBeRequired()
  expect(screen.getByText(/last proof in scope/)).toBeVisible()
})
