import { apiClient } from './client'
import type {
  InventoryTransactionRecord,
  OrderAuditEvent,
  ProcurementAnalyticsResponse,
  PurchaseOrderPaymentStatus,
  PurchaseOrderRecord,
  PurchaseOrderStatus,
  ReorderSuggestionsResponse,
  SupplierIngredientRecord,
  SupplierRecord,
} from './types'

export async function getSuppliers(
  restaurantId: string,
  params?: { active_only?: boolean; search?: string },
) {
  const response = await apiClient.get<{ items: SupplierRecord[] }>(
    `/restaurants/${restaurantId}/suppliers`,
    { params },
  )
  return response.data.items
}

export async function createSupplier(
  restaurantId: string,
  input: { name: string; email?: string | null; phone?: string | null },
) {
  const response = await apiClient.post<SupplierRecord>(
    `/restaurants/${restaurantId}/suppliers`,
    input,
  )
  return response.data
}

export async function updateSupplier(
  restaurantId: string,
  supplierId: string,
  input: {
    name?: string
    email?: string | null
    phone?: string | null
    is_active?: boolean
  },
) {
  const response = await apiClient.patch<SupplierRecord>(
    `/restaurants/${restaurantId}/suppliers/${supplierId}`,
    input,
  )
  return response.data
}

export async function getSupplierCatalog(restaurantId: string, supplierId: string) {
  const response = await apiClient.get<{ items: SupplierIngredientRecord[] }>(
    `/restaurants/${restaurantId}/suppliers/${supplierId}/ingredients`,
  )
  return response.data.items
}

export async function addSupplierCatalogItem(
  restaurantId: string,
  supplierId: string,
  input: {
    ingredient_id: string
    supplier_sku?: string | null
    purchase_unit?: string | null
    unit_price: string
    min_order_quantity?: string
    lead_time_days?: number
    is_preferred?: boolean
  },
) {
  const response = await apiClient.post<SupplierIngredientRecord>(
    `/restaurants/${restaurantId}/suppliers/${supplierId}/ingredients`,
    input,
  )
  return response.data
}

export async function updateSupplierCatalogItem(
  restaurantId: string,
  supplierId: string,
  catalogId: string,
  input: {
    supplier_sku?: string | null
    purchase_unit?: string | null
    unit_price?: string
    min_order_quantity?: string
    lead_time_days?: number
    is_preferred?: boolean
  },
) {
  const response = await apiClient.patch<SupplierIngredientRecord>(
    `/restaurants/${restaurantId}/suppliers/${supplierId}/ingredients/${catalogId}`,
    input,
  )
  return response.data
}

export async function deleteSupplierCatalogItem(
  restaurantId: string,
  supplierId: string,
  catalogId: string,
) {
  await apiClient.delete(
    `/restaurants/${restaurantId}/suppliers/${supplierId}/ingredients/${catalogId}`,
  )
}

export async function getIngredientSuppliers(restaurantId: string, ingredientId: string) {
  const response = await apiClient.get<{ items: SupplierIngredientRecord[] }>(
    `/restaurants/${restaurantId}/ingredients/${ingredientId}/suppliers`,
  )
  return response.data.items
}

export async function getPurchaseOrders(
  restaurantId: string,
  params?: { branch_id?: string; status_filter?: PurchaseOrderStatus; limit?: number },
) {
  const response = await apiClient.get<{ items: PurchaseOrderRecord[] }>(
    `/restaurants/${restaurantId}/purchase-orders`,
    { params },
  )
  return response.data.items
}

export async function createPurchaseOrder(
  restaurantId: string,
  input: {
    branch_id: string
    supplier_id: string
    expected_at?: string | null
    tax_amount?: string
    payment_status?: PurchaseOrderPaymentStatus
    notes?: string | null
    items: Array<{ ingredient_id: string; quantity_ordered: string; unit_cost: string }>
  },
) {
  const response = await apiClient.post<PurchaseOrderRecord>(
    `/restaurants/${restaurantId}/purchase-orders`,
    input,
  )
  return response.data
}

