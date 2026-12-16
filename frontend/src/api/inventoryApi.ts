import { apiClient } from './client'
import type {
  BranchStockItem,
  BranchStockSummary,
  InventoryMovementType,
  InventoryTransactionRecord,
  StockTransferResult,
} from './types'

export async function getBranchInventory(
  restaurantId: string,
  params?: { branch_id?: string; search?: string; low_stock_only?: boolean },
) {
  const response = await apiClient.get<BranchStockSummary>(
    `/restaurants/${restaurantId}/inventory`,
    { params },
  )
  return response.data
}

export async function updateBranchStockThresholds(
  restaurantId: string,
  branchId: string,
  ingredientId: string,
  input: { low_stock_threshold?: string | null; reorder_level?: string | null },
) {
  const response = await apiClient.patch<BranchStockItem>(
    `/restaurants/${restaurantId}/inventory/branches/${branchId}/ingredients/${ingredientId}/thresholds`,
    input,
  )
  return response.data
}

export async function getInventoryTransactions(
  restaurantId: string,
  params?: {
    branch_id?: string
    ingredient_id?: string
    movement_type?: InventoryMovementType
    start_date?: string
    end_date?: string
    limit?: number
  },
) {
  const response = await apiClient.get<{ items: InventoryTransactionRecord[] }>(
    `/restaurants/${restaurantId}/inventory/transactions`,
    { params },
  )
  return response.data.items
}

export async function recordStockAdjustment(
  restaurantId: string,
  input: {
    branch_id: string
    ingredient_id: string
    quantity_delta: string
    note?: string | null
  },
) {
  const response = await apiClient.post<InventoryTransactionRecord>(
    `/restaurants/${restaurantId}/inventory/adjustments`,
    { movement_type: 'adjustment', ...input },
  )
  return response.data
}

export async function recordStockCount(
  restaurantId: string,
  input: {
    branch_id: string
    ingredient_id: string
    counted_quantity: string
    note?: string | null
  },
) {
  const response = await apiClient.post<InventoryTransactionRecord>(
    `/restaurants/${restaurantId}/inventory/counts`,
    input,
  )
  return response.data
}

export async function recordStockTransfer(
  restaurantId: string,
  input: {
    from_branch_id: string
    to_branch_id: string
    ingredient_id: string
    quantity: string
    note?: string | null
  },
) {
  const response = await apiClient.post<StockTransferResult>(
    `/restaurants/${restaurantId}/inventory/transfers`,
    input,
  )
  return response.data
}
