import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { DataTable, Modal, Pagination, SearchBar } from './index'

afterEach(cleanup)

it('provides a controlled search field with a clear action', () => {
  const onChange = vi.fn()
  render(<SearchBar label="Search orders" onChange={onChange} value="soup" />)

  fireEvent.change(screen.getByRole('searchbox', { name: 'Search orders' }), {
    target: { value: 'soup dumplings' },
  })
  expect(onChange).toHaveBeenCalledWith('soup dumplings')

  fireEvent.click(screen.getByRole('button', { name: 'Clear search' }))
  expect(onChange).toHaveBeenLastCalledWith('')
})

it('renders accessible data tables and empty states', () => {
  type Item = { id: string; name: string }
  const columns = [{ key: 'name', header: 'Name', render: (item: Item) => item.name }]
  const { rerender } = render(
    <DataTable columns={columns} getRowKey={(item) => item.id} rows={[{ id: '1', name: 'Soup' }]} />,
  )

  expect(screen.getByRole('table')).toBeTruthy()
  expect(screen.getByRole('cell', { name: 'Soup' })).toBeTruthy()

  rerender(
    <DataTable
      columns={columns}
      emptyDescription="Add a record to get started."
      emptyTitle="Nothing here"
      getRowKey={(item) => item.id}
      rows={[]}
    />,
  )
  expect(screen.getByRole('heading', { name: 'Nothing here' })).toBeTruthy()
})

it('closes a modal on Escape and supports accessible pagination controls', () => {
  const onClose = vi.fn()
  const onPageChange = vi.fn()
  render(
    <>
      <Modal onClose={onClose} open title="Confirm update">
        Review before saving.
      </Modal>
      <Pagination onPageChange={onPageChange} page={2} pageSize={10} totalItems={25} />
    </>,
  )

  expect(screen.getByRole('dialog', { name: 'Confirm update' })).toBeTruthy()
  expect(screen.getByRole('dialog', { name: 'Confirm update' }).classList).toContain(
    'bm-operation-drawer',
  )
  fireEvent.keyDown(document, { key: 'Escape' })
  expect(onClose).toHaveBeenCalledOnce()

  fireEvent.click(screen.getByRole('button', { name: 'Next page' }))
  expect(onPageChange).toHaveBeenCalledWith(3)
})
