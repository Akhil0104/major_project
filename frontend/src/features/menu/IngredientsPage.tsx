import { Boxes, Pencil, Plus, RefreshCw } from 'lucide-react'
import { useCallback, useEffect, useId, useMemo, useState, type FormEvent } from 'react'
import { getApiErrorMessage } from '../../api/client'
import { createIngredient, getIngredients } from '../../api/intelligenceApi'
import { updateIngredient, updateIngredientStock } from '../../api/recipeApi'
import type { Ingredient } from '../../api/types'
import {
  DataTable,
  EmptyState,
  ErrorState,
  FormInput,
  Modal,
  PageHeader,
  Pagination,
  PrimaryButton,
  SearchBar,
  SecondaryButton,
  StatusBadge,
  ToastNotification,
  type DataTableColumn,
} from '../../components/ui'
import { TableSkeleton } from '../../components/Skeletons'
import { useWorkspace } from '../workspace/useWorkspace'
import {
  formatDecimal,
  formatMoney,
  isValidNonNegativeDecimal,
} from './menuEngineering'

const PAGE_SIZE = 10

type ModalMode = 'create' | 'edit' | 'stock' | null

function IngredientsPage() {
  const { restaurant } = useWorkspace()
  const canManage = restaurant.role === 'owner' || restaurant.role === 'manager'

  const [ingredients, setIngredients] = useState<Ingredient[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadToken, setReloadToken] = useState(0)

  const [searchQuery, setSearchQuery] = useState('')
  const [page, setPage] = useState(1)
  const [toast, setToast] = useState<string | null>(null)

  const [modalMode, setModalMode] = useState<ModalMode>(null)
  const [selectedIngredient, setSelectedIngredient] = useState<Ingredient | null>(null)

  const loadIngredients = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const records = await getIngredients(restaurant.id)
      setIngredients(records)
      setError(null)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setLoading(false)
    }
  }, [restaurant.id])

  useEffect(() => {
    let active = true
    getIngredients(restaurant.id)
      .then((records) => {
        if (active) {
          setIngredients(records)
          setError(null)
        }
      })
      .catch((requestError: unknown) => {
        if (active) {
          setError(getApiErrorMessage(requestError))
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [restaurant.id, reloadToken])

  function handleRetry() {
    setLoading(true)
    setError(null)
    setReloadToken((value) => value + 1)
  }

  const filteredIngredients = useMemo(() => {
    const query = searchQuery.trim().toLowerCase()
    if (!query) return ingredients
    return ingredients.filter(
      (item) =>
        item.name.toLowerCase().includes(query) || item.unit.toLowerCase().includes(query),
    )
  }, [ingredients, searchQuery])

  const pageCount = Math.max(1, Math.ceil(filteredIngredients.length / PAGE_SIZE))
  const currentPage = Math.min(page, pageCount)
  const pagedIngredients = useMemo(() => {
    const start = (currentPage - 1) * PAGE_SIZE
    return filteredIngredients.slice(start, start + PAGE_SIZE)
  }, [filteredIngredients, currentPage])

  async function handleSaved(notice: string) {
    setModalMode(null)
    setSelectedIngredient(null)
    await loadIngredients()
    setToast(notice)
  }

  const columns: Array<DataTableColumn<Ingredient>> = [
    {
      key: 'name',
      header: 'Ingredient',
      render: (item) => (
        <div className="flex items-center gap-3">
          <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-bm-blue-100 text-bm-blue-700">
            <Boxes aria-hidden="true" size={16} />
          </span>
          <span className="font-semibold text-bm-text">{item.name}</span>
        </div>
      ),
    },
    {
      key: 'unit',
      header: 'Unit',
      render: (item) => <StatusBadge tone="neutral">{item.unit}</StatusBadge>,
    },
    {
      key: 'unit_cost',
      header: 'Unit cost',
      render: (item) => (
        <span className="font-medium text-bm-text">
          {formatMoney(restaurant.currency, item.unit_cost)} / {item.unit}
        </span>
      ),
    },
    {
      key: 'current_stock',
      header: 'Current stock',
      render: (item) => (
        <span className="text-bm-text">
          {formatDecimal(item.current_stock)} {item.unit}
        </span>
      ),
    },
    {
      key: 'actions',
      header: 'Actions',
      render: (item) =>
        canManage ? (
          <div className="flex flex-wrap items-center gap-2">
            <SecondaryButton
              aria-label={`Edit ${item.name}`}
              className="min-h-8 px-3 py-1 text-xs"
              onClick={() => {
                setSelectedIngredient(item)
                setModalMode('edit')
              }}
            >
              <Pencil aria-hidden="true" size={13} />
              Edit cost & details
            </SecondaryButton>
            <SecondaryButton
              aria-label={`Update stock for ${item.name}`}
              className="min-h-8 px-3 py-1 text-xs"
              onClick={() => {
                setSelectedIngredient(item)
                setModalMode('stock')
              }}
            >
              Update stock
            </SecondaryButton>
          </div>
        ) : (
          <span className="text-xs text-bm-muted">View only</span>
        ),
    },
  ]

  return (
    <div className="space-y-6">
      <PageHeader
        actions={
          <>
            <SecondaryButton disabled={loading} onClick={() => void loadIngredients()}>
              <RefreshCw
                aria-hidden="true"
                className={loading ? 'animate-spin' : ''}
                size={15}
              />
              {loading ? 'Refreshing...' : 'Refresh'}
            </SecondaryButton>
            {canManage && (
              <PrimaryButton
                onClick={() => {
                  setSelectedIngredient(null)
                  setModalMode('create')
                }}
              >
                <Plus aria-hidden="true" size={16} />
                Add ingredient
              </PrimaryButton>
            )}
          </>
        }
        description="Manage ingredient units, current unit costs, and stock balances. Recipe costing and menu profitability recalculate automatically when unit costs change."
        eyebrow={`${restaurant.name} · Kitchen inputs`}
        title="Ingredients"
      />

      {toast && (
        <ToastNotification message={toast} onDismiss={() => setToast(null)} tone="success" />
      )}

      {!canManage && (
        <div className="rounded-xl border border-bm-border bg-slate-50 px-4 py-3 text-sm text-bm-muted">
          Your role is <span className="font-semibold text-bm-text">{restaurant.role}</span>. Only restaurant owners and managers can add or modify ingredient unit costs and stock.
        </div>
      )}

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="w-full sm:max-w-xs">
          <SearchBar
            label="Search ingredients"
            onChange={(value) => {
              setSearchQuery(value)
              setPage(1)
            }}
            placeholder="Search by name or unit..."
            value={searchQuery}
          />
        </div>
        <p className="text-xs text-bm-muted">
          {ingredients.length} configured {ingredients.length === 1 ? 'ingredient' : 'ingredients'}
        </p>
      </div>

      {loading && ingredients.length === 0 ? (
        <TableSkeleton columns={5} label="Loading ingredients..." rows={5} />
      ) : error ? (
        <ErrorState
          message={error}
          onRetry={handleRetry}
          title="Could not load ingredients"
        />
      ) : ingredients.length === 0 ? (
        <EmptyState
          action={
            canManage ? (
              <PrimaryButton
                onClick={() => {
                  setSelectedIngredient(null)
                  setModalMode('create')
                }}
              >
                <Plus aria-hidden="true" size={16} />
                Add your first ingredient
              </PrimaryButton>
            ) : undefined
          }
          description={`No ingredients have been created for ${restaurant.name} yet.`}
          icon={Boxes}
          title="No ingredients yet"
        />
      ) : filteredIngredients.length === 0 ? (
        <EmptyState
          action={<SecondaryButton onClick={() => setSearchQuery('')}>Clear search</SecondaryButton>}
          description="No ingredients match your search."
          title="No matching ingredients"
        />
      ) : (
        <>
          <DataTable
            columns={columns}
            getRowKey={(item) => item.id}
            rows={pagedIngredients}
          />
          <Pagination
            onPageChange={setPage}
            page={currentPage}
            pageSize={PAGE_SIZE}
            totalItems={filteredIngredients.length}
          />
        </>
      )}

      <IngredientModal
        currency={restaurant.currency}
        ingredient={selectedIngredient}
        mode={modalMode}
        onClose={() => {
          setModalMode(null)
          setSelectedIngredient(null)
        }}
        onSaved={(notice) => void handleSaved(notice)}
        restaurantId={restaurant.id}
      />
    </div>
  )
}

function IngredientModal({
  mode,
  restaurantId,
  currency,
  ingredient,
  onClose,
  onSaved,
}: {
  mode: ModalMode
  restaurantId: string
  currency: string
  ingredient: Ingredient | null
  onClose: () => void
  onSaved: (notice: string) => void
}) {
  if (!mode) return null
  return (
    <IngredientModalContent
      key={`${mode}-${restaurantId}-${ingredient?.id ?? 'new'}`}
      currency={currency}
      ingredient={ingredient}
      mode={mode}
      onClose={onClose}
      onSaved={onSaved}
      restaurantId={restaurantId}
    />
  )
}

function IngredientModalContent({
  mode,
  restaurantId,
  currency,
  ingredient,
  onClose,
  onSaved,
}: {
  mode: Exclude<ModalMode, null>
  restaurantId: string
  currency: string
  ingredient: Ingredient | null
  onClose: () => void
  onSaved: (notice: string) => void
}) {
  const formId = useId()
  const [name, setName] = useState(ingredient?.name ?? '')
  const [unit, setUnit] = useState(ingredient?.unit ?? '')
  const [unitCost, setUnitCost] = useState(ingredient?.unit_cost ?? '')
  const [currentStock, setCurrentStock] = useState(ingredient?.current_stock ?? '0')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const title =
    mode === 'create'
      ? 'Add ingredient'
      : mode === 'edit'
        ? `Edit ${ingredient?.name ?? 'ingredient'}`
        : `Update stock · ${ingredient?.name ?? ''}`

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    if (mode === 'stock') {
      if (!ingredient) return
      const trimmedStock = currentStock.trim()
      if (!isValidNonNegativeDecimal(trimmedStock)) {
        setError('Enter a valid non-negative stock quantity (up to 4 decimal places).')
        return
      }
      setBusy(true)
      try {
        await updateIngredientStock(restaurantId, ingredient.id, trimmedStock)
        onSaved(`Updated stock balance for "${ingredient.name}".`)
      } catch (requestError) {
        setError(getApiErrorMessage(requestError))
      } finally {
        setBusy(false)
      }
      return
    }

    const trimmedName = name.trim()
    const trimmedUnit = unit.trim()
    const trimmedCost = unitCost.trim()

    if (!trimmedName || trimmedName.length > 160) {
      setError('Enter an ingredient name (1 to 160 characters).')
      return
    }
    if (!trimmedUnit || trimmedUnit.length > 32) {
      setError('Enter a measurement unit (1 to 32 characters, e.g. kg, l, pcs).')
      return
    }
    if (!isValidNonNegativeDecimal(trimmedCost)) {
      setError('Enter a valid non-negative unit cost (up to 4 decimal places).')
      return
    }

    if (mode === 'create') {
      const trimmedStock = currentStock.trim()
      if (!isValidNonNegativeDecimal(trimmedStock)) {
        setError('Enter a valid non-negative starting stock (up to 4 decimal places).')
        return
      }
      setBusy(true)
      try {
        await createIngredient(restaurantId, {
          name: trimmedName,
          unit: trimmedUnit,
          unit_cost: trimmedCost,
          current_stock: trimmedStock,
        })
        onSaved(`Created ingredient "${trimmedName}".`)
      } catch (requestError) {
        setError(getApiErrorMessage(requestError))
      } finally {
        setBusy(false)
      }
      return
    }

    if (!ingredient) return
    const payload: { name?: string; unit?: string; unit_cost?: string } = {}
    if (trimmedName !== ingredient.name) payload.name = trimmedName
    if (trimmedUnit !== ingredient.unit) payload.unit = trimmedUnit
    if (trimmedCost !== ingredient.unit_cost) payload.unit_cost = trimmedCost

    if (Object.keys(payload).length === 0) {
      setError('Make at least one change before saving.')
      return
    }

    setBusy(true)
    try {
      await updateIngredient(restaurantId, ingredient.id, payload)
      onSaved(`Updated ingredient "${trimmedName}".`)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      description={
        mode === 'stock'
          ? `Adjust on-hand inventory balance in ${ingredient?.unit ?? 'units'}.`
          : 'Recipe lines use this ingredient unit and unit cost for profitability estimates.'
      }
      footer={
        <>
          <SecondaryButton disabled={busy} onClick={onClose}>
            Cancel
          </SecondaryButton>
          <PrimaryButton disabled={busy} form={formId} type="submit">
            {busy ? 'Saving...' : mode === 'create' ? 'Create ingredient' : 'Save changes'}
          </PrimaryButton>
        </>
      }
      onClose={onClose}
      open
      title={title}
    >
      <form className="space-y-4" id={formId} onSubmit={handleSubmit}>
        {error && (
          <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-bm-critical" role="alert">
            {error}
          </p>
        )}

        {mode !== 'stock' && (
          <>
            <FormInput
              disabled={busy}
              label="Ingredient name *"
              onChange={(event) => setName(event.target.value)}
              placeholder="Mozzarella Cheese"
              value={name}
            />
            <div className="grid gap-4 sm:grid-cols-2">
              <FormInput
                disabled={busy}
                label="Unit *"
                onChange={(event) => setUnit(event.target.value)}
                placeholder="kg"
                value={unit}
              />
              <FormInput
                disabled={busy}
                label={`Unit cost (${currency}) *`}
                onChange={(event) => setUnitCost(event.target.value)}
                placeholder="4.50"
                value={unitCost}
              />
            </div>
          </>
        )}

        {(mode === 'create' || mode === 'stock') && (
          <FormInput
            disabled={busy}
            label={mode === 'create' ? 'Starting stock *' : `Current stock (${ingredient?.unit ?? ''}) *`}
            onChange={(event) => setCurrentStock(event.target.value)}
            placeholder="10"
            value={currentStock}
          />
        )}
      </form>
    </Modal>
  )
}

export default IngredientsPage