export async function updatePurchaseOrder(
  restaurantId: string,
  purchaseOrderId: string,
  input: {
    expected_at?: string | null
    tax_amount?: string
    payment_status?: PurchaseOrderPaymentStatus
    notes?: string | null
    items?: Array<{ ingredient_id: string; quantity_ordered: string; unit_cost: string }>
  },
) {
  const response = await apiClient.patch<PurchaseOrderRecord>(
    `/restaurants/${restaurantId}/purchase-orders/${purchaseOrderId}`,
    input,
  )
  return response.data
}

export async function requestApprovalPurchaseOrder(
  restaurantId: string,
  purchaseOrderId: string,
) {
  const response = await apiClient.post<PurchaseOrderRecord>(
    `/restaurants/${restaurantId}/purchase-orders/${purchaseOrderId}/request-approval`,
  )
  return response.data
}

export async function approvePurchaseOrder(restaurantId: string, purchaseOrderId: string) {
  const response = await apiClient.post<PurchaseOrderRecord>(
    `/restaurants/${restaurantId}/purchase-orders/${purchaseOrderId}/approve`,
  )
  return response.data
}

export async function rejectPurchaseOrder(
  restaurantId: string,
  purchaseOrderId: string,
  reason: string,
) {
  const response = await apiClient.post<PurchaseOrderRecord>(
    `/restaurants/${restaurantId}/purchase-orders/${purchaseOrderId}/reject`,
    { reason },
  )
  return response.data
}

export async function submitPurchaseOrder(restaurantId: string, purchaseOrderId: string) {
  const response = await apiClient.post<PurchaseOrderRecord>(
    `/restaurants/${restaurantId}/purchase-orders/${purchaseOrderId}/submit`,
  )
  return response.data
}

export async function cancelPurchaseOrder(restaurantId: string, purchaseOrderId: string) {
  const response = await apiClient.post<PurchaseOrderRecord>(
    `/restaurants/${restaurantId}/purchase-orders/${purchaseOrderId}/cancel`,
  )
  return response.data
}

export async function receivePurchaseOrder(
  restaurantId: string,
  purchaseOrderId: string,
  input: {
    items: Array<{ purchase_order_item_id: string; quantity_received: string; note?: string | null }>
    note?: string | null
  },
) {
  const response = await apiClient.post<PurchaseOrderRecord>(
    `/restaurants/${restaurantId}/purchase-orders/${purchaseOrderId}/receive`,
    input,
  )
  return response.data
}

export async function getPurchaseOrderAudit(restaurantId: string, purchaseOrderId: string) {
  const response = await apiClient.get<{ items: OrderAuditEvent[] }>(
    `/restaurants/${restaurantId}/purchase-orders/${purchaseOrderId}/audit`,
  )
  return response.data.items
}

export async function getPurchaseOrderReceipts(restaurantId: string, purchaseOrderId: string) {
  const response = await apiClient.get<{ items: InventoryTransactionRecord[] }>(
    `/restaurants/${restaurantId}/purchase-orders/${purchaseOrderId}/receipts`,
  )
  return response.data.items
}

export async function getProcurementAnalytics(
  restaurantId: string,
  params?: { branch_id?: string; start_date?: string; end_date?: string },
) {
  const response = await apiClient.get<ProcurementAnalyticsResponse>(
    `/restaurants/${restaurantId}/procurement/analytics`,
    { params },
  )
  return response.data
}

export async function getReorderSuggestions(restaurantId: string, branchId: string) {
  const response = await apiClient.get<ReorderSuggestionsResponse>(
    `/restaurants/${restaurantId}/procurement/reorder-suggestions`,
    { params: { branch_id: branchId } },
  )
  return response.data
}
