import { apiClient } from './client'
import type {
  Customer,
  Order,
  OrderAuditEvent,
  OrderCreateInput,
  OrderItemCreateInput,
  OrderItemUpdateInput,
  OrderSummary,
  OrderUpdateInput,
} from './types'

export async function getCustomers(restaurantId: string) {
  const response = await apiClient.get<{ items: Customer[] }>(
    `/restaurants/${restaurantId}/customers`,
  )
  return response.data.items
}

export async function createCustomer(
  restaurantId: string,
  input: { name: string; email?: string | null; phone?: string | null },
) {
  const response = await apiClient.post<Customer>(
    `/restaurants/${restaurantId}/customers`,
    input,
  )
  return response.data
}

export async function getOrders(
  restaurantId: string,
  params?: {
    branch_id?: string
    status_filter?: string
    source?: string
    start_date?: string
    end_date?: string
    search?: string
    limit?: number
  },
) {
  const response = await apiClient.get<{ items: Order[] }>(
    `/restaurants/${restaurantId}/orders`,
    { params },
  )
  return response.data.items
}

export async function getOrder(restaurantId: string, orderId: string) {
  const response = await apiClient.get<Order>(
    `/restaurants/${restaurantId}/orders/${orderId}`,
  )
  return response.data
}

export async function createOrder(restaurantId: string, input: OrderCreateInput) {
  const response = await apiClient.post<Order>(
    `/restaurants/${restaurantId}/orders`,
    input,
  )
  return response.data
}

export async function updateOrder(
  restaurantId: string,
  orderId: string,
  input: OrderUpdateInput,
) {
  const response = await apiClient.patch<Order>(
    `/restaurants/${restaurantId}/orders/${orderId}`,
    input,
  )
  return response.data
}

export async function addOrderItem(
  restaurantId: string,
  orderId: string,
  input: OrderItemCreateInput,
) {
  const response = await apiClient.post<Order>(
    `/restaurants/${restaurantId}/orders/${orderId}/items`,
    input,
  )
  return response.data
}

export async function updateOrderItem(
  restaurantId: string,
  orderId: string,
  orderItemId: string,
  input: OrderItemUpdateInput,
) {
  const response = await apiClient.patch<Order>(
    `/restaurants/${restaurantId}/orders/${orderId}/items/${orderItemId}`,
    input,
  )
  return response.data
}

export async function deleteOrderItem(
  restaurantId: string,
  orderId: string,
  orderItemId: string,
) {
  const response = await apiClient.delete<Order>(
    `/restaurants/${restaurantId}/orders/${orderId}/items/${orderItemId}`,
  )
  return response.data
}

export async function completeOrder(restaurantId: string, orderId: string) {
  const response = await apiClient.post<Order>(
    `/restaurants/${restaurantId}/orders/${orderId}/complete`,
  )
  return response.data
}

export async function cancelOrder(
  restaurantId: string,
  orderId: string,
  reason?: string | null,
) {
  const trimmedReason = reason?.trim()
  const response = await apiClient.post<Order>(
    `/restaurants/${restaurantId}/orders/${orderId}/cancel`,
    trimmedReason ? { reason: trimmedReason } : undefined,
  )
  return response.data
}

export async function getOrderAuditEvents(restaurantId: string, orderId: string) {
  const response = await apiClient.get<{ items: OrderAuditEvent[] }>(
    `/restaurants/${restaurantId}/orders/${orderId}/audit`,
  )
  return response.data.items
}

export async function getOrderSummary(
  restaurantId: string,
  startDate: string,
  endDate: string,
  branchId?: string,
) {
  const response = await apiClient.get<OrderSummary>(
    `/restaurants/${restaurantId}/orders/summary`,
    {
      params: {
        start_date: startDate,
        end_date: endDate,
        ...(branchId ? { branch_id: branchId } : {}),
      },
    },
  )
  return response.data
}
