import { apiClient } from './client'

export type InventoryAlertRecord = {
  id: string
  restaurant_id: string
  branch_id: string
  branch_name: string | null
  ingredient_id: string
  ingredient_name: string
  unit: string
  current_quantity: string
  alert_level: 'LOW_STOCK_WARNING' | 'CRITICAL_STOCK' | 'OUT_OF_STOCK'
  severity: 'warning' | 'critical'
  status: 'open' | 'resolved'
  is_read: boolean
  read_at: string | null
  triggered_at: string
  updated_at: string
  resolved_at: string | null
}

export type InventoryAlertListResponse = {
  items: InventoryAlertRecord[]
  open_count: number
  unread_count: number
}

export async function getInventoryAlerts(
  restaurantId: string,
  params?: { branch_id?: string; status?: 'open' | 'resolved' | 'all' },
): Promise<InventoryAlertListResponse> {
  const response = await apiClient.get<InventoryAlertListResponse>(
    `/restaurants/${restaurantId}/inventory-alerts`,
    { params },
  )
  return response.data
}

export async function markInventoryAlertRead(
  restaurantId: string,
  alertId: string,
): Promise<InventoryAlertRecord> {
  const response = await apiClient.post<InventoryAlertRecord>(
    `/restaurants/${restaurantId}/inventory-alerts/${alertId}/read`,
  )
  return response.data
}
