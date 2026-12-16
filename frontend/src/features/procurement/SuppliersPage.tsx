import { BookOpen, Plus, RefreshCw, Trash2, Truck } from 'lucide-react'
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../api/client'
import { getIngredients } from '../../api/intelligenceApi'
import {
  addSupplierCatalogItem,
  createSupplier,
  deleteSupplierCatalogItem,
  getSupplierCatalog,
  getSuppliers,
  updateSupplier,
} from '../../api/procurementApi'
import type { Ingredient, SupplierIngredientRecord, SupplierRecord } from '../../api/types'
import {
  DataTable,
  EmptyState,
  ErrorState,
  FormInput,
  FormSelect,
  LoadingState,
  Modal,
  PageHeader,
  PrimaryButton,
  SearchBar,
  SecondaryButton,
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
} from '../../components/ui'
import { TableSkeleton } from '../../components/Skeletons'
import { formatDecimal, formatMoney, isValidNonNegativeDecimal, isValidPositiveDecimal } from '../menu/menuEngineering'
import { useWorkspace } from '../workspace/useWorkspace'

function SuppliersPage() {
  const { restaurant } = useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [suppliers, setSuppliers] = useState<SupplierRecord[]>([])
  const [searchQuery, setSearchQuery] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)
  const [toast, setToast] = useState<string | null>(null)

  const [editing, setEditing] = useState<SupplierRecord | null>(null)
  const [modalOpen, setModalOpen] = useState(false)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [phone, setPhone] = useState('')
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const [catalogSupplier, setCatalogSupplier] = useState<SupplierRecord | null>(null)
  const [catalogItems, setCatalogItems] = useState<SupplierIngredientRecord[]>([])
  const [ingredients, setIngredients] = useState<Ingredient[]>([])
  const [catalogLoading, setCatalogLoading] = useState(false)
  const [catalogError, setCatalogError] = useState<string | null>(null)
  const [catIngredientId, setCatIngredientId] = useState('')
  const [catPrice, setCatPrice] = useState('1.00')
  const [catMoq, setCatMoq] = useState('1')
  const [catLeadTime, setCatLeadTime] = useState('2')
  const [catSku, setCatSku] = useState('')
  const [catPreferred, setCatPreferred] = useState(true)

  const refreshData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const items = await getSuppliers(restaurant.id, {
        search: searchQuery.trim() || undefined,
      })
      setSuppliers(items)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id, searchQuery])

  useEffect(() => {
    let active = true
    getSuppliers(restaurant.id, { search: searchQuery.trim() || undefined })
      .then((items) => {
        if (active) {
          setSuppliers(items)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, searchQuery, reloadToken])

  function openCreate() {
    setEditing(null)
    setName('')
    setEmail('')
    setPhone('')
    setFormError(null)
    setModalOpen(true)
  }

  function openEdit(supplier: SupplierRecord) {
    setEditing(supplier)
    setName(supplier.name)
    setEmail(supplier.email ?? '')
    setPhone(supplier.phone ?? '')
    setFormError(null)
    setModalOpen(true)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setFormError(null)
    if (!name.trim()) {
      setFormError('Supplier name is required.')
      return
    }
    setSaving(true)
    try {
      if (editing) {
        await updateSupplier(restaurant.id, editing.id, {
          name: name.trim(),
          email: email.trim() || null,
          phone: phone.trim() || null,
        })
        setToast(`Updated ${name.trim()}.`)
      } else {
        await createSupplier(restaurant.id, {
          name: name.trim(),
          email: email.trim() || null,
          phone: phone.trim() || null,
        })
        setToast(`Added ${name.trim()}.`)
      }
      setModalOpen(false)
      await refreshData()
    } catch (err) {
      setFormError(getApiErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function openCatalog(supplier: SupplierRecord) {
    setCatalogSupplier(supplier)
    setCatalogError(null)
    setCatalogLoading(true)
    try {
      const [items, ingList] = await Promise.all([
        getSupplierCatalog(restaurant.id, supplier.id),
        getIngredients(restaurant.id),
      ])
      setCatalogItems(items)
      setIngredients(ingList)
      setCatIngredientId(ingList[0]?.id ?? '')
      setCatPrice(ingList[0]?.unit_cost ?? '1.00')
      setCatMoq('1')
      setCatLeadTime('2')
      setCatSku('')
      setCatPreferred(true)
    } catch (err) {
      setCatalogError(getApiErrorMessage(err))
    } finally {
      setCatalogLoading(false)
    }
  }

  async function handleAddCatalogItem(event: FormEvent) {
    event.preventDefault()
    if (!catalogSupplier) return
    setCatalogError(null)
    if (
      !catIngredientId ||
      !isValidNonNegativeDecimal(catPrice) ||
      !isValidPositiveDecimal(catMoq)
    ) {
      setCatalogError('Select an ingredient with a valid unit price and positive MOQ.')
      return
    }
    const leadDays = Number.parseInt(catLeadTime, 10)
    if (Number.isNaN(leadDays) || leadDays < 0) {
      setCatalogError('Lead time days must be 0 or greater.')
      return
    }
    setSaving(true)
    try {
      await addSupplierCatalogItem(restaurant.id, catalogSupplier.id, {
        ingredient_id: catIngredientId,
        supplier_sku: catSku.trim() || null,
        unit_price: catPrice.trim(),
        min_order_quantity: catMoq.trim(),
        lead_time_days: leadDays,
        is_preferred: catPreferred,
      })
      const updated = await getSupplierCatalog(restaurant.id, catalogSupplier.id)
      setCatalogItems(updated)
      setToast('Added ingredient to supplier catalog.')
    } catch (err) {
      setCatalogError(getApiErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  async function handleDeleteCatalogItem(catalogId: string) {
    if (!catalogSupplier) return
    setCatalogError(null)
    try {
      await deleteSupplierCatalogItem(restaurant.id, catalogSupplier.id, catalogId)
      setCatalogItems((prev) => prev.filter((item) => item.id !== catalogId))
      setToast('Removed catalog item.')
    } catch (err) {
      setCatalogError(getApiErrorMessage(err))
    }
  }

  async function handleToggleActive(supplier: SupplierRecord) {
    try {
      await updateSupplier(restaurant.id, supplier.id, { is_active: !supplier.is_active })
      setToast(`${supplier.name} ${supplier.is_active ? 'deactivated' : 'activated'}.`)
      await refreshData()
    } catch (err) {
      setError(getApiErrorMessage(err))
    }
  }

  const columns: DataTableColumn<SupplierRecord>[] = [
    {
      key: 'name',
      header: 'Supplier',
      render: (row) => (
        <div className="flex items-center gap-2">
          <Truck aria-hidden="true" className="text-bm-muted" size={16} />
          <span className="font-semibold text-bm-text">{row.name}</span>
        </div>
      ),
    },
    {
      key: 'contact',
      header: 'Contact',
      render: (row) => (
        <div className="text-xs text-bm-muted">
          <p>{row.email ?? 'No email'}</p>
          <p>{row.phone ?? 'No phone'}</p>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (row) =>
        row.is_active ? (
          <StatusBadge tone="success">Active</StatusBadge>
        ) : (
          <StatusBadge tone="warning">Inactive</StatusBadge>
        ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (row) =>
        canManage ? (
          <div className="flex flex-wrap gap-2">
            <SecondaryButton onClick={() => void openCatalog(row)} type="button">
              <BookOpen aria-hidden="true" size={14} />
              Catalog
            </SecondaryButton>
            <SecondaryButton onClick={() => openEdit(row)} type="button">
              Edit
            </SecondaryButton>
            <SecondaryButton onClick={() => void handleToggleActive(row)} type="button">
              {row.is_active ? 'Deactivate' : 'Activate'}
            </SecondaryButton>
          </div>
        ) : (
          <SecondaryButton onClick={() => void openCatalog(row)} type="button">
            <BookOpen aria-hidden="true" size={14} />
            Catalog
          </SecondaryButton>
        ),
    },
  ]

  return (
    <div className="space-y-6">
      {toast && <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />}

      <PageHeader
        actions={
          <div className="flex flex-wrap gap-2">
            <SecondaryButton
              onClick={() => {
                setLoading(true)
                setReloadToken((t) => t + 1)
              }}
              type="button"
            >
              <RefreshCw aria-hidden="true" size={16} />
              Refresh
            </SecondaryButton>
            {canManage && (
              <PrimaryButton onClick={openCreate} type="button">
                <Plus aria-hidden="true" size={16} />
                Add supplier
              </PrimaryButton>
            )}
          </div>
        }
        description="Maintain vendor contacts used for branch purchase orders and receiving."
        eyebrow="Procurement"
        title="Suppliers"
      />

      {loading && suppliers.length === 0 ? (
        <TableSkeleton columns={5} label="Loading suppliers..." rows={4} />
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={() => {
            setLoading(true)
            setReloadToken((t) => t + 1)
          }}
          title="Could not load suppliers"
        />
      ) : (
        <section className="rounded-2xl border border-bm-border bg-white p-5 shadow-bm-card">
          <div className="mb-4">
            <SearchBar
              onChange={setSearchQuery}
              placeholder="Search suppliers..."
              value={searchQuery}
            />
          </div>
          {suppliers.length === 0 ? (
            <EmptyState
              description="Add a supplier before creating purchase orders."
              title="No suppliers configured"
            />
          ) : (
            <DataTable columns={columns} getRowKey={(row) => row.id} rows={suppliers} />
          )}
        </section>
      )}

      <Modal
        onClose={() => setModalOpen(false)}
        open={modalOpen}
        title={editing ? 'Edit supplier' : 'Add supplier'}
      >
        <form className="space-y-4" onSubmit={handleSubmit}>
          {formError && (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{formError}</p>
          )}
          <FormInput
            label="Supplier name"
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. Fresh Farms Produce"
            value={name}
          />
          <FormInput
            label="Email (optional)"
            onChange={(event) => setEmail(event.target.value)}
            placeholder="orders@supplier.com"
            type="email"
            value={email}
          />
          <FormInput
            label="Phone (optional)"
            onChange={(event) => setPhone(event.target.value)}
            placeholder="+1 555-0100"
            value={phone}
          />
          <div className="flex justify-end gap-2 pt-2">
            <SecondaryButton onClick={() => setModalOpen(false)} type="button">
              Cancel
            </SecondaryButton>
            <PrimaryButton disabled={saving} type="submit">
              {saving ? 'Saving...' : 'Save supplier'}
            </PrimaryButton>
          </div>
        </form>
      </Modal>

      <Modal
        onClose={() => setCatalogSupplier(null)}
        open={catalogSupplier !== null}
        title={catalogSupplier ? `${catalogSupplier.name} — Ingredient catalog` : 'Supplier catalog'}
      >
        <div className="space-y-4">
          {catalogError && (
            <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">{catalogError}</p>
          )}
          {catalogLoading ? (
            <LoadingState label="Loading catalog..." />
          ) : catalogItems.length === 0 ? (
            <p className="text-xs text-bm-muted">No catalog ingredients linked to this supplier yet.</p>
          ) : (
            <div className="max-h-56 space-y-2 overflow-y-auto">
              {catalogItems.map((entry) => (
                <div
                  className="flex items-center justify-between rounded-xl border border-bm-border px-3 py-2 text-xs"
                  key={entry.id}
                >
                  <div>
                    <p className="font-semibold text-bm-text">
                      {entry.ingredient_name ?? entry.ingredient_id}{' '}
                      {entry.is_preferred && <StatusBadge tone="success">Preferred</StatusBadge>}
                    </p>
                    <p className="text-bm-muted">
                      {formatMoney(restaurant.currency, entry.unit_price)} / {entry.purchase_unit ?? entry.ingredient_unit ?? 'unit'} · MOQ {formatDecimal(entry.min_order_quantity)} · Lead {entry.lead_time_days}d
                      {entry.supplier_sku ? ` · SKU ${entry.supplier_sku}` : ''}
                    </p>
                  </div>
                  {canManage && (
                    <SecondaryButton
                      aria-label={`Remove ${entry.ingredient_name ?? 'item'}`}
                      onClick={() => void handleDeleteCatalogItem(entry.id)}
                      type="button"
                    >
                      <Trash2 aria-hidden="true" size={14} />
                    </SecondaryButton>
                  )}
                </div>
              ))}
            </div>
          )}

          {canManage && ingredients.length > 0 && (
            <form className="space-y-3 border-t border-bm-border pt-3" onSubmit={handleAddCatalogItem}>
              <p className="text-xs font-semibold uppercase tracking-wide text-bm-muted">
                Add ingredient to catalog
              </p>
              <FormSelect
                label="Catalog ingredient"
                onChange={(event) => {
                  const nextId = event.target.value
                  setCatIngredientId(nextId)
                  const match = ingredients.find((item) => item.id === nextId)
                  if (match) setCatPrice(match.unit_cost)
                }}
                value={catIngredientId}
              >
                {ingredients.map((ing) => (
                  <option key={ing.id} value={ing.id}>
                    {ing.name} ({ing.unit})
                  </option>
                ))}
              </FormSelect>
              <div className="grid grid-cols-3 gap-2">
                <FormInput
                  label="Unit price"
                  onChange={(event) => setCatPrice(event.target.value)}
                  step="any"
                  type="number"
                  value={catPrice}
                />
                <FormInput
                  label="Min order qty"
                  onChange={(event) => setCatMoq(event.target.value)}
                  step="any"
                  type="number"
                  value={catMoq}
                />
                <FormInput
                  label="Lead time (days)"
                  onChange={(event) => setCatLeadTime(event.target.value)}
                  type="number"
                  value={catLeadTime}
                />
              </div>
              <div className="flex items-center justify-between gap-2">
                <FormInput
                  label="Supplier SKU (optional)"
                  onChange={(event) => setCatSku(event.target.value)}
                  placeholder="SKU-100"
                  value={catSku}
                />
                <label className="mt-5 flex items-center gap-2 text-xs text-bm-text">
                  <input
                    checked={catPreferred}
                    onChange={(event) => setCatPreferred(event.target.checked)}
                    type="checkbox"
                  />
                  Preferred
                </label>
              </div>
              <div className="flex justify-end">
                <PrimaryButton disabled={saving} type="submit">
                  {saving ? 'Adding...' : 'Add to catalog'}
                </PrimaryButton>
              </div>
            </form>
          )}
        </div>
      </Modal>
    </div>
  )
}

export default SuppliersPage
