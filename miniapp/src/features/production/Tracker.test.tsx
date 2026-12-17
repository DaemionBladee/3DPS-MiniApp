import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import { apiDownload } from '../../lib/api/client'
import { Tracker } from './Tracker'
import type { Schema } from './work'

vi.mock('../../lib/api/client', () => ({ apiDownload: vi.fn() }))
const design: Schema['Progress'] = {
  phase: 'completed',
  design_version: 2,
  total: 0,
  passed: 0,
  milestones: [],
}

it('keeps manufacturing-only handoff separate from physical delivery and digital rights', () => {
  render(
    <MemoryRouter>
      <Tracker p={design} owner={false} id="a" />
    </MemoryRouter>,
  )
  expect(screen.getByText(/excludes downloadable files/)).toBeVisible()
  expect(screen.queryByRole('link')).toBeNull()
  expect(screen.queryByRole('button')).toBeNull()
  expect(screen.queryByRole('progressbar')).toBeNull()
})

it('requests only the released design and surfaces a failed download', async () => {
  vi.mocked(apiDownload).mockRejectedValueOnce(new Error('Download unavailable'))
  render(
    <MemoryRouter>
      <Tracker p={{ ...design, file_id: 'file-2', file_name: 'bracket.stl' }} owner={false} id="a" />
    </MemoryRouter>,
  )
  expect(screen.getByText(/Version 2/)).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Download approved model' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Refresh the order')
  expect(apiDownload).toHaveBeenCalledWith('/files/file-2/download', 'bracket.stl')
})
